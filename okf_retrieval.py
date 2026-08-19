"""Retrieval over an OKF bundle, used instead of stuffing raw PDF text.

The chat and explain endpoints used to paste the first 4,000 characters of the
extracted PDF into the system prompt. That is cheap but blunt: the answer to a
question near the end of a long document simply is not in the window, and the
model gets no signal about which part of the document matters.

This module retrieves over the OKF tree instead. The unit of retrieval is a
whole concept page, which is what makes this different from chunk-based vector
RAG:

  * Pages are authored units, not fixed-width windows, so a definition is never
    split across a chunk boundary and no chunk overlap tuning is needed.
  * Scoring is BM25 over the page text with field boosts for the frontmatter
    `title` and `tags`, so it is deterministic, inspectable and needs no
    embedding model, vector store or re-index step.
  * After scoring, one hop of the bundle's own link graph is followed, so a
    topic page drags in the concept pages it references even when the question
    never used those words. This is the part a flat chunk index cannot do.

`retrieve` returns ranked page records; `build_context` renders them into a
prompt block with the source path on each, so answers can cite where they came
from.
"""
from __future__ import annotations

import math
import re

from okf_agent import FRONTMATTER_RE, LINK_RE

# BM25 parameters, the usual defaults.
K1 = 1.5
B = 0.75

# Frontmatter fields are repeated into the scored token stream this many times.
TITLE_BOOST = 3
TAG_BOOST = 2
TYPE_BOOST = 1

DEFAULT_LIMIT = 6
DEFAULT_BUDGET = 6000
# A linked page inherits this share of the score of the page that linked to it.
LINK_DECAY = 0.35

# Prior on the frontmatter `type`. Assessment pages are practice artefacts
# derived from the knowledge, not the knowledge itself, so a quiz that happens
# to repeat the question's wording should not outrank the page that actually
# answers it. Having a declared type on every page is what makes this possible;
# a flat chunk index has nothing to apply a prior to.
TYPE_WEIGHTS = {
    "Concept": 1.0,
    "Study Topic": 1.0,
    "Mind Map Branch": 0.9,
    "Revision Sheet": 0.7,
    "Flashcard Deck": 0.5,
    "Quiz": 0.4,
    "Exam": 0.4,
}
DEFAULT_TYPE_WEIGHT = 1.0

# A figure page carries only its caption as text, so it can never out-score a
# prose page on raw term overlap -- even for "show me the diagram of X", where
# the figure is exactly what was asked for. When the question signals visual
# intent, Figure pages get promoted.
VISUAL_INTENT_RE = re.compile(
    r"\b(diagram|figure|fig|image|picture|photo|illustrat\w*|graph|chart|plot|"
    r"drawing|sketch|visual\w*|show me|look\w* like|depict\w*|labell?ed)\b",
    re.IGNORECASE)
VISUAL_INTENT_BOOST = 2.5
FIGURE_TYPE = "Figure"


def has_visual_intent(question: str) -> bool:
    return bool(VISUAL_INTENT_RE.search(question or ""))

STOPWORDS = frozenset("""
a an and are as at be been but by can could did do does for from had has have
how i if in into is it its me my of on or our so some than that the their them
then there these they this those to was were what when where which who why
will with would you your about above after again all also am any because been
before being below between both during each few further here him his more most
no nor not now only other out over own same such too under until up very
""".split())

TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalise(word: str) -> str:
    """Very light suffix stripping: enough to match plurals, no full stemmer."""
    for suffix in ("ations", "ation", "ing", "ies", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def tokenize(text: str) -> list:
    return [_normalise(w) for w in TOKEN_RE.findall((text or "").lower())
            if w not in STOPWORDS and len(w) > 1]


def _parse_page(path: str, markdown: str) -> dict:
    """Split one page into its frontmatter fields and its body."""
    fields, body = {}, markdown
    match = FRONTMATTER_RE.match(markdown or "")
    if match:
        body = markdown[match.end():]
        for line in match.group(1).splitlines():
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            value = value.strip()
            if value.startswith("[") and value.endswith("]"):
                fields[key.strip()] = [v.strip().strip('"')
                                       for v in value[1:-1].split(",") if v.strip()]
            else:
                fields[key.strip()] = value.strip('"')

    return {
        "path": path,
        "type": fields.get("type", ""),
        "title": fields.get("title", "") or path.rsplit("/", 1)[-1][:-3],
        "description": fields.get("description", ""),
        "tags": fields.get("tags", []) if isinstance(fields.get("tags"), list) else [],
        "body": body.strip(),
        "links": [t.lstrip("/") for t in LINK_RE.findall(markdown or "")],
    }


def index_tree(tree: dict) -> dict:
    """Build the BM25 index. Cheap enough to do per request for a bundle."""
    pages, doc_freq = [], {}

    for path in sorted(tree):
        if not path.endswith(".md") or not isinstance(tree[path], str):
            continue
        record = _parse_page(path, tree[path])
        # Index pages are navigation, not knowledge: they would otherwise
        # outrank real content by repeating every title in the bundle.
        if record["type"] == "Index" or path.endswith("/index.md") or path == "log.md":
            record["navigational"] = True
        else:
            record["navigational"] = False

        tokens = (tokenize(record["title"]) * TITLE_BOOST
                  + tokenize(" ".join(record["tags"])) * TAG_BOOST
                  + tokenize(record["type"]) * TYPE_BOOST
                  + tokenize(record["body"]))
        counts = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        record["counts"] = counts
        record["length"] = len(tokens)
        for token in counts:
            doc_freq[token] = doc_freq.get(token, 0) + 1
        pages.append(record)

    scorable = [p for p in pages if not p["navigational"]] or pages
    avg_len = sum(p["length"] for p in scorable) / len(scorable) if scorable else 1.0
    return {"pages": pages, "by_path": {p["path"]: p for p in pages},
            "doc_freq": doc_freq, "count": len(pages) or 1,
            "avg_len": avg_len or 1.0}


def _bm25(index: dict, page: dict, query_tokens) -> float:
    score, n = 0.0, index["count"]
    for token in query_tokens:
        tf = page["counts"].get(token, 0)
        if not tf:
            continue
        df = index["doc_freq"].get(token, 0)
        idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
        norm = 1 - B + B * (page["length"] / index["avg_len"])
        score += idf * (tf * (K1 + 1)) / (tf + K1 * norm)
    return score


def retrieve(tree: dict, question: str, *, limit: int = DEFAULT_LIMIT,
             expand: bool = True, index: dict = None) -> list:
    """Rank pages for a question. Returns records with a `score` and `why`."""
    index = index or index_tree(tree)
    query_tokens = tokenize(question)
    if not query_tokens:
        return []

    visual = has_visual_intent(question)
    scored = {}
    for page in index["pages"]:
        if page["navigational"]:
            continue
        score = _bm25(index, page, query_tokens) * TYPE_WEIGHTS.get(
            page["type"], DEFAULT_TYPE_WEIGHT)
        if visual and page["type"] == FIGURE_TYPE:
            score *= VISUAL_INTENT_BOOST
        if score > 0:
            scored[page["path"]] = {"page": page, "score": score, "why": "matched"}

    if expand:
        # One hop along the bundle's own links: a topic that matched pulls in
        # the concepts it defines, which is how the graph earns its keep.
        for entry in sorted(scored.values(), key=lambda e: -e["score"])[:limit]:
            for target in entry["page"]["links"]:
                linked = index["by_path"].get(target)
                if not linked or linked["navigational"]:
                    continue
                inherited = entry["score"] * LINK_DECAY
                current = scored.get(target)
                if current is None:
                    scored[target] = {"page": linked, "score": inherited,
                                      "why": f"linked from {entry['page']['path']}"}
                elif current["score"] < inherited:
                    current["score"] = inherited

    ranked = sorted(scored.values(), key=lambda e: (-e["score"], e["page"]["path"]))
    return [{**e["page"], "score": round(e["score"], 4), "why": e["why"]}
            for e in ranked[:limit]]


def build_context(tree: dict, question: str, *, limit: int = DEFAULT_LIMIT,
                  budget: int = DEFAULT_BUDGET) -> tuple:
    """Render retrieved pages into a prompt block.

    Returns (context, cited_paths). Each page keeps its source path so the model
    can cite it and so a wrong answer can be traced to the page that caused it.
    """
    hits = retrieve(tree, question, limit=limit)
    if not hits:
        return "", []

    parts, cited, used = [], [], 0
    for hit in hits:
        block = (f"--- source: {hit['path']} (type: {hit['type']}) ---\n"
                 f"{hit['body']}\n")
        if used + len(block) > budget:
            if cited:
                break
            block = block[:budget]
        parts.append(block)
        cited.append(hit["path"])
        used += len(block)

    return "\n".join(parts), cited

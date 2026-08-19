"""Retrieval benchmark: truncation vs chunk RAG vs OKF, lexical and dense.

Run: python bench_retrieval.py

WHAT THIS MEASURES
    Retrieval hit rate: given a question, does the assembled context actually
    contain the fact needed to answer it? Every strategy gets the SAME
    character budget, so this compares how well each one spends a fixed
    context window.

    The arms form a 2x2 over the two things that actually differ, plus the
    old behaviour as a floor:

                        lexical (BM25)        dense (embeddings)
        fixed chunks    chunk BM25 RAG        chunk dense RAG
        OKF pages       OKF (shipped)         OKF dense

    Reading across a row isolates the SCORER; reading down a column isolates
    the RETRIEVAL UNIT. The shipped OKF arm additionally carries the type
    prior and one-hop link expansion, so it is the full system rather than a
    clean cell of the grid -- that is called out in the output.

WHAT THIS DOES NOT MEASURE
    * End-to-end answer accuracy. No generation model is called; a perfect
      context can still be answered badly.
    * Real documents. The corpus is synthetic and generated below, so the
      absolute numbers describe this fixture, not PDFs in general.
    * Every embedding model. Dense arms use whatever EMBED_MODEL points at
      (default nomic-embed-text via Ollama), with that model's documented
      search_document/search_query prefixes.

EXPERIMENTAL DESIGN
    Each generated document has N sections; exactly one section carries the
    fact answering a given question. Questions are held out -- they are phrased
    differently from the section text and are never part of the indexed corpus,
    so no strategy can win by finding an answer key. The raw-text baselines and
    the OKF bundle are built from the same notes + glossary content.
"""
from __future__ import annotations

import json
import math
import os
import urllib.error
import urllib.request
from datetime import datetime
from types import SimpleNamespace

import okf_agent
import okf_retrieval

BUDGET = 4000          # characters of context, identical for every strategy
CHUNK_SIZE = 800       # characters per chunk in the chunked baselines
CHUNK_OVERLAP = 100

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
# nomic-embed-text is trained with asymmetric prefixes; omitting them would
# handicap the dense arms and make this comparison dishonest.
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "
EMBED_BATCH = 32

FILLER = ("This section reviews the surrounding background material and its "
          "routine experimental context in ordinary descriptive language. ")

TOPICS = [
    ("glycolysis", "hexokinase"), ("the Krebs cycle", "isocitrate dehydrogenase"),
    ("fatty acid synthesis", "acetyl-CoA carboxylase"),
    ("cholesterol synthesis", "HMG-CoA reductase"),
    ("the urea cycle", "carbamoyl phosphate synthetase"),
    ("glycogen breakdown", "glycogen phosphorylase"),
    ("pyrimidine synthesis", "aspartate transcarbamoylase"),
    ("purine synthesis", "PRPP amidotransferase"),
    ("the pentose phosphate pathway", "glucose-6-phosphate dehydrogenase"),
    ("ketone body synthesis", "HMG-CoA synthase"),
]


# -- corpus -------------------------------------------------------------------
def make_document(n_sections: int):
    """Build a document plus a held-out query set.

    Returns (doc, raw_text, queries) where queries is [(question, gold_fact)].
    """
    sections, terms, queries = [], [], []
    for i in range(n_sections):
        topic, enzyme = TOPICS[i % len(TOPICS)]
        # Disambiguate repeats so each fact stays unique across the document.
        topic = f"{topic} (stage {i // len(TOPICS) + 1})" if i >= len(TOPICS) else topic
        enzyme = f"{enzyme} isoform {i // len(TOPICS) + 1}" if i >= len(TOPICS) else enzyme

        fact = f"The rate limiting enzyme of {topic} is {enzyme}."
        sections.append({
            "heading": topic.title(),
            "content": FILLER * 3 + fact + " " + FILLER * 2,
            "key_terms": [topic],
        })
        terms.append({"term": topic, "definition": f"A metabolic pathway. {fact}",
                      "example": ""})
        queries.append((f"Which enzyme controls the rate of {topic}?", enzyme))

    notes = {"subject": "Biochemistry", "title": "Metabolic Pathways",
             "summary": "Regulation of the major metabolic pathways.",
             "sections": sections, "key_takeaways": []}
    glossary = {"subject": "Biochemistry", "title": "Metabolic Pathways",
                "summary": "Terms.", "terms": terms}

    doc = SimpleNamespace(
        session_id="bench-0000-0000-0000-000000000000",
        title="Metabolic Pathways.pdf",
        upload_time=datetime(2026, 8, 19, 12, 0, 0),
        materials=[SimpleNamespace(type="notes", content=notes),
                   SimpleNamespace(type="glossary", content=glossary)],
    )
    raw_text = " ".join(s["content"] for s in sections)
    return doc, raw_text, queries


def chunk(raw_text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    chunks, start = [], 0
    while start < len(raw_text):
        chunks.append(raw_text[start:start + size])
        start += size - overlap
    return chunks


# -- embeddings ---------------------------------------------------------------
class Embedder:
    """Minimal Ollama embedding client. Degrades to unavailable, never raises."""

    def __init__(self, url=OLLAMA_URL, model=EMBED_MODEL):
        self.url, self.model, self.cache = url, model, {}
        self.available, self.reason = self._probe()

    def _post(self, path, payload, timeout=120):
        request = urllib.request.Request(
            self.url + path, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())

    def _probe(self):
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=10) as r:
                names = [m["name"] for m in json.loads(r.read()).get("models", [])]
        except Exception as exc:
            return False, f"Ollama unreachable at {self.url} ({exc})"
        if not any(n == self.model or n.startswith(self.model + ":") for n in names):
            return False, f"model {self.model!r} not pulled (have: {', '.join(names)})"
        return True, ""

    def embed(self, texts, prefix):
        """Embed, using the cache. Returns a list of unit-normalised vectors."""
        missing = [t for t in texts if (prefix + t) not in self.cache]
        for i in range(0, len(missing), EMBED_BATCH):
            batch = missing[i:i + EMBED_BATCH]
            data = self._post("/api/embed", {"model": self.model,
                                             "input": [prefix + t for t in batch]})
            for text, vector in zip(batch, data["embeddings"]):
                norm = math.sqrt(sum(v * v for v in vector)) or 1.0
                self.cache[prefix + text] = [v / norm for v in vector]
        return [self.cache[prefix + t] for t in texts]


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


# -- corpus bundle passed to every strategy -----------------------------------
class Corpus:
    def __init__(self, doc, raw_text, user, embedder):
        self.raw_text = raw_text
        self.tree = okf_agent.build_tree(doc, user)
        self.chunks = chunk(raw_text)

        # OKF pages, minus navigational index pages, same filter the shipped
        # retriever applies -- otherwise the dense arm gets a different corpus.
        index = okf_retrieval.index_tree(self.tree)
        self.pages = [p for p in index["pages"] if not p["navigational"]]
        self.page_texts = [f"{p['title']}\n\n{p['body']}" for p in self.pages]

        self.embedder = embedder
        self.chunk_vectors = None
        self.page_vectors = None
        if embedder.available:
            self.chunk_vectors = embedder.embed(self.chunks, DOC_PREFIX)
            self.page_vectors = embedder.embed(self.page_texts, DOC_PREFIX)

    def query_vector(self, question):
        return self.embedder.embed([question], QUERY_PREFIX)[0]


# -- strategies ---------------------------------------------------------------
def strategy_truncate(corpus, _question, budget=BUDGET):
    """What the app did before: paste the front of the document."""
    return corpus.raw_text[:budget]


def _bm25_rank(chunks, question):
    """Textbook BM25 over fixed-width chunks: the lexical RAG baseline."""
    tokenized = [okf_retrieval.tokenize(c) for c in chunks]
    doc_freq = {}
    for tokens in tokenized:
        for token in set(tokens):
            doc_freq[token] = doc_freq.get(token, 0) + 1
    n = len(chunks) or 1
    avg_len = sum(len(t) for t in tokenized) / n if n else 1.0

    query = okf_retrieval.tokenize(question)
    scored = []
    for i, tokens in enumerate(tokenized):
        counts = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        score = 0.0
        for token in query:
            tf = counts.get(token, 0)
            if not tf:
                continue
            df = doc_freq.get(token, 0)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            norm = 1 - okf_retrieval.B + okf_retrieval.B * (len(tokens) / (avg_len or 1))
            score += idf * (tf * (okf_retrieval.K1 + 1)) / (tf + okf_retrieval.K1 * norm)
        scored.append((score, i))
    return [i for score, i in sorted(scored, key=lambda s: (-s[0], s[1])) if score > 0]


def _fill(texts, order, budget):
    """Greedily fill the context budget in rank order."""
    parts, used = [], 0
    for i in order:
        if used + len(texts[i]) > budget:
            break
        parts.append(texts[i])
        used += len(texts[i])
    return "\n".join(parts)


def strategy_chunk_bm25(corpus, question, budget=BUDGET):
    return _fill(corpus.chunks, _bm25_rank(corpus.chunks, question), budget)


def _dense_order(vectors, query_vec):
    scored = [(cosine(v, query_vec), i) for i, v in enumerate(vectors)]
    return [i for _, i in sorted(scored, key=lambda s: (-s[0], s[1]))]


def strategy_chunk_dense(corpus, question, budget=BUDGET):
    order = _dense_order(corpus.chunk_vectors, corpus.query_vector(question))
    return _fill(corpus.chunks, order, budget)


def strategy_okf_dense(corpus, question, budget=BUDGET):
    order = _dense_order(corpus.page_vectors, corpus.query_vector(question))
    return _fill(corpus.page_texts, order, budget)


def strategy_okf_shipped(corpus, question, budget=BUDGET):
    """The system as shipped: BM25 + type prior + one-hop link expansion."""
    context, _ = okf_retrieval.build_context(corpus.tree, question, limit=8,
                                             budget=budget)
    return context


STRATEGIES = [
    ("truncate (old behaviour)", strategy_truncate, False),
    ("chunks + BM25", strategy_chunk_bm25, False),
    ("chunks + dense", strategy_chunk_dense, True),
    ("OKF pages + dense", strategy_okf_dense, True),
    ("OKF shipped (BM25+graph)", strategy_okf_shipped, False),
]


# -- harness ------------------------------------------------------------------
def evaluate(n_sections, embedder):
    doc, raw_text, queries = make_document(n_sections)
    user = SimpleNamespace(email="bench@example.com", full_name="Bench")
    corpus = Corpus(doc, raw_text, user, embedder)

    results = []
    for label, fn, needs_embeddings in STRATEGIES:
        if needs_embeddings and not embedder.available:
            results.append({"label": label, "skipped": True})
            continue
        hits, total_chars = 0, 0
        for question, gold in queries:
            context = fn(corpus, question)
            total_chars += len(context)
            if gold.lower() in context.lower():
                hits += 1
        results.append({"label": label, "skipped": False,
                        "hit_rate": hits / len(queries), "hits": hits,
                        "queries": len(queries),
                        "avg_chars": total_chars / len(queries)})
    return corpus, queries, results


def main():
    embedder = Embedder()
    print(f"Retrieval benchmark - {BUDGET} character budget for every strategy")
    print("Metric: does the assembled context contain the fact that answers "
          "the question?")
    if embedder.available:
        print(f"Dense arms: {EMBED_MODEL} via {OLLAMA_URL}")
    else:
        print(f"Dense arms SKIPPED: {embedder.reason}")
    print()

    for n_sections in (10, 25, 50):
        corpus, queries, results = evaluate(n_sections, embedder)
        print(f"--- {n_sections} sections | {len(corpus.raw_text):,} chars raw "
              f"| {len(corpus.chunks)} chunks | {len(corpus.pages)} OKF pages "
              f"| {len(queries)} held-out questions ---")
        print(f"{'strategy':<28} {'hit rate':>10} {'hits':>10} {'avg context':>13}")
        for row in results:
            if row["skipped"]:
                print(f"{row['label']:<28} {'skipped':>10}")
                continue
            print(f"{row['label']:<28} {row['hit_rate']:>9.1%} "
                  f"{str(row['hits']) + '/' + str(row['queries']):>10} "
                  f"{row['avg_chars']:>12,.0f}c")
        print()

    print("Caveats: synthetic corpus; retrieval only, no generation model is\n"
          "called, so this is not end-to-end answer accuracy. The OKF shipped\n"
          "arm includes the type prior and link expansion, so it is the full\n"
          "system rather than a clean cell of the unit-vs-scorer grid.")


if __name__ == "__main__":
    main()

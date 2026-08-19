"""Google Open Knowledge Format (OKF v0.1) export for Study.

Google Cloud's OKF (announced 2026-06-13) represents knowledge as a directory
of markdown files with YAML frontmatter, cross-linked with ordinary markdown
links, so both people and agents can walk it. That is a different standard from
the Frictionless Data Package export in `okf.py`: that one ships tabular rows
to data tooling, this one ships navigable concepts to an LLM. Both are built
from the same generated study materials.

Layout produced for one document: `index.md` (entry point) and `log.md` at the
root, then `topics/<slug>.md` per note section, `concepts/<slug>.md` per
glossary term, `branches/<slug>.md` per mind map branch, `assessments/` for the
flashcard deck, quiz and exam, and `revision/index.md`.

Every populated directory also carries an `index.md`, which is what lets an
agent navigate by progressive disclosure instead of reading the whole bundle.
Note sections link their key terms to `concepts/` pages where a glossary entry
exists, so the bundle is a graph rather than a flat pile of files.

`build_tree` returns {path: markdown}; `to_bundle` zips it.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime, timezone

from okf import slugify

OKF_VERSION = "0.1"
SPEC_URL = "https://github.com/GoogleCloudPlatform/knowledge-catalog/tree/main/okf"

# Concept types. OKF makes `type` the one required frontmatter field and leaves
# the vocabulary to the producer, so these are ours and are kept stable.
TYPE_DOCUMENT = "Study Document"
TYPE_INDEX = "Index"
TYPE_TOPIC = "Study Topic"
TYPE_CONCEPT = "Concept"
TYPE_BRANCH = "Mind Map Branch"
TYPE_FLASHCARDS = "Flashcard Deck"
TYPE_QUIZ = "Quiz"
TYPE_EXAM = "Exam"
TYPE_REVISION = "Revision Sheet"
TYPE_FIGURE = "Figure"

FRONTMATTER_ORDER = ("type", "title", "description", "resource", "tags", "timestamp")
# Emitted unquoted so they parse as YAML timestamps, matching the spec's example.
BARE_FIELDS = ("timestamp",)

MAX_DESCRIPTION = 200


# -- YAML frontmatter --------------------------------------------------------
def _flat(value) -> str:
    """Collapse to a single line: YAML scalars here are never multi-line."""
    return re.sub(r"\s+", " ", str(value)).strip()


def _quote(value) -> str:
    return '"' + _flat(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _trim(value, limit: int = MAX_DESCRIPTION) -> str:
    text = _flat(value)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "..."


def frontmatter(fields: dict) -> str:
    """Render the YAML frontmatter block. `type` is mandatory per spec."""
    lines = ["---"]
    for key in FRONTMATTER_ORDER:
        value = fields.get(key)
        if value is None or value == "" or value == []:
            continue
        if isinstance(value, (list, tuple)):
            lines.append(f"{key}: [" + ", ".join(_quote(v) for v in value) + "]")
        elif key in BARE_FIELDS:
            lines.append(f"{key}: {_flat(value)}")
        else:
            lines.append(f"{key}: {_quote(value)}")
    lines.append("---")
    return "\n".join(lines)


def page(fields: dict, body: str) -> str:
    return frontmatter(fields) + "\n\n" + body.rstrip() + "\n"


# -- helpers -----------------------------------------------------------------
def _cell(value) -> str:
    """Escape a value for a markdown table cell."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(v) for v in value)
    return _flat(value).replace("|", "\\|")


def _unique(slug: str, taken: set) -> str:
    """Filenames must not collide when two sections share a heading."""
    base = slug or "item"
    candidate, n = base, 2
    while candidate in taken:
        candidate, n = f"{base}-{n}", n + 1
    taken.add(candidate)
    return candidate


def _stamp(value=None) -> str:
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    else:
        dt = datetime.now(timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _materials_by_type(doc) -> dict:
    """{material_type: content}. Later materials win, matching /api/reload."""
    out = {}
    for mat in (doc.materials or []):
        key = mat.type.value if hasattr(mat.type, "value") else str(mat.type)
        out[key] = mat.content or {}
    return out


def _descriptive(materials: dict) -> dict:
    out = {}
    for content in materials.values():
        for key in ("subject", "title", "summary"):
            if not out.get(key) and content.get(key):
                out[key] = content[key]
    return out


def _link(title, path: str) -> str:
    return f"[{_flat(title)}]({path})"


# -- per-material page builders ----------------------------------------------
def _concept_pages(content: dict, base_tags, stamp, resource) -> dict:
    """Glossary terms become the bundle's canonical concept pages."""
    pages, taken = {}, set()
    for term in content.get("terms") or []:
        if not isinstance(term, dict) or not term.get("term"):
            continue
        slug = _unique(slugify(term["term"], "term"), taken)
        body = [f"# {_flat(term['term'])}", "", _flat(term.get("definition", "")), ""]
        if term.get("example"):
            body += ["## Example", "", _flat(term["example"]), ""]
        pages[f"concepts/{slug}.md"] = page(
            {"type": TYPE_CONCEPT, "title": term["term"],
             "description": _trim(term.get("definition", "")),
             "resource": resource, "tags": list(base_tags) + ["glossary"],
             "timestamp": stamp},
            "\n".join(body))
    return pages


def _topic_pages(content: dict, base_tags, stamp, resource, concept_paths) -> dict:
    """Note sections, with key terms linked into concepts/ where they exist."""
    pages, taken = {}, set()
    for section in content.get("sections") or []:
        if not isinstance(section, dict) or not section.get("heading"):
            continue
        slug = _unique(slugify(section["heading"], "section"), taken)
        body = [f"# {_flat(section['heading'])}", "",
                _flat(section.get("content", "")), ""]
        terms = [t for t in (section.get("key_terms") or []) if t]
        if terms:
            body += ["## Key terms", ""]
            for term in terms:
                target = concept_paths.get(_flat(term).lower())
                body.append(f"- {_link(term, target)}" if target
                            else f"- `{_flat(term)}`")
            body.append("")
        pages[f"topics/{slug}.md"] = page(
            {"type": TYPE_TOPIC, "title": section["heading"],
             "description": _trim(section.get("content", "")),
             "resource": resource,
             "tags": list(base_tags) + [_flat(t).lower() for t in terms[:5]],
             "timestamp": stamp},
            "\n".join(body))
    return pages


def _branch_pages(content: dict, base_tags, stamp, resource) -> dict:
    pages, taken = {}, set()
    for branch in content.get("branches") or []:
        if not isinstance(branch, dict) or not branch.get("name"):
            continue
        slug = _unique(slugify(branch["name"], "branch"), taken)
        body = [f"# {_flat(branch['name'])}", ""]
        subtopics = [s for s in (branch.get("subtopics") or [])
                     if isinstance(s, dict) and s.get("name")]
        for sub in subtopics:
            body += [f"## {_flat(sub['name'])}", ""]
            for detail in (sub.get("details") or []):
                body.append(f"- {_flat(detail)}")
            body.append("")
        summary = (", ".join(_flat(s["name"]) for s in subtopics) if subtopics
                   else _flat(branch["name"]))
        pages[f"branches/{slug}.md"] = page(
            {"type": TYPE_BRANCH, "title": branch["name"],
             "description": _trim(f"Mind map branch covering {summary}."),
             "resource": resource, "tags": list(base_tags) + ["mindmap"],
             "timestamp": stamp},
            "\n".join(body))
    return pages


def _table_page(rows, headers, keys, fields, heading, intro) -> str:
    body = [f"# {heading}", ""]
    if intro:
        body += [intro, ""]
    body.append("| " + " | ".join(headers) + " |")
    body.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        body.append("| " + " | ".join(_cell(row.get(k)) for k in keys) + " |")
    body.append("")
    return page(fields, "\n".join(body))


def _assessment_pages(materials: dict, base_tags, stamp, resource) -> dict:
    pages = {}

    cards = [c for c in (materials.get("flashcards", {}).get("flashcards") or [])
             if isinstance(c, dict) and c.get("front")]
    if cards:
        pages["assessments/flashcards.md"] = _table_page(
            cards, ["Front", "Back", "Difficulty"], ["front", "back", "difficulty"],
            {"type": TYPE_FLASHCARDS, "title": "Flashcard deck",
             "description": f"{len(cards)} flashcards for spaced review.",
             "resource": resource, "tags": list(base_tags) + ["flashcards"],
             "timestamp": stamp},
            "Flashcard deck", f"{len(cards)} cards.")

    questions = [q for q in (materials.get("quiz", {}).get("questions") or [])
                 if isinstance(q, dict) and q.get("question")]
    if questions:
        body = ["# Quiz", "", f"{len(questions)} multiple choice questions.", ""]
        for i, q in enumerate(questions, 1):
            body += [f"## {i}. {_flat(q['question'])}", ""]
            for option in (q.get("options") or []):
                body.append(f"- {_flat(option)}")
            body += ["", f"**Answer:** {_flat(q.get('answer', ''))}"]
            if q.get("explanation"):
                body.append(f"**Why:** {_flat(q['explanation'])}")
            body.append("")
        pages["assessments/quiz.md"] = page(
            {"type": TYPE_QUIZ, "title": "Quiz",
             "description": f"{len(questions)} multiple choice questions with answers.",
             "resource": resource, "tags": list(base_tags) + ["quiz"],
             "timestamp": stamp},
            "\n".join(body))

    exam = [q for q in (materials.get("exam", {}).get("exam_questions") or [])
            if isinstance(q, dict) and q.get("question")]
    if exam:
        pages["assessments/exam.md"] = _table_page(
            exam, ["Question", "Type", "Ideal answer", "Rubric"],
            ["question", "type", "ideal_answer", "rubric"],
            {"type": TYPE_EXAM, "title": "Exam questions",
             "description": f"{len(exam)} application-based exam questions.",
             "resource": resource, "tags": list(base_tags) + ["exam"],
             "timestamp": stamp},
            "Exam questions", f"{len(exam)} questions.")

    points = [p for p in (materials.get("revision", {}).get("revision_points") or [])
              if p]
    if points:
        body = ["# Revision points", ""] + [f"- {_flat(p)}" for p in points] + [""]
        pages["revision/index.md"] = page(
            {"type": TYPE_REVISION, "title": "Revision points",
             "description": f"{len(points)} condensed points for last-minute review.",
             "resource": resource, "tags": list(base_tags) + ["revision"],
             "timestamp": stamp},
            "\n".join(body))

    return pages


def _figure_pages(content: dict, base_tags, stamp, resource, topic_titles) -> dict:
    """One page per extracted figure.

    A figure page is a normal OKF concept page whose body embeds the bitmap, so
    the same retrieval that ranks prose ranks diagrams, and an agent reading the
    bundle sees the image inline rather than a dangling reference.
    """
    pages, taken = {}, set()
    for figure in content.get("figures") or []:
        if not isinstance(figure, dict) or not figure.get("name"):
            continue
        description = _flat(figure.get("description") or figure.get("caption") or "")
        label = _flat(figure.get("caption") or "").split(":")[0][:60] \
            or f"Figure on page {figure.get('page', '?')}"
        # Drop the bitmap's extension so the page slug does not read ".jpg.md".
        stem = figure["name"].rsplit(".", 1)[0]
        slug = _unique(slugify(f"{label}-{stem}", "figure"), taken)
        asset = f"/{ASSET_DIR}/{figure['name']}"

        body = [f"# {label}", "", f"![{description or label}]({asset})", ""]
        if description:
            body += [description, ""]
        body += ["## Provenance", "",
                 f"- Source page: {figure.get('page', 'unknown')}",
                 f"- Image: `{asset}` ({figure.get('media_type', 'image')}"
                 + (f", {figure['width']}x{figure['height']}px"
                    if figure.get("width") and figure.get("height") else "") + ")", ""]

        # Link the figure to topics it plausibly illustrates, so graph
        # expansion can reach the diagram from a question about the topic.
        haystack = f"{description} {figure.get('caption', '')}".lower()
        related = [(title, path) for title, path in topic_titles.items()
                   if title and len(title) > 3 and title in haystack]
        if related:
            body += ["## Illustrates", ""]
            body += [f"- {_link(title.title(), path)}" for title, path in related]
            body.append("")

        pages[f"figures/{slug}.md"] = page(
            {"type": TYPE_FIGURE, "title": label,
             "description": _trim(description or label),
             "resource": resource, "tags": list(base_tags) + ["figure"],
             "timestamp": stamp},
            "\n".join(body))
    return pages


# -- directory indexes -------------------------------------------------------
DIRECTORY_TITLES = {
    "topics": ("Study topics", "One page per section of the source document."),
    "concepts": ("Concepts", "Defined terms, one page each."),
    "branches": ("Mind map branches", "Topic hierarchy from the mind map."),
    "figures": ("Figures", "Diagrams and images extracted from the source PDF."),
    "assessments": ("Assessments", "Flashcards, quiz and exam questions."),
}

# Where figure bitmaps live inside a bundle, relative to its root.
ASSET_DIR = "assets"


def _title_of(markdown: str) -> str:
    """Read the `title` back out of a rendered page's frontmatter."""
    match = re.search(r'^title:\s*"(.*)"\s*$', markdown, re.MULTILINE)
    if not match:
        return ""
    return match.group(1).replace('\\"', '"').replace("\\\\", "\\")


def _directory_indexes(pages: dict, base_tags, stamp, resource) -> dict:
    """An index.md per populated directory: OKF's progressive disclosure hook."""
    indexes = {}
    for directory, (title, blurb) in DIRECTORY_TITLES.items():
        entries = sorted(p for p in pages
                         if p.startswith(f"{directory}/") and not p.endswith("/index.md"))
        if not entries:
            continue
        body = [f"# {title}", "", blurb, ""]
        for path in entries:
            name = _title_of(pages[path]) or path.rsplit("/", 1)[-1][:-3]
            body.append(f"- {_link(name, '/' + path)}")
        body.append("")
        indexes[f"{directory}/index.md"] = page(
            {"type": TYPE_INDEX, "title": title,
             "description": f"{len(entries)} pages. {blurb}",
             "resource": resource, "tags": list(base_tags), "timestamp": stamp},
            "\n".join(body))
    return indexes


def _root_index(doc, user, materials, pages, descriptive, base_tags, stamp,
                resource) -> str:
    subject = descriptive.get("subject")
    body = [f"# {_flat(descriptive.get('title') or doc.title)}", ""]
    if descriptive.get("summary"):
        body += [_flat(descriptive["summary"]), ""]
    body += ["## About this bundle", "",
             f"- Source document: `{_flat(doc.title)}`",
             f"- Subject: {_flat(subject) if subject else 'unspecified'}",
             f"- Generated by Study for {_flat(user.full_name or user.email)}",
             f"- Materials: {', '.join(sorted(materials)) or 'none'}",
             f"- Open Knowledge Format v{OKF_VERSION}", "",
             "## Contents", ""]

    for directory, (title, _) in DIRECTORY_TITLES.items():
        if f"{directory}/index.md" in pages:
            count = sum(1 for p in pages if p.startswith(f"{directory}/")
                        and not p.endswith("/index.md"))
            body.append(f"- {_link(title, '/' + directory + '/index.md')} "
                        f"({count} pages)")
    if "revision/index.md" in pages:
        body.append(f"- {_link('Revision points', '/revision/index.md')}")
    body += ["", "Start here, then follow the links: each page is a single "
             "concept with its own frontmatter.", ""]

    return page(
        {"type": TYPE_DOCUMENT,
         "title": descriptive.get("title") or doc.title,
         "description": _trim(descriptive.get("summary")
                              or f"Study knowledge bundle for {doc.title}"),
         "resource": resource, "tags": list(base_tags), "timestamp": stamp},
        "\n".join(body))


def _log(doc, materials, stamp, pages_count) -> str:
    body = ["# Log", "",
            f"- {stamp} — bundle exported with {pages_count} pages "
            f"from {len(materials)} material type(s): "
            f"{', '.join(sorted(materials)) or 'none'}.",
            f"- {_stamp(doc.upload_time)} — source document `{_flat(doc.title)}` "
            f"ingested by Study.", ""]
    return page({"type": TYPE_INDEX, "title": "Change log",
                 "description": "Chronological history of this bundle.",
                 "timestamp": stamp}, "\n".join(body))


# -- public API --------------------------------------------------------------
def build_tree(doc, user) -> dict:
    """Build the full OKF directory for one document. Returns {path: markdown}."""
    materials = _materials_by_type(doc)
    descriptive = _descriptive(materials)
    stamp = _stamp(doc.upload_time)
    resource = f"study://document/{doc.session_id}"
    subject = descriptive.get("subject")
    base_tags = [t for t in [_flat(subject).lower() if subject else None,
                             "study"] if t]

    pages = {}
    pages.update(_concept_pages(materials.get("glossary", {}), base_tags, stamp,
                                resource))
    # Topics link into concepts, so concept paths have to exist first.
    concept_paths = {_title_of(md).lower(): "/" + path
                     for path, md in pages.items() if path.startswith("concepts/")}
    pages.update(_topic_pages(materials.get("notes", {}), base_tags, stamp,
                              resource, concept_paths))
    pages.update(_branch_pages(materials.get("mindmap", {}), base_tags, stamp,
                               resource))
    # Figures link into topics, so topic pages must already exist.
    topic_titles = {_title_of(md).lower(): "/" + path
                    for path, md in pages.items() if path.startswith("topics/")}
    pages.update(_figure_pages(materials.get("figures", {}), base_tags, stamp,
                               resource, topic_titles))
    pages.update(_assessment_pages(materials, base_tags, stamp, resource))
    pages.update(_directory_indexes(pages, base_tags, stamp, resource))

    takeaways = [t for t in (materials.get("notes", {}).get("key_takeaways") or [])
                 if t]
    if takeaways:
        body = ["# Key takeaways", ""] + [f"- {_flat(t)}" for t in takeaways] + [""]
        pages["takeaways.md"] = page(
            {"type": TYPE_REVISION, "title": "Key takeaways",
             "description": f"{len(takeaways)} headline points from the document.",
             "resource": resource, "tags": list(base_tags), "timestamp": stamp},
            "\n".join(body))

    pages["index.md"] = _root_index(doc, user, materials, pages, descriptive,
                                    base_tags, stamp, resource)
    pages["log.md"] = _log(doc, materials, stamp, len(pages))
    return pages


def build_user_tree(docs, user) -> dict:
    """Every document this account owns, each under its own directory."""
    tree, taken = {}, set()
    entries = []
    for doc in docs:
        sub = build_tree(doc, user)
        if len(sub) <= 2:  # index.md + log.md only: nothing was generated
            continue
        prefix = _unique(slugify(doc.title or doc.session_id, "document"), taken)
        for path, markdown in sub.items():
            # Links are root-absolute, so they need the same prefix.
            tree[f"{prefix}/{path}"] = re.sub(
                r"\]\(/(?!/)", f"](/{prefix}/", markdown)
        entries.append((prefix, doc))

    stamp = _stamp()
    body = [f"# Knowledge base for {_flat(user.full_name or user.email)}", "",
            f"{len(entries)} Study document bundle(s).", "", "## Documents", ""]
    for prefix, doc in entries:
        body.append(f"- {_link(doc.title, f'/{prefix}/index.md')}")
    body.append("")
    tree["index.md"] = page(
        {"type": TYPE_INDEX,
         "title": f"Knowledge base for {user.full_name or user.email}",
         "description": f"{len(entries)} Study document bundles in Open "
                        f"Knowledge Format v{OKF_VERSION}.",
         "tags": ["study", "knowledge-base"], "timestamp": stamp},
        "\n".join(body))
    return tree


# -- validation --------------------------------------------------------------
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
LINK_RE = re.compile(r"\]\((/[^)\s]+\.md)\)")


def validate_tree(tree) -> list:
    """Structural check against OKF v0.1 and our own linking rules.

    Dependency-free on purpose, so it runs in tests and at request time without
    a YAML parser in the loop.
    """
    errors = []
    if not isinstance(tree, dict):
        return ["tree must be a mapping of path to markdown"]
    if "index.md" not in tree:
        errors.append("bundle is missing the root index.md")

    for path in sorted(tree):
        markdown = tree[path]
        if not path.endswith(".md"):
            errors.append(f"{path}: OKF bundles contain only markdown files")
        if path.startswith("/") or ".." in path.split("/"):
            errors.append(f"{path}: path must be relative and contain no '..'")
        if not isinstance(markdown, str):
            errors.append(f"{path}: content must be a string")
            continue

        match = FRONTMATTER_RE.match(markdown)
        if not match:
            errors.append(f"{path}: missing YAML frontmatter block")
            continue

        fields = {}
        for line in match.group(1).splitlines():
            if ":" in line:
                key, _, value = line.partition(":")
                fields[key.strip()] = value.strip()
        if not fields.get("type"):
            errors.append(f"{path}: frontmatter is missing the required 'type' field")
        if "timestamp" in fields and not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", fields["timestamp"]):
            errors.append(f"{path}: timestamp is not an ISO-8601 UTC instant")
        if not markdown[match.end():].strip():
            errors.append(f"{path}: page has frontmatter but no body")

    for path in sorted(tree):
        if not isinstance(tree[path], str):
            continue
        for target in LINK_RE.findall(tree[path]):
            if target.lstrip("/") not in tree:
                errors.append(f"{path}: link to {target} does not resolve")

    return errors


# -- bundle ------------------------------------------------------------------
def collect_assets(doc, figure_dir) -> dict:
    """{bundle path: bytes} for every figure the document still has on disk.

    Missing files are skipped rather than fatal: a figure whose bitmap was
    cleaned up should cost you that image, not the whole export.
    """
    from pathlib import Path

    assets, base = {}, Path(figure_dir)
    for mat in (doc.materials or []):
        kind = mat.type.value if hasattr(mat.type, "value") else str(mat.type)
        if kind != "figures":
            continue
        for figure in (mat.content or {}).get("figures") or []:
            name = (figure or {}).get("name")
            if not name:
                continue
            source = base / name
            if source.is_file():
                assets[f"{ASSET_DIR}/{name}"] = source.read_bytes()
    return assets


def to_bundle(tree, assets=None) -> bytes:
    """Zip the directory. OKF is 'just files', so this is the whole transport.

    `assets` carries figure bitmaps, which are bytes rather than markdown and
    so are kept out of `tree` (and out of `validate_tree`, which is a markdown
    check).
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(tree):
            zf.writestr(path, tree[path])
        for path in sorted(assets or {}):
            zf.writestr(path, assets[path])
    return buf.getvalue()

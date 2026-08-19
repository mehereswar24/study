"""Google OKF export + retrieval tests.

Run: python test_okf_agent.py   (or: python -m pytest test_okf_agent.py -q)

The export tests care about spec conformance (frontmatter, required `type`,
resolvable links). The retrieval tests care about the property the whole thing
exists for: that the page holding an answer is actually retrieved, including
when the question never uses the words on that page.
"""
import io
import zipfile
from datetime import datetime
from types import SimpleNamespace

import okf_agent
import okf_retrieval
from test_okf import SAMPLES, USER, _doc, _mat


def _full_doc():
    return _doc([_mat(t, c) for t, c in SAMPLES.items()])


# -- export ------------------------------------------------------------------
def test_full_bundle_validates():
    tree = okf_agent.build_tree(_full_doc(), USER)
    assert not okf_agent.validate_tree(tree), okf_agent.validate_tree(tree)


def test_every_page_declares_the_required_type_field():
    tree = okf_agent.build_tree(_full_doc(), USER)
    for path, markdown in tree.items():
        assert markdown.startswith("---\n"), f"{path} has no frontmatter"
        block = markdown.split("---\n")[1]
        assert "type:" in block, f"{path} is missing the required type field"


def test_expected_pages_exist_for_every_material_type():
    tree = okf_agent.build_tree(_full_doc(), USER)
    for expected in ("index.md", "log.md", "takeaways.md",
                     "topics/index.md", "topics/nucleus.md",
                     "concepts/index.md", "concepts/chromatin.md",
                     "branches/organelles.md",
                     "assessments/flashcards.md", "assessments/quiz.md",
                     "assessments/exam.md", "revision/index.md"):
        assert expected in tree, f"missing {expected}"


def test_topics_link_to_glossary_concepts():
    tree = okf_agent.build_tree(_full_doc(), USER)
    # "chromatin" is a key term of the Nucleus section and a glossary term.
    assert "(/concepts/chromatin.md)" in tree["topics/nucleus.md"]
    # "cristae" has no glossary entry, so it stays a plain code span.
    assert "`cristae`" in tree["topics/mitochondria.md"]


def test_colliding_headings_get_distinct_files():
    content = {"subject": "Bio", "title": "T", "summary": "S", "sections": [
        {"heading": "Overview", "content": "First.", "key_terms": []},
        {"heading": "Overview", "content": "Second.", "key_terms": []},
    ]}
    tree = okf_agent.build_tree(_doc([_mat("notes", content)]), USER)
    assert "topics/overview.md" in tree and "topics/overview-2.md" in tree
    assert not okf_agent.validate_tree(tree)


def test_frontmatter_escapes_quotes_and_colons():
    content = {"subject": "Bio", "title": 'The "cell": a unit',
               "summary": "S", "terms": [
                   {"term": 'A "quoted" term: with colon',
                    "definition": 'He said "hello"\nacross lines.'}]}
    tree = okf_agent.build_tree(_doc([_mat("glossary", content)]), USER)
    markdown = next(v for k, v in tree.items() if k.startswith("concepts/")
                    and k != "concepts/index.md")
    block = markdown.split("---\n")[1]
    for line in block.splitlines():
        # Every scalar we emit is a quoted string, so quotes inside must be
        # escaped or the YAML parser sees the value end early.
        if line.startswith(("title:", "description:")):
            value = line.split(": ", 1)[1]
            assert value.startswith('"') and value.endswith('"')
            assert '\n' not in value
            inner = value[1:-1]
            assert '"' not in inner.replace('\\"', "")
    assert not okf_agent.validate_tree(tree)


def test_bundle_is_a_zip_of_the_tree():
    tree = okf_agent.build_tree(_full_doc(), USER)
    payload = okf_agent.to_bundle(tree)
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        assert sorted(zf.namelist()) == sorted(tree)
        assert zf.read("index.md").decode() == tree["index.md"]


def test_user_tree_namespaces_documents_and_rewrites_links():
    docs = [_full_doc(), _full_doc()]
    tree = okf_agent.build_user_tree(docs, USER)
    assert "index.md" in tree
    prefixes = {p.split("/")[0] for p in tree if "/" in p}
    assert len(prefixes) == 2, prefixes
    # Root-absolute links must have been rewritten under the document prefix.
    prefix = sorted(prefixes)[0]
    assert f"(/{prefix}/concepts/chromatin.md)" in tree[f"{prefix}/topics/nucleus.md"]
    assert not okf_agent.validate_tree(tree)


def test_document_with_no_materials_still_produces_a_valid_entry_point():
    tree = okf_agent.build_tree(_doc([]), USER)
    assert set(tree) == {"index.md", "log.md"}
    assert not okf_agent.validate_tree(tree)


def test_validator_catches_missing_frontmatter_type_and_dead_links():
    good = okf_agent.build_tree(_full_doc(), USER)

    errors = okf_agent.validate_tree({"index.md": "no frontmatter here"})
    assert any("frontmatter" in e for e in errors)

    errors = okf_agent.validate_tree({"index.md": '---\ntitle: "x"\n---\n\nbody\n'})
    assert any("required 'type'" in e for e in errors)

    broken = dict(good)
    broken["index.md"] = broken["index.md"] + "\n[dead](/topics/nope.md)\n"
    assert any("does not resolve" in e for e in okf_agent.validate_tree(broken))

    assert any("index.md" in e for e in okf_agent.validate_tree({}))


def test_validator_rejects_traversal_and_non_markdown_paths():
    errors = okf_agent.validate_tree({
        "index.md": '---\ntype: "Index"\n---\n\nbody\n',
        "../escape.md": '---\ntype: "Index"\n---\n\nbody\n',
        "notes.txt": "plain",
    })
    assert any("'..'" in e for e in errors)
    assert any("only markdown" in e for e in errors)


# -- retrieval ---------------------------------------------------------------
def test_retrieval_finds_the_page_that_holds_the_answer():
    tree = okf_agent.build_tree(_full_doc(), USER)
    hits = okf_retrieval.retrieve(tree, "which organelle produces ATP?")
    assert hits, "expected at least one hit"
    assert hits[0]["path"] == "topics/mitochondria.md", [h["path"] for h in hits]


def test_retrieval_skips_navigational_index_pages():
    tree = okf_agent.build_tree(_full_doc(), USER)
    hits = okf_retrieval.retrieve(tree, "cell structure overview", limit=10)
    assert all(not h["path"].endswith("/index.md") for h in hits)
    assert all(h["path"] != "log.md" for h in hits)


def test_graph_expansion_pulls_in_linked_concepts():
    tree = okf_agent.build_tree(_full_doc(), USER)
    # "genome" appears on the Nucleus topic page but not on the Chromatin
    # concept page, which is reachable only by following the link.
    hits = okf_retrieval.retrieve(tree, "what holds the genome?", limit=6)
    paths = [h["path"] for h in hits]
    assert "topics/nucleus.md" in paths
    assert "concepts/chromatin.md" in paths, paths
    linked = next(h for h in hits if h["path"] == "concepts/chromatin.md")
    assert linked["why"].startswith("linked from")


def test_context_carries_citations_and_respects_the_budget():
    tree = okf_agent.build_tree(_full_doc(), USER)
    context, cited = okf_retrieval.build_context(tree, "what makes ATP?",
                                                 budget=400)
    assert cited and all(path in tree for path in cited)
    assert len(context) <= 400 + 200  # one block may straddle the boundary
    assert "--- source: " in context


def test_unanswerable_question_returns_nothing_rather_than_noise():
    tree = okf_agent.build_tree(_full_doc(), USER)
    assert okf_retrieval.retrieve(tree, "??? !!!") == []


def test_retrieval_reaches_content_a_truncated_window_would_miss():
    """The reason this module exists.

    The old chat path pasted the first 4,000 characters of the document into
    the prompt. Build a document whose answer sits well past that point and
    check retrieval still surfaces it.
    """
    filler = [{"heading": f"Filler section {i}",
               "content": "Routine background material. " * 40,
               "key_terms": []} for i in range(20)]
    answer = {"heading": "Krebs cycle regulation",
              "content": "Isocitrate dehydrogenase is the rate limiting enzyme.",
              "key_terms": []}
    content = {"subject": "Biology", "title": "Metabolism", "summary": "S",
               "sections": filler + [answer], "key_takeaways": []}
    doc = _doc([_mat("notes", content)])

    tree = okf_agent.build_tree(doc, USER)
    question = "which enzyme is rate limiting in the Krebs cycle?"

    hits = okf_retrieval.retrieve(tree, question)
    assert hits[0]["path"] == "topics/krebs-cycle-regulation.md"

    # The same content under the old strategy: first 4,000 chars of the raw text.
    raw = " ".join(s["content"] for s in content["sections"])
    assert "Isocitrate dehydrogenase" not in raw[:4000], (
        "fixture is wrong: the answer must fall outside the truncation window")
    context, _ = okf_retrieval.build_context(tree, question)
    assert "Isocitrate dehydrogenase" in context


if __name__ == "__main__":
    passed = failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
                passed += 1
            except AssertionError as e:
                print(f"FAIL {name}: {e}")
                failed += 1
    print(f"\n{passed} passed, {failed} failed")
    raise SystemExit(1 if failed else 0)

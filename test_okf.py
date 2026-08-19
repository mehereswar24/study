"""OKF export/import tests.

Run: python -m pytest test_okf.py -q   (or: python test_okf.py)

Covers every material type, because schemas drift silently otherwise: a
generator changing a key name would otherwise produce an empty resource that
still validates.
"""
import json
import zipfile
import io
from datetime import datetime
from types import SimpleNamespace

import okf

SAMPLES = {
    "notes": {
        "subject": "Biology", "title": "Cell Structure",
        "summary": "An overview of the eukaryotic cell.",
        "sections": [
            {"heading": "Nucleus", "content": "Holds the genome.",
             "key_terms": ["chromatin", "nucleolus"]},
            {"heading": "Mitochondria", "content": "Makes ATP.",
             "key_terms": ["cristae"]},
        ],
        "key_takeaways": ["Cells are the unit of life", "Organelles specialise"],
    },
    "flashcards": {
        "subject": "Biology", "title": "Cell Structure", "summary": "Cards.",
        "flashcards": [
            {"front": "What makes ATP?", "back": "Mitochondria", "difficulty": "easy"},
        ],
    },
    "quiz": {
        "subject": "Biology", "title": "Cell Structure", "summary": "Quiz.",
        "questions": [
            {"question": "Which organelle holds DNA?",
             "options": ["A) Nucleus", "B) Golgi"], "answer": "A",
             "explanation": "The nucleus contains the genome."},
        ],
    },
    "mindmap": {
        "subject": "Biology", "title": "Cell Structure", "summary": "Map.",
        "central_topic": "The Cell",
        "branches": [
            {"name": "Organelles", "color": "#c8a96e",
             "subtopics": [{"name": "Nucleus", "details": ["Holds DNA"]}]},
        ],
    },
    "glossary": {
        "subject": "Biology", "title": "Cell Structure", "summary": "Terms.",
        "terms": [
            {"term": "Chromatin", "definition": "DNA plus protein.",
             "example": "Condenses into chromosomes."},
        ],
    },
    "revision": {
        "subject": "Biology", "title": "Cell Structure", "summary": "Revision.",
        "revision_points": ["Nucleus holds DNA", "Mitochondria make ATP"],
    },
    "exam": {
        "subject": "Biology", "title": "Cell Structure", "summary": "Exam.",
        "exam_questions": [
            {"question": "Explain oxidative phosphorylation.",
             "type": "short_answer", "ideal_answer": "Electron transport chain...",
             "rubric": "2 marks for the gradient, 1 for ATP synthase."},
        ],
    },
}


def _doc(materials):
    return SimpleNamespace(
        session_id="11111111-2222-3333-4444-555555555555",
        title="Cell Structure.pdf",
        upload_time=datetime(2026, 8, 14, 12, 0, 0),
        materials=materials,
    )


def _mat(type_, content):
    return SimpleNamespace(type=type_, content=content)


USER = SimpleNamespace(email="student@example.com", full_name="A Student")


def test_every_material_type_validates():
    for mat_type, content in SAMPLES.items():
        doc = _doc([_mat(mat_type, content)])
        pkg = okf.build_package(doc, USER)
        errors = okf.validate_package(pkg)
        assert not errors, f"{mat_type}: {errors}"
        assert pkg["resources"], f"{mat_type} produced no resources"


def test_resources_carry_required_spec_keys():
    doc = _doc([_mat(t, c) for t, c in SAMPLES.items()])
    pkg = okf.build_package(doc, USER)
    assert len(pkg["resources"]) == 8  # notes yields two, the rest one each
    for res in pkg["resources"]:
        for key in ("name", "format", "mediatype", "encoding", "schema", "profile"):
            assert res.get(key), f"{res.get('name')} missing {key}"
        assert isinstance(res["schema"]["fields"], list)
        assert res["schema"]["fields"], "schema.fields must not be empty"
        assert res["mediatype"] == "application/json"


def test_rows_only_use_declared_columns():
    doc = _doc([_mat(t, c) for t, c in SAMPLES.items()])
    pkg = okf.build_package(doc, USER)
    for res in pkg["resources"]:
        declared = {f["name"] for f in res["schema"]["fields"]}
        for row in res["data"]:
            assert set(row) <= declared, f"{res['name']}: {set(row) - declared}"


def test_package_metadata_is_present():
    doc = _doc([_mat("notes", SAMPLES["notes"])])
    pkg = okf.build_package(doc, USER)
    assert pkg["profile"] == "data-package"
    assert pkg["id"].startswith("urn:uuid:")
    assert pkg["licenses"] and pkg["licenses"][0]["name"]
    assert pkg["sources"][0]["path"].endswith(doc.session_id)
    assert pkg["created"]
    assert pkg["name"] == okf.slugify(pkg["name"])


def test_round_trip_preserves_rows():
    doc = _doc([_mat(t, c) for t, c in SAMPLES.items()])
    pkg = okf.build_package(doc, USER)
    back = okf.parse_package(pkg)

    assert set(back) == set(SAMPLES)
    assert back["notes"]["key_takeaways"] == SAMPLES["notes"]["key_takeaways"]
    assert back["revision"]["revision_points"] == SAMPLES["revision"]["revision_points"]
    assert back["glossary"]["terms"][0]["term"] == "Chromatin"
    assert back["quiz"]["questions"][0]["answer"] == "A"
    assert back["notes"]["sections"][0]["key_terms"] == ["chromatin", "nucleolus"]


def test_bundle_is_a_valid_zip_with_paths_not_inline_data():
    doc = _doc([_mat("notes", SAMPLES["notes"])])
    pkg = okf.build_package(doc, USER)
    blob = okf.to_bundle(pkg)

    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        names = zf.namelist()
        assert "datapackage.json" in names
        assert "README.md" in names
        descriptor = json.loads(zf.read("datapackage.json"))
        for res in descriptor["resources"]:
            assert "data" not in res, "bundle resources must reference a path"
            assert res["path"] in names
            rows = json.loads(zf.read(res["path"]))
            assert isinstance(rows, list) and rows


def test_bundle_does_not_mutate_the_original_package():
    doc = _doc([_mat("notes", SAMPLES["notes"])])
    pkg = okf.build_package(doc, USER)
    okf.to_bundle(pkg)
    assert all("data" in r for r in pkg["resources"]), "to_bundle mutated its input"


def test_user_knowledge_pack_namespaces_resource_names():
    docs = [_doc([_mat("notes", SAMPLES["notes"])]),
            _doc([_mat("quiz", SAMPLES["quiz"])])]
    pkg = okf.build_user_package(docs, USER)
    assert not okf.validate_package(pkg)
    names = [r["name"] for r in pkg["resources"]]
    assert len(names) == len(set(names)), "duplicate resource names in the pack"
    assert pkg["okf:documentCount"] == 2


def test_validator_rejects_the_old_broken_shape():
    """The previous export declared data-package but omitted required keys."""
    legacy = {
        "name": "Cell Structure.pdf",           # not a valid Frictionless name
        "profile": "data-package",
        "description": "Study AI Knowledge Extract",
        "author": "student@example.com",
        "resources": [{
            "name": "study-ai-notes",
            "schema": "okf-study-notes",         # a string, not an object
            "data": {"sections": []},
            "created_at": "2026-08-14T12:00:00",
        }],
    }
    errors = okf.validate_package(legacy)
    assert errors
    joined = " ".join(errors)
    assert "format" in joined and "mediatype" in joined
    assert "schema" in joined
    assert "not a valid Frictionless name" in joined


def test_validator_catches_undeclared_columns_and_bad_primary_key():
    bad = {
        "profile": "data-package", "name": "x",
        "resources": [{
            "name": "r", "format": "json", "mediatype": "application/json",
            "encoding": "utf-8",
            "schema": {"fields": [{"name": "a", "type": "string"}],
                       "primaryKey": "nope"},
            "data": [{"a": "1", "surprise": "2"}],
        }],
    }
    errors = " ".join(okf.validate_package(bad))
    assert "undeclared columns" in errors
    assert "primaryKey" in errors


def test_empty_material_produces_an_invalid_package():
    """A package with no resources is invalid per spec, so callers must not
    serve it. main.py turns this into a 'nothing to export yet' 409."""
    doc = _doc([_mat("notes", {"subject": "X", "sections": [], "key_takeaways": []})])
    pkg = okf.build_package(doc, USER)
    assert pkg["resources"] == []
    assert okf.validate_package(pkg), "empty resources must fail validation"


def test_unknown_material_type_is_skipped_not_crashed():
    doc = _doc([_mat("podcast", {"episodes": []}),
                _mat("notes", SAMPLES["notes"])])
    pkg = okf.build_package(doc, USER)
    assert not okf.validate_package(pkg)
    assert all(r["okf:materialType"] == "notes" for r in pkg["resources"])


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

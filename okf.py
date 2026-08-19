"""Open Knowledge Format export/import for StudyAI.

Emits Frictionless-style Data Packages. The previous implementation declared
`profile: "data-package"` but emitted resources with no `path`/`format`/
`mediatype` and a `schema` that was a bare string, so no standards-aware
consumer would accept it. Here each material type gets a real, versioned Table
Schema, and every resource carries the fields the spec requires.

Shape of an exported package:

    datapackage.json          the descriptor (this module builds it)
      resources[]             one per material type, rows inline or by path
        schema.fields[]       a real Table Schema
    data/<resource>.json      row arrays, in the zip bundle form

`build_package` produces the descriptor with inline `data`; `to_bundle` writes
the zip form where each resource's rows live in their own file.
"""
from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Iterable

SCHEMA_VERSION = "1.0.0"
PROFILE = "data-package"
OKF_NAMESPACE = "https://okfn.org/standards/data-package/"

# Every material type shares these three descriptive keys at the top level of
# its generated content; they become package metadata rather than table rows.
DESCRIPTIVE_KEYS = ("subject", "title", "summary")


def _f(name: str, type_: str, description: str, required: bool = False) -> dict:
    """One Table Schema field descriptor."""
    field: dict[str, Any] = {"name": name, "type": type_, "description": description}
    if required:
        field["constraints"] = {"required": True}
    return field


# ── Table Schemas, one set per material type ─────────────────────────────────
# Each entry maps a material type to the resources it produces. `key` is the
# key in the generated JSON holding the row array; `fields` is its Table Schema.
RESOURCE_SPECS: dict[str, list[dict[str, Any]]] = {
    "notes": [
        {
            "key": "sections",
            "suffix": "sections",
            "title": "Study note sections",
            "primary_key": "heading",
            "fields": [
                _f("heading", "string", "Section heading", required=True),
                _f("content", "string", "Section body text", required=True),
                _f("key_terms", "array", "Key terms introduced in this section"),
            ],
        },
        {
            "key": "key_takeaways",
            "suffix": "takeaways",
            "title": "Key takeaways",
            "scalar_field": "takeaway",
            "fields": [
                _f("takeaway", "string", "A single key takeaway", required=True),
            ],
        },
    ],
    "flashcards": [
        {
            "key": "flashcards",
            "suffix": "flashcards",
            "title": "Flashcards",
            "fields": [
                _f("front", "string", "Prompt side: question or term", required=True),
                _f("back", "string", "Answer side: answer or definition", required=True),
                _f("difficulty", "string", "One of easy, medium, hard"),
            ],
        },
    ],
    "quiz": [
        {
            "key": "questions",
            "suffix": "questions",
            "title": "Multiple choice questions",
            "fields": [
                _f("question", "string", "Question text", required=True),
                _f("options", "array", "Answer options in presentation order", required=True),
                _f("answer", "string", "Letter of the correct option", required=True),
                _f("explanation", "string", "Why that option is correct"),
            ],
        },
    ],
    "mindmap": [
        {
            "key": "branches",
            "suffix": "branches",
            "title": "Mind map branches",
            "primary_key": "name",
            "fields": [
                _f("name", "string", "Branch topic", required=True),
                _f("color", "string", "Display colour as a hex triplet"),
                _f("subtopics", "array", "Subtopic objects with name and details"),
            ],
        },
    ],
    "glossary": [
        {
            "key": "terms",
            "suffix": "terms",
            "title": "Glossary terms",
            "primary_key": "term",
            "fields": [
                _f("term", "string", "Term being defined", required=True),
                _f("definition", "string", "Definition of the term", required=True),
                _f("example", "string", "Example of the term in context"),
            ],
        },
    ],
    "revision": [
        {
            "key": "revision_points",
            "suffix": "points",
            "title": "Revision points",
            "scalar_field": "point",
            "fields": [
                _f("point", "string", "A condensed revision point", required=True),
            ],
        },
    ],
    "exam": [
        {
            "key": "exam_questions",
            "suffix": "questions",
            "title": "Exam questions",
            "fields": [
                _f("question", "string", "Application-based question", required=True),
                _f("type", "string", "Question style, e.g. short_answer or essay"),
                _f("ideal_answer", "string", "Key points expected in a strong answer"),
                _f("rubric", "string", "Mark allocation"),
            ],
        },
    ],
}

SUPPORTED_TYPES = tuple(RESOURCE_SPECS)


def slugify(value: str, fallback: str = "study-package") -> str:
    """Frictionless names must be lowercase alphanumeric with . _ - only."""
    slug = re.sub(r"[^a-z0-9._-]+", "-", (value or "").lower()).strip("-._")
    return slug[:80] or fallback


def _rows_for(spec: dict[str, Any], content: dict) -> list[dict]:
    """Pull a resource's rows out of a material's generated content."""
    raw = content.get(spec["key"]) or []
    if not isinstance(raw, list):
        return []
    scalar_field = spec.get("scalar_field")
    rows: list[dict] = []
    for item in raw:
        if scalar_field:
            # e.g. key_takeaways is a list of plain strings
            rows.append({scalar_field: item if isinstance(item, str) else json.dumps(item)})
        elif isinstance(item, dict):
            rows.append({f["name"]: item.get(f["name"]) for f in spec["fields"]})
    return rows


def build_resources(material_type: str, content: dict,
                    inline: bool = True) -> list[dict]:
    """Build conformant resource descriptors for one study material."""
    specs = RESOURCE_SPECS.get(material_type)
    if not specs:
        return []

    resources = []
    for spec in specs:
        rows = _rows_for(spec, content)
        if not rows:
            continue
        name = f"{material_type}-{spec['suffix']}"
        schema: dict[str, Any] = {"fields": spec["fields"]}
        if spec.get("primary_key"):
            schema["primaryKey"] = spec["primary_key"]

        resource: dict[str, Any] = {
            "name": name,
            "title": spec["title"],
            "profile": "tabular-data-resource",
            "format": "json",
            "mediatype": "application/json",
            "encoding": "utf-8",
            "schema": schema,
            "okf:materialType": material_type,
            "okf:schemaVersion": SCHEMA_VERSION,
        }
        if inline:
            resource["data"] = rows
        else:
            resource["path"] = f"data/{name}.json"
        resource["okf:rowCount"] = len(rows)
        resources.append(resource)
    return resources


def _descriptive(materials: Iterable) -> dict:
    """Collect subject/title/summary from the newest material that has them."""
    out: dict[str, Any] = {}
    for mat in materials:
        content = mat.content or {}
        for key in DESCRIPTIVE_KEYS:
            if not out.get(key) and content.get(key):
                out[key] = content[key]
    return out


def _material_type(mat) -> str:
    return mat.type.value if hasattr(mat.type, "value") else str(mat.type)


def build_package(doc, user, *, inline: bool = True,
                  description: str | None = None) -> dict:
    """Build a Data Package descriptor for one document's study materials."""
    materials = list(doc.materials or [])
    descriptive = _descriptive(materials)
    created = datetime.now(timezone.utc).isoformat()

    resources: list[dict] = []
    for mat in materials:
        resources.extend(build_resources(_material_type(mat), mat.content or {},
                                         inline=inline))

    return {
        "$schema": OKF_NAMESPACE,
        "profile": PROFILE,
        "name": slugify(doc.title or "study-package"),
        "id": f"urn:uuid:{uuid.uuid4()}",
        "title": descriptive.get("title") or doc.title,
        "description": description or descriptive.get("summary")
            or "StudyAI knowledge extract in Open Knowledge Format",
        "version": SCHEMA_VERSION,
        "created": created,
        "licenses": [{
            "name": "CC0-1.0",
            "path": "https://creativecommons.org/publicdomain/zero/1.0/",
            "title": "CC0 1.0 Universal",
        }],
        "contributors": [{"title": user.full_name or user.email,
                          "role": "author"}],
        "sources": [{
            "title": doc.title,
            "path": f"studyai://document/{doc.session_id}",
        }],
        "keywords": [k for k in [descriptive.get("subject"), "studyai", "okf"] if k],
        "okf:subject": descriptive.get("subject"),
        "okf:sessionId": doc.session_id,
        "okf:generatedAt": doc.upload_time.isoformat() if doc.upload_time else created,
        "resources": resources,
    }


def build_user_package(docs, user) -> dict:
    """One package covering every document a user owns."""
    created = datetime.now(timezone.utc).isoformat()
    resources: list[dict] = []
    sources = []
    for doc in docs:
        sources.append({"title": doc.title,
                        "path": f"studyai://document/{doc.session_id}"})
        for mat in (doc.materials or []):
            for resource in build_resources(_material_type(mat), mat.content or {}):
                # Namespace per document so names stay unique across the pack.
                resource["name"] = f"{slugify(doc.session_id)}-{resource['name']}"
                resource["okf:sessionId"] = doc.session_id
                resources.append(resource)

    return {
        "$schema": OKF_NAMESPACE,
        "profile": PROFILE,
        "name": slugify(f"{user.email}-knowledge-pack", "knowledge-pack"),
        "id": f"urn:uuid:{uuid.uuid4()}",
        "title": f"Knowledge pack for {user.full_name or user.email}",
        "description": "Every StudyAI document and derived study material for this account.",
        "version": SCHEMA_VERSION,
        "created": created,
        "licenses": [{
            "name": "CC0-1.0",
            "path": "https://creativecommons.org/publicdomain/zero/1.0/",
            "title": "CC0 1.0 Universal",
        }],
        "contributors": [{"title": user.full_name or user.email, "role": "author"}],
        "sources": sources,
        "keywords": ["studyai", "okf", "knowledge-pack"],
        "okf:documentCount": len(sources),
        "resources": resources,
    }


# ── Validation ───────────────────────────────────────────────────────────────
REQUIRED_PACKAGE_KEYS = ("profile", "name", "resources")
REQUIRED_RESOURCE_KEYS = ("name", "format", "mediatype", "encoding", "schema")


def validate_package(pkg: Any) -> list[str]:
    """Structural check against the parts of the spec we commit to.

    Deliberately dependency-free so it can run in tests and at import time
    without pulling in the full frictionless toolchain.
    """
    errors: list[str] = []
    if not isinstance(pkg, dict):
        return ["package must be a JSON object"]

    for key in REQUIRED_PACKAGE_KEYS:
        if not pkg.get(key):
            errors.append(f"package is missing required key: {key}")

    if pkg.get("profile") and pkg["profile"] != PROFILE:
        errors.append(f"package profile must be {PROFILE!r}")

    name = pkg.get("name")
    if isinstance(name, str) and name != slugify(name):
        errors.append(f"package name {name!r} is not a valid Frictionless name")

    resources = pkg.get("resources")
    if resources is not None and not isinstance(resources, list):
        errors.append("resources must be an array")
        return errors

    seen: set[str] = set()
    for i, res in enumerate(resources or []):
        where = f"resources[{i}]"
        if not isinstance(res, dict):
            errors.append(f"{where} must be an object")
            continue
        for key in REQUIRED_RESOURCE_KEYS:
            if not res.get(key):
                errors.append(f"{where} is missing required key: {key}")
        if "data" not in res and "path" not in res:
            errors.append(f"{where} must carry either inline data or a path")

        rname = res.get("name")
        if isinstance(rname, str):
            if rname in seen:
                errors.append(f"{where} has a duplicate name: {rname}")
            seen.add(rname)
            if rname != slugify(rname):
                errors.append(f"{where} name {rname!r} is not a valid Frictionless name")

        schema = res.get("schema")
        if isinstance(schema, dict):
            fields = schema.get("fields")
            if not isinstance(fields, list) or not fields:
                errors.append(f"{where}.schema.fields must be a non-empty array")
            else:
                names = [f.get("name") for f in fields if isinstance(f, dict)]
                for f in fields:
                    if not isinstance(f, dict) or not f.get("name") or not f.get("type"):
                        errors.append(f"{where}.schema.fields entries need name and type")
                pk = schema.get("primaryKey")
                if pk and pk not in names:
                    errors.append(f"{where}.schema.primaryKey {pk!r} is not a declared field")
            # Inline rows must match the declared fields.
            if isinstance(res.get("data"), list) and isinstance(fields, list):
                declared = {f.get("name") for f in fields if isinstance(f, dict)}
                for row in res["data"][:50]:
                    if isinstance(row, dict):
                        extra = set(row) - declared
                        if extra:
                            errors.append(
                                f"{where} row has undeclared columns: {sorted(extra)}")
                            break
        elif schema is not None:
            errors.append(f"{where}.schema must be an object with a fields array")

    return errors


# ── Bundle (zip) form ────────────────────────────────────────────────────────
def to_bundle(pkg: dict) -> bytes:
    """Zip containing datapackage.json plus one data file per resource.

    This is the form most Frictionless tooling expects; the inline-data form
    stays available for the browser.
    """
    descriptor = json.loads(json.dumps(pkg))  # deep copy
    payloads: list[tuple[str, Any]] = []

    for res in descriptor.get("resources", []):
        rows = res.pop("data", None)
        if rows is None:
            continue
        path = res.get("path") or f"data/{res['name']}.json"
        res["path"] = path
        payloads.append((path, rows))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("datapackage.json", json.dumps(descriptor, indent=2))
        for path, rows in payloads:
            zf.writestr(path, json.dumps(rows, indent=2))
        zf.writestr("README.md", _bundle_readme(descriptor))
    return buf.getvalue()


def _bundle_readme(pkg: dict) -> str:
    lines = [
        f"# {pkg.get('title') or pkg.get('name')}",
        "",
        pkg.get("description", ""),
        "",
        f"Open Knowledge Format data package, schema version {SCHEMA_VERSION}.",
        "Read `datapackage.json` for the descriptor; row data lives under `data/`.",
        "",
        "## Resources",
        "",
    ]
    for res in pkg.get("resources", []):
        lines.append(
            f"- `{res['name']}` — {res.get('title', '')} "
            f"({res.get('okf:rowCount', '?')} rows) → `{res.get('path', 'inline')}`")
    return "\n".join(lines) + "\n"


# ── Import (round-trip) ──────────────────────────────────────────────────────
def parse_package(pkg: dict) -> dict[str, dict]:
    """Turn a package back into {material_type: content} for rehydration.

    Inverse of build_resources, so an exported package can be re-imported
    without loss of the fields we declare.
    """
    by_type: dict[str, dict] = {}

    for res in pkg.get("resources", []):
        if not isinstance(res, dict):
            continue
        mat_type = res.get("okf:materialType")
        rows = res.get("data")
        if mat_type not in RESOURCE_SPECS or not isinstance(rows, list):
            continue

        spec = next((s for s in RESOURCE_SPECS[mat_type]
                     if res.get("name", "").endswith(f"-{s['suffix']}")), None)
        if spec is None:
            continue

        content = by_type.setdefault(mat_type, {})
        scalar_field = spec.get("scalar_field")
        if scalar_field:
            content[spec["key"]] = [r.get(scalar_field) for r in rows
                                    if isinstance(r, dict)]
        else:
            content[spec["key"]] = [r for r in rows if isinstance(r, dict)]

    # Restore the descriptive keys that were lifted to package level.
    for content in by_type.values():
        content.setdefault("subject", pkg.get("okf:subject"))
        content.setdefault("title", pkg.get("title"))
        content.setdefault("summary", pkg.get("description"))

    return by_type

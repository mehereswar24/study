"""Figure extraction from PDFs, so retrieval can reach diagrams as well as text.

A study PDF's diagrams carry information the prose does not repeat -- a cycle
diagram, a labelled cross-section, a plotted curve. Text-only ingestion drops
them entirely, so a question about "the diagram of the electron transport
chain" has nothing to retrieve.

This module pulls embedded raster images out of a PDF and pairs each with the
text that describes it, in descending order of quality:

  1. A caption line on the same page ("Figure 3: ..."), matched by CAPTION_RE.
  2. A vision-model description, when one is configured (see `describe`).
  3. The surrounding page text, truncated -- always available, weakest signal.

Decorative images (logos, rules, spacers) are filtered by size before any of
this, because a header logo repeated on forty pages would otherwise become
forty retrievable "figures".

The result feeds `okf_agent`, where each figure becomes its own OKF concept
page, and so becomes retrievable by the same BM25 + graph machinery as text.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import urllib.error
import urllib.request

# A figure smaller than this in either dimension, or lighter than this on disk,
# is almost always a logo, rule or bullet glyph rather than a diagram.
MIN_WIDTH = int(os.getenv("FIGURE_MIN_WIDTH", 120))
MIN_HEIGHT = int(os.getenv("FIGURE_MIN_HEIGHT", 120))
MIN_BYTES = int(os.getenv("FIGURE_MIN_BYTES", 2048))
MAX_FIGURES = int(os.getenv("FIGURE_MAX", 40))

# "Figure 3:", "Fig. 3 -", "Diagram 2", "Table 4." and friends.
CAPTION_RE = re.compile(
    r"^\s*((?:figure|fig\.?|diagram|chart|exhibit|table|plate|scheme)\s*"
    r"[0-9ivxlc]+[.:)\-–—]?\s+.{3,300})$",
    re.IGNORECASE | re.MULTILINE)

NEARBY_CHARS = 600

# Optional vision backend. Unset by default: no vision model is required for
# figure extraction to be useful, only to make the descriptions better.
VLM_MODEL = os.getenv("FIGURE_VLM_MODEL", "")
VLM_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
VLM_PROMPT = (
    "Describe this figure from a study document in two or three sentences. "
    "Name what it depicts, list any labelled parts, and state what a student "
    "should take from it. Do not speculate beyond what is visible.")

MEDIA_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
               "gif": "image/gif", "webp": "image/webp", "tif": "image/tiff",
               "tiff": "image/tiff", "bmp": "image/bmp"}


def _media_type(name: str) -> str:
    return MEDIA_TYPES.get(name.rsplit(".", 1)[-1].lower(), "application/octet-stream")


def media_type(name: str) -> str:
    """Public alias: callers outside this module need the MIME type too."""
    return _media_type(name)


def _captions_on(page_text: str) -> list:
    return [re.sub(r"\s+", " ", m.group(1)).strip()
            for m in CAPTION_RE.finditer(page_text or "")]


def _dimensions(data: bytes):
    """Width/height without hard-depending on Pillow being importable."""
    try:
        import io

        from PIL import Image
        with Image.open(io.BytesIO(data)) as img:
            return img.width, img.height
    except Exception:
        return None, None


def extract_figures(pdf_path, *, max_figures: int = MAX_FIGURES) -> list:
    """Pull figures out of a PDF. Returns a list of figure records.

    Never raises on a malformed image: a PDF with one undecodable XObject
    should still yield its other figures.
    """
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    figures, seen = [], set()

    for page_number, page in enumerate(reader.pages, 1):
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""
        captions = _captions_on(page_text)

        try:
            images = list(page.images)
        except Exception:
            continue

        for slot, image in enumerate(images):
            if len(figures) >= max_figures:
                return figures
            try:
                data = image.data
            except Exception:
                continue
            if not data or len(data) < MIN_BYTES:
                continue

            digest = hashlib.sha256(data).hexdigest()
            if digest in seen:
                continue  # same logo repeated across pages
            width, height = _dimensions(data)
            if width and height and (width < MIN_WIDTH or height < MIN_HEIGHT):
                continue
            seen.add(digest)

            name = getattr(image, "name", None) or f"page{page_number}-{slot}.img"
            figures.append({
                "index": len(figures) + 1,
                "page": page_number,
                "name": f"fig-{page_number}-{slot + 1}-{name}",
                "media_type": _media_type(name),
                "width": width,
                "height": height,
                "bytes": len(data),
                "sha256": digest,
                # Pair the nth image on a page with the nth caption on it.
                "caption": captions[slot] if slot < len(captions) else "",
                "nearby_text": re.sub(r"\s+", " ", page_text).strip()[:NEARBY_CHARS],
                "data": data,
            })

    return figures


def save_figures(figures, dest_dir) -> list:
    """Write figure bytes under dest_dir; drop `data` from the records.

    Figures outlive the source PDF on purpose: the 24h upload cleanup removes
    only *.pdf, so a document stays multimodally searchable afterwards.
    """
    from pathlib import Path

    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    saved = []
    for figure in figures:
        record = {k: v for k, v in figure.items() if k != "data"}
        target = dest / figure["name"]
        target.write_bytes(figure["data"])
        record["file"] = str(target)
        saved.append(record)
    return saved


# -- description ---------------------------------------------------------------
def describe_with_vlm(data: bytes, *, model: str = "", url: str = VLM_URL,
                      timeout: int = 120) -> str:
    """Caption an image with a local Ollama vision model. "" if unavailable.

    Kept deliberately optional: pulling a VLM is a multi-gigabyte decision, and
    everything else in the multimodal path works without one.
    """
    model = model or VLM_MODEL
    if not model:
        return ""
    payload = {"model": model, "prompt": VLM_PROMPT, "stream": False,
               "images": [base64.b64encode(data).decode()]}
    try:
        request = urllib.request.Request(
            url + "/api/generate", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return re.sub(r"\s+", " ",
                          json.loads(response.read()).get("response", "")).strip()
    except Exception:
        return ""


def describe(figure: dict, *, vlm_model: str = "") -> str:
    """Best available description, preferring the caption the author wrote."""
    if figure.get("description"):
        return figure["description"]
    if figure.get("caption"):
        return figure["caption"]
    if vlm_model or VLM_MODEL:
        data = figure.get("data")
        if data:
            described = describe_with_vlm(data, model=vlm_model)
            if described:
                return described
    nearby = figure.get("nearby_text", "")
    if nearby:
        return f"Unlabelled figure from page {figure.get('page', '?')}. " \
               f"Surrounding text: {nearby[:200]}"
    return f"Unlabelled figure from page {figure.get('page', '?')}."


def enrich(figures, *, vlm_model: str = "") -> list:
    """Attach a `description` to each figure, using a VLM when configured."""
    model = vlm_model or VLM_MODEL
    for figure in figures:
        if model and not figure.get("caption") and figure.get("data"):
            described = describe_with_vlm(figure["data"], model=model)
            if described:
                figure["description"] = described
        figure.setdefault("description", describe(figure, vlm_model=model))
    return figures


def to_material(figures, *, subject: str = "", title: str = "") -> dict:
    """Shape the records into StudyMaterial content for the `figures` type."""
    return {
        "subject": subject,
        "title": title,
        "summary": f"{len(figures)} figure(s) extracted from the source document.",
        "figures": [{
            "name": f["name"],
            "page": f.get("page"),
            "caption": f.get("caption", ""),
            "description": f.get("description") or describe(f),
            "media_type": f.get("media_type", "image/jpeg"),
            "width": f.get("width"),
            "height": f.get("height"),
            "sha256": f.get("sha256", ""),
        } for f in figures],
    }

"""Multimodal (figure) extraction and retrieval tests.

Run: python test_okf_figures.py

Builds a real PDF with two embedded JPEGs and captions, then checks the whole
path: extraction, caption pairing, decorative-image filtering, OKF figure
pages, asset bundling, and that a visual question actually retrieves a figure.
"""
import io
import zipfile
from datetime import datetime
from types import SimpleNamespace

import okf_agent
import okf_figures
import okf_retrieval
from test_okf import USER, _doc, _mat


# -- fixture PDF ---------------------------------------------------------------
def _jpeg(w, h, bg):
    """A busy image, not a flat fill.

    A solid-colour JPEG compresses to well under MIN_BYTES and would be
    filtered out as decorative, so the fixture has to carry real detail --
    which is also what an actual diagram looks like to the filter.
    """
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    for i in range(0, w, 7):
        draw.line([(i, 0), (w - i, h)], fill=((i * 7) % 256, (i * 13) % 256, 90))
    for i in range(0, h, 11):
        draw.ellipse([i, i // 2, i + 30, i // 2 + 24], outline=(20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _pdf(pages):
    """pages = [(text_lines, caption, jpeg_bytes|None, w, h)] -> PDF bytes."""
    def esc(s):
        return s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")

    def block(lines, x, y):
        out = f"BT\n/F1 11 Tf\n14 TL\n{x} {y} Td\n"
        for ln in lines:
            out += f"({esc(ln)}) Tj\nT*\n"
        return out + "ET\n"

    objs = [b"<</Type/Catalog/Pages 2 0 R>>", None,
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    page_refs, extra = [], []
    next_obj = 4
    for lines, caption, jpeg, w, h in pages:
        content = block(lines, 60, 760)
        resources = b"<</Font<</F1 3 0 R>>"
        if jpeg:
            content += f"q\n{w} 0 0 {h} 60 480 cm\n/Im Do\nQ\n"
            content += block([caption], 60, 450)
            img_ref = next_obj + 1
            resources += f"/XObject<</Im {img_ref} 0 R>>".encode()
        resources += b">>"
        cb = content.encode("latin-1")

        page_obj = next_obj
        content_obj = next_obj + (2 if jpeg else 1)
        # page, [image], content
        extra.append((page_obj,
                      b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents "
                      + str(content_obj).encode() + b" 0 R/Resources" + resources + b">>"))
        if jpeg:
            extra.append((next_obj + 1,
                          f"<</Type/XObject/Subtype/Image/Width {w}/Height {h}"
                          f"/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode"
                          f"/Length {len(jpeg)}>>\nstream\n".encode("latin-1")
                          + jpeg + b"\nendstream"))
        extra.append((content_obj,
                      b"<</Length " + str(len(cb)).encode() + b">>\nstream\n"
                      + cb + b"\nendstream"))
        page_refs.append(page_obj)
        next_obj = content_obj + 1

    objs[1] = (b"<</Type/Pages/Kids[" +
               b" ".join(f"{r} 0 R".encode() for r in page_refs) +
               b"]/Count " + str(len(page_refs)).encode() + b">>")

    table = {i + 1: body for i, body in enumerate(objs)}
    table.update(dict(extra))

    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for num in sorted(table):
        offsets[num] = len(out)
        out += str(num).encode() + b" 0 obj\n" + table[num] + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 " + str(max(table) + 1).encode() + b"\n0000000000 65535 f \n"
    for num in sorted(table):
        out += f"{offsets[num]:010d} 00000 n \n".encode()
    out += (b"trailer\n<</Size " + str(max(table) + 1).encode() +
            b"/Root 1 0 R>>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n")
    return bytes(out)


def _fixture_pdf(tmp, *, with_tiny=False):
    pages = [
        (["Cellular Respiration", "", "Glycolysis splits glucose into pyruvate."],
         "Figure 1: The electron transport chain and ATP synthase.",
         _jpeg(240, 160, (230, 240, 255)), 240, 160),
        (["The Krebs cycle runs in the matrix."],
         "Figure 2: The Krebs cycle and its eight steps.",
         _jpeg(260, 170, (255, 240, 230)), 260, 170),
    ]
    if with_tiny:
        # A 40x40 logo: must be filtered out as decorative.
        pages.append(([" A page with only a logo."], "",
                      _jpeg(40, 40, (10, 10, 10)), 40, 40))
    path = tmp / "figs.pdf"
    path.write_bytes(_pdf(pages))
    return path


def _tmpdir():
    import tempfile
    from pathlib import Path
    return Path(tempfile.mkdtemp(prefix="okffig-"))


# -- extraction ----------------------------------------------------------------
def test_extracts_each_figure_with_its_caption():
    figures = okf_figures.extract_figures(_fixture_pdf(_tmpdir()))
    assert len(figures) == 2, [f["name"] for f in figures]
    assert figures[0]["page"] == 1 and figures[1]["page"] == 2
    assert "electron transport chain" in figures[0]["caption"]
    assert "Krebs cycle" in figures[1]["caption"]
    assert figures[0]["media_type"] == "image/jpeg"
    assert figures[0]["width"] == 240 and figures[0]["height"] == 160


def test_decorative_images_are_filtered_out():
    figures = okf_figures.extract_figures(_fixture_pdf(_tmpdir(), with_tiny=True))
    assert len(figures) == 2, "the 40x40 logo should not survive filtering"
    assert all(f["width"] >= okf_figures.MIN_WIDTH for f in figures)


def test_identical_images_are_deduplicated():
    tmp = _tmpdir()
    same = _jpeg(240, 160, (200, 200, 200))
    path = tmp / "dupe.pdf"
    path.write_bytes(_pdf([
        (["Page one"], "Figure 1: A repeated header mark.", same, 240, 160),
        (["Page two"], "Figure 2: The same bitmap again.", same, 240, 160),
    ]))
    assert len(okf_figures.extract_figures(path)) == 1


def test_saving_writes_bytes_and_drops_the_blob():
    tmp = _tmpdir()
    figures = okf_figures.extract_figures(_fixture_pdf(tmp))
    saved = okf_figures.save_figures(figures, tmp / "out")
    assert all("data" not in record for record in saved)
    for record in saved:
        from pathlib import Path
        assert Path(record["file"]).is_file()
        assert Path(record["file"]).read_bytes()[:3] == b"\xff\xd8\xff"


def test_description_falls_back_when_there_is_no_caption():
    figure = {"page": 7, "nearby_text": "Mitochondrial membrane potential."}
    described = okf_figures.describe(figure)
    assert "page 7" in described and "Mitochondrial" in described
    # A caption always wins over the fallback.
    assert okf_figures.describe({"page": 7, "caption": "Figure 9: A curve."}) \
        == "Figure 9: A curve."


# -- OKF integration -----------------------------------------------------------
def _doc_with_figures():
    tmp = _tmpdir()
    figures = okf_figures.enrich(okf_figures.extract_figures(_fixture_pdf(tmp)))
    saved = okf_figures.save_figures(figures, tmp / "assets")
    notes = {"subject": "Biology", "title": "Respiration", "summary": "S",
             "sections": [{"heading": "Oxidative Phosphorylation",
                           "content": "Protons are pumped across the membrane.",
                           "key_terms": []}],
             "key_takeaways": []}
    doc = _doc([_mat("notes", notes),
                _mat("figures", okf_figures.to_material(saved, subject="Biology",
                                                        title="Respiration"))])
    return doc, tmp / "assets"


def test_figures_become_valid_okf_pages():
    doc, _ = _doc_with_figures()
    tree = okf_agent.build_tree(doc, USER)
    figure_pages = [p for p in tree
                    if p.startswith("figures/") and not p.endswith("index.md")]
    assert len(figure_pages) == 2, figure_pages
    assert "figures/index.md" in tree
    assert not okf_agent.validate_tree(tree), okf_agent.validate_tree(tree)

    body = tree[sorted(figure_pages)[0]]
    assert 'type: "Figure"' in body
    assert "![" in body and "](/assets/" in body, "figure page must embed its image"
    assert "## Provenance" in body and "Source page:" in body
    # The slug must not carry the bitmap extension.
    assert not any(".jpg" in p for p in figure_pages)


def test_bundle_carries_the_bitmaps():
    doc, asset_dir = _doc_with_figures()
    tree = okf_agent.build_tree(doc, USER)
    assets = okf_agent.collect_assets(doc, asset_dir)
    assert len(assets) == 2 and all(k.startswith("assets/") for k in assets)

    payload = okf_agent.to_bundle(tree, assets)
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        names = zf.namelist()
        assert all(path in names for path in assets)
        assert zf.read(sorted(assets)[0])[:3] == b"\xff\xd8\xff"
        assert "index.md" in names


def test_missing_bitmap_is_skipped_not_fatal():
    doc, _ = _doc_with_figures()
    from pathlib import Path
    assert okf_agent.collect_assets(doc, Path("no-such-directory")) == {}


# -- multimodal retrieval ------------------------------------------------------
def test_visual_question_retrieves_the_figure_first():
    doc, _ = _doc_with_figures()
    tree = okf_agent.build_tree(doc, USER)
    hits = okf_retrieval.retrieve(tree, "show me the diagram of the electron "
                                        "transport chain", limit=5)
    assert hits[0]["type"] == "Figure", [(h["type"], h["path"]) for h in hits]


def test_non_visual_question_still_prefers_prose():
    doc, _ = _doc_with_figures()
    tree = okf_agent.build_tree(doc, USER)
    hits = okf_retrieval.retrieve(tree, "how are protons pumped across the "
                                        "membrane?", limit=5)
    assert hits[0]["type"] == "Study Topic", [(h["type"], h["path"]) for h in hits]


def test_visual_intent_detection():
    for question in ["show me the diagram", "what does it look like?",
                     "is there a figure of this", "the labelled illustration"]:
        assert okf_retrieval.has_visual_intent(question), question
    for question in ["which enzyme is rate limiting?", "define chromatin"]:
        assert not okf_retrieval.has_visual_intent(question), question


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

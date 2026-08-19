from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Response
from sqlalchemy.orm import Session
import database, models, auth, okf, okf_agent, okf_retrieval, okf_figures
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from groq import Groq
from pypdf import PdfReader
from pathlib import Path
from contextlib import asynccontextmanager
import os, json, uuid, logging
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("study")


@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_old_uploads()
    yield


app = FastAPI(title="Study API", lifespan=lifespan)

# Pin to the actual frontend origin. "*" leaves a token-bearing SPA with no
# origin control at all, and becomes a real CSRF path the moment auth moves
# to cookies.
ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Routers ---
from routers import auth_routes
app.include_router(auth_routes.router)

# ── Config ───────────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is not set. Add it to your .env file.")

client = Groq(api_key=GROQ_API_KEY)
MODEL  = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

BASE         = Path(__file__).parent
UPLOAD_DIR   = BASE / "uploads"
# Figures outlive their PDF: cleanup_old_uploads only globs *.pdf, so a
# document stays multimodally searchable after the source file is purged.
FIGURE_DIR   = UPLOAD_DIR / "figures"
BUILD_DIR    = (BASE / "frontend" / "build").resolve()
UPLOAD_DIR.mkdir(exist_ok=True)

# Uploads are streamed to disk, so an unbounded body fills the disk.
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", 25 * 1024 * 1024))
UPLOAD_CHUNK = 1024 * 1024

# ── Cleanup Helper ──────────────────────────────────────────────────────────
def cleanup_old_uploads():
    """Removes PDF files older than 24 hours to save disk space."""
    now = datetime.now()
    for f in UPLOAD_DIR.glob("*.pdf"):
        if f.is_file():
            mtime = datetime.fromtimestamp(f.stat().st_mtime)
            if now - mtime > timedelta(hours=24):
                try:
                    f.unlink()
                except Exception:
                    pass

# ── Token budget ─────────────────────────────────────────────────────────────
# Groq bills input + reserved output against one tokens-per-minute ceiling, so
# the two have to be budgeted together. The old settings (6,000 words in, 4,000
# reserved out) needed ~13,700 tokens against a free-tier limit of 8,000, which
# is why anything past a few pages failed with a 413 while short PDFs worked.
TPM_LIMIT = int(os.getenv("GROQ_TPM_LIMIT", 8000))
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", 2500))
# ~1.35 tokens per word for prose, plus headroom for the prompt scaffolding.
TOKENS_PER_WORD = 1.35
PROMPT_OVERHEAD_TOKENS = 400
# Word-to-token ratio is an estimate and varies with the document (formulae and
# code tokenise far worse than prose), so spend only part of the ceiling.
TPM_SAFETY = float(os.getenv("GROQ_TPM_SAFETY", 0.85))
MAX_INPUT_WORDS = int(os.getenv(
    "MAX_INPUT_WORDS",
    max(500, int((TPM_LIMIT * TPM_SAFETY - MAX_OUTPUT_TOKENS
                  - PROMPT_OVERHEAD_TOKENS) / TOKENS_PER_WORD))))


def is_rate_limited(exc: Exception) -> bool:
    text = str(exc)
    return "rate_limit" in text or "tokens per minute" in text or "TPM" in text


# ── PDF text extractor ───────────────────────────────────────────────────────
def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    words = text.split()
    if len(words) > MAX_INPUT_WORDS:
        text = (" ".join(words[:MAX_INPUT_WORDS])
                + "\n\n[Document truncated to fit the model's token budget...]")
    return text.strip()

# ── Error + input hygiene ────────────────────────────────────────────────────
def internal_error(where: str, exc: Exception) -> HTTPException:
    """Log the detail, return a correlation id.

    Forwarding str(exc) to the browser leaked Groq SDK errors, driver messages
    and filesystem paths from every handler.
    """
    ref = uuid.uuid4().hex[:8]
    log.exception("[%s] failed (ref=%s): %s", where, ref, exc)
    return HTTPException(
        500, f"Something went wrong on our end. Reference: {ref}")


def safe_filename(name: str | None) -> str:
    """Strip any path components and control characters from an upload name."""
    base = Path(name or "document.pdf").name
    cleaned = "".join(c for c in base if c.isprintable() and c not in '<>:"/\\|?*')
    return (cleaned.strip() or "document.pdf")[:120]


# ── Ownership ────────────────────────────────────────────────────────────────
def get_owned_document(session_id: str, db: Session,
                       current_user: models.User) -> models.Document:
    """Resolve a session_id to a document the caller actually owns.

    Every handler that takes a session_id from the request body goes through
    here. Without it, knowing another user's session_id was enough to read and
    query their PDF, since the file path was derived straight from the input.
    """
    doc = db.query(models.Document).filter(
        models.Document.session_id == session_id,
        models.Document.user_id == current_user.id,
    ).first()
    if not doc:
        raise HTTPException(404, "Session not found.")
    return doc


def owned_pdf_path(session_id: str, db: Session,
                   current_user: models.User) -> Path:
    """Ownership-checked path to a session's PDF."""
    get_owned_document(session_id, db, current_user)
    pdf_path = UPLOAD_DIR / f"{session_id}.pdf"
    if not pdf_path.exists():
        raise HTTPException(404, "PDF no longer available. Please re-upload.")
    return pdf_path


# ── Grounding ────────────────────────────────────────────────────────────────
# Retrieval budget for the OKF path. Larger than the old 4,000-character raw
# slice because the content is selected rather than truncated, so every
# character spent is on a page that scored against the question.
OKF_CONTEXT_BUDGET = int(os.getenv("OKF_CONTEXT_BUDGET", 6000))
OKF_CONTEXT_PAGES = int(os.getenv("OKF_CONTEXT_PAGES", 6))


def okf_context(doc, question: str) -> tuple[str, list[str]]:
    """Ground a question in the document's OKF bundle.

    Returns ("", []) when the document has no generated materials yet, so the
    caller can fall back to the raw PDF. Note this path keeps working after the
    24h upload cleanup has deleted the file: the knowledge lives in the
    database, not on disk.
    """
    if not doc.materials:
        return "", []
    try:
        tree = okf_agent.build_tree(doc, doc.owner)
        return okf_retrieval.build_context(tree, question,
                                           limit=OKF_CONTEXT_PAGES,
                                           budget=OKF_CONTEXT_BUDGET)
    except Exception:
        # Grounding is an optimisation; never let it take the endpoint down.
        log.exception("OKF retrieval failed for session %s", doc.session_id)
        return "", []


def cited_figures(doc, cited: list) -> list:
    """Resolve cited figure pages back to displayable images.

    Retrieval cites OKF page paths; the browser needs URLs. Without this the
    model can describe a diagram it retrieved but the user never sees it.
    """
    if not any(path.startswith("figures/") for path in cited or []):
        return []
    figures = []
    for mat in doc.materials or []:
        kind = mat.type.value if hasattr(mat.type, "value") else str(mat.type)
        if kind != "figures":
            continue
        for figure in (mat.content or {}).get("figures") or []:
            stem = okf.slugify(figure.get("name", "").rsplit(".", 1)[0])
            if any(stem and stem in path for path in cited):
                figures.append({
                    "name": figure.get("name"),
                    "page": figure.get("page"),
                    "description": figure.get("description", ""),
                    "url": f"/api/figure/{doc.session_id}/{figure.get('name')}",
                })
    return figures


def grounded_prompt(doc, question: str, instruction: str) -> tuple[str, list[str]]:
    """Build the system prompt, preferring OKF retrieval over raw PDF text."""
    context, cited = okf_context(doc, question)
    if context:
        return (
            f"{instruction}\n\n"
            "The following pages come from this document's Open Knowledge "
            "Format bundle. Each is a self-contained concept with its source "
            "path. Answer only from these pages, and name the source path you "
            "used. If they do not contain the answer, say so.\n\n"
            f"{context}"
        ), cited
    return "", []

# ── Prompts ──────────────────────────────────────────────────────────────────
def make_prompt(mode: str, text: str, detail: str = "standard", flashcard_count: int = 15, quiz_count: int = 10) -> str:
    base = f"Here is the text extracted from a PDF document:\n\n{text}\n\n"

    if detail == "in-depth":
        detail_instruction = "extremely comprehensive, detailed notes covering every nuance, minor point, and extended explanations for this section (at least 6-8 detailed sentences or a well-developed paragraph)"
    elif detail == "brief":
        detail_instruction = "short, concise, high-level summary notes for this section in 1-2 sentences"
    else:
        detail_instruction = "standard balanced notes for this section in 3-5 sentences"

    if mode == "notes":
        return base + f"""Based on this document, generate {detail} structured study notes.

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "2-3 sentence overview of the document",
  "sections": [
    {{
      "heading": "section name",
      "content": "{detail_instruction}",
      "key_terms": ["term1", "term2", "term3"]
    }}
  ],
  "key_takeaways": ["important point 1", "important point 2", "important point 3", "important point 4", "important point 5"]
}}"""

    elif mode == "flashcards":
        return base + f"""Based on this document, create comprehensive flashcards for studying.

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "2-3 sentence overview",
  "flashcards": [
    {{
      "front": "question or term",
      "back": "answer or definition",
      "difficulty": "easy"
    }}
  ]
}}

Create exactly {flashcard_count} flashcards. Use "easy", "medium", or "hard" for difficulty."""

    elif mode == "quiz":
        return base + f"""Based on this document, create a multiple choice quiz.

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "2-3 sentence overview",
  "questions": [
    {{
      "question": "question text",
      "options": ["A) option1", "B) option2", "C) option3", "D) option4"],
      "answer": "A",
      "explanation": "why this answer is correct"
    }}
  ]
}}

Create exactly {quiz_count} questions mixing easy, medium, and hard difficulty."""

    elif mode == "mindmap":
        return base + """Based on this document, create a mind map structure.

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "2-3 sentence overview",
  "central_topic": "main topic of the document",
  "branches": [
    {
      "name": "main branch topic",
      "color": "#c8a96e",
      "subtopics": [
        {
          "name": "subtopic name",
          "details": ["detail point 1", "detail point 2"]
        }
      ]
    }
  ]
}

Create 4-6 branches with 2-3 subtopics each. Use different hex colors for each branch."""

    elif mode == "glossary":
        return base + """Based on this document, create a comprehensive glossary of all key terms, jargon, and specific vocabulary used.

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "2-3 sentence overview",
  "terms": [
    {
      "term": "term name",
      "definition": "clear, concise definition",
      "example": "example of usage in context"
    }
  ]
}

Extract at least 15-20 important terms."""

    elif mode == "revision":
        return base + """Based on this document, generate highly condensed, bulleted revision notes optimized for last-minute exam review.

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "1 sentence overview",
  "revision_points": [
    "Core concept 1 condensed into a single punchy line",
    "Core concept 2 condensed into a single punchy line"
  ]
}

Extract the absolute most critical 15-25 points."""

    elif mode == "exam":
        return base + f"""Based on this document, generate advanced, application-based exam questions (short answer and essay style).

Return ONLY a valid JSON object with this exact structure (no markdown, no explanation):
{{
  "subject": "detected subject/topic",
  "title": "document title or main topic",
  "summary": "2-3 sentence overview",
  "exam_questions": [
    {{
      "question": "complex application-based question",
      "type": "short_answer",
      "ideal_answer": "the key points that should be in the answer",
      "rubric": "1 point for X, 2 points for Y"
    }}
  ]
}}

Create exactly {quiz_count} rigorous questions."""

    return base

# ── Helper: parse JSON from AI ────────────────────────────────────────────────
def clean_json(text: str) -> dict:
    text = text.strip()
    # Strip markdown fences if present
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0]
    elif "```" in text:
        text = text.split("```")[1].split("```")[0]
    # Find the JSON object
    start = text.find("{")
    end   = text.rfind("}") + 1
    if start != -1 and end > start:
        text = text[start:end]
    return json.loads(text)

# ── Request models ────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    session_id: str
    message: str
    history: list = []

class ExplainRequest(BaseModel):
    session_id: str
    selected_text: str

class ReloadRequest(BaseModel):
    session_id: str
    mode: str = "notes"
    detail: str = "standard"
    flashcard_count: int = 15
    quiz_count: int = 10

# ── Routes ────────────────────────────────────────────────────────────────────
# NOTE: the SPA catch-all is registered at the BOTTOM of this file, on purpose.
# Starlette matches routes in registration order, so a "/{file_path:path}"
# declared here would swallow every API route defined after it.

@app.get("/")
async def serve_index():
    return FileResponse(BUILD_DIR / "index.html")

# Serve static assets (CSS, JS, etc.)
app.mount("/static", StaticFiles(directory=BUILD_DIR / "static"), name="static")

@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.post("/api/upload")
async def upload_pdf(
    file: UploadFile = File(...), 
    mode: str = "notes", 
    detail: str = "standard", 
    flashcard_count: int = 15, 
    quiz_count: int = 10,
    db: Session = Depends(database.get_db),
    current_user: models.User = Depends(auth.get_current_user)
):
    cleanup_old_uploads()
    filename = safe_filename(file.filename)
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")

    session_id = str(uuid.uuid4())
    pdf_path   = UPLOAD_DIR / f"{session_id}.pdf"

    # Stream to disk with a hard byte cap, and verify it really is a PDF
    # rather than trusting the filename extension.
    written = 0
    first_chunk = True
    try:
        with open(pdf_path, "wb") as f:
            while chunk := await file.read(UPLOAD_CHUNK):
                if first_chunk:
                    if not chunk.startswith(b"%PDF-"):
                        raise HTTPException(400, "That file is not a valid PDF.")
                    first_chunk = False
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        413, f"PDF is too large (limit "
                             f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB).")
                f.write(chunk)
        if written == 0:
            raise HTTPException(400, "The uploaded file is empty.")
    except Exception:
        pdf_path.unlink(missing_ok=True)
        raise

    try:
        # Extract text from PDF
        pdf_text = extract_pdf_text(pdf_path)
        if not pdf_text:
            raise HTTPException(400, "Could not extract text from PDF. The file may be scanned or image-based.")

        # Build prompt and call Groq
        prompt = make_prompt(mode, pdf_text, detail, flashcard_count, quiz_count)
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are an expert study assistant. Always respond with valid JSON only, no explanation or markdown."},
                {"role": "user",   "content": prompt}
            ],
            temperature=0.3,
            max_tokens=MAX_OUTPUT_TOKENS,
        )
        raw  = response.choices[0].message.content
        data = clean_json(raw)

    except json.JSONDecodeError:
        pdf_path.unlink(missing_ok=True)
        raise HTTPException(500, "AI returned invalid response. Please try again.")
    except HTTPException:
        pdf_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        pdf_path.unlink(missing_ok=True)
        if is_rate_limited(e):
            log.warning("upload hit the provider token limit: %s", e)
            raise HTTPException(
                429, "This document is too large for the current model tier's "
                     "per-minute token limit. Try a shorter PDF, wait a minute, "
                     "or raise the limit on your Groq plan.")
        raise internal_error("upload", e)

    result = {
        "session_id": session_id,
        "mode":       mode,
        "filename":   filename,
        "created_at": datetime.now().isoformat(),
        **data
    }

    # Save to database
    new_doc = models.Document(
        session_id=session_id,
        title=filename,
        raw_text=pdf_text,
        user_id=current_user.id
    )
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)
    
    new_material = models.StudyMaterial(
        type=mode,
        content=data,
        document_id=new_doc.id
    )
    db.add(new_material)
    db.commit()

    # Multimodal ingestion: pull diagrams out of the PDF and store them as
    # their own material, so retrieval can reach figures and not just prose.
    # Best-effort by design -- a PDF with undecodable images must still upload.
    try:
        figures = okf_figures.extract_figures(pdf_path)
        if figures:
            okf_figures.enrich(figures)
            saved = okf_figures.save_figures(figures, FIGURE_DIR / session_id)
            db.add(models.StudyMaterial(
                type=models.MaterialType.FIGURES,
                content=okf_figures.to_material(
                    saved, subject=data.get("subject", ""),
                    title=data.get("title", filename)),
                document_id=new_doc.id))
            db.commit()
            result["figures"] = [
                {"name": f["name"], "page": f.get("page"),
                 "description": f.get("description", ""),
                 "url": f"/api/figure/{session_id}/{f['name']}"} for f in saved]
    except Exception as e:
        log.warning("figure extraction failed for %s: %s", session_id, e)

    return JSONResponse(result)


@app.post("/api/chat")
async def chat_with_pdf(req: ChatRequest,
                        db: Session = Depends(database.get_db),
                        current_user: models.User = Depends(auth.get_current_user)):
    doc = get_owned_document(req.session_id, db, current_user)

    # Prefer the OKF bundle: it selects the pages that match the question
    # instead of pasting the first 4,000 characters of the document, and it
    # survives the upload cleanup. Raw PDF stays as the fallback for documents
    # uploaded before any material was generated.
    system, cited = grounded_prompt(
        doc, req.message,
        "You are a helpful study assistant. Be clear and concise.")
    if not system:
        pdf_text = extract_pdf_text(owned_pdf_path(req.session_id, db, current_user))
        system = ("You are a helpful study assistant. Answer questions based on "
                  f"this document:\n\n{pdf_text[:4000]}\n\nBe clear and concise.")

    try:
        messages = [{"role": "system", "content": system}]
        # Add conversation history
        for msg in req.history[-6:]:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": req.message})

        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.5,
            max_tokens=1000,
        )
        return {"reply": response.choices[0].message.content.strip(),
                "sources": cited,
                "figures": cited_figures(doc, cited)}
    except HTTPException:
        raise
    except Exception as e:
        raise internal_error("chat", e)


@app.post("/api/explain")
async def explain_text(req: ExplainRequest,
                       db: Session = Depends(database.get_db),
                       current_user: models.User = Depends(auth.get_current_user)):
    doc = get_owned_document(req.session_id, db, current_user)

    # Ground the explanation in the pages that actually cover the selection,
    # so "explain this" answers from the document rather than general priors.
    system, cited = grounded_prompt(
        doc, req.selected_text,
        "You are a study assistant. Explain concepts clearly and simply.")
    if not system:
        owned_pdf_path(req.session_id, db, current_user)
        system = "You are a study assistant. Explain concepts clearly and simply."

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": f"""The user selected this text from a study document:

"{req.selected_text}"

Please:
1. Explain this concept in simple, clear terms
2. Give a real-world example if helpful
3. Keep it concise (3-5 sentences max)"""}
            ],
            temperature=0.4,
            max_tokens=400,
        )
        return {"explanation": response.choices[0].message.content.strip(),
                "sources": cited}
    except HTTPException:
        raise
    except Exception as e:
        raise internal_error("explain", e)


@app.get("/api/history")
async def get_history(db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    docs = db.query(models.Document).filter(models.Document.user_id == current_user.id).order_by(models.Document.upload_time.desc()).all()
    history = []
    for d in docs:
        if d.materials:
            # Prefer a material the UI can actually render. `figures` is
            # generated alongside every upload but has no view of its own, and
            # picking it left the result screen blank.
            renderable = [m for m in d.materials
                          if (m.type.value if hasattr(m.type, "value") else m.type)
                          != "figures"]
            mat = (renderable or d.materials)[-1]
            history.append({
                "session_id": d.session_id,
                "filename": d.title,
                "mode": mat.type.value if hasattr(mat.type, "value") else mat.type,
                "subject": mat.content.get("subject", "Unknown"),
                "title": mat.content.get("title", d.title),
                "created_at": d.upload_time.isoformat()
            })
    return history


@app.delete("/api/history/{session_id}")
async def delete_history_item(session_id: str, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    doc = db.query(models.Document).filter(models.Document.session_id == session_id, models.Document.user_id == current_user.id).first()
    if doc:
        db.delete(doc)
        db.commit()
    pdf_path = UPLOAD_DIR / f"{session_id}.pdf"
    if pdf_path.exists():
        pdf_path.unlink()
    return {"ok": True}

@app.post("/api/reload")
async def reload_session(req: ReloadRequest, db: Session = Depends(database.get_db), current_user: models.User = Depends(auth.get_current_user)):
    doc = get_owned_document(req.session_id, db, current_user)
    pdf_path = owned_pdf_path(req.session_id, db, current_user)
    try:
        pdf_text = extract_pdf_text(pdf_path)
        prompt = make_prompt(req.mode, pdf_text, req.detail, req.flashcard_count, req.quiz_count)
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are an expert study assistant. Always respond with valid JSON only."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=MAX_OUTPUT_TOKENS,
        )
        data = clean_json(response.choices[0].message.content)
    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(500, "AI returned invalid response. Please try again.")
    except Exception as e:
        if is_rate_limited(e):
            raise HTTPException(
                429, "This document is too large for the current model tier's "
                     "per-minute token limit. Try again in a minute.")
        raise internal_error("reload", e)

    new_material = models.StudyMaterial(type=req.mode, content=data, document_id=doc.id)
    db.add(new_material)
    db.commit()
    return JSONResponse({
        "session_id": req.session_id,
        "mode": req.mode,
        "filename": doc.title,
        "created_at": doc.upload_time.isoformat(),
        **data
    })

# ── Open Knowledge Format ────────────────────────────────────────────────────
def _validated_package(package: dict, what: str) -> dict:
    """A package with no resources is invalid per spec — say so plainly
    rather than serving a broken descriptor or a bare 500."""
    if not package.get("resources"):
        raise HTTPException(
            409, "Nothing to export yet — generate some study material first.")
    errors = okf.validate_package(package)
    if errors:
        log.error("OKF %s produced an invalid package: %s", what, errors)
        raise HTTPException(500, "Could not build a valid export package.")
    return package


@app.get("/api/export/okf/{session_id}")
async def export_okf(session_id: str, db: Session = Depends(database.get_db),
                     current_user: models.User = Depends(auth.get_current_user)):
    """Conformant Data Package for one document, with inline row data."""
    doc = get_owned_document(session_id, db, current_user)
    package = _validated_package(okf.build_package(doc, current_user), "export")
    return JSONResponse(package)


@app.get("/api/export/okf/{session_id}/bundle")
async def export_okf_bundle(session_id: str, db: Session = Depends(database.get_db),
                            current_user: models.User = Depends(auth.get_current_user)):
    """Zip bundle: datapackage.json plus one data file per resource."""
    doc = get_owned_document(session_id, db, current_user)
    package = _validated_package(okf.build_package(doc, current_user), "bundle")

    payload = okf.to_bundle(package)
    filename = f"{okf.slugify(doc.title or 'study-package')}-okf.zip"
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/export/okf")
async def export_okf_knowledge_pack(db: Session = Depends(database.get_db),
                                    current_user: models.User = Depends(auth.get_current_user)):
    """Every document this account owns, as one package."""
    docs = db.query(models.Document).filter(
        models.Document.user_id == current_user.id
    ).order_by(models.Document.upload_time.desc()).all()
    package = _validated_package(okf.build_user_package(docs, current_user),
                                 "knowledge pack")
    return JSONResponse(package)


@app.post("/api/import/okf")
async def import_okf(package: dict, db: Session = Depends(database.get_db),
                     current_user: models.User = Depends(auth.get_current_user)):
    """Validate a package and rehydrate it into a document for this account."""
    errors = okf.validate_package(package)
    if errors:
        raise HTTPException(422, {"error": "Invalid OKF package", "details": errors[:20]})

    materials = okf.parse_package(package)
    if not materials:
        raise HTTPException(422, "Package contains no recognised study materials.")

    session_id = str(uuid.uuid4())
    title = package.get("title") or package.get("name") or "Imported package"
    doc = models.Document(
        session_id=session_id,
        title=safe_filename(str(title)),
        raw_text=package.get("description") or "",
        user_id=current_user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    imported = []
    for mat_type, content in materials.items():
        db.add(models.StudyMaterial(type=mat_type, content=content,
                                    document_id=doc.id))
        imported.append(mat_type)
    db.commit()

    return {"session_id": session_id, "title": doc.title, "imported": imported}


# ── Google Open Knowledge Format (OKF v0.1) ──────────────────────────────────
# Distinct from the Frictionless Data Package routes above: those emit tabular
# JSON for data tooling, these emit the markdown concept tree agents consume.
def _validated_tree(tree: dict, what: str) -> dict:
    if len(tree) <= 2:  # index.md + log.md and nothing else
        raise HTTPException(
            409, "Nothing to export yet — generate some study material first.")
    errors = okf_agent.validate_tree(tree)
    if errors:
        log.error("OKF %s produced an invalid bundle: %s", what, errors[:10])
        raise HTTPException(500, "Could not build a valid OKF bundle.")
    return tree


@app.get("/api/export/okf-agent/{session_id}")
async def export_okf_agent(session_id: str, db: Session = Depends(database.get_db),
                           current_user: models.User = Depends(auth.get_current_user)):
    """The OKF bundle as {path: markdown}, for the browser to preview."""
    doc = get_owned_document(session_id, db, current_user)
    tree = _validated_tree(okf_agent.build_tree(doc, current_user), "export")
    return JSONResponse({"okf_version": okf_agent.OKF_VERSION,
                         "spec": okf_agent.SPEC_URL,
                         "page_count": len(tree),
                         "files": tree})


@app.get("/api/export/okf-agent/{session_id}/bundle")
async def export_okf_agent_bundle(session_id: str, db: Session = Depends(database.get_db),
                                  current_user: models.User = Depends(auth.get_current_user)):
    """The OKF bundle as a zip of the directory tree."""
    doc = get_owned_document(session_id, db, current_user)
    tree = _validated_tree(okf_agent.build_tree(doc, current_user), "bundle")
    assets = okf_agent.collect_assets(doc, FIGURE_DIR / session_id)
    filename = f"{okf.slugify(doc.title or 'study')}-okf.zip"
    return Response(
        content=okf_agent.to_bundle(tree, assets),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/export/okf-agent")
async def export_okf_agent_knowledge_base(db: Session = Depends(database.get_db),
                                          current_user: models.User = Depends(auth.get_current_user)):
    """Every document this account owns, as one navigable OKF knowledge base."""
    docs = db.query(models.Document).filter(
        models.Document.user_id == current_user.id
    ).order_by(models.Document.upload_time.desc()).all()
    tree = _validated_tree(okf_agent.build_user_tree(docs, current_user),
                           "knowledge base")
    return Response(
        content=okf_agent.to_bundle(tree),
        media_type="application/zip",
        headers={"Content-Disposition":
                 'attachment; filename="study-knowledge-base-okf.zip"'},
    )


@app.get("/api/materials/{session_id}")
async def list_materials(session_id: str, db: Session = Depends(database.get_db),
                         current_user: models.User = Depends(auth.get_current_user)):
    """Which formats already exist for this document. No generation."""
    doc = get_owned_document(session_id, db, current_user)
    modes = []
    for mat in doc.materials or []:
        kind = mat.type.value if hasattr(mat.type, "value") else str(mat.type)
        if kind not in modes:
            modes.append(kind)
    return {"session_id": session_id, "modes": modes}


@app.get("/api/material/{session_id}/{mode}")
async def get_material(session_id: str, mode: str,
                       db: Session = Depends(database.get_db),
                       current_user: models.User = Depends(auth.get_current_user)):
    """Return an already-generated format, or 404 if it does not exist yet.

    Every generated material is persisted, so returning to a format the user
    already has must be instant and free. Regenerating it through the model
    would cost seconds and tokens to produce something we already stored --
    and could come back different, which makes the UI feel unstable.
    """
    doc = get_owned_document(session_id, db, current_user)
    latest = None
    for mat in doc.materials or []:
        kind = mat.type.value if hasattr(mat.type, "value") else str(mat.type)
        if kind == mode:
            latest = mat  # later rows win, matching /api/reload's append
    if latest is None:
        raise HTTPException(404, f"No {mode} generated for this document yet.")

    return JSONResponse({
        "session_id": doc.session_id,
        "mode": mode,
        "filename": doc.title,
        "created_at": (doc.upload_time.isoformat() if doc.upload_time else None),
        **(latest.content or {}),
    })


@app.get("/api/figure/{session_id}/{name}")
async def serve_figure(session_id: str, name: str,
                       db: Session = Depends(database.get_db),
                       current_user: models.User = Depends(auth.get_current_user)):
    """Ownership-checked figure bitmap.

    The filename comes from the request, so it is resolved and confirmed to sit
    inside this session's figure directory rather than trusted.
    """
    get_owned_document(session_id, db, current_user)
    base = (FIGURE_DIR / session_id).resolve()
    candidate = (base / name).resolve()
    if not candidate.is_relative_to(base) or not candidate.is_file():
        raise HTTPException(404, "Figure not found.")
    return FileResponse(candidate, media_type=okf_figures.media_type(name))


@app.get("/api/figures/{session_id}")
async def list_figures(session_id: str, db: Session = Depends(database.get_db),
                       current_user: models.User = Depends(auth.get_current_user)):
    """Every figure extracted from a document, with its description."""
    doc = get_owned_document(session_id, db, current_user)
    for mat in doc.materials or []:
        if (mat.type.value if hasattr(mat.type, "value") else mat.type) == "figures":
            figures = (mat.content or {}).get("figures") or []
            return {"session_id": session_id, "count": len(figures),
                    "figures": [{**f,
                                 "url": f"/api/figure/{session_id}/{f['name']}"}
                                for f in figures]}
    return {"session_id": session_id, "count": 0, "figures": []}


@app.get("/api/retrieve/{session_id}")
async def inspect_retrieval(session_id: str, q: str,
                            limit: int = 6,
                            db: Session = Depends(database.get_db),
                            current_user: models.User = Depends(auth.get_current_user)):
    """Show what retrieval would feed the model, and why each page was picked.

    Retrieval that cannot be inspected cannot be debugged; this is the endpoint
    the evaluation harness scores against.
    """
    doc = get_owned_document(session_id, db, current_user)
    if not doc.materials:
        raise HTTPException(409, "No study material generated for this document yet.")
    tree = okf_agent.build_tree(doc, current_user)
    hits = okf_retrieval.retrieve(tree, q, limit=max(1, min(limit, 20)))
    return {
        "question": q,
        "page_count": len(tree),
        "hits": [{"path": h["path"], "type": h["type"], "title": h["title"],
                  "score": h["score"], "why": h["why"]} for h in hits],
    }


# ── SPA catch-all — MUST stay last ───────────────────────────────────────────
# Starlette matches in registration order, so anything below this line is
# unreachable. Every API route above was previously shadowed by it.
@app.get("/{file_path:path}")
async def serve_static_files(file_path: str):
    if file_path.startswith("api/"):
        raise HTTPException(404, "Not found")
    # Resolve and confirm containment rather than trusting the joined path.
    candidate = (BUILD_DIR / file_path).resolve()
    if candidate.is_relative_to(BUILD_DIR) and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(BUILD_DIR / "index.html")
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from itertools import zip_longest
import secrets, re, threading
import jwt
from fastapi import FastAPI, Depends, HTTPException, Request, Response, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from pwdlib import PasswordHash
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from .config import settings
from .db import (
    db,
    User,
    LoginSession,
    Document,
    Artifact,
    Embedding,
    IndexJob,
    ChatEntry,
    QuizAttempt,
)
from .processing import extract
from .ai import generate

@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = threading.Event()
    thread = None
    if settings.run_worker_in_api:
        from .worker import run_loop

        thread = threading.Thread(target=run_loop, args=(stop_event,), daemon=True)
        thread.start()
    try:
        yield
    finally:
        if thread is not None:
            stop_event.set()
            thread.join(timeout=5)


app = FastAPI(title="MindVault", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
passwords = PasswordHash.recommended()


@app.middleware("http")
async def security(request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("origin") != settings.frontend_origin:
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "Invalid origin"}, status_code=403)
        cookie, header = (
            request.cookies.get("mv_csrf"),
            request.headers.get("x-csrf-token"),
        )
        if not cookie or not header or not secrets.compare_digest(cookie, header):
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "Invalid CSRF token"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def purge_derived(session, owner, id):
    artifacts = list(
        session.scalars(
            select(Artifact.id).where(
                Artifact.owner_id == owner, Artifact.document_id == id
            )
        )
    )
    if artifacts:
        session.execute(
            delete(QuizAttempt).where(
                QuizAttempt.owner_id == owner, QuizAttempt.artifact_id.in_(artifacts)
            )
        )
    for entry in session.scalars(select(ChatEntry).where(ChatEntry.owner_id == owner)):
        if id in entry.source_ids:
            session.delete(entry)


def current(request: Request, session=Depends(db)):
    try:
        payload = jwt.decode(
            request.cookies.get("mv_access", ""),
            settings.jwt_secret,
            algorithms=["HS256"],
            audience="mindvault",
            issuer="mindvault",
            options={"require": ["exp", "sub", "sid"]},
        )
        login = session.get(LoginSession, payload["sid"])
        if not login or login.owner_id != payload["sub"]:
            raise ValueError()
        return payload["sub"]
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Please sign in")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class Note(Input):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=100000)
    collection: str = Field(default="Inbox", min_length=1, max_length=100)


class Question(Input):
    question: str = Field(min_length=1, max_length=4000)
    document_id: str | None = None


class Rename(Input):
    title: str = Field(min_length=1, max_length=200)
    collection: str = Field(min_length=1, max_length=100)


@app.get("/health/live")
def health():
    return {"status": "ok"}


@app.get("/api/v1/auth/csrf")
def csrf(request: Request, response: Response):
    existing = request.cookies.get("mv_csrf", "")
    token = (
        existing
        if re.fullmatch(r"[A-Za-z0-9_-]{43}", existing)
        else secrets.token_urlsafe(32)
    )
    response.set_cookie(
        "mv_csrf", token, httponly=True, secure=settings.secure_cookies, samesite="lax"
    )
    return {"csrf_token": token}


@app.post("/api/v1/auth/register", status_code=201)
def register(body: Credentials, session=Depends(db)):
    user = User(
        email=str(body.email).lower(), password_hash=passwords.hash(body.password)
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Unable to register this email")
    return {"id": user.id, "email": user.email}


@app.post("/api/v1/auth/login")
def login(body: Credentials, response: Response, session=Depends(db)):
    from .limits import allow

    if not allow("login:" + str(body.email).lower(), 10, 900):
        raise HTTPException(
            429,
            "Too many login attempts. Try again later.",
            headers={"Retry-After": "900"},
        )
    user = session.scalar(select(User).where(User.email == str(body.email).lower()))
    if not user or not passwords.verify(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    login = LoginSession(owner_id=user.id)
    session.add(login)
    session.commit()
    ttl = timedelta(days=settings.session_days)
    token = jwt.encode(
        {
            "sub": user.id,
            "sid": login.id,
            "iss": "mindvault",
            "aud": "mindvault",
            "exp": datetime.now(timezone.utc) + ttl,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    response.set_cookie(
        "mv_access",
        token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=int(ttl.total_seconds()),
    )
    return {"email": user.email}


@app.get("/api/v1/users/me")
def me(owner=Depends(current), session=Depends(db)):
    return {"email": session.get(User, owner).email}


@app.post("/api/v1/auth/logout")
def logout(
    request: Request, response: Response, owner=Depends(current), session=Depends(db)
):
    payload = jwt.decode(
        request.cookies["mv_access"],
        settings.jwt_secret,
        algorithms=["HS256"],
        audience="mindvault",
        issuer="mindvault",
    )
    session.execute(
        delete(LoginSession).where(
            LoginSession.id == payload["sid"], LoginSession.owner_id == owner
        )
    )
    session.commit()
    response.delete_cookie(
        "mv_access",
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return {"ok": True}


def owned(session, owner, id):
    doc = session.scalar(
        select(Document).where(Document.id == id, Document.owner_id == owner)
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


def embedding_key_error() -> str | None:
    if settings.embedding_provider == "gemini":
        if not settings.gemini_api_key:
            return "Configure GEMINI_API_KEY and start the indexing worker to enable semantic search"
        return None
    if settings.embedding_provider == "openai":
        if not settings.openai_api_key:
            return "Configure OPENAI_API_KEY and start the indexing worker to enable semantic search"
        return None
    return "Unsupported embedding provider configured"


def queue_index_job(session, owner: str, document_id: str) -> IndexJob:
    job = session.scalar(
        select(IndexJob).where(
            IndexJob.document_id == document_id, IndexJob.owner_id == owner
        )
    )
    if not job:
        job = IndexJob(owner_id=owner, document_id=document_id, status="queued")
        session.add(job)
    elif job.status != "running":
        job.status = "queued"
        job.error = None
    return job


def maybe_queue_index(session, owner: str, document_id: str) -> str:
    if embedding_key_error() is not None:
        return "not_indexed"
    return queue_index_job(session, owner, document_id).status


def doc_index_status(session, owner: str, document_id: str) -> str:
    return (
        session.scalar(
            select(IndexJob.status).where(
                IndexJob.document_id == document_id, IndexJob.owner_id == owner
            )
        )
        or "not_indexed"
    )


def view(doc, index_status: str = "not_indexed"):
    return {
        "id": doc.id,
        "title": doc.title,
        "kind": doc.kind,
        "collection": doc.collection,
        "created_at": doc.created_at,
        "segment_count": len(doc.segments),
        "index_status": index_status,
    }


@app.get("/api/v1/documents")
def documents(owner=Depends(current), session=Depends(db)):
    statuses = dict(
        session.execute(
            select(IndexJob.document_id, IndexJob.status).where(
                IndexJob.owner_id == owner
            )
        ).all()
    )
    return [
        view(d, statuses.get(d.id, "not_indexed"))
        for d in session.scalars(
            select(Document)
            .where(Document.owner_id == owner)
            .order_by(Document.created_at.desc())
        )
    ]


@app.post("/api/v1/notes", status_code=201)
def note(body: Note, owner=Depends(current), session=Depends(db)):
    segments = extract("note.txt", body.body.encode())
    doc = Document(
        owner_id=owner,
        title=body.title,
        text=body.body,
        segments=segments,
        kind="note",
        collection=body.collection,
    )
    session.add(doc)
    session.flush()
    index_state = maybe_queue_index(session, owner, doc.id)
    session.commit()
    return view(doc, index_state)


@app.post("/api/v1/uploads", status_code=201)
def upload(file: UploadFile = File(), owner=Depends(current), session=Depends(db)):
    data = file.file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "Maximum file size is 20 MiB")
    try:
        segments = extract(file.filename or "", data)
    except Exception:
        raise HTTPException(
            422,
            "Cannot extract this file. Use a text PDF, DOCX, TXT, or MD within the documented limits.",
        )
    doc = Document(
        owner_id=owner,
        title=(file.filename or "Document")[:200],
        kind="file",
        segments=segments,
        text="\n".join(s["text"] for s in segments),
    )
    session.add(doc)
    session.flush()
    index_state = maybe_queue_index(session, owner, doc.id)
    session.commit()
    return view(doc, index_state)


@app.get("/api/v1/documents/{id}")
def document(id: str, owner=Depends(current), session=Depends(db)):
    doc = owned(session, owner, id)
    return {
        **view(doc, doc_index_status(session, owner, id)),
        "segments": doc.segments,
        "body": doc.text if doc.kind == "note" else None,
    }


@app.patch("/api/v1/documents/{id}")
def rename(id: str, body: Rename, owner=Depends(current), session=Depends(db)):
    doc = owned(session, owner, id)
    doc.title = body.title
    doc.collection = body.collection
    session.commit()
    return view(doc, doc_index_status(session, owner, id))


@app.delete("/api/v1/documents/{id}")
def remove(id: str, owner=Depends(current), session=Depends(db)):
    doc = owned(session, owner, id)
    purge_derived(session, owner, id)
    session.execute(
        delete(IndexJob).where(IndexJob.document_id == id, IndexJob.owner_id == owner)
    )
    session.execute(
        delete(Embedding).where(
            Embedding.document_id == id, Embedding.owner_id == owner
        )
    )
    session.execute(
        delete(Artifact).where(Artifact.document_id == id, Artifact.owner_id == owner)
    )
    session.delete(doc)
    session.commit()
    return {"ok": True}


def evidence(docs, question):
    terms = set(re.findall(r"\w+", question.lower()))
    scored = []
    for d in docs:
        for s in d.segments:
            overlap = len(terms & set(re.findall(r"\w+", s["text"].lower())))
            if overlap > 0:
                scored.append((overlap, {"document_id": d.id, "title": d.title, **s}))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [{"id": i + 1, **s} for i, (_, s) in enumerate(scored[:8])]


def merge_sources(semantic_sources: list[dict], keyword_sources: list[dict]) -> list[dict]:
    merged = []
    seen = set()
    for sem_item, kw_item in zip_longest(semantic_sources, keyword_sources):
        for item in (sem_item, kw_item):
            if item is None:
                continue
            key = (item["document_id"], item.get("location", ""), item["text"])
            if key in seen:
                continue
            seen.add(key)
            merged.append({**item, "id": len(merged) + 1})
            if len(merged) == 8:
                return merged
    return merged


@app.post("/api/v1/ask")
def ask(body: Question, owner=Depends(current), session=Depends(db)):
    from .limits import allow

    if not allow("generation:" + owner, 10, 60):
        raise HTTPException(429, "Generation limit reached. Try again in a minute.")
    docs = (
        [owned(session, owner, body.document_id)]
        if body.document_id
        else list(session.scalars(select(Document).where(Document.owner_id == owner)))
    )
    if not docs:
        return {
            "answer": "Your vault has no sources yet.",
            "citations": [],
            "sources": [],
        }
    from .retrieval import indexed_document_ids, semantic

    indexed_ids = indexed_document_ids(session, owner, docs)
    unindexed_docs = [d for d in docs if d.id not in indexed_ids]
    try:
        semantic_sources = (
            semantic(session, owner, docs, body.question) if indexed_ids else None
        )
    except Exception:
        raise HTTPException(503, "Semantic retrieval failed. Please retry.")
    keyword_sources = evidence(unindexed_docs, body.question) if unindexed_docs else []
    if semantic_sources is not None and unindexed_docs:
        retrieval_mode = "mixed"
    elif semantic_sources is not None:
        retrieval_mode = "semantic"
    else:
        retrieval_mode = "keyword"
    sources = merge_sources(semantic_sources or [], keyword_sources)
    if not sources:
        return {
            "answer": "No matching passages found in your saved sources.",
            "citations": [],
            "sources": [],
            "retrieval_mode": retrieval_mode,
        }
    try:
        result = generate("answer", body.question, sources)
    except Exception:
        raise HTTPException(
            503, "AI request failed. Check provider configuration or try again."
        )
    cited_sources = [s for s in sources if s["id"] in result.get("citations", [])]
    content = {
        **result,
        "retrieval_mode": retrieval_mode,
        "sources": cited_sources,
    }
    session.add(
        ChatEntry(
            owner_id=owner,
            question=body.question,
            content=content,
            source_ids=list(dict.fromkeys(s["document_id"] for s in cited_sources)),
        )
    )
    session.commit()
    return content


@app.post("/api/v1/documents/{id}/generate/{kind}")
def artifact(id: str, kind: str, owner=Depends(current), session=Depends(db)):
    from .limits import allow

    if not allow("generation:" + owner, 10, 60):
        raise HTTPException(429, "Generation limit reached. Try again in a minute.")
    if kind not in ("summary", "quiz"):
        raise HTTPException(404)
    doc = owned(session, owner, id)
    if len(doc.text) > 24000:
        raise HTTPException(
            422,
            "Learning tools currently support up to 24,000 characters; long-document summarization is not implemented.",
        )
    sources = [{"id": i + 1, **s} for i, s in enumerate(doc.segments)]
    try:
        result = generate(
            kind,
            "Summarize the source" if kind == "summary" else "Create a study quiz",
            sources,
        )
    except Exception:
        raise HTTPException(
            503, "AI generation failed. Check provider configuration or try again."
        )
    artifact_sources = (
        [s for s in sources if s["id"] in result.get("citations", [])]
        if kind == "summary"
        else sources
    )
    artifact = Artifact(
        owner_id=owner,
        document_id=id,
        kind=kind,
        content={**result, "sources": artifact_sources},
    )
    session.add(artifact)
    session.commit()
    from .learning import public_content

    return {"id": artifact.id, "kind": kind, "content": public_content(artifact)}


class UrlInput(Input):
    url: str = Field(min_length=8, max_length=2048)
    title: str = Field(min_length=1, max_length=200)


@app.post("/api/v1/url-imports", status_code=201)
def import_url(body: UrlInput, owner=Depends(current), session=Depends(db)):
    from .url_import import fetch_text

    try:
        text = fetch_text(body.url)
        segments = extract("page.txt", text.encode())
    except Exception:
        raise HTTPException(
            422, "Unable to import this URL. Use a public static HTML page."
        )
    doc = Document(
        owner_id=owner, title=body.title, kind="url", segments=segments, text=text
    )
    session.add(doc)
    session.flush()
    index_state = maybe_queue_index(session, owner, doc.id)
    session.commit()
    return view(doc, index_state)


@app.put("/api/v1/documents/{id}/note")
def edit_note(id: str, body: Note, owner=Depends(current), session=Depends(db)):
    doc = owned(session, owner, id)
    purge_derived(session, owner, id)
    if doc.kind != "note":
        raise HTTPException(409, "Only notes can be edited")
    doc.title = body.title
    doc.text = body.body
    doc.collection = body.collection
    doc.segments = extract("note.txt", body.body.encode())
    session.execute(
        delete(IndexJob).where(IndexJob.document_id == id, IndexJob.owner_id == owner)
    )
    session.execute(
        delete(Embedding).where(
            Embedding.document_id == id, Embedding.owner_id == owner
        )
    )
    session.execute(
        delete(Artifact).where(Artifact.document_id == id, Artifact.owner_id == owner)
    )
    index_state = maybe_queue_index(session, owner, id)
    session.commit()
    return view(doc, index_state)


from .learning import router as learning_router

app.include_router(learning_router(current))


@app.post("/api/v1/documents/{id}/index", status_code=202)
def index_document(id: str, owner=Depends(current), session=Depends(db)):
    owned(session, owner, id)
    err = embedding_key_error()
    if err:
        raise HTTPException(503, err)
    job = queue_index_job(session, owner, id)
    session.commit()
    return {"id": job.id, "status": job.status}


@app.get("/api/v1/documents/{id}/index")
def index_status(id: str, owner=Depends(current), session=Depends(db)):
    owned(session, owner, id)
    job = session.scalar(
        select(IndexJob).where(IndexJob.document_id == id, IndexJob.owner_id == owner)
    )
    return {
        "status": job.status if job else "not_indexed",
        "error": job.error if job else None,
    }


@app.get("/api/v1/history")
def history(owner=Depends(current), session=Depends(db)):
    return [
        {"id": entry.id, "question": entry.question, "content": entry.content}
        for entry in session.scalars(
            select(ChatEntry)
            .where(ChatEntry.owner_id == owner)
            .order_by(ChatEntry.created_at.desc())
            .limit(50)
        )
    ]

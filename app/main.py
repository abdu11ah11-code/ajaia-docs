"""Ajaia Docs - a lightweight collaborative document editor.

FastAPI backend: mocked login with seeded users, document CRUD, sharing with
viewer/editor roles, and file import (.txt / .md / .docx -> new document).
The static frontend in /static is served from the same app, so one deployment
covers everything.
"""
import hashlib
import hmac
import io
import os
from contextlib import asynccontextmanager
from pathlib import Path

import bleach
import mammoth
import markdown as md
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .db import get_conn, init_db

SECRET = os.environ.get("SESSION_SECRET", "dev-secret-change-me").encode()
COOKIE = "session"
# On HTTPS hosts (Vercel, or anything with COOKIE_SECURE=1) the cookie is
# sent only over HTTPS (Secure, SameSite=None). Locally over plain HTTP
# we keep the default SameSite=Lax.
COOKIE_OPTS = ({"httponly": True, "samesite": "none", "secure": True}
               if os.environ.get("COOKIE_SECURE") == "1" or os.environ.get("VERCEL") else {"httponly": True, "samesite": "lax"})
MAX_TITLE = 200
MAX_CONTENT_BYTES = 1_000_000  # 1 MB of HTML per document
MAX_UPLOAD_BYTES = 2_000_000  # 2 MB per uploaded file
ALLOWED_UPLOADS = {".txt", ".md", ".docx"}

# Only the tags/attributes the editor can actually produce are kept, so shared
# documents can never carry scripts into another user's browser.
ALLOWED_TAGS = ["p", "br", "strong", "b", "em", "i", "u", "s", "h1", "h2", "h3",
                "ul", "ol", "li", "blockquote", "pre", "code", "a", "span"]
ALLOWED_ATTRS = {"a": ["href", "target", "rel"], "li": ["data-list"], "span": ["class"],
                 "p": ["class"], "ol": ["class"], "ul": ["class"]}

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Ajaia Docs", lifespan=lifespan)


# ---------------------------------------------------------------- auth ----
def _sign(user_id: int) -> str:
    sig = hmac.new(SECRET, str(user_id).encode(), hashlib.sha256).hexdigest()
    return f"{user_id}.{sig}"


def _verify(token: str | None) -> int | None:
    if not token or "." not in token:
        return None
    uid, sig = token.split(".", 1)
    if not uid.isdigit():
        return None
    expected = hmac.new(SECRET, uid.encode(), hashlib.sha256).hexdigest()
    return int(uid) if hmac.compare_digest(sig, expected) else None


def current_user(request: Request) -> dict:
    uid = _verify(request.cookies.get(COOKIE))
    if uid is None:
        raise HTTPException(401, "Please sign in.")
    with get_conn() as conn:
        row = conn.execute("SELECT id, email, name FROM users WHERE id = ?", (uid,)).fetchone()
    if row is None:
        raise HTTPException(401, "Please sign in.")
    return dict(row)


class LoginIn(BaseModel):
    email: str


@app.get("/api/users")
def list_users() -> list[dict]:
    """Seeded demo accounts shown on the login screen (mocked auth)."""
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT id, email, name FROM users ORDER BY id")]


@app.post("/api/login")
def login(body: LoginIn, response: Response) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT id, email, name FROM users WHERE email = ?",
                           (body.email.strip().lower(),)).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown user. Pick one of the demo accounts.")
    response.set_cookie(COOKIE, _sign(row["id"]), max_age=7 * 24 * 3600, **COOKIE_OPTS)
    return dict(row)


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE, **COOKIE_OPTS)
    return {"ok": True}


@app.get("/api/me")
def me(user: dict = Depends(current_user)) -> dict:
    return user


# ----------------------------------------------------------- documents ----
def _access(conn, doc_id: int, user_id: int) -> tuple[dict, str]:
    """Return (document, role) where role is 'owner', 'editor' or 'viewer'.

    Raises 404 for documents the user cannot see, so we don't reveal that a
    private document exists.
    """
    doc = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if doc is None:
        raise HTTPException(404, "Document not found.")
    if doc["owner_id"] == user_id:
        return dict(doc), "owner"
    share = conn.execute("SELECT role FROM shares WHERE document_id = ? AND user_id = ?",
                         (doc_id, user_id)).fetchone()
    if share is None:
        raise HTTPException(404, "Document not found.")
    return dict(doc), share["role"]


def _clean_title(title: str) -> str:
    title = (title or "").strip()
    if not title:
        raise HTTPException(422, "Title cannot be empty.")
    if len(title) > MAX_TITLE:
        raise HTTPException(422, f"Title must be at most {MAX_TITLE} characters.")
    return title


def _clean_html(html: str) -> str:
    if len(html.encode()) > MAX_CONTENT_BYTES:
        raise HTTPException(413, "Document is too large (limit 1 MB).")
    return bleach.clean(html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS,
                        protocols=["http", "https", "mailto"], strip=True)


class DocCreate(BaseModel):
    title: str = Field(default="Untitled document")
    content: str = ""


class DocUpdate(BaseModel):
    title: str | None = None
    content: str | None = None


class ShareIn(BaseModel):
    email: str
    role: str = "editor"

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        if v not in ("viewer", "editor"):
            raise ValueError("role must be 'viewer' or 'editor'")
        return v


def _summary(row) -> dict:
    keys = ("id", "title", "owner_id", "owner_name", "updated_at", "role")
    return {k: row[k] for k in keys if k in row.keys()}


@app.get("/api/documents")
def list_documents(user: dict = Depends(current_user)) -> dict:
    with get_conn() as conn:
        owned = conn.execute(
            "SELECT d.id, d.title, d.owner_id, u.name AS owner_name, d.updated_at, 'owner' AS role "
            "FROM documents d JOIN users u ON u.id = d.owner_id WHERE d.owner_id = ? "
            "ORDER BY d.updated_at DESC", (user["id"],)).fetchall()
        shared = conn.execute(
            "SELECT d.id, d.title, d.owner_id, u.name AS owner_name, d.updated_at, s.role "
            "FROM shares s JOIN documents d ON d.id = s.document_id JOIN users u ON u.id = d.owner_id "
            "WHERE s.user_id = ? ORDER BY d.updated_at DESC", (user["id"],)).fetchall()
    return {"owned": [_summary(r) for r in owned], "shared": [_summary(r) for r in shared]}


@app.post("/api/documents", status_code=201)
def create_document(body: DocCreate, user: dict = Depends(current_user)) -> dict:
    title, content = _clean_title(body.title), _clean_html(body.content)
    with get_conn() as conn:
        doc_id = conn.execute("INSERT INTO documents (owner_id, title, content) VALUES (?, ?, ?) RETURNING id",
                              (user["id"], title, content)).fetchone()["id"]
    return get_document(doc_id, user)


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: int, user: dict = Depends(current_user)) -> dict:
    with get_conn() as conn:
        doc, role = _access(conn, doc_id, user["id"])
        owner = conn.execute("SELECT id, email, name FROM users WHERE id = ?", (doc["owner_id"],)).fetchone()
        shares = []
        if role == "owner":
            shares = [dict(r) for r in conn.execute(
                "SELECT u.id AS user_id, u.email, u.name, s.role FROM shares s JOIN users u ON u.id = s.user_id "
                "WHERE s.document_id = ? ORDER BY u.name", (doc_id,))]
    return {**doc, "role": role, "owner": dict(owner), "shares": shares}


@app.patch("/api/documents/{doc_id}")
def update_document(doc_id: int, body: DocUpdate, user: dict = Depends(current_user)) -> dict:
    with get_conn() as conn:
        doc, role = _access(conn, doc_id, user["id"])
        if role == "viewer":
            raise HTTPException(403, "You have view-only access to this document.")
        if body.title is not None and role != "owner":
            raise HTTPException(403, "Only the owner can rename this document.")
        title = _clean_title(body.title) if body.title is not None else doc["title"]
        content = _clean_html(body.content) if body.content is not None else doc["content"]
        conn.execute("UPDATE documents SET title = ?, content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                     (title, content, doc_id))
    return get_document(doc_id, user)


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int, user: dict = Depends(current_user)) -> dict:
    with get_conn() as conn:
        _, role = _access(conn, doc_id, user["id"])
        if role != "owner":
            raise HTTPException(403, "Only the owner can delete this document.")
        conn.execute("DELETE FROM shares WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return {"ok": True}


# ------------------------------------------------------------- sharing ----
@app.post("/api/documents/{doc_id}/shares")
def share_document(doc_id: int, body: ShareIn, user: dict = Depends(current_user)) -> dict:
    with get_conn() as conn:
        _, role = _access(conn, doc_id, user["id"])
        if role != "owner":
            raise HTTPException(403, "Only the owner can share this document.")
        target = conn.execute("SELECT id FROM users WHERE email = ?", (body.email.strip().lower(),)).fetchone()
        if target is None:
            raise HTTPException(404, "No user with that email.")
        if target["id"] == user["id"]:
            raise HTTPException(422, "You already own this document.")
        conn.execute(
            "INSERT INTO shares (document_id, user_id, role) VALUES (?, ?, ?) "
            "ON CONFLICT(document_id, user_id) DO UPDATE SET role = excluded.role",
            (doc_id, target["id"], body.role))
    return get_document(doc_id, user)


@app.delete("/api/documents/{doc_id}/shares/{user_id}")
def unshare_document(doc_id: int, user_id: int, user: dict = Depends(current_user)) -> dict:
    with get_conn() as conn:
        _, role = _access(conn, doc_id, user["id"])
        if role != "owner":
            raise HTTPException(403, "Only the owner can change sharing.")
        conn.execute("DELETE FROM shares WHERE document_id = ? AND user_id = ?", (doc_id, user_id))
    return get_document(doc_id, user)


# -------------------------------------------------------------- import ----
def file_to_html(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".docx":
        try:
            return mammoth.convert_to_html(io.BytesIO(data)).value
        except Exception as exc:  # corrupt or non-docx file renamed to .docx
            raise HTTPException(422, "Could not read that .docx file.") from exc
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "Text files must be UTF-8 encoded.") from exc
    if ext == ".md":
        return md.markdown(text)
    # .txt: one paragraph per line, HTML-escaped
    return "".join(f"<p>{bleach.clean(line) or '<br>'}</p>" for line in text.splitlines()) or "<p><br></p>"


@app.post("/api/documents/import", status_code=201)
async def import_document(file: UploadFile = File(...), user: dict = Depends(current_user)) -> dict:
    name = file.filename or "upload"
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_UPLOADS:
        raise HTTPException(415, "Unsupported file type. Upload a .txt, .md or .docx file.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is too large (limit 2 MB).")
    if not data:
        raise HTTPException(422, "The file is empty.")
    html = file_to_html(name, data)
    return create_document(DocCreate(title=Path(name).stem[:MAX_TITLE] or "Imported document", content=html), user)


# ------------------------------------------------------------ frontend ----
@app.get("/healthz")
def health() -> dict:
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")

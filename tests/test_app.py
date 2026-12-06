"""API tests covering the core product rules: access control, sharing roles,
persistence of formatting, validation, and file import."""
import io
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    from app.main import app

    clients = []

    def _make(email: str) -> TestClient:
        c = TestClient(app)
        c.__enter__()  # runs startup (init_db + seed users)
        assert c.post("/api/login", json={"email": email}).status_code == 200
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def test_requires_login(make_client):
    make_client("alice@example.com")  # ensures DB is initialised
    from app.main import app
    anon = TestClient(app)
    assert anon.get("/api/documents").status_code == 401


def test_private_until_shared_then_visible_with_role(make_client):
    alice = make_client("alice@example.com")
    bob = make_client("bob@example.com")

    doc = alice.post("/api/documents", json={"title": "Plan", "content": "<p><strong>Hi</strong></p>"}).json()

    # Bob cannot see or edit it before it is shared (404 hides its existence)
    assert bob.get(f"/api/documents/{doc['id']}").status_code == 404
    assert bob.get("/api/documents").json()["shared"] == []

    # Only the owner can share
    assert bob.post(f"/api/documents/{doc['id']}/shares", json={"email": "bob@example.com"}).status_code == 404
    r = alice.post(f"/api/documents/{doc['id']}/shares", json={"email": "bob@example.com", "role": "viewer"})
    assert r.status_code == 200 and r.json()["shares"][0]["role"] == "viewer"

    # Bob now sees it under "shared", but as a viewer he cannot edit
    shared = bob.get("/api/documents").json()["shared"]
    assert [d["id"] for d in shared] == [doc["id"]] and shared[0]["role"] == "viewer"
    assert bob.patch(f"/api/documents/{doc['id']}", json={"content": "<p>x</p>"}).status_code == 403

    # Upgrade to editor: Bob can edit content but still cannot rename, share or delete
    alice.post(f"/api/documents/{doc['id']}/shares", json={"email": "bob@example.com", "role": "editor"})
    assert bob.patch(f"/api/documents/{doc['id']}", json={"content": "<p>Edited by Bob</p>"}).status_code == 200
    assert bob.patch(f"/api/documents/{doc['id']}", json={"title": "Hijack"}).status_code == 403
    assert bob.delete(f"/api/documents/{doc['id']}").status_code == 403
    assert alice.get(f"/api/documents/{doc['id']}").json()["content"] == "<p>Edited by Bob</p>"

    # Revoking access removes it again
    alice.delete(f"/api/documents/{doc['id']}/shares/{r.json()['shares'][0]['user_id']}")
    assert bob.get(f"/api/documents/{doc['id']}").status_code == 404


def test_formatting_persists_and_scripts_are_stripped(make_client):
    alice = make_client("alice@example.com")
    html = '<h1>Title</h1><p><strong>b</strong> <em>i</em> <u>u</u></p><ol><li data-list="bullet">x</li></ol><script>alert(1)</script>'
    doc = alice.post("/api/documents", json={"title": "Fmt", "content": html}).json()
    saved = alice.get(f"/api/documents/{doc['id']}").json()["content"]
    for tag in ("<h1>", "<strong>", "<em>", "<u>", 'data-list="bullet"'):
        assert tag in saved
    assert "<script>" not in saved


def test_validation_errors(make_client):
    alice = make_client("alice@example.com")
    assert alice.post("/api/documents", json={"title": "   "}).status_code == 422
    assert alice.post("/api/documents", json={"title": "x" * 201}).status_code == 422
    doc = alice.post("/api/documents", json={"title": "ok"}).json()
    assert alice.post(f"/api/documents/{doc['id']}/shares", json={"email": "nobody@example.com"}).status_code == 404
    assert alice.post(f"/api/documents/{doc['id']}/shares", json={"email": "alice@example.com"}).status_code == 422
    assert alice.post(f"/api/documents/{doc['id']}/shares",
                      json={"email": "bob@example.com", "role": "admin"}).status_code == 422


def test_import_markdown_and_reject_unsupported(make_client):
    alice = make_client("alice@example.com")
    r = alice.post("/api/documents/import",
                   files={"file": ("notes.md", io.BytesIO(b"# Heading\n\n- one\n- **two**\n"), "text/markdown")})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "notes" and "<h1>Heading</h1>" in body["content"] and "<strong>two</strong>" in body["content"]

    r = alice.post("/api/documents/import", files={"file": ("photo.png", io.BytesIO(b"\x89PNG"), "image/png")})
    assert r.status_code == 415


def test_import_docx(make_client):
    docx = pytest.importorskip("docx")  # python-docx is only needed to build the fixture
    alice = make_client("alice@example.com")
    d = docx.Document()
    d.add_heading("Quarterly plan", level=1)
    p = d.add_paragraph()
    p.add_run("Bold part").bold = True
    buf = io.BytesIO()
    d.save(buf)
    r = alice.post("/api/documents/import", files={"file": ("plan.docx", io.BytesIO(buf.getvalue()),
                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 201
    assert "Quarterly plan" in r.json()["content"] and "<strong>Bold part</strong>" in r.json()["content"]

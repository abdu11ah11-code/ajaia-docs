# Ajaia Docs — a lightweight collaborative document editor

A small full-stack document editor inspired by Google Docs: create, rename, edit with rich text, import files, and share documents with other users as **viewers** or **editors**.

**Live app:** https://ajaia-docs-alpha-steel.vercel.app
**Walkthrough video:** https://www.loom.com/share/19d87c44531c4db8a7f99323454c7339

## Test accounts (mocked sign-in, no passwords)

| User | Email |
|---|---|
| Alice Khan | alice@example.com |
| Bob Ahmed | bob@example.com |
| Carol Rizvi | carol@example.com |

**To test sharing:** open the app in two browsers, or one normal and one private window. Sign in as Alice in one and Bob in the other. As Alice, create a document and click **Share**, enter `bob@example.com`, and pick *Can view* or *Can edit*. Bob sees it under **Shared with me**.

## What works

- **Documents:** create, rename (owner only), delete (owner only), and reopen after refresh. Each document has its own URL (`#/doc/<id>`).
- **Rich text:** Heading 1–3, bold, italic, underline, numbered and bulleted lists, and clear formatting. Keyboard shortcuts work.
- **Autosave:** saves 0.8 s after you stop typing, and Ctrl/Cmd+S saves immediately. Shows "Saving… / All changes saved", retries if a save fails, and warns before you leave with unsaved changes.
- **File import:** a `.txt`, `.md` or `.docx` file (up to 2 MB) becomes a **new editable document**. Formatting from Markdown and Word (headings, bold, lists) is kept. Other file types are rejected with a clear message. Sample files are in `samples/`.
- **Sharing:** every document has one owner. The owner can share by email with a role:
  - **Viewer:** read-only. The editor and toolbar are disabled, and the server rejects edits.
  - **Editor:** can edit content, but can't rename, delete or re-share.
  - The owner can change a role or remove access at any time.
  - The sidebar separates **Owned by me** from **Shared with me**, showing the owner's name and your role.
- **Persistence:** stored in Postgres (Neon) in production, so data survives restarts and in SQLite locally. Formatting is stored as sanitised HTML.
- **Safety and validation:** the server enforces every permission check, not just the UI. Users get a 404 for documents they can't access, so private documents aren't revealed. HTML is sanitised against an allow-list, so a shared document can't run scripts in someone else's browser. Titles, sizes and file types are validated, with friendly error messages.

## Run locally

Requires Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000. Data is saved to `data/app.db` (SQLite). Set `DATABASE_URL=postgresql://…` to use Postgres instead.

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest
```

There are 6 API tests. They cover:
- access control (private until shared, viewer vs editor, owner-only actions, revoking access)
- formatting surviving a save while `<script>` is stripped
- validation errors
- Markdown and Word import
- rejection of unsupported files

## Deploy (free, no credit card)

The live app runs on **Vercel** (free Hobby plan), with a free **Neon** Postgres database.

1. Create a free Postgres database on [neon.tech](https://neon.tech) and copy its connection string.
2. On [vercel.com/new](https://vercel.com/new), import this GitHub repository. Vercel detects FastAPI; `pyproject.toml` points it at `app.main:app`.
3. Before deploying, add two **Environment Variables**:
   - `DATABASE_URL`: the Neon connection string
   - `SESSION_SECRET`: any long random string
4. Click **Deploy** and open the `*.vercel.app` URL.

`render.yaml` is also included as an alternative Render Blueprint. Render asks for a card to verify accounts, which is why it isn't the primary path.

## Project structure

```
app/main.py      API: auth, documents, sharing, import, static files
app/db.py        SQLite/Postgres layer + schema + seeded users
static/          Frontend (index.html, app.js, style.css, vendored Quill 2)
tests/           pytest API tests
samples/         Files to try the import feature
screenshots/     Screens of the main flows
```

## Not included (deliberate scope cuts)

- **No real-time co-editing.** If two editors save the same document, the last save wins. See ARCHITECTURE.md for the next step.
- **Mocked sign-in only.** There are no passwords, so it isn't secure for real use.
- **Import creates new documents only.** There are no attachments or importing into an existing document.
- **No comments, version history or export.**

**Next 2–4 hours:**
- version history (save a snapshot on each save, with a restore button)
- "last edited by" plus a conflict warning when someone else saved after you opened the document
- export to Markdown or PDF

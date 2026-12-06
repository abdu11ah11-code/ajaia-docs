# Architecture note

## Shape of the system

```
Browser (plain JS + Quill 2)  ──fetch/JSON──►  FastAPI (app/main.py)  ──►  Postgres (prod) / SQLite (local, tests)
        ▲                                             │
        └──────────── static files served by the same app (one deployment, one URL)
```

- **Frontend:** a single page with plain JavaScript, and **Quill 2** for rich text. Quill is vendored in `static/vendor`, so there's no build step and no CDN dependency. Hash routing (`#/doc/<id>`) means a refresh reopens the same document.
- **Backend:** **FastAPI** with about 12 JSON endpoints. Pydantic validates request bodies. One process also serves the frontend.
- **Data:** three tables.
  - `users`, seeded with 3 demo accounts
  - `documents`, with `owner_id`, `title`, `content` (HTML) and timestamps
  - `shares`, keyed on `(document_id, user_id)`, with a `role` of `viewer` or `editor`

  `app/db.py` is a thin layer that runs the same SQL on SQLite locally and Postgres in production.

## What I prioritised, and why

1. **A coherent core loop before extras.** The loop is create → write with formatting → autosave → refresh → it's still there. That's the heart of a docs product, so it got the most polish: save status, retries, Ctrl+S, and a warning about unsaved changes.
2. **Sharing that's enforced on the server.** Every endpoint goes through one `_access()` helper that returns the caller's role (owner, editor or viewer) or a 404. Viewer and editor roles, plus owner-only rename, delete and share, fit in the time and make the sharing logic meaningful rather than cosmetic. Returning 404 instead of 403 avoids revealing that private documents exist.
3. **Safety, because sharing is involved.** Content is stored as HTML because it keeps headings, lists and inline styles without extra conversion. Since one user's HTML is shown in another user's browser, the server **sanitises** it against an allow-list of the tags the editor produces.
4. **Import that's useful in the product.** Turning a `.txt`, `.md` or `.docx` into a new editable document is the most common real need: "bring my existing notes in". Markdown goes through `markdown` and Word through `mammoth`, both converting to HTML, so formatting carries over.
5. **Deployability.** It's one Vercel deployment (FastAPI as a single serverless function) plus a free Neon Postgres database, so reviewers pay nothing and need no account. Postgres was chosen over the container's SQLite file because free hosts wipe local disk on restart, and documents must survive between reviewer visits.

## Trade-offs and what I'd change at scale

- **Last write wins.** Two editors saving at once can overwrite each other. Next steps would be optimistic locking (send `updated_at` and reject stale saves), then real-time co-editing with Yjs or OT over WebSockets.
- **Whole-document saves.** Each save sends the full HTML, which is simple and fine for small documents. Large documents would want diffs or deltas.
- **Mocked auth.** A signed cookie identifies the user. Production would use real auth (OAuth or magic links) and invite-by-email for people who don't have an account yet.
- **HTML storage.** It's easy to render and sanitise. Storing Quill Deltas would make diffs and version history easier later.

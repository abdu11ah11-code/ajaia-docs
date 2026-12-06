# AI-native workflow note

> **Muhammad: before submitting, read this, correct anything that isn't true for you, and add your own changes and decisions in your own words.** It has to describe what actually happened.

## Tools used
- **Claude (Anthropic):** pair programmer for scoping, the first version of the backend and frontend, tests, and documentation drafts.
- *(Add any others you actually used, e.g. ChatGPT or Copilot, and what for.)*

## Where AI materially sped things up
- **Scaffolding:** the FastAPI endpoints, the SQLite schema and the Quill editor wiring were drafted in minutes instead of hours.
- **The test suite:** AI drafted pytest cases for the access-control matrix (owner, editor, viewer, no access), which would have been slow to enumerate by hand.
- **Docs:** first drafts of the README and this note.

## AI output I changed or rejected
- **Loading Quill from a CDN → vendored it locally.** The first version loaded Quill from jsDelivr. In my test environment the CDN was blocked, so I served Quill from `static/vendor`. That also removes an external dependency for reviewers.
- **SQLite only → SQLite plus Postgres.** The first plan stored data in a SQLite file. Free hosts wipe local disk when the app sleeps, which would break "documents remain available". I added a small layer so production uses free Neon Postgres while tests and local runs stay on SQLite.
- **Render → Vercel.** The first deployment plan was a Render Blueprint, but Render required a credit card, and Hugging Face Docker Spaces now need a paid plan. I moved to Vercel, which meant two changes: the database schema is created on first connection, because serverless functions may not run startup events, and the login cookie is marked `Secure` on HTTPS.
- **Trusting editor HTML → sanitising it on the server.** Saving raw HTML from the editor would let a shared document carry a `<script>` into another user's browser. I added `bleach` with an allow-list, plus a test that proves scripts are stripped.
- **403 → 404 for documents you can't access,** so private documents aren't revealed.
- *(Add your own: anything you rewrote, simplified, restyled or decided differently.)*

## How I verified correctness, UX and reliability
- **Automated tests:** 6 pytest API tests. I ran them on **both SQLite and a real Postgres** to make sure the database layer behaves the same.
- **End-to-end browser check:** a headless Chromium script drove the real UI:
  - Alice creates and formats a document, renames it, and shares it with Bob as a viewer.
  - Refreshing keeps the formatting.
  - Bob sees "Shared · view only", the editor is read-only, and the Share button is hidden.
  - Bob imports a `.md` file and its headings and bold text survive.

  Screenshots are in `screenshots/`.
- **Manual check:** *(describe what you clicked through yourself on the live deployment.)*

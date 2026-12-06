# Submission: Full Stack Product Engineer — Muhammad Abdullah

**Live app:** https://ajaia-docs-alpha-steel.vercel.app
**Video:** https://www.loom.com/share/19d87c44531c4db8a7f99323454c7339
**Test accounts:** alice@example.com, bob@example.com, carol@example.com. Sign-in is mocked: click a name, no password.

## Included in this folder
| Item | File / folder |
|---|---|
| Source code | `app/` (backend), `static/` (frontend), `tests/` |
| Setup and run instructions | `README.md` |
| Architecture note | `ARCHITECTURE.md` |
| AI workflow note | `AI_WORKFLOW.md` |
| Walkthrough video link | `VIDEO_URL.txt` |
| Deployment config | `pyproject.toml` (Vercel), `render.yaml` (alternative), `requirements.txt` |
| Screenshots of the main flows | `screenshots/` |
| Sample files for the import feature | `samples/` |

## Status
- **Working end to end:**
  - create, rename, edit, delete and reopen documents
  - rich text (headings, bold, italic, underline, lists) with autosave
  - .txt, .md and .docx import into a new document
  - sharing with viewer or editor roles, changing or removing access
  - an "Owned by me" vs "Shared with me" split
  - persistence in Postgres
  - 6 automated tests
- **Deliberately left out:**
  - real-time co-editing (last save wins)
  - real authentication (sign-in is mocked)
  - attachments
  - comments, version history and export
- **Next with 2–4 more hours:**
  - version history with restore
  - a stale-save warning when another editor saved first
  - export to Markdown or PDF

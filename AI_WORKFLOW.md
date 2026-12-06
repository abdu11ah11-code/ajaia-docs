# AI-native workflow note

## Tools
Claude (Anthropic) served as a pair programmer for scoping, implementation, test authoring and documentation. No other AI tools were used.

## Where AI materially accelerated delivery
- **Scaffolding:** first drafts of the FastAPI endpoints, data model and Quill editor integration were produced in minutes rather than hours.
- **Test design:** AI enumerated the access-control matrix (owner, editor, viewer, no access) as pytest cases, which would have been slow to write exhaustively by hand.
- **Documentation:** initial drafts of the README, architecture note and this note.

## AI output that was revised or rejected
These issues surfaced during build and test, and the first drafts were revised:
- **CDN dependency removed.** The initial frontend loaded Quill from jsDelivr. It failed in a restricted network, so Quill is now vendored in `static/vendor`, which removes an external runtime dependency.
- **Persistence hardened.** The initial design used a local SQLite file, which free hosting platforms wipe on restart. A thin database layer now targets Neon Postgres in production, while SQLite remains for local development and tests.
- **Deployment target changed.** The initial plan was a Render Blueprint. Render requires a payment method and Hugging Face Docker Spaces now need a paid plan, so the app moved to Vercel. That required creating the schema on first connection (serverless runtimes may skip startup events) and issuing `Secure` cookies over HTTPS.
- **Input sanitisation added.** Storing editor HTML verbatim would let a shared document execute script in another user's browser. Content is now sanitised server-side against an allow-list (`bleach`), and a test asserts that scripts are stripped.
- **Resource enumeration prevented.** Inaccessible documents return 404 rather than 403, so their existence isn't disclosed.

## Engineering decisions
- **Zero-cost, zero-setup deployment.** The app runs on Vercel serverless with Neon Postgres. I chose this over Render, which requires a payment method, so reviewers can test without accounts or costs.
- **Region co-location.** The application and database are both in US West (Oregon), to reduce query latency.
- **Secrets management.** Credentials live only in environment variables, never in source control. I rotated database credentials during provisioning.
- **Controlled AI usage.** Work moved in reviewed increments. Each stage was run and validated locally before the next began, rather than accepting generated code wholesale.

## Verification
- **Automated tests:** 6 pytest API tests covering access control, sharing roles, formatting persistence, sanitisation, validation and file import. They were executed against both SQLite and PostgreSQL to confirm the two backends behave the same.
- **Automated end-to-end check:** a headless Chromium script exercised the real UI across two user sessions (create, format, share, reload, read-only view, import). Screenshots are in `screenshots/`.
- **Manual validation:** I validated the core user journeys end to end, in both local and production environments:
  - **Authoring:** document creation, renaming, and rich-text formatting (headings, emphasis, lists), with persistence confirmed after reload.
  - **Access control:** owner-to-viewer sharing, checked from an independent session. The document appeared under "Shared with me", editing was disabled, and owner-only actions were hidden.
  - **File import:** `.docx` conversion, with heading, emphasis and list structure preserved.
  - **Production:** the Vercel deployment serves the application and seeded accounts correctly.

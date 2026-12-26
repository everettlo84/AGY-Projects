# AGY-Projects

Personal monorepo for Everett's software and AI projects, website, and Antigravity agent skills — deployed on Google Cloud Platform (`white-flame-462620-s6`, `us-central1`).

## Structure

- `GEMINI.md` — Always-on workspace rules and GCP environment reference for Antigravity agents.
- `.agents/skills/` — Reusable Antigravity skills:
  - `deploy-to-gcp` — Staging-first Cloud Run deployments, health checks, and log inspection.
  - `new-web-project` — Blueprint for scaffolding new projects and wiring them onto your website.
  - `latin-llm-dev` — Development, evaluation, and Cloud Run sizing guide for Latin LLM projects.
  - `github-ship` — Pre-push hygiene/secret checks and clean Git commits.
- `website/` — Main website / hub that links or embeds deployed projects.
- `projects/` — Self-contained project folders (Latin LLM, new web/AI apps, etc.).

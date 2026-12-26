---
name: new-web-project
description: >-
  Use this skill whenever the user asks to start, scaffold, or create a new
  software or AI web project inside AGY-Projects and render or connect it on
  their GCP-hosted website.
---

# Scaffold a New GCP Web Project

Use this blueprint whenever adding a new app or AI demo to `AGY-Projects` so it deploys cleanly to Cloud Run (`white-flame-462620-s6`, `us-central1`) and integrates cleanly with `website/`.

## Step 1: Confirm Project Basics

Before generating files, confirm with the user if not already stated:
- **Project slug**: lowercase, hyphenated (e.g., `latin-translator`), used for both `projects/<slug>/` and the Cloud Run service name `<slug>` (with staging `<slug>-testing`).
- **Stack**: Python (`FastAPI` / `Streamlit` / `Gradio`) or Node/TypeScript (`Next.js` / `Vite` + static/API server).
- **Website integration**: Standalone Cloud Run app linked/embedded from `website/`, or a route directly inside `website/`.
- **GCP APIs or data needed**: Vertex AI / Gemini API, Cloud Storage bucket (e.g., `gs://ai_latin_data`), or none.

## Step 2: Create the Standard Project Layout

Create `projects/<slug>/` with:

```text
projects/<slug>/
├── README.md          # What it does, local run command, env vars, Cloud Run URLs
├── Dockerfile         # Production container listening on $PORT (default 8080)
├── .dockerignore      # Exclude .git, .venv, node_modules, .env, local weights
├── .env.example       # Documented env var names (no real values)
├── src/               # Application source code (must expose GET /health -> 200 OK)
└── tests/             # At least one smoke test covering /health and core logic
```

For Python services, start from [examples/Dockerfile.python](./examples/Dockerfile.python).

### Mandatory Container Requirements for Cloud Run
- Bind to `0.0.0.0` and read the port from the `PORT` environment variable (default `8080`).
- Expose a lightweight `GET /health` endpoint returning HTTP `200` and `{"status": "ok"}`.
- Never bake secrets or large model weights into the container image; read secrets from environment variables / Secret Manager and large artifacts from GCS.
- Include CORS headers if `website/` will call this service's API from the browser.

## Step 3: Wire Into Your Website (`website/`)

If `website/` contains the main site / project directory:
1. Register the new project entry (title, one-line summary, tags, and live URL placeholder or staging URL `https://<slug>-testing-...run.app`).
2. Ensure the UI handles both standalone links ("Open App") and responsive iframe/embed display cleanly if embedded.
3. Update the `Existing Cloud Run Services` table in root `GEMINI.md` once the staging/production URLs are live.

## Step 4: Local Verification

1. Start the app locally and verify `GET /health` and the main UI/API flow return expected responses.
2. Run the project's tests (`pytest` or `npm test`).
3. Hand off to the **`deploy-to-gcp`** skill to deploy `<slug>-testing` to Cloud Run and verify live before promoting to `<slug>`.

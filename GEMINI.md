# AGY-Projects Workspace Rules

This repository (`everettlo84/AGY-Projects`) is a monorepo containing Everett's software projects, LLM applications, main website, and Antigravity agent skills.

## Repository Layout

```text
AGY-Projects/
├── GEMINI.md                # Always-on workspace rules (this file)
├── .agents/
│   └── skills/              # Repo-scoped Antigravity agent skills
│       ├── deploy-to-gcp/
│       ├── new-web-project/
│       ├── latin-llm-dev/
│       └── github-ship/
├── website/                 # Main website / project hub that renders or links to live apps
└── projects/                # Individual apps & AI projects (one self-contained folder per project)
    └── <project-name>/      # Contains app code, Dockerfile, tests, and README.md
```

- Keep each project self-contained under `projects/<project-name>/` with its own `Dockerfile`, dependencies, tests, and `README.md`.
- Keep shared website/hub code under `website/`.

## Google Cloud Platform (GCP) Environment

- **Project Name:** `EvProjects`
- **Project ID:** `white-flame-462620-s6`
- **Default Region:** `us-central1`
- **Primary Hosting:** **Cloud Run** (`us-central1`) — **do not use Firebase**. Build via Cloud Build (`gcloud run deploy --source`) into Artifact Registry (`us-central1-docker.pkg.dev/white-flame-462620-s6/cloud-run-source-deploy`).
- **Enabled Core APIs:** Cloud Run, Cloud Build, Artifact Registry, Secret Manager (`secretmanager.googleapis.com`), Identity-Aware Proxy (`iap.googleapis.com`), Cloud Storage, Vertex AI / Gemini.
- **Custom Domain & Subdomains:**
  - Main site domain: `everettlo.com` (`www.everettlo.com` → `ghs.googlehosted.com`, DNS on Google Domains / Squarespace `ns-cloud-c1..c4.googledomains.com`).
  - Future apps use **subdomains** (`<app>.everettlo.com`) mapped to individual Cloud Run services via Cloud Run Domain Mapping + a `CNAME` record pointing to `ghs.googlehosted.com.`.
- **Public vs. Private App Access:**
  - **Public apps:** Cloud Run with `--allow-unauthenticated`.
  - **Private apps:** Cloud Run **Native IAP** (`--no-allow-unauthenticated --iap`) allowlisting `everettqlo@gmail.com` (`roles/iap.httpsResourceAccessor`) — accessible from any browser/phone via Google Sign-In with zero app auth code.
- **Preferred Stack:** Python-first (FastAPI or Flask + Gunicorn/Uvicorn; `uv` locally targeting Python 3.12 to match Dockerfiles; HTML/Tailwind/HTMX frontends unless an app specifically needs a JS SPA). Use default Cloud Run service account unless requested otherwise.

### Existing Cloud Run Services (`us-central1`)

| Service | Production URL | Current Sizing | Notes |
| :--- | :--- | :--- | :--- |
| `everettqlo-latin-model` | `https://everettqlo-latin-model-dlqj4bbwwa-uc.a.run.app` | 1 vCPU / 256Mi | Legacy standalone V1 Latin model |
| `latin-cluster-app` | `https://latin-cluster-app-dlqj4bbwwa-uc.a.run.app` | 4 vCPU / 4Gi / 600s | Most recent live Latin app (rev `00068-jkr`; V3.0 LinearSVC rewrite ready in `projects/latin-cluster-app/`) |
| `latin-cluster-app-v3` | `https://latin-cluster-app-v3-dlqj4bbwwa-uc.a.run.app` | 4 vCPU / 4Gi / 300s | Earlier CLTK/Stanza experiment (rev `00007-t9z`) |
| `id-entity` | `https://id-entity-dlqj4bbwwa-uc.a.run.app` | 1 vCPU / 256Mi | Web app (staging: `id-entity-testing`) |
| `id-entity-testing` | `https://id-entity-testing-dlqj4bbwwa-uc.a.run.app` | 2 vCPU / 4Gi / 300s | Staging service for `id-entity` |
| `rando` | — | 1 vCPU / 256Mi | Experimental service |

### Key Cloud Storage Buckets

- `gs://ai_latin_data` — Latin NLP / LLM datasets and assets
- `gs://identidy-data`, `gs://identidy-data-regional`, `gs://identidy-models` — `id-entity` data and models
- `gs://white-flame-462620-s6-us-notebooks` — Vertex AI / notebook artifacts

## Non-Negotiable Safety & Engineering Rules

1. **Staging First (`-testing`)**: Never deploy directly to a production Cloud Run service first. Always deploy to `<service>-testing`, verify it is healthy, share the testing URL with the user, and wait for explicit approval before updating production.
2. **Explicit GCP Scoping**: Always pass `--project=white-flame-462620-s6` and `--region=us-central1` (or the explicitly requested region) to `gcloud` commands. Never rely on implicit defaults.
3. **No Secrets or Large Artifacts in Git**: Never commit `.env` files, API keys, OAuth tokens, service account JSON keys, datasets, or model weights (`*.pt`, `*.bin`, `*.safetensors`, `*.gguf`). Store secrets in GCP Secret Manager or Cloud Run environment variables, and store large data/weights in Cloud Storage (`gs://ai_latin_data`, etc.).
4. **Verify Locally Before Deploying**: Build and test locally (including a `/health` check) before pushing to Cloud Run.
5. **Prefer Modern Builds**: Prefer `gcloud run deploy --source` or Artifact Registry (`us-central1-docker.pkg.dev/white-flame-462620-s6/...`) over legacy `gcr.io` container paths for new deployments.
6. **Confirm Destructive Actions**: Never delete Cloud Run services, Cloud Storage buckets, or IAM bindings without explicit user confirmation.

## Available Repo Skills

Use the matching skill under `.agents/skills/` whenever a task fits:
- **`deploy-to-gcp`**: Deploying or updating services on Cloud Run (`-testing` first, then production after approval).
- **`new-web-project`**: Scaffolding a new project in `projects/<name>/` and wiring it to render on your website.
- **`latin-llm-dev`**: Developing, evaluating, and sizing Latin LLM / clustering workloads.
- **`github-ship`**: Running pre-push secret/hygiene checks, committing cleanly, and pushing to GitHub.

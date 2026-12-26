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
- **Primary Hosting:** Cloud Run (`us-central1`); Firebase Hosting and Vertex AI / Gemini APIs are also enabled.

### Existing Cloud Run Services (`us-central1`)

| Service | Production URL | Current Sizing | Notes |
| :--- | :--- | :--- | :--- |
| `everettqlo-latin-model` | `https://everettqlo-latin-model-dlqj4bbwwa-uc.a.run.app` | 1 vCPU / 256Mi | Latin model service |
| `latin-cluster-app` | `https://latin-cluster-app-dlqj4bbwwa-uc.a.run.app` | — | Legacy clustering app |
| `latin-cluster-app-v3` | `https://latin-cluster-app-v3-dlqj4bbwwa-uc.a.run.app` | 4 vCPU / 4Gi / 300s | Active Latin cluster app |
| `id-entity` | `https://id-entity-dlqj4bbwwa-uc.a.run.app` | 1 vCPU / 256Mi | Web app (staging: `id-entity-testing`) |
| `id-entity-testing` | `https://id-entity-testing-dlqj4bbwwa-uc.a.run.app` | — | Staging service for `id-entity` |
| `rando` | — | — | Experimental service |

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

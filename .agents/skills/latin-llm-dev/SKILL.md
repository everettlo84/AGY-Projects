---
name: latin-llm-dev
description: >-
  Use this skill when developing, training, evaluating, debugging, or deploying
  Everett's Latin LLM, Latin NLP, or Latin clustering projects
  (everettqlo-latin-model, latin-cluster-app, latin-cluster-app-v3) and working
  with gs://ai_latin_data on GCP.
---

# Latin LLM & NLP Development Workflow

## Project & GCP Context

- **GCP Project:** `white-flame-462620-s6` (`us-central1`)
- **Cloud Run Services:**
  - `everettqlo-latin-model` — lightweight model/API service (`1 vCPU / 256Mi`, 300s timeout)
  - `latin-cluster-app-v3` — compute/memory-heavy clustering app (`4 vCPU / 4Gi`, 300s timeout)
- **Data Bucket:** `gs://ai_latin_data` (store corpora, embeddings, checkpoints, and evaluation sets here—never commit large datasets or model weights to Git).
- **Enabled AI APIs:** Vertex AI (`aiplatform.googleapis.com`) and Gemini API (`generativelanguage.googleapis.com`).

## Step 1: Local Dev & Credential Checks

1. Verify local Python dependencies are isolated in a project virtual environment (`.venv/`) and excluded from Git.
2. If the app calls Vertex AI, Cloud Storage (`gs://ai_latin_data`), or other GCP APIs locally, confirm Application Default Credentials (ADC) are available (`gcloud auth application-default login` if missing).
3. If the app calls Gemini API via API key, load it strictly from environment variables (`.env` locally, Secret Manager / Cloud Run env vars in GCP).

## Step 2: Evaluation & Quality Checks Before Shipping

Before deploying any prompt, model, tokenizer, or clustering change:
1. Run a small reproducible **Latin sanity suite** covering:
   - Classical Latin inflections / lemmatization / macron handling (UTF-8 normalization: check both macronized e.g. `amāre` and plain `amare` inputs).
   - Expected output format (JSON schema, cluster labels, or translation/gloss structure).
   - Edge cases: short phrases, poetry vs. prose, unknown/medieval vocabulary, and empty/malformed input.
2. Measure cold-start time and per-request latency locally so it stays well within Cloud Run's `300s` timeout.

## Step 3: Cloud Run Resource Sizing & Deployment

1. **Lightweight API / Gemini / Vertex client apps** (like `everettqlo-latin-model`): start with `--cpu=1 --memory=512Mi` (or `256Mi` if verified minimal) and `--timeout=300`.
2. **In-container embeddings / scikit-learn / PyTorch / clustering apps** (like `latin-cluster-app-v3`): use `--cpu=4 --memory=4Gi --timeout=300` (and load large artifacts lazily or from GCS with caching in `/tmp`).
3. Follow the **`deploy-to-gcp`** skill: always deploy to `<service>-testing` first, test live Latin inference/rendering end-to-end, check logs for OOMs or timeouts, and wait for user approval before promoting to production.

---
name: deploy-to-gcp
description: >-
  Use this skill whenever the user asks to deploy, publish, update, roll back,
  or debug a public or private web app or service on Google Cloud Run in project
  white-flame-462620-s6 (us-central1), including subdomain mapping on everettlo.com
  and Native IAP protection. Enforces staging-first deployments to a -testing
  service and explicit user approval before updating production.
---

# Deploy to GCP (Staging-First Cloud Run Workflow)

Target GCP project: `white-flame-462620-s6` (`EvProjects`), default region: `us-central1`.

## Core Rule: Always Deploy `-testing` First

Never deploy directly to a production Cloud Run service on the first pass.

1. Map the target production service `<service>` to its staging counterpart `<service>-testing` (for example, `id-entity` -> `id-entity-testing`, `everettqlo-latin-model` -> `everettqlo-latin-model-testing`).
2. Deploy and verify `<service>-testing` first.
3. Present the testing URL and verification output to the user and **stop to ask for explicit approval** before deploying to production `<service>`.

## Step 1: Pre-Deploy Local Verification

Before touching GCP:
1. Confirm the target project directory under `projects/<project-name>/` or `website/` contains a `Dockerfile` (or valid buildpack config) listening on the `PORT` environment variable (default `8080`).
2. Run the project's unit tests or smoke test locally.
3. Verify no `.env`, credentials JSON, or large local weights will be packaged into the build context (check `.dockerignore` and `.gitignore`).

## Step 2: Inspect Existing Service Configuration

Always validate leaf-level `gcloud` syntax with `gcloud help <leaf_command>` before executing commands (per the `gcloud` skill).

1. Check the current production service settings (CPU, memory, timeout, env var names — never print secret values):
   ```bash
   gcloud run services describe <service> \
     --project=white-flame-462620-s6 \
     --region=us-central1 \
     --format="json(spec.template.spec.containers[0].resources,spec.template.spec.timeoutSeconds,status.url)" \
     --quiet
   ```
2. Match the staging service's memory/CPU/timeout to the workload (e.g., `256Mi`/`1` vCPU for lightweight web apps like `id-entity`; `4Gi`/`4` vCPU and `300s` timeout for heavy ML/clustering apps like `latin-cluster-app-v3`).

## Step 3: Deploy to `<service>-testing`

1. Validate `gcloud help run deploy` before running.
2. Deploy from source (preferred over legacy `gcr.io` manual pushes):
   ```bash
   gcloud run deploy <service>-testing \
     --source=<path-to-project-dir> \
     --project=white-flame-462620-s6 \
     --region=us-central1 \
     --quiet
   ```
   Include explicit `--memory`, `--cpu`, `--timeout`, `--set-env-vars`, or `--set-secrets` (Secret Manager) flags as required by the app:
   - **Public apps**: pass `--allow-unauthenticated` (ask the user first if exposure level is unspecified).
   - **Private apps**: pass `--no-allow-unauthenticated --iap` (Cloud Run Native IAP), and grant `roles/iap.httpsResourceAccessor` to `everettqlo@gmail.com` (and any other explicitly requested Google accounts) after user approval for IAM changes.
   - **Subdomains (`<app>.everettlo.com`)**: map the production service via Cloud Run Domain Mapping and add a `CNAME` record `<app>` → `ghs.googlehosted.com.` in DNS.

## Step 4: Verify Staging Health & Logs

1. Retrieve the deployed testing URL:
   ```bash
   gcloud run services describe <service>-testing \
     --project=white-flame-462620-s6 \
     --region=us-central1 \
     --format="value(status.url)" \
     --quiet
   ```
2. Hit the `/health` endpoint (or root URL) and verify a `200 OK` response.
3. If the deploy or health check fails, inspect recent Cloud Run logs (`gcloud help logging read` first):
   ```bash
   gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=<service>-testing" \
     --project=white-flame-462620-s6 \
     --limit=30 \
     --format="value(timestamp,severity,textPayload)" \
     --quiet
   ```
4. Share the working `<service>-testing` URL and verification summary with the user.

## Step 5: Promote to Production (Only After Explicit User Approval)

Only after the user confirms they tested `<service>-testing` and explicitly approves promoting to production:
1. Run `gcloud run deploy <service>` using the exact verified source/image and flags from Step 3.
2. Re-verify HTTP `200 OK` on the production URL.
3. Remind the user of any website link/route updates needed in `website/` if this is a brand-new service.

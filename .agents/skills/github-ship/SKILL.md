---
name: github-ship
description: >-
  Use this skill whenever the user asks to commit, branch, push, or ship code
  changes to the everettlo84/AGY-Projects GitHub repository. Enforces secret
  scanning, large-file checks, clean commit messages, and safe git operations.
---

# GitHub Ship Workflow (`everettlo84/AGY-Projects`)

## Step 1: Inspect Working Tree & Branch

1. Run `git status` and `git diff --stat` to review every modified and untracked file.
2. Verify `git config user.name` and `git config user.email` are set before committing. If unset, ask the user what name/email they want configured.

## Step 2: Pre-Commit Safety Checks (Mandatory)

Before staging or committing:
1. **No Secrets:** Scan staged/modified files to ensure no API keys (`AIza...`, `ghp_...`, `sk-...`), `.env` files, private keys, or service account JSON files are included.
2. **No Large Binaries / Model Weights:** Check that no file exceeds ~10 MB (especially datasets, `.pt`, `.bin`, `.safetensors`, `.gguf`, `.zip`). Store large assets in Cloud Storage (`gs://ai_latin_data`, etc.) instead of Git.
3. **Tests / Sanity Checks:** Run relevant local tests or linters for any modified project under `projects/` or `website/`.

## Step 3: Commit & Push

1. Stage intentional files explicitly (`git add <paths>`) rather than blindly staging everything when untracked scratch files exist.
2. Write a clear, concise commit message summarizing *what* changed and *why* (e.g., `feat(latin-llm): add macron-safe tokenizer evaluation`).
3. Push safely to `origin` (`git push -u origin <branch>`). Never force-push to `main` unless the user explicitly requests it.
4. Report the commit hash, branch name, and summary of pushed files to the user.

# Latin Author Attribution (`latin-cluster-app` v3)

Dual-model Classical Latin author attribution web application and API for **Caesar, Cicero, Horace, Livy, Ovid, Tacitus, and Vergil** (plus open-set low-confidence detection for potentially unattributed texts).

## Key Improvements Over Legacy Deployments

1. **Classical Latin Normalization (`preprocess.py`)**:
   - Strips Unicode macrons (NFKD) and unifies `v → u` and `j → i` so models learn authorial style instead of edition orthography.
   - Keeps function words (stopwords) and surface inflections, which carry the strongest topic-independent stylometric signal in Latin.
2. **Dual-View Supervised Stylometry + Cosine Similarity (`stylometry_model.py`)**:
   - Blends an unmasked surface view and a proper-noun-masked view (`__proper__`) using Word `(1, 2)` + Character `char_wb (3, 5)` TF-IDF (`sublinear_tf=True`).
   - Uses calibrated `LinearSVC` (`class_weight='balanced'`) for closed-set accuracy + margin-based open-set "Unknown" detection, alongside L2-normalized TF-IDF author centroids for interpretable cosine similarity.
   - Splits long passages (>70 words) into overlapping 50-word windows and averages predictions.
   - Removes CLTK/Stanza runtime dependencies—cutting Cloud Run memory from `4Gi` down to `512Mi` and cold starts to ~1–2s.
3. **Fixed Vertex AI Gemini Integration (`app.py`)**:
   - Replaces the misconfigured `Identidy_v1` endpoint with an env-driven `GEMINI_MODEL_ENDPOINT` (defaulting safely to structured JSON `gemini-2.5-flash` with `temperature=0.0` and canonical `Vergil` spelling; also supports re-deployed Latin SFT endpoints via `GEMINI_IS_TUNED_ENDPOINT=true`).
   - Reuses a singleton Vertex AI client and adds `/health` and `/stylometry_predict`.

## Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Train and evaluate the local stylometry bundle (data lives in gs://ai_latin_data/)
python train_stylometry.py \
  --train /path/to/AI_Latin_Training2.jsonl \
  --test /path/to/AI_Latin_Testing2.jsonl \
  --eval /path/to/AI_Latin_Eval_Data_gemini_tuning.jsonl \
  --output models/stylometry_bundle.joblib

# 2. Run unit tests & Latin sanity suite
pytest -v

# 3. Run locally
python app.py
```

## Staging-First Cloud Run Deployment

Upload the trained bundle to `gs://ai_latin_data/models/stylometry_bundle.joblib`, then deploy to **`latin-cluster-app-testing`** first and verify `/health` and `/predict` before promoting to production `latin-cluster-app`.

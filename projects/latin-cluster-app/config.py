"""Application configuration for Latin Author Attribution service."""

import os


class Config:
    # Local path to trained stylometry bundle (cached in /tmp if downloaded from GCS)
    MODEL_PATH = os.environ.get("MODEL_PATH", os.path.join(".", "models", "stylometry_bundle.joblib"))
    # Optional GCS URI fallback (e.g. gs://ai_latin_data/models/stylometry_bundle.joblib)
    MODEL_GCS_URI = os.environ.get("MODEL_GCS_URI", "")

    # GCP / Vertex AI Gemini settings
    GCP_PROJECT = os.environ.get("GCP_PROJECT", "white-flame-462620-s6")
    GCP_LOCATION = os.environ.get("GCP_LOCATION", "us-central1")
    # Default to base gemini-2.5-flash (structured JSON) until a Latin SFT endpoint is deployed.
    # NEVER hardcode an unrelated endpoint (previously pointed to Identidy_v1).
    GEMINI_MODEL_ENDPOINT = os.environ.get("GEMINI_MODEL_ENDPOINT", "gemini-2.5-flash")
    # Set to "true" when GEMINI_MODEL_ENDPOINT points to a tuned Vertex AI Latin SFT endpoint
    # trained on raw Latin text inputs (matches AI_Latin_Training2_gemini_tuning.jsonl).
    GEMINI_IS_TUNED_ENDPOINT = os.environ.get("GEMINI_IS_TUNED_ENDPOINT", "false").lower() == "true"

    KNOWN_AUTHORS = ["Caesar", "Cicero", "Horace", "Livy", "Ovid", "Tacitus", "Vergil"]

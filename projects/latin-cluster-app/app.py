"""Flask application serving upgraded Latin author attribution models.

Models served side-by-side:
1. Local Stylometry Bundle (Surface + Proper-Noun-Masked Word/Char TF-IDF +
   Calibrated LinearSVC + L2-normalized Cosine Centroids + Open-Set detection).
2. Vertex AI Gemini model (configured via GEMINI_MODEL_ENDPOINT; defaults to
   structured JSON `gemini-2.5-flash` rather than the unrelated Identidy_v1
   endpoint, and supports re-deployed Latin SFT endpoints cleanly).
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Optional

from flask import Flask, jsonify, request, send_from_directory

from config import Config
from stylometry_model import StylometryBundle

try:
    from google.genai import types as genai_types
    from google.genai.client import Client as GenAIClient
except ImportError:  # pragma: no cover - optional for local stylometry-only testing
    genai_types = None
    GenAIClient = None


def _canonicalize_author(name: str) -> str:
    cleaned = (name or "").strip().strip("\"'.,;")
    if cleaned.lower() == "virgil":
        return "Vergil"
    return cleaned or "Unknown"


def _resolve_model_path(local_path: str, gcs_uri: str, logger: logging.Logger) -> str:
    """Return local_path if present, otherwise download from gcs_uri into /tmp."""
    if os.path.exists(local_path):
        return local_path

    if not gcs_uri or not gcs_uri.startswith("gs://"):
        raise FileNotFoundError(
            f"Stylometry model not found at {local_path} and no valid MODEL_GCS_URI configured."
        )

    from google.cloud import storage

    bucket_and_blob = gcs_uri[len("gs://") :]
    bucket_name, _, blob_name = bucket_and_blob.partition("/")
    cache_path = os.path.join("/tmp", os.path.basename(blob_name) or "stylometry_bundle.joblib")
    if os.path.exists(cache_path):
        logger.info("Using cached stylometry bundle at %s", cache_path)
        return cache_path

    logger.info("Downloading stylometry bundle from %s to %s...", gcs_uri, cache_path)
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    bucket.blob(blob_name).download_to_filename(cache_path)
    logger.info("Downloaded stylometry bundle successfully.")
    return cache_path


def identify_author_gemini(
    text_input: str,
    client: Any,
    model_endpoint: str,
    is_tuned_endpoint: bool,
    known_authors: list[str],
) -> Dict[str, Any]:
    """Identify the Latin author using Vertex AI Gemini with deterministic decoding."""
    if client is None or genai_types is None:
        return {
            "predicted_author": "Unavailable (Gemini client not initialized)",
            "confidence": None,
            "model": model_endpoint,
        }

    try:
        safety_settings = [
            genai_types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
            genai_types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE"),
            genai_types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
            genai_types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
        ]

        if is_tuned_endpoint:
            # Match exact raw-text training format of AI_Latin_Training2_gemini_tuning.jsonl
            config = genai_types.GenerateContentConfig(
                temperature=0.0,
                max_output_tokens=32,
                safety_settings=safety_settings,
            )
            response = client.models.generate_content(
                model=model_endpoint,
                contents=text_input.strip(),
                config=config,
            )
            raw_text = (response.text or "").strip()
            return {
                "predicted_author": _canonicalize_author(raw_text),
                "confidence": None,
                "model": model_endpoint,
                "mode": "sft",
            }

        # Base Gemini model: structured JSON output constrained to canonical author names + Unknown
        allowed_labels = list(known_authors) + ["Unknown"]
        schema = {
            "type": "OBJECT",
            "properties": {
                "predicted_author": {"type": "STRING", "enum": allowed_labels},
                "confidence": {"type": "NUMBER"},
                "reasoning": {"type": "STRING"},
            },
            "required": ["predicted_author", "confidence", "reasoning"],
        }
        system_instruction = (
            "You are an expert in classical Latin philology and stylometry. "
            "Identify the most likely author of the provided Latin passage from: "
            f"{', '.join(known_authors)}, or 'Unknown' if it is clearly by none of them. "
            "Always spell 'Vergil' with an 'e'. Provide a confidence between 0.0 and 1.0 "
            "and a brief one-sentence stylistic rationale."
        )
        config_kwargs: Dict[str, Any] = {
            "system_instruction": system_instruction,
            "temperature": 0.0,
            "max_output_tokens": 512,
            "response_mime_type": "application/json",
            "response_schema": schema,
            "safety_settings": safety_settings,
        }
        if hasattr(genai_types, "ThinkingConfig"):
            config_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_budget=0)
        config = genai_types.GenerateContentConfig(**config_kwargs)
        response = client.models.generate_content(
            model=model_endpoint,
            contents=f'Latin passage:\n"{text_input.strip()}"',
            config=config,
        )
        payload = json.loads((response.text or "{}").strip())
        author = _canonicalize_author(payload.get("predicted_author", "Unknown"))
        conf = payload.get("confidence")
        return {
            "predicted_author": author,
            "confidence": round(float(conf), 4) if isinstance(conf, (int, float)) else None,
            "reasoning": str(payload.get("reasoning", "")).strip(),
            "model": model_endpoint,
            "mode": "structured_base",
        }

    except Exception as exc:
        logging.error("Gemini inference error (%s): %s", model_endpoint, exc, exc_info=True)
        return {
            "predicted_author": f"Error: Could not process request via Gemini API. {exc}",
            "confidence": None,
            "model": model_endpoint,
        }


def create_app(
    config_class: Any = Config,
    stylometry_bundle: Optional[StylometryBundle] = None,
    gemini_client: Any = None,
    init_gemini: bool = True,
) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    gunicorn_logger = logging.getLogger("gunicorn.error")
    if gunicorn_logger.handlers:
        app.logger.handlers = gunicorn_logger.handlers
        app.logger.setLevel(gunicorn_logger.level)

    # Load local stylometry bundle once at startup
    if stylometry_bundle is not None:
        bundle = stylometry_bundle
    else:
        resolved_path = _resolve_model_path(
            app.config["MODEL_PATH"], app.config.get("MODEL_GCS_URI", ""), app.logger
        )
        app.logger.info("Loading StylometryBundle from %s...", resolved_path)
        bundle = StylometryBundle.load(resolved_path)
        app.logger.info("StylometryBundle loaded (%d authors).", len(bundle.authors))

    # Initialize singleton Vertex AI GenAI client once at startup
    client = gemini_client
    if client is None and init_gemini and GenAIClient is not None:
        try:
            client = GenAIClient(
                vertexai=True,
                project=app.config["GCP_PROJECT"],
                location=app.config["GCP_LOCATION"],
            )
            app.logger.info(
                "Vertex AI GenAI client initialized (model=%s, tuned=%s).",
                app.config["GEMINI_MODEL_ENDPOINT"],
                app.config["GEMINI_IS_TUNED_ENDPOINT"],
            )
        except Exception as exc:
            app.logger.warning("Vertex AI GenAI client unavailable at startup: %s", exc)
            client = None

    app.extensions["stylometry"] = bundle
    app.extensions["gemini_client"] = client

    def _extract_text():
        data = request.get_json(silent=True)
        if not data or "text" not in data:
            return None, (jsonify({"error": "Invalid input. JSON with a 'text' key is required."}), 400)
        input_text = data.get("text", "")
        if not isinstance(input_text, str) or not input_text.strip():
            return None, (jsonify({"error": "Input text must be a non-empty string."}), 400)
        return input_text, None

    @app.route("/")
    def index():
        return send_from_directory(os.path.dirname(os.path.abspath(__file__)), "index.html")

    @app.route("/health", methods=["GET"])
    def health():
        model = app.extensions.get("stylometry")
        if model is None:
            return jsonify({"status": "error", "model_loaded": False}), 503
        return jsonify(
            {
                "status": "ok",
                "model_loaded": True,
                "model_version": model.metadata.get("model_version", "stylometry-v3"),
                "authors": model.authors,
                "gemini_model": app.config["GEMINI_MODEL_ENDPOINT"],
                "gemini_is_tuned": app.config["GEMINI_IS_TUNED_ENDPOINT"],
                "gemini_client_ready": app.extensions.get("gemini_client") is not None,
            }
        )

    @app.route("/stylometry_predict", methods=["POST"])
    def stylometry_predict():
        input_text, err = _extract_text()
        if err is not None:
            return err
        result = app.extensions["stylometry"].predict(input_text)
        return jsonify({"input_text": input_text, "stylometry_prediction": result})

    @app.route("/gemini_predict", methods=["POST"])
    def gemini_predict():
        input_text, err = _extract_text()
        if err is not None:
            return err
        result = identify_author_gemini(
            text_input=input_text,
            client=app.extensions.get("gemini_client"),
            model_endpoint=app.config["GEMINI_MODEL_ENDPOINT"],
            is_tuned_endpoint=app.config["GEMINI_IS_TUNED_ENDPOINT"],
            known_authors=app.config["KNOWN_AUTHORS"],
        )
        return jsonify(result)

    @app.route("/predict", methods=["POST"])
    def predict():
        input_text, err = _extract_text()
        if err is not None:
            return err

        try:
            stylo_result = app.extensions["stylometry"].predict(input_text)
        except Exception as exc:
            app.logger.error("Stylometry prediction error: %s", exc, exc_info=True)
            stylo_result = {
                "predicted_author": "Error during stylometry prediction",
                "closest_known_author": "Unknown",
                "confidence": 0.0,
                "is_likely_unknown": True,
                "cluster_id": -1,
                "author_probabilities": {},
                "author_similarities": {},
            }

        gemini_result = identify_author_gemini(
            text_input=input_text,
            client=app.extensions.get("gemini_client"),
            model_endpoint=app.config["GEMINI_MODEL_ENDPOINT"],
            is_tuned_endpoint=app.config["GEMINI_IS_TUNED_ENDPOINT"],
            known_authors=app.config["KNOWN_AUTHORS"],
        )

        # Keep `cluster_prediction` key for backwards compatibility with any existing clients
        return jsonify(
            {
                "input_text": input_text,
                "stylometry_prediction": stylo_result,
                "cluster_prediction": stylo_result,
                "gemini_prediction": gemini_result,
            }
        )

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

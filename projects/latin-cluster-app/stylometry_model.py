"""Stylometric Latin Author Attribution model (Supervised + Geometric Similarity).

Combines two complementary views of each passage:
1. Surface view (`normalize_latin`): word (1-2)-grams + character `char_wb` (3-5)-grams
2. Proper-noun-masked view (`normalize_latin_masked`): forces syntactic/metrical style

Each view runs:
- Class-balanced `LinearSVC` for high-accuracy closed-set attribution and
  margin-based open-set ("Unknown author") detection, with temperature-scaled
  softmax probabilities aligned with the margin winner.
- L2-normalized TF-IDF author centroids for interpretable cosine similarity scores
  to every known author (without K-Means's Euclidean centroid-norm sink bias).
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
from sklearn.preprocessing import normalize

from preprocess import chunk_text, normalize_latin, normalize_latin_masked


def _softmax(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    scaled = logits / max(temperature, 1e-4)
    shifted = scaled - np.max(scaled, axis=-1, keepdims=True)
    exp = np.exp(shifted)
    return exp / np.sum(exp, axis=-1, keepdims=True)


class StylometryBundle:
    """Compact, serializable inference bundle for Latin author attribution."""

    def __init__(
        self,
        authors: List[str],
        surface_vectorizer: Any,
        surface_svc: Any,
        surface_centroids: np.ndarray,
        masked_vectorizer: Any,
        masked_svc: Any,
        masked_centroids: np.ndarray,
        surface_weight: float = 0.5,
        temperature: float = 0.35,
        unknown_margin_threshold: float = -0.15,
        unknown_prob_threshold: float = 0.42,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.authors = list(authors)
        self.surface_vectorizer = surface_vectorizer
        self.surface_svc = surface_svc
        self.surface_centroids = normalize(np.asarray(surface_centroids, dtype=np.float32), norm="l2")
        self.masked_vectorizer = masked_vectorizer
        self.masked_svc = masked_svc
        self.masked_centroids = normalize(np.asarray(masked_centroids, dtype=np.float32), norm="l2")
        self.surface_weight = float(surface_weight)
        self.temperature = float(temperature)
        self.unknown_margin_threshold = float(unknown_margin_threshold)
        self.unknown_prob_threshold = float(unknown_prob_threshold)
        self.metadata = metadata or {}

    def _align_matrix(self, mat: np.ndarray, classes: List[str]) -> np.ndarray:
        mat = np.atleast_2d(mat)
        if classes == self.authors:
            return mat
        idx_map = [classes.index(a) for a in self.authors]
        return mat[:, idx_map]

    def predict_batch(self, texts: List[str]) -> List[Dict[str, Any]]:
        """Vectorized batch prediction for single-window texts (fast evaluation)."""
        surf_texts = [normalize_latin(t) for t in texts]
        mask_texts = [normalize_latin_masked(t) for t in texts]

        X_surf = self.surface_vectorizer.transform(surf_texts)
        X_mask = self.masked_vectorizer.transform(mask_texts)

        w_s = self.surface_weight
        w_m = 1.0 - w_s
        marg_surf = self._align_matrix(self.surface_svc.decision_function(X_surf), list(self.surface_svc.classes_))
        marg_mask = self._align_matrix(self.masked_svc.decision_function(X_mask), list(self.masked_svc.classes_))
        margins = w_s * marg_surf + w_m * marg_mask
        probs = _softmax(margins, self.temperature)

        sim_surf = np.asarray(normalize(X_surf, norm="l2") @ self.surface_centroids.T)
        sim_mask = np.asarray(normalize(X_mask, norm="l2") @ self.masked_centroids.T)
        sims = w_s * sim_surf + w_m * sim_mask

        results: List[Dict[str, Any]] = []
        for idx, s_txt in enumerate(surf_texts):
            if not s_txt:
                results.append(self._empty_result("Text was empty after Latin normalization."))
                continue
            results.append(self._format_result(probs[idx], margins[idx], sims[idx], chunks_analyzed=1))
        return results

    def _format_result(
        self,
        avg_probs: np.ndarray,
        avg_margins: np.ndarray,
        avg_sims: np.ndarray,
        chunks_analyzed: int,
    ) -> Dict[str, Any]:
        best_idx = int(np.argmax(avg_margins))
        closest_author = self.authors[best_idx]
        confidence = float(avg_probs[best_idx])
        max_margin = float(avg_margins[best_idx])

        is_likely_unknown = bool(
            max_margin < self.unknown_margin_threshold or confidence < self.unknown_prob_threshold
        )

        prob_map = {
            author: round(float(avg_probs[i]), 4)
            for i, author in sorted(enumerate(self.authors), key=lambda kv: avg_probs[kv[0]], reverse=True)
        }
        sim_map = {
            author: round(float(avg_sims[i]), 4)
            for i, author in sorted(enumerate(self.authors), key=lambda kv: avg_sims[kv[0]], reverse=True)
        }

        return {
            "predicted_author": closest_author,
            "closest_known_author": closest_author,
            "confidence": round(confidence, 4),
            "is_likely_unknown": is_likely_unknown,
            "max_margin": round(max_margin, 4),
            "author_probabilities": prob_map,
            "author_similarities": sim_map,
            "chunks_analyzed": chunks_analyzed,
            "cluster_id": best_idx,
        }

    def _empty_result(self, detail: str) -> Dict[str, Any]:
        return {
            "predicted_author": "Unknown",
            "closest_known_author": "Unknown",
            "confidence": 0.0,
            "is_likely_unknown": True,
            "max_margin": -1.0,
            "author_probabilities": {},
            "author_similarities": {},
            "chunks_analyzed": 0,
            "cluster_id": -1,
            "detail": detail,
        }

    def predict(self, text: str) -> Dict[str, Any]:
        """Predict author, calibrated probabilities, cosine similarities, and open-set flag."""
        chunks = chunk_text(text, window_words=50, stride_words=25)
        if not chunks:
            return self._empty_result("Empty input text.")

        surf_texts = [normalize_latin(c) for c in chunks]
        mask_texts = [normalize_latin_masked(c) for c in chunks]
        if not any(surf_texts):
            return self._empty_result("Text was empty after Latin normalization.")

        X_surf = self.surface_vectorizer.transform(surf_texts)
        X_mask = self.masked_vectorizer.transform(mask_texts)

        w_s = self.surface_weight
        w_m = 1.0 - w_s
        marg_surf = self._align_matrix(self.surface_svc.decision_function(X_surf), list(self.surface_svc.classes_))
        marg_mask = self._align_matrix(self.masked_svc.decision_function(X_mask), list(self.masked_svc.classes_))
        avg_margins = (w_s * marg_surf + w_m * marg_mask).mean(axis=0)
        avg_probs = _softmax(avg_margins, self.temperature)

        sim_surf = np.asarray(normalize(X_surf, norm="l2") @ self.surface_centroids.T)
        sim_mask = np.asarray(normalize(X_mask, norm="l2") @ self.masked_centroids.T)
        avg_sims = (w_s * sim_surf + w_m * sim_mask).mean(axis=0)

        return self._format_result(avg_probs, avg_margins, avg_sims, chunks_analyzed=len(chunks))

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        joblib.dump(self, path, compress=3)

    @staticmethod
    def load(path: str) -> "StylometryBundle":
        bundle = joblib.load(path)
        if not isinstance(bundle, StylometryBundle):
            raise TypeError(f"Expected StylometryBundle at {path}, got {type(bundle)}")
        return bundle

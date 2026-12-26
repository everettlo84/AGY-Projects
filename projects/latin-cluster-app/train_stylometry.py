"""Train and evaluate the upgraded Latin stylometry attribution bundle.

Usage:
    python train_stylometry.py \
      --train /path/to/AI_Latin_Training2.jsonl \
      --test /path/to/AI_Latin_Testing2.jsonl \
      --eval /path/to/AI_Latin_Eval_Data_gemini_tuning.jsonl \
      --output models/stylometry_bundle.joblib
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from typing import List, Tuple

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score, log_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import FeatureUnion
from sklearn.preprocessing import normalize
from sklearn.svm import LinearSVC

from preprocess import normalize_latin, normalize_latin_masked
from stylometry_model import StylometryBundle, _softmax


def load_jsonl_pairs(path: str) -> Tuple[List[str], List[str]]:
    texts: List[str] = []
    labels: List[str] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if "contents" in row:
                text = row["contents"][0]["parts"][0]["text"].strip()
                label = row["contents"][1]["parts"][0]["text"].strip()
            elif "input" in row and "output" in row:
                text = row["input"].strip()
                label = row["output"].strip()
            else:
                raise ValueError(f"Unrecognized JSONL schema in {path}: {list(row.keys())}")
            texts.append(text)
            labels.append(label)
    return texts, labels


def build_vectorizer() -> FeatureUnion:
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    min_df=2,
                    max_df=0.95,
                    sublinear_tf=True,
                    max_features=40000,
                    dtype=np.float32,
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=3,
                    max_df=0.95,
                    sublinear_tf=True,
                    max_features=60000,
                    dtype=np.float32,
                ),
            ),
        ]
    )


def fit_view(texts: List[str], labels: List[str], authors: List[str], c_val: float = 0.5):
    vec = build_vectorizer()
    X = vec.fit_transform(texts)
    svc = LinearSVC(C=c_val, class_weight="balanced", random_state=42)
    svc.fit(X, labels)
    # Cast weights to float32 to keep bundle compact (<15 MiB)
    svc.coef_ = svc.coef_.astype(np.float32)
    svc.intercept_ = svc.intercept_.astype(np.float32)

    y_arr = np.array(labels)
    X_norm = normalize(X, norm="l2")
    centroids = normalize(
        np.vstack([np.asarray(X_norm[y_arr == a].mean(axis=0)).ravel() for a in authors]).astype(np.float32),
        norm="l2",
    )
    return vec, svc, centroids, X


def fit_temperature(X_surf, X_mask, y_tr: List[str], authors: List[str], surface_weight: float) -> float:
    """Fit a single temperature scalar on 3-fold OOF LinearSVC margins (no extra weights stored)."""
    y_idx = np.array([authors.index(y) for y in y_tr])
    oof_margins = np.zeros((len(y_tr), len(authors)), dtype=np.float64)
    skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
    w_s = surface_weight
    w_m = 1.0 - w_s

    for tr_i, va_i in skf.split(X_surf, y_idx):
        y_sub = [y_tr[i] for i in tr_i]
        m_s = LinearSVC(C=0.5, class_weight="balanced", random_state=42).fit(X_surf[tr_i], y_sub)
        m_m = LinearSVC(C=0.5, class_weight="balanced", random_state=42).fit(X_mask[tr_i], y_sub)
        oof_margins[va_i] = w_s * m_s.decision_function(X_surf[va_i]) + w_m * m_m.decision_function(X_mask[va_i])

    def nll(temp: float) -> float:
        probs = _softmax(oof_margins, temp)
        return float(log_loss(y_idx, probs, labels=list(range(len(authors)))))

    res = minimize_scalar(nll, bounds=(0.35, 2.0), method="bounded")
    return float(res.x)


def evaluate_bundle(bundle: StylometryBundle, name: str, texts: List[str], labels: List[str]) -> dict:
    results = bundle.predict_batch(texts)
    preds = [r["closest_known_author"] for r in results]
    margins = [r["max_margin"] for r in results]

    acc = accuracy_score(labels, preds)
    present_labels = sorted(set(labels))
    macro_f1 = f1_score(labels, preds, labels=present_labels, average="macro")
    print(f"\n=== Evaluation: {name} (n={len(labels)}) ===")
    print(f"Accuracy: {acc:.4f} | Macro-F1 ({len(present_labels)} authors): {macro_f1:.4f}")
    print(
        f"Max margin p5/p50/p95: {np.percentile(margins, 5):.3f} / "
        f"{np.percentile(margins, 50):.3f} / {np.percentile(margins, 95):.3f}"
    )
    print(classification_report(labels, preds, labels=present_labels, digits=3, zero_division=0))
    return {"accuracy": round(float(acc), 4), "macro_f1": round(float(macro_f1), 4), "n": len(labels)}


def evaluate_open_set_auroc(
    X_tr_raw: List[str],
    y_tr: List[str],
    X_ev_raw: List[str],
    y_ev: List[str],
    surface_weight: float = 0.5,
    held_out_authors: Tuple[str, ...] = ("Vergil", "Tacitus", "Caesar"),
) -> dict:
    print("\n=== Open-Set 'Unknown Author' Detection (Leave-One-Author-Out AUROC on Eval) ===")
    scores = {}
    X_ev_s = [normalize_latin(t) for t in X_ev_raw]
    X_ev_m = [normalize_latin_masked(t) for t in X_ev_raw]
    w_s = surface_weight
    w_m = 1.0 - w_s

    for held_out in held_out_authors:
        keep = [i for i, y in enumerate(y_tr) if y != held_out]
        y_sub = [y_tr[i] for i in keep]
        X_sub_s = [normalize_latin(X_tr_raw[i]) for i in keep]
        X_sub_m = [normalize_latin_masked(X_tr_raw[i]) for i in keep]

        vec_s = build_vectorizer()
        Xs_tr = vec_s.fit_transform(X_sub_s)
        svc_s = LinearSVC(C=0.5, class_weight="balanced", random_state=42).fit(Xs_tr, y_sub)

        vec_m = build_vectorizer()
        Xm_tr = vec_m.fit_transform(X_sub_m)
        svc_m = LinearSVC(C=0.5, class_weight="balanced", random_state=42).fit(Xm_tr, y_sub)

        m_s = svc_s.decision_function(vec_s.transform(X_ev_s))
        m_m = svc_m.decision_function(vec_m.transform(X_ev_m))
        blend_margin = w_s * m_s + w_m * m_m

        is_unknown = np.array([1 if y == held_out else 0 for y in y_ev])
        auroc = float(roc_auc_score(is_unknown, -blend_margin.max(axis=1)))
        scores[held_out] = round(auroc, 4)
        print(f"  Held-out {held_out:8s} -> Blend LinearSVC Margin AUROC: {auroc:.4f}")
    return scores


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Latin author attribution stylometry model.")
    parser.add_argument("--train", required=True, help="Path to AI_Latin_Training2.jsonl")
    parser.add_argument("--test", help="Path to AI_Latin_Testing2.jsonl")
    parser.add_argument("--eval", help="Path to AI_Latin_Eval_Data_gemini_tuning.jsonl")
    parser.add_argument("--output", default="models/stylometry_bundle.joblib", help="Output joblib path")
    parser.add_argument("--surface-weight", type=float, default=0.5, help="Weight on unmasked surface view")
    parser.add_argument("--skip-open-set", action="store_true", help="Skip leave-one-author-out AUROC check")
    args = parser.parse_args()

    X_tr_raw, y_tr = load_jsonl_pairs(args.train)
    authors = sorted(set(y_tr))
    print(f"Loaded {len(X_tr_raw)} training passages across {len(authors)} authors: {authors}")

    X_tr_surf = [normalize_latin(t) for t in X_tr_raw]
    X_tr_mask = [normalize_latin_masked(t) for t in X_tr_raw]

    print("Fitting surface stylometry view (Word 1-2 + Char 3-5, LinearSVC + Cosine Centroids)...")
    surf_vec, surf_svc, surf_cents, X_surf = fit_view(X_tr_surf, y_tr, authors)

    print("Fitting proper-noun-masked stylometry view...")
    mask_vec, mask_svc, mask_cents, X_mask = fit_view(X_tr_mask, y_tr, authors)

    print("Calibrating softmax temperature on 3-fold OOF margins...")
    temperature = fit_temperature(X_surf, X_mask, y_tr, authors, args.surface_weight)
    print(f"Fitted temperature: {temperature:.4f}")

    metrics = {}
    bundle = StylometryBundle(
        authors=authors,
        surface_vectorizer=surf_vec,
        surface_svc=surf_svc,
        surface_centroids=surf_cents,
        masked_vectorizer=mask_vec,
        masked_svc=mask_svc,
        masked_centroids=mask_cents,
        surface_weight=args.surface_weight,
        temperature=temperature,
        unknown_margin_threshold=0.25,
        unknown_prob_threshold=0.50,
        metadata={
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "train_examples": len(X_tr_raw),
            "authors": authors,
            "model_version": "stylometry-v3-blend",
            "temperature": round(temperature, 4),
        },
    )

    if args.test:
        X_te_raw, y_te = load_jsonl_pairs(args.test)
        metrics["test"] = evaluate_bundle(bundle, "Testing2 (Same-Work)", X_te_raw, y_te)

    if args.eval:
        X_ev_raw, y_ev = load_jsonl_pairs(args.eval)
        metrics["eval_unseen"] = evaluate_bundle(bundle, "Eval (Unseen-Work)", X_ev_raw, y_ev)
        if not args.skip_open_set:
            metrics["open_set_auroc"] = evaluate_open_set_auroc(
                X_tr_raw, y_tr, X_ev_raw, y_ev, surface_weight=args.surface_weight
            )

    bundle.metadata["metrics"] = metrics
    bundle.save(args.output)
    size_mb = os.path.getsize(args.output) / (1024 * 1024)
    print(f"\nSaved StylometryBundle to {args.output} ({size_mb:.2f} MiB)")


if __name__ == "__main__":
    main()

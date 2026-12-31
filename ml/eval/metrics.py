"""Evaluation metrics and bootstrap confidence intervals."""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, roc_auc_score


def precision_at_recall(y_true: NDArray[np.int64], y_prob: NDArray[np.float64], target_recall: float) -> float:
    """Return the maximum precision achieved at or above `target_recall`."""
    if y_true.sum() == 0:
        return 0.0
    precision, recall, _ = precision_recall_curve(y_true, y_prob)
    mask = recall >= target_recall
    if not np.any(mask):
        return 0.0
    return float(np.max(precision[mask]))


def precision_at_k(y_true: NDArray[np.int64], y_prob: NDArray[np.float64], k: int) -> float:
    """Return precision among the top-k highest-scoring samples."""
    if len(y_true) == 0 or k <= 0:
        return 0.0
    k_eff = min(k, len(y_true))
    top_idx = np.argsort(y_prob)[::-1][:k_eff]
    return float(y_true[top_idx].mean())


def find_best_f1_threshold(y_true: NDArray[np.int64], y_prob: NDArray[np.float64]) -> tuple[float, float]:
    """Find the probability threshold on validation data maximizing F1 score."""
    if y_true.sum() == 0:
        return 0.5, 0.0
    precision, recall, thresholds = precision_recall_curve(y_true, y_prob)
    if len(thresholds) == 0:
        return 0.5, 0.0
    denom = precision[:-1] + recall[:-1]
    f1s = np.divide(
        2 * precision[:-1] * recall[:-1],
        denom,
        out=np.zeros_like(denom, dtype=np.float64),
        where=denom > 0,
    )
    best_idx = int(np.argmax(f1s))
    return float(thresholds[best_idx]), float(f1s[best_idx])


def compute_classification_metrics(
    y_true: NDArray[np.int64],
    y_prob: NDArray[np.float64],
    threshold: float = 0.5,
) -> dict[str, float]:
    """Compute all binary classification metrics for RingRadar."""
    y_true = np.asarray(y_true, dtype=np.int64)
    y_prob = np.asarray(y_prob, dtype=np.float64)

    has_both_classes = len(np.unique(y_true)) > 1
    auc_roc = float(roc_auc_score(y_true, y_prob)) if has_both_classes else 0.5
    pr_auc = float(average_precision_score(y_true, y_prob)) if y_true.sum() > 0 else 0.0

    y_pred = (y_prob >= threshold).astype(np.int64)
    f1 = float(f1_score(y_true, y_pred, zero_division=0))

    return {
        "auc_roc": auc_roc,
        "pr_auc": pr_auc,
        "p_at_r05": precision_at_recall(y_true, y_prob, 0.05),
        "p_at_r10": precision_at_recall(y_true, y_prob, 0.10),
        "p_at_r20": precision_at_recall(y_true, y_prob, 0.20),
        "p_at_k50": precision_at_k(y_true, y_prob, 50),
        "p_at_k100": precision_at_k(y_true, y_prob, 100),
        "f1": f1,
        "threshold": float(threshold),
        "positive_rate": float(y_true.mean()) if len(y_true) > 0 else 0.0,
        "num_samples": float(len(y_true)),
        "num_positives": float(y_true.sum()),
    }


def bootstrap_ci(
    y_true: NDArray[np.int64],
    y_prob: NDArray[np.float64],
    threshold: float = 0.5,
    n_resamples: int = 1000,
    seed: int = 42,
) -> dict[str, dict[str, float]]:
    """Compute 95% bootstrap confidence intervals using a single sort per resample."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    keys = ["auc_roc", "pr_auc", "p_at_r10", "f1"]
    samples: dict[str, list[float]] = {k: [] for k in keys}
    ranks = np.arange(1, n + 1, dtype=np.float64)

    for _ in range(n_resamples):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        total_pos = int(yt.sum())
        if total_pos == 0 or total_pos == n:
            continue
        yp = y_prob[idx]

        order = np.argsort(yp, kind="mergesort")[::-1]
        yt_s = yt[order]
        tp = np.cumsum(yt_s, dtype=np.float64)
        fp = ranks - tp
        total_neg = float(n - total_pos)

        tpr = tp / float(total_pos)
        fpr = fp / total_neg
        auc_roc = float(np.trapezoid(np.concatenate(([0.0], tpr)), np.concatenate(([0.0], fpr))))

        prec = tp / ranks
        pr_auc = float(prec[yt_s == 1].sum() / float(total_pos))
        r10_mask = tpr >= 0.10
        p_at_r10 = float(np.max(prec[r10_mask])) if np.any(r10_mask) else 0.0

        y_pred = yp >= threshold
        tp_t = float(np.sum(y_pred & (yt == 1)))
        fp_t = float(np.sum(y_pred & (yt == 0)))
        fn_t = float(total_pos) - tp_t
        denom_f1 = 2.0 * tp_t + fp_t + fn_t
        f1 = (2.0 * tp_t / denom_f1) if denom_f1 > 0.0 else 0.0

        samples["auc_roc"].append(auc_roc)
        samples["pr_auc"].append(pr_auc)
        samples["p_at_r10"].append(p_at_r10)
        samples["f1"].append(f1)

    out: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = samples[k]
        if vals:
            out[k] = {
                "mean": float(np.mean(vals)),
                "ci_low": float(np.percentile(vals, 2.5)),
                "ci_high": float(np.percentile(vals, 97.5)),
            }
        else:
            out[k] = {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    return out


def metrics_summary_table(metrics_list: list[dict[str, Any]], keys: list[str]) -> dict[str, dict[str, float]]:
    """Aggregate mean and std across multiple seed runs."""
    agg: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = [float(m[k]) for m in metrics_list if k in m]
        agg[k] = {
            "mean": float(np.mean(vals)) if vals else 0.0,
            "std": float(np.std(vals)) if vals else 0.0,
        }
    return agg

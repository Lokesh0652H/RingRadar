"""Privacy leakage attacks on DP-protected Boundary Embedding Exchange (BEE)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import r2_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor

from ml.config import ROOT_DIR, load_config
from ml.logging_setup import setup_logging
from ml.models.gnn import RingRadarGNN
from ml.privacy.dp import calibrate_noise_multiplier, clip_and_noise_embeddings
from ml.seed import set_seed


def run_leakage_attacks_for_run(
    run_id: str,
    epsilon: float | None,
    seed: int = 42,
    max_samples: int = 4000,
) -> dict[str, Any]:
    """Run embedding inversion, attribute inference, and membership inference on a saved run."""
    set_seed(seed)
    cfg = load_config()
    run_dir = ROOT_DIR / "artifacts" / "runs" / run_id
    model_path = run_dir / "global_model.pt"
    if not model_path.exists():
        raise FileNotFoundError(f"Model checkpoint not found: {model_path}")

    state_dict = torch.load(model_path, map_location="cpu", weights_only=True)
    processed_dir = ROOT_DIR / cfg.dataset.processed_dir
    summary = json.loads((processed_dir / "partition_summary.json").read_text(encoding="utf-8"))
    bank_ids = sorted(summary["banks"].keys())

    # Collect boundary embeddings, raw features, and train/test membership from banks
    z_list: list[np.ndarray[Any, np.dtype[np.float32]]] = []
    x_list: list[np.ndarray[Any, np.dtype[np.float32]]] = []
    train_scores: list[np.ndarray[Any, np.dtype[np.float32]]] = []
    test_scores: list[np.ndarray[Any, np.dtype[np.float32]]] = []

    noise_mult = calibrate_noise_multiplier(epsilon, delta=cfg.training.delta, steps=10)
    gen = torch.Generator().manual_seed(seed)

    for bid in bank_ids:
        tr = torch.load(processed_dir / bid / "train.pt", map_location="cpu", weights_only=False)
        te = torch.load(processed_dir / bid / "test.pt", map_location="cpu", weights_only=False)
        model = RingRadarGNN(
            in_dim=int(te.x.size(1)),
            hidden_dim=cfg.training.hidden_dim,
            embed_dim=cfg.training.embed_dim,
            model_type=cfg.training.model_type,
        )
        model.load_state_dict(state_dict)
        model.eval()

        with torch.no_grad():
            h1 = model.encode_layer1(te.x, te.edge_index)
            b_mask = te.is_boundary
            z_b = model.project_boundary(h1[b_mask])
            z_dp = clip_and_noise_embeddings(
                z_b, clip_norm=cfg.training.clip_norm, noise_multiplier=noise_mult, generator=gen
            )
            z_list.append(z_dp.numpy().astype(np.float32))
            x_list.append(te.x[b_mask].numpy().astype(np.float32))

            p_tr = torch.sigmoid(model(tr.x, tr.edge_index)[tr.mask]).numpy().astype(np.float32)
            p_te = torch.sigmoid(model(te.x, te.edge_index)[te.mask]).numpy().astype(np.float32)
            # Confidence margin around 0.5 or predicted probability
            train_scores.append(p_tr)
            test_scores.append(p_te)

    z_all = np.concatenate(z_list, axis=0)
    x_all = np.concatenate(x_list, axis=0)

    rng = np.random.default_rng(seed)
    if len(z_all) > max_samples:
        idx = rng.choice(len(z_all), size=max_samples, replace=False)
        z_all = z_all[idx]
        x_all = x_all[idx]

    z_tr, z_te, x_tr, x_te = train_test_split(z_all, x_all, test_size=0.3, random_state=seed)

    # 1. Embedding inversion: MLP regressor reconstructing raw standardized features
    inv_model = MLPRegressor(hidden_layer_sizes=(64, 64), max_iter=80, random_state=seed)
    inv_model.fit(z_tr, x_tr)
    x_pred = inv_model.predict(z_te)
    inversion_r2 = float(max(-1.0, r2_score(x_te, x_pred, multioutput="variance_weighted")))
    inversion_baseline_r2 = 0.0  # mean predictor

    # 2. Attribute inference: predict high vs low out_amount_mean (col index 6)
    attr_col = 6
    median_val = float(np.median(x_tr[:, attr_col]))
    attr_tr = (x_tr[:, attr_col] > median_val).astype(np.int64)
    attr_te = (x_te[:, attr_col] > median_val).astype(np.int64)
    clf = LogisticRegression(max_iter=300, random_state=seed)
    clf.fit(z_tr, attr_tr)
    attr_acc = float((clf.predict(z_te) == attr_te).mean())
    attr_baseline_acc = float(max(attr_te.mean(), 1.0 - attr_te.mean()))

    # 3. Membership inference: distinguish train-window nodes vs held-out test-window nodes
    p_train_all = np.concatenate(train_scores)
    p_test_all = np.concatenate(test_scores)
    n_mi = min(max_samples // 2, len(p_train_all), len(p_test_all))
    mi_tr_s = rng.choice(p_train_all, size=n_mi, replace=False)
    mi_te_s = rng.choice(p_test_all, size=n_mi, replace=False)
    mi_scores = np.concatenate([mi_tr_s, mi_te_s])
    mi_labels = np.concatenate([np.ones(n_mi, dtype=np.int64), np.zeros(n_mi, dtype=np.int64)])
    mi_auc = float(roc_auc_score(mi_labels, mi_scores))
    mi_baseline_auc = 0.5

    # Composite leakage score: normalized mean advantage over baselines in [0, 1]
    inv_adv = max(0.0, min(1.0, inversion_r2 - inversion_baseline_r2))
    attr_adv = max(0.0, min(1.0, (attr_acc - attr_baseline_acc) / max(1.0 - attr_baseline_acc, 1e-6)))
    mi_adv = max(0.0, min(1.0, abs(mi_auc - mi_baseline_auc) * 2.0))
    leakage_score = float((inv_adv + attr_adv + mi_adv) / 3.0)

    return {
        "run_id": run_id,
        "epsilon": "inf" if epsilon is None else float(epsilon),
        "num_boundary_samples": int(len(z_all)),
        "inversion_r2": inversion_r2,
        "inversion_baseline_r2": inversion_baseline_r2,
        "attribute_inference_acc": attr_acc,
        "attribute_baseline_acc": attr_baseline_acc,
        "membership_inference_auc": mi_auc,
        "membership_baseline_auc": mi_baseline_auc,
        "leakage_score": leakage_score,
    }


def run_all_privacy_attacks(out_path: Path | None = None) -> list[dict[str, Any]]:
    """Run leakage attacks across all epsilon settings and save artifacts/privacy/leakage_results.json."""
    log = setup_logging()
    targets: list[tuple[str, float | None]] = [
        ("bee_nodp_42", None),
        ("bee_eps8_42", 8.0),
        ("bee_eps4_42", 4.0),
        ("bee_eps2_42", 2.0),
        ("bee_eps1_42", 1.0),
    ]
    results: list[dict[str, Any]] = []
    for run_id, eps in targets:
        log.info("Running privacy leakage attacks for %s (eps=%s)...", run_id, eps)
        res = run_leakage_attacks_for_run(run_id, epsilon=eps, seed=42)
        results.append(res)
        log.info(
            "  [%s] inv_R2=%.4f | attr_acc=%.4f (base=%.4f) | mi_AUC=%.4f | leakage=%.4f",
            run_id,
            res["inversion_r2"],
            res["attribute_inference_acc"],
            res["attribute_baseline_acc"],
            res["membership_inference_auc"],
            res["leakage_score"],
        )

    resolved_out = out_path or (ROOT_DIR / "artifacts" / "privacy" / "leakage_results.json")
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    with resolved_out.open("w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)
    return results


if __name__ == "__main__":
    run_all_privacy_attacks()

"""Single-bank local baseline training and evaluation."""

from __future__ import annotations

import argparse
import copy
import json
from typing import Any

import numpy as np
import torch
from torch import nn
from torch_geometric.data import Data

from ml.config import ROOT_DIR, AppConfig, load_config
from ml.eval.metrics import (
    bootstrap_ci,
    compute_classification_metrics,
    find_best_f1_threshold,
)
from ml.logging_setup import setup_logging
from ml.models.gnn import RingRadarGNN
from ml.seed import set_seed


def train_single_bank(
    bank_id: str,
    train_data: Data,
    val_data: Data,
    test_data: Data,
    model_type: str = "graphsage",
    hidden_dim: int = 64,
    lr: float = 0.005,
    epochs: int = 30,
    patience: int = 10,
    seed: int = 42,
    shuffle_labels: bool = False,
) -> dict[str, Any]:
    """Train a local GNN on one bank's private graph with early stopping on val PR-AUC."""
    set_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    x_tr = train_data.x.to(device)
    ei_tr = train_data.edge_index.to(device)
    y_tr = train_data.y.clone().float().to(device)
    m_tr = train_data.mask.to(device)

    if shuffle_labels:
        perm = torch.randperm(y_tr.size(0), device=device)
        y_tr = y_tr[perm]

    x_va = val_data.x.to(device)
    ei_va = val_data.edge_index.to(device)
    y_va_np = val_data.y[val_data.mask].cpu().numpy().astype(np.int64)
    m_va = val_data.mask.to(device)

    x_te = test_data.x.to(device)
    ei_te = test_data.edge_index.to(device)
    y_te_np = test_data.y[test_data.mask].cpu().numpy().astype(np.int64)
    m_te = test_data.mask.to(device)

    num_pos = float(y_tr[m_tr].sum().item())
    num_neg = float(m_tr.sum().item()) - num_pos
    pos_weight_val = min(num_neg / max(num_pos, 1.0), 50.0)
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_weight_val], device=device))

    model = RingRadarGNN(
        in_dim=int(x_tr.size(1)),
        hidden_dim=hidden_dim,
        model_type=model_type,
    ).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)

    best_val_pr_auc = -1.0
    best_state = copy.deepcopy(model.state_dict())
    no_improve = 0
    history: list[dict[str, float]] = []

    for epoch in range(1, epochs + 1):
        model.train()
        optimizer.zero_grad()
        logits = model(x_tr, ei_tr)
        loss = criterion(logits[m_tr], y_tr[m_tr])
        loss.backward()
        optimizer.step()

        model.eval()
        with torch.no_grad():
            val_probs = torch.sigmoid(model(x_va, ei_va)[m_va]).cpu().numpy().astype(np.float64)
        val_m = compute_classification_metrics(y_va_np, val_probs)
        val_pr_auc = val_m["pr_auc"]

        history.append(
            {
                "epoch": float(epoch),
                "train_loss": float(loss.item()),
                "val_pr_auc": float(val_pr_auc),
                "val_auc_roc": float(val_m["auc_roc"]),
            }
        )

        if val_pr_auc > best_val_pr_auc:
            best_val_pr_auc = val_pr_auc
            best_state = copy.deepcopy(model.state_dict())
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                break

    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        val_probs_best = torch.sigmoid(model(x_va, ei_va)[m_va]).cpu().numpy().astype(np.float64)
        test_probs = torch.sigmoid(model(x_te, ei_te)[m_te]).cpu().numpy().astype(np.float64)

    val_thr, val_best_f1 = find_best_f1_threshold(y_va_np, val_probs_best)
    test_metrics = compute_classification_metrics(y_te_np, test_probs, threshold=val_thr)
    val_base_rate = float(y_va_np.mean()) if len(y_va_np) > 0 else 0.0

    return {
        "bank_id": bank_id,
        "best_val_pr_auc": float(best_val_pr_auc),
        "val_base_rate_pr_auc": val_base_rate,
        "beats_dummy_val_pr_auc": bool(best_val_pr_auc > val_base_rate),
        "val_tuned_threshold": float(val_thr),
        "val_best_f1": float(val_best_f1),
        "test_metrics": test_metrics,
        "history": history,
        "state_dict": {k: v.cpu() for k, v in best_state.items()},
        "y_test": y_te_np,
        "p_test": test_probs,
    }


def run_local_baseline(
    cfg: AppConfig,
    seed: int,
    epochs: int = 30,
    shuffle_labels: bool = False,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Train local baselines for all banks and save pooled + per-bank metrics."""
    log = setup_logging(cfg.log_level)
    processed_dir = ROOT_DIR / cfg.dataset.processed_dir
    summary_path = processed_dir / "partition_summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"Partition summary not found: {summary_path}. Run ml.data.prepare first.")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    bank_ids = sorted(summary["banks"].keys())

    resolved_run_id = run_id or (f"local_shuffled_{seed}" if shuffle_labels else f"local_{seed}")
    run_dir = ROOT_DIR / "artifacts" / "runs" / resolved_run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    per_bank: dict[str, Any] = {}
    all_y: list[np.ndarray[Any, np.dtype[np.int64]]] = []
    all_p: list[np.ndarray[Any, np.dtype[np.float64]]] = []

    for bank_id in bank_ids:
        bank_dir = processed_dir / bank_id
        train_data = torch.load(bank_dir / "train.pt", weights_only=False)
        val_data = torch.load(bank_dir / "val.pt", weights_only=False)
        test_data = torch.load(bank_dir / "test.pt", weights_only=False)

        log.info("[%s] Training local %s (seed=%d, shuffle=%s)...", bank_id, cfg.training.model_type, seed, shuffle_labels)
        res = train_single_bank(
            bank_id=bank_id,
            train_data=train_data,
            val_data=val_data,
            test_data=test_data,
            model_type=cfg.training.model_type,
            hidden_dim=cfg.training.hidden_dim,
            lr=cfg.training.lr,
            epochs=epochs,
            seed=seed,
            shuffle_labels=shuffle_labels,
        )
        torch.save(res["state_dict"], run_dir / f"{bank_id}_model.pt")
        all_y.append(res["y_test"])
        all_p.append(res["p_test"])

        per_bank[bank_id] = {
            "best_val_pr_auc": res["best_val_pr_auc"],
            "val_base_rate_pr_auc": res["val_base_rate_pr_auc"],
            "beats_dummy_val_pr_auc": res["beats_dummy_val_pr_auc"],
            "val_tuned_threshold": res["val_tuned_threshold"],
            "test_metrics": res["test_metrics"],
            "initial_loss": res["history"][0]["train_loss"] if res["history"] else 0.0,
            "final_loss": res["history"][-1]["train_loss"] if res["history"] else 0.0,
            "epochs_ran": len(res["history"]),
        }
        log.info(
            "[%s] loss: %.4f -> %.4f | val PR-AUC: %.4f (dummy: %.4f) | test AUC: %.4f, PR-AUC: %.4f",
            bank_id,
            per_bank[bank_id]["initial_loss"],
            per_bank[bank_id]["final_loss"],
            res["best_val_pr_auc"],
            res["val_base_rate_pr_auc"],
            res["test_metrics"]["auc_roc"],
            res["test_metrics"]["pr_auc"],
        )

    y_pooled = np.concatenate(all_y)
    p_pooled = np.concatenate(all_p)
    mean_thr = float(np.mean([per_bank[b]["val_tuned_threshold"] for b in bank_ids]))
    pooled_metrics = compute_classification_metrics(y_pooled, p_pooled, threshold=mean_thr)
    pooled_ci = bootstrap_ci(y_pooled, p_pooled, threshold=mean_thr, n_resamples=1000, seed=seed)

    np.savez_compressed(run_dir / "test_predictions.npz", y_true=y_pooled, y_prob=p_pooled)

    out = {
        "run_id": resolved_run_id,
        "mode": "local_shuffled" if shuffle_labels else "local",
        "seed": seed,
        "config": {
            "model_type": cfg.training.model_type,
            "hidden_dim": cfg.training.hidden_dim,
            "lr": cfg.training.lr,
            "epochs": epochs,
            "shuffle_labels": shuffle_labels,
        },
        "pooled_test_metrics": pooled_metrics,
        "pooled_bootstrap_ci": pooled_ci,
        "per_bank": per_bank,
    }
    with (run_dir / "metrics.json").open("w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)

    log.info(
        "[POOLED %s] AUC-ROC: %.4f | PR-AUC: %.4f | P@R10: %.4f | F1: %.4f",
        resolved_run_id,
        pooled_metrics["auc_roc"],
        pooled_metrics["pr_auc"],
        pooled_metrics["p_at_r10"],
        pooled_metrics["f1"],
    )
    return out


def main() -> int:
    """CLI entrypoint for single-bank local baseline."""
    parser = argparse.ArgumentParser(description="Train RingRadar single-bank local baseline.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--shuffle-labels", action="store_true")
    parser.add_argument("--run-id", type=str, default=None)
    args = parser.parse_args()

    cfg = load_config()
    run_local_baseline(
        cfg,
        seed=args.seed,
        epochs=args.epochs,
        shuffle_labels=args.shuffle_labels,
        run_id=args.run_id,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Benchmark aggregator, Oracle reference, figures, and docs/BENCHMARK.md generator."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import torch
from sklearn.metrics import precision_recall_curve, roc_curve
from torch import nn

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ml.config import ROOT_DIR, load_config
from ml.eval.metrics import (
    bootstrap_ci,
    compute_classification_metrics,
    find_best_f1_threshold,
)
from ml.logging_setup import setup_logging
from ml.models.gnn import RingRadarGNN
from ml.privacy.attacks import run_all_privacy_attacks
from ml.seed import set_seed


def validate_runs_compatibility(runs: list[dict[str, Any]], expected_seeds: tuple[int, ...] = (42, 43, 44)) -> None:
    """Refuse to benchmark if runs have mismatched seeds or incompatible configurations."""
    seeds_found = tuple(sorted(int(r["seed"]) for r in runs))
    if seeds_found != expected_seeds:
        raise ValueError(
            f"Run seed mismatch: expected {expected_seeds}, got {seeds_found} for {[r['run_id'] for r in runs]}"
        )
    model_types = {str(r.get("config", {}).get("model_type", "graphsage")) for r in runs}
    if len(model_types) > 1:
        raise ValueError(f"Incompatible model_type across runs: {model_types}")


def run_centralized_oracle(seed: int = 42, epochs: int = 15) -> dict[str, Any]:
    """Train a centralized GNN on pooled bank graphs (NOT privacy-preserving, reference only)."""
    run_id = f"oracle_{seed}"
    run_dir = ROOT_DIR / "artifacts" / "runs" / run_id
    metrics_path = run_dir / "metrics.json"
    if metrics_path.exists():
        loaded: dict[str, Any] = json.loads(metrics_path.read_text(encoding="utf-8"))
        return loaded

    set_seed(seed)
    cfg = load_config()
    processed_dir = ROOT_DIR / cfg.dataset.processed_dir
    summary = json.loads((processed_dir / "partition_summary.json").read_text(encoding="utf-8"))
    bank_ids = sorted(summary["banks"].keys())

    def _pool_split(split_name: str) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        xs, eis, ys, masks = [], [], [], []
        offset = 0
        for bid in bank_ids:
            d = torch.load(processed_dir / bid / f"{split_name}.pt", map_location="cpu", weights_only=False)
            xs.append(d.x)
            eis.append(d.edge_index + offset)
            ys.append(d.y)
            masks.append(d.mask)
            offset += int(d.x.size(0))
        return torch.cat(xs, dim=0), torch.cat(eis, dim=1), torch.cat(ys, dim=0), torch.cat(masks, dim=0)

    x_tr, ei_tr, y_tr, m_tr = _pool_split("train")
    x_va, ei_va, y_va, m_va = _pool_split("val")
    x_te, ei_te, y_te, m_te = _pool_split("test")

    model = RingRadarGNN(
        in_dim=int(x_tr.size(1)),
        hidden_dim=cfg.training.hidden_dim,
        embed_dim=cfg.training.embed_dim,
        model_type=cfg.training.model_type,
    )
    num_pos = float(y_tr[m_tr].sum().item())
    num_neg = float(m_tr.sum().item()) - num_pos
    pos_w = min(num_neg / max(num_pos, 1.0), 50.0)
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_w]))
    opt = torch.optim.Adam(model.parameters(), lr=cfg.training.lr, weight_decay=1e-4)

    for _ in range(epochs):
        model.train()
        opt.zero_grad()
        loss = criterion(model(x_tr, ei_tr)[m_tr], y_tr[m_tr].float())
        loss.backward()
        opt.step()

    model.eval()
    with torch.no_grad():
        val_p = torch.sigmoid(model(x_va, ei_va)[m_va]).numpy().astype(np.float64)
        test_p = torch.sigmoid(model(x_te, ei_te)[m_te]).numpy().astype(np.float64)

    y_va_np = y_va[m_va].numpy().astype(np.int64)
    y_te_np = y_te[m_te].numpy().astype(np.int64)
    thr, _ = find_best_f1_threshold(y_va_np, val_p)
    test_m = compute_classification_metrics(y_te_np, test_p, threshold=thr)
    ci = bootstrap_ci(y_te_np, test_p, threshold=thr, n_resamples=1000, seed=seed)

    run_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(run_dir / "test_predictions.npz", y_true=y_te_np, y_prob=test_p)
    out = {
        "run_id": run_id,
        "mode": "oracle",
        "label": "Not privacy-preserving, reference only",
        "seed": seed,
        "config": {"model_type": cfg.training.model_type, "hidden_dim": cfg.training.hidden_dim, "epochs": epochs},
        "pooled_test_metrics": test_m,
        "pooled_bootstrap_ci": ci,
    }
    with metrics_path.open("w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    return out


def _load_group_runs(prefix: str, seeds: tuple[int, ...] = (42, 43, 44)) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for s in seeds:
        path = ROOT_DIR / "artifacts" / "runs" / f"{prefix}_{s}" / "metrics.json"
        if not path.exists():
            raise FileNotFoundError(f"Missing run metrics: {path}")
        runs.append(json.loads(path.read_text(encoding="utf-8")))
    validate_runs_compatibility(runs, expected_seeds=seeds)
    return runs


def _summarize_group(
    name: str,
    label: str,
    runs: list[dict[str, Any]],
    epsilon: str,
    leakage_score: float | None,
) -> dict[str, Any]:
    keys = ["auc_roc", "pr_auc", "p_at_r05", "p_at_r10", "p_at_r20", "p_at_k50", "p_at_k100", "f1"]
    agg: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = [float(r["pooled_test_metrics"][k]) for r in runs]
        agg[k] = {"mean": float(np.mean(vals)), "std": float(np.std(vals))}

    # 1000-resample bootstrap CI on seed-42 test predictions
    rep_run = runs[0]
    npz_path = ROOT_DIR / "artifacts" / "runs" / rep_run["run_id"] / "test_predictions.npz"
    ci_1000: dict[str, dict[str, float]] = {}
    if npz_path.exists():
        arr = np.load(npz_path)
        thr = float(rep_run["pooled_test_metrics"]["threshold"])
        ci_1000 = bootstrap_ci(arr["y_true"], arr["y_prob"], threshold=thr, n_resamples=1000, seed=42)

    return {
        "group": name,
        "label": label,
        "epsilon": epsilon,
        "leakage_score": leakage_score,
        "metrics": agg,
        "bootstrap_ci_seed42": ci_1000,
    }


def _plot_curves(groups_for_curves: list[tuple[str, str]], fig_dir: Path) -> None:
    fig_dir.mkdir(parents=True, exist_ok=True)

    # ROC curves
    plt.figure(figsize=(7, 5))
    for run_id, label in groups_for_curves:
        npz = ROOT_DIR / "artifacts" / "runs" / run_id / "test_predictions.npz"
        if not npz.exists():
            continue
        arr = np.load(npz)
        fpr, tpr, _ = roc_curve(arr["y_true"], arr["y_prob"])
        plt.plot(fpr, tpr, label=label, linewidth=1.8)
    plt.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Random")
    plt.xlabel("False Positive Rate")
    plt.ylabel("True Positive Rate")
    plt.title("Test ROC Curves (HI-Small, Seed 42)")
    plt.legend(fontsize=8)
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(fig_dir / "roc_curves.png", dpi=150)
    plt.close()

    # PR curves
    plt.figure(figsize=(7, 5))
    for run_id, label in groups_for_curves:
        npz = ROOT_DIR / "artifacts" / "runs" / run_id / "test_predictions.npz"
        if not npz.exists():
            continue
        arr = np.load(npz)
        prec, rec, _ = precision_recall_curve(arr["y_true"], arr["y_prob"])
        plt.plot(rec, prec, label=label, linewidth=1.8)
    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.title("Test Precision-Recall Curves (HI-Small, Seed 42)")
    plt.legend(fontsize=8)
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(fig_dir / "pr_curves.png", dpi=150)
    plt.close()


def _plot_deltas_and_privacy(summaries: list[dict[str, Any]], fig_dir: Path) -> None:
    # Metric delta bars with 95% CIs (PR-AUC across groups)
    labels = [s["label"] for s in summaries]
    means = [s["metrics"]["pr_auc"]["mean"] for s in summaries]
    stds = [s["metrics"]["pr_auc"]["std"] for s in summaries]

    plt.figure(figsize=(8, 4.5))
    x = np.arange(len(labels))
    plt.bar(x, means, yerr=stds, capsize=4, color="#3b82f6", alpha=0.85)
    plt.xticks(x, labels, rotation=20, ha="right", fontsize=8)
    plt.ylabel("PR-AUC (mean ± std across 3 seeds)")
    plt.title("PR-AUC Comparison Across Methods")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(fig_dir / "metric_deltas_ci.png", dpi=150)
    plt.close()

    # Privacy-Utility curve (AUC-ROC & PR-AUC vs epsilon)
    eps_order = ["1.0", "2.0", "4.0", "8.0", "inf"]
    eps_rows = [s for s in summaries if s["group"].startswith("bee_")]
    eps_map = {str(s["epsilon"]): s for s in eps_rows}
    ordered = [eps_map[e] for e in eps_order if e in eps_map]
    if ordered:
        x_labels = [str(s["epsilon"]) for s in ordered]
        aucs = [s["metrics"]["auc_roc"]["mean"] for s in ordered]
        prs = [s["metrics"]["pr_auc"]["mean"] for s in ordered]

        fig, ax1 = plt.subplots(figsize=(7, 4.5))
        ax1.plot(x_labels, aucs, "o-", color="#2563eb", label="AUC-ROC")
        ax1.set_xlabel("Privacy Budget (ε)")
        ax1.set_ylabel("AUC-ROC", color="#2563eb")
        ax2 = ax1.twinx()
        ax2.plot(x_labels, prs, "s--", color="#10b981", label="PR-AUC")
        ax2.set_ylabel("PR-AUC", color="#10b981")
        plt.title("Privacy-Utility Tradeoff (RingRadar BEE + DP)")
        fig.tight_layout()
        plt.savefig(fig_dir / "privacy_utility_curve.png", dpi=150)
        plt.close()


def generate_benchmark_report(
    out_dir: Path | None = None,
    docs_path: Path | None = None,
    run_attacks: bool = True,
) -> dict[str, Any]:
    """Run full benchmark aggregation, privacy attacks, figures, CSVs, and docs/BENCHMARK.md."""
    log = setup_logging()
    bench_dir = out_dir or (ROOT_DIR / "artifacts" / "benchmark")
    fig_dir = ROOT_DIR / "artifacts" / "figures"
    bench_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    leakage_path = ROOT_DIR / "artifacts" / "privacy" / "leakage_results.json"
    if run_attacks or not leakage_path.exists():
        leakage_list = run_all_privacy_attacks(leakage_path)
    else:
        leakage_list = json.loads(leakage_path.read_text(encoding="utf-8"))
    leakage_by_eps = {str(item["epsilon"]): float(item["leakage_score"]) for item in leakage_list}

    oracle_runs = [run_centralized_oracle(seed=s, epochs=15) for s in (42, 43, 44)]

    group_specs = [
        ("local", "Single-bank (Local)", "n/a", None),
        ("fedavg", "FedAvg (No BEE)", "n/a", None),
        ("bee_nodp", "RingRadar BEE (No DP)", "inf", leakage_by_eps.get("inf")),
        ("bee_eps8", "RingRadar BEE (eps=8)", "8.0", leakage_by_eps.get("8.0")),
        ("bee_eps4", "RingRadar BEE (eps=4)", "4.0", leakage_by_eps.get("4.0")),
        ("bee_eps2", "RingRadar BEE (eps=2)", "2.0", leakage_by_eps.get("2.0")),
        ("bee_eps1", "RingRadar BEE (eps=1)", "1.0", leakage_by_eps.get("1.0")),
    ]

    summaries: list[dict[str, Any]] = []
    for g_name, g_label, g_eps, g_leak in group_specs:
        runs = _load_group_runs(g_name, seeds=(42, 43, 44))
        summaries.append(_summarize_group(g_name, g_label, runs, g_eps, g_leak))

    summaries.append(
        _summarize_group(
            "oracle",
            "Oracle (Not privacy-preserving, reference only)",
            oracle_runs,
            "n/a",
            None,
        )
    )

    _plot_curves(
        [
            ("local_42", "Single-bank"),
            ("fedavg_42", "FedAvg (No BEE)"),
            ("bee_nodp_42", "RingRadar BEE (No DP)"),
            ("bee_eps8_42", "RingRadar BEE (eps=8)"),
            ("bee_eps4_42", "RingRadar BEE (eps=4)"),
            ("oracle_42", "Oracle (Reference)"),
        ],
        fig_dir,
    )
    _plot_deltas_and_privacy(summaries, fig_dir)

    summary_doc = {
        "dataset": "HI-Small (synthetic, UPI-style benchmark)",
        "seeds": [42, 43, 44],
        "groups": summaries,
        "privacy_attacks": leakage_list,
    }
    with (bench_dir / "summary.json").open("w", encoding="utf-8") as fh:
        json.dump(summary_doc, fh, indent=2)

    # Write table.csv and ablations.csv
    with (bench_dir / "table.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["group", "label", "epsilon", "auc_roc_mean", "auc_roc_std", "pr_auc_mean", "pr_auc_std", "p_at_r10_mean", "p_at_r10_std", "f1_mean", "f1_std", "leakage_score"])
        for s in summaries:
            m = s["metrics"]
            writer.writerow([
                s["group"], s["label"], s["epsilon"],
                f"{m['auc_roc']['mean']:.4f}", f"{m['auc_roc']['std']:.4f}",
                f"{m['pr_auc']['mean']:.4f}", f"{m['pr_auc']['std']:.4f}",
                f"{m['p_at_r10']['mean']:.4f}", f"{m['p_at_r10']['std']:.4f}",
                f"{m['f1']['mean']:.4f}", f"{m['f1']['std']:.4f}",
                "" if s["leakage_score"] is None else f"{s['leakage_score']:.4f}",
            ])

    # Generate docs/BENCHMARK.md strictly from summary_doc
    md_lines = [
        "# RingRadar Benchmark Report",
        "",
        "> **Honesty Notice:** Dataset is synthetic (`HI-Small`, IBM AMLworld, UPI-style benchmark); results may not transfer to real UPI traffic.",
        "",
        "## Main Comparison (Mean ± Std over 3 Seeds: 42, 43, 44)",
        "",
        "| Method | ε | AUC-ROC | PR-AUC | P@10% Recall | F1 | Leakage Score |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        m = s["metrics"]
        leak_str = "-" if s["leakage_score"] is None else f"{s['leakage_score']:.4f}"
        md_lines.append(
            f"| {s['label']} | {s['epsilon']} | "
            f"{m['auc_roc']['mean']:.4f} ± {m['auc_roc']['std']:.4f} | "
            f"{m['pr_auc']['mean']:.4f} ± {m['pr_auc']['std']:.4f} | "
            f"{m['p_at_r10']['mean']:.4f} ± {m['p_at_r10']['std']:.4f} | "
            f"{m['f1']['mean']:.4f} ± {m['f1']['std']:.4f} | "
            f"{leak_str} |"
        )

    md_lines.extend([
        "",
        "## Privacy Leakage Attacks (Boundary Embeddings)",
        "",
        "| Run | ε | Inversion R² (base 0.0) | Attr Inf Acc | Attr Baseline | Membership AUC (base 0.5) | Leakage Score |",
        "|---|---|---|---|---|---|---|",
    ])
    for lk in leakage_list:
        md_lines.append(
            f"| {lk['run_id']} | {lk['epsilon']} | {lk['inversion_r2']:.4f} | "
            f"{lk['attribute_inference_acc']:.4f} | {lk['attribute_baseline_acc']:.4f} | "
            f"{lk['membership_inference_auc']:.4f} | {lk['leakage_score']:.4f} |"
        )

    md_target = docs_path or (ROOT_DIR / "docs" / "BENCHMARK.md")
    md_target.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    log.info("Generated benchmark report at %s and %s", bench_dir, md_target)
    return summary_doc


if __name__ == "__main__":
    generate_benchmark_report()

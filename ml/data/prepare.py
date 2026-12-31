"""End-to-end data preparation: partition -> temporal split -> features -> PyG shards."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
import torch
from numpy.typing import NDArray
from torch_geometric.data import Data

from ml.config import ROOT_DIR, AppConfig, load_config
from ml.data.features import apply_scaler, extract_node_features, fit_scaler
from ml.data.load import load_transactions
from ml.data.partition import BankShardData, build_bank_shards
from ml.data.split import compute_temporal_boundaries, compute_window_labels, split_window_edges
from ml.logging_setup import setup_logging


def _build_pyg_data(
    shard: BankShardData,
    window_tx: pd.DataFrame,
    label_tx: pd.DataFrame,
    x_scaled: NDArray[np.float32],
) -> Data:
    """Build a PyG Data object for one bank and one temporal window."""
    acct_to_idx = {a: i for i, a in enumerate(shard.own_accounts)}

    intra_w = window_tx[
        (window_tx["from_logical_bank"] == shard.bank_id)
        & (window_tx["to_logical_bank"] == shard.bank_id)
    ]
    if len(intra_w) > 0:
        src = [acct_to_idx[str(a)] for a in intra_w["from_key"]]
        dst = [acct_to_idx[str(a)] for a in intra_w["to_key"]]
        edge_index = torch.tensor([src, dst], dtype=torch.long)
    else:
        edge_index = torch.zeros((2, 0), dtype=torch.long)

    y_np, active_mask_np = compute_window_labels(shard.own_accounts, label_tx, shard.bank_id)

    # Boundary accounts & cross-bank stubs observed up to this window
    max_ts = int(window_tx["timestamp_sec"].max()) if len(window_tx) > 0 else -1
    cross_w = shard.cross_edges_local[shard.cross_edges_local["timestamp_sec"] <= max_ts]
    is_boundary = np.zeros(len(shard.own_accounts), dtype=bool)
    cross_local_idx: list[int] = []
    cross_remote_tokens: list[str] = []
    cross_remote_banks: list[str] = []

    if len(cross_w) > 0:
        for local_k, r_tok, r_bank in zip(
            cross_w["local_key"].astype(str),
            cross_w["remote_token"].astype(str),
            cross_w["remote_bank"].astype(str),
            strict=False,
        ):
            idx = acct_to_idx.get(local_k)
            if idx is not None:
                is_boundary[idx] = True
                cross_local_idx.append(idx)
                cross_remote_tokens.append(r_tok)
                cross_remote_banks.append(r_bank)

    return Data(
        x=torch.from_numpy(x_scaled),
        edge_index=edge_index,
        y=torch.from_numpy(y_np),
        mask=torch.from_numpy(active_mask_np),
        is_boundary=torch.from_numpy(is_boundary),
        tokens=list(shard.own_tokens),
        cross_local_idx=torch.tensor(cross_local_idx, dtype=torch.long),
        cross_remote_tokens=cross_remote_tokens,
        cross_remote_banks=cross_remote_banks,
        num_nodes=len(shard.own_accounts),
    )


def prepare_all(cfg: AppConfig, df: pd.DataFrame | None = None) -> dict[str, Any]:
    """Run partition, temporal split, and feature extraction, saving shards to data/processed/."""
    log = setup_logging(cfg.log_level)
    if df is None:
        raw_path = ROOT_DIR / cfg.dataset.raw_dir / cfg.dataset.transactions_file
        log.info("Loading %s...", raw_path)
        df = load_transactions(raw_path)

    log.info("Partitioning into %d logical banks...", cfg.partition.num_banks)
    shards, token_directory = build_bank_shards(
        df,
        num_banks=cfg.partition.num_banks,
        secret=cfg.consortium_secret,
        include_residual_bank=cfg.partition.include_residual_bank,
    )

    boundaries = compute_temporal_boundaries(
        df["timestamp_sec"],
        train_ratio=cfg.split.train_ratio,
        val_ratio=cfg.split.val_ratio,
    )
    log.info(
        "Temporal boundaries: train<=%d, val<=%d, test>%d",
        boundaries.train_end_sec,
        boundaries.val_end_sec,
        boundaries.val_end_sec,
    )

    processed_dir = ROOT_DIR / cfg.dataset.processed_dir
    processed_dir.mkdir(parents=True, exist_ok=True)

    bank_summaries: dict[str, dict[str, Any]] = {}

    for bank_id, shard in shards.items():
        bank_dir = processed_dir / bank_id
        bank_dir.mkdir(parents=True, exist_ok=True)

        train_tx, val_tx, test_tx = split_window_edges(shard.all_local_tx, boundaries)
        train_val_tx = pd.concat([train_tx, val_tx], ignore_index=True)
        all_tx = shard.all_local_tx

        # Features computed strictly from observed window up to each split
        x_train_raw, feature_names = extract_node_features(
            shard.own_accounts, train_tx, bank_id, include_upi_style=cfg.features.include_upi_style
        )
        scaler = fit_scaler(x_train_raw, feature_names)
        x_train = apply_scaler(x_train_raw, scaler)

        x_val_raw, _ = extract_node_features(
            shard.own_accounts, train_val_tx, bank_id, include_upi_style=cfg.features.include_upi_style
        )
        x_val = apply_scaler(x_val_raw, scaler)

        x_test_raw, _ = extract_node_features(
            shard.own_accounts, all_tx, bank_id, include_upi_style=cfg.features.include_upi_style
        )
        x_test = apply_scaler(x_test_raw, scaler)

        train_data = _build_pyg_data(shard, train_tx, train_tx, x_train)
        val_data = _build_pyg_data(shard, train_val_tx, val_tx, x_val)
        test_data = _build_pyg_data(shard, all_tx, test_tx, x_test)

        torch.save(train_data, bank_dir / "train.pt")
        torch.save(val_data, bank_dir / "val.pt")
        torch.save(test_data, bank_dir / "test.pt")

        # Save private account mapping ONLY inside this bank's own directory
        with (bank_dir / "accounts_private.json").open("w", encoding="utf-8") as fh:
            json.dump(
                {"tokens": shard.own_tokens, "accounts": shard.own_accounts},
                fh,
            )

        with (bank_dir / "scaler_stats.json").open("w", encoding="utf-8") as fh:
            json.dump(
                {
                    "feature_names": scaler.feature_names,
                    "mean": scaler.mean.tolist(),
                    "std": scaler.std.tolist(),
                },
                fh,
                indent=2,
            )

        pos_train = int(train_data.y[train_data.mask].sum().item()) if train_data.mask.any() else 0
        pos_val = int(val_data.y[val_data.mask].sum().item()) if val_data.mask.any() else 0
        pos_test = int(test_data.y[test_data.mask].sum().item()) if test_data.mask.any() else 0
        total_active_train = int(train_data.mask.sum().item())

        meta = {
            "bank_id": bank_id,
            "num_nodes": len(shard.own_accounts),
            "intra_edges_total": int(len(shard.intra_edges)),
            "cross_bank_edges_total": int(len(shard.cross_edges_local)),
            "boundary_accounts": int(test_data.is_boundary.sum().item()),
            "train_edges": int(train_data.edge_index.size(1)),
            "val_edges": int(val_data.edge_index.size(1)),
            "test_edges": int(test_data.edge_index.size(1)),
            "train_active_nodes": total_active_train,
            "train_positives": pos_train,
            "val_positives": pos_val,
            "test_positives": pos_test,
            "train_positive_rate": pos_train / total_active_train if total_active_train else 0.0,
            "feature_dim": len(feature_names),
            "feature_names": feature_names,
        }
        with (bank_dir / "metadata.json").open("w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        bank_summaries[bank_id] = meta

    summary = {
        "dataset": cfg.dataset.name,
        "num_banks": cfg.partition.num_banks,
        "temporal_boundaries": {
            "train_end_sec": boundaries.train_end_sec,
            "val_end_sec": boundaries.val_end_sec,
            "train_max_sec": boundaries.train_max_sec,
            "val_min_sec": boundaries.val_min_sec,
            "val_max_sec": boundaries.val_max_sec,
            "test_min_sec": boundaries.test_min_sec,
            "test_max_sec": boundaries.test_max_sec,
        },
        "banks": bank_summaries,
    }
    with (processed_dir / "partition_summary.json").open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    with (processed_dir / "token_directory.json").open("w", encoding="utf-8") as fh:
        json.dump(token_directory, fh)

    log.info("Prepared %d bank shards in %s", len(shards), processed_dir)
    return summary


def main() -> int:
    """CLI entrypoint for data preparation."""
    cfg = load_config()
    summary = prepare_all(cfg)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

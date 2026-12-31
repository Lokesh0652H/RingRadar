"""Vectorized local-window node feature extraction and train-only standardisation."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray

PAYMENT_FORMATS = [
    "Cheque",
    "Credit Card",
    "ACH",
    "Cash",
    "Reinvestment",
    "Wire",
    "Bitcoin",
]


@dataclass
class ScalerStats:
    """Train-only feature standardisation statistics."""

    mean: NDArray[np.float32]
    std: NDArray[np.float32]
    feature_names: list[str]


def get_feature_names(include_upi_style: bool = True) -> list[str]:
    """Return ordered list of node feature names."""
    names = [
        "in_degree",
        "out_degree",
        "total_degree",
        "in_amount_mean",
        "in_amount_std",
        "in_amount_max",
        "out_amount_mean",
        "out_amount_std",
        "out_amount_max",
        "in_out_amount_ratio",
        "cross_bank_edge_ratio",
        "has_cross_bank_stub",
        *[f"fmt_{fmt.lower().replace(' ', '_')}" for fmt in PAYMENT_FORMATS],
    ]
    if include_upi_style:
        names.extend(
            [
                "tx_velocity",
                "burst_5m",
                "burst_15m",
                "burst_60m",
                "pass_through_min_sec",
                "round_amount_ratio",
                "night_time_ratio",
            ]
        )
    return names


def extract_node_features(
    own_accounts: list[str],
    window_tx: pd.DataFrame,
    own_bank_id: str,
    include_upi_style: bool = True,
) -> tuple[NDArray[np.float32], list[str]]:
    """Compute node features for `own_accounts` using ONLY `window_tx`."""
    feature_names = get_feature_names(include_upi_style=include_upi_style)
    n = len(own_accounts)
    acct_to_idx = {a: i for i, a in enumerate(own_accounts)}
    feats = np.zeros((n, len(feature_names)), dtype=np.float32)

    if len(window_tx) == 0 or n == 0:
        return feats, feature_names

    col_map = {name: i for i, name in enumerate(feature_names)}

    # Outgoing transactions owned by this bank
    out_df = window_tx[window_tx["from_logical_bank"] == own_bank_id]
    if len(out_df) > 0:
        out_idx = out_df["from_key"].astype(str).map(acct_to_idx).dropna().astype(np.int64)
        out_valid = out_df.loc[out_idx.index]
        out_grp = out_valid.assign(_nid=out_idx.to_numpy()).groupby("_nid")["amount_paid_norm"]
        out_deg = out_grp.size()
        out_mean = out_grp.mean()
        out_std = out_grp.std().fillna(0.0)
        out_max = out_grp.max()

        feats[out_deg.index.to_numpy(), col_map["out_degree"]] = out_deg.to_numpy(dtype=np.float32)
        feats[out_mean.index.to_numpy(), col_map["out_amount_mean"]] = out_mean.to_numpy(dtype=np.float32)
        feats[out_std.index.to_numpy(), col_map["out_amount_std"]] = out_std.to_numpy(dtype=np.float32)
        feats[out_max.index.to_numpy(), col_map["out_amount_max"]] = out_max.to_numpy(dtype=np.float32)

    # Incoming transactions owned by this bank
    in_df = window_tx[window_tx["to_logical_bank"] == own_bank_id]
    if len(in_df) > 0:
        in_idx = in_df["to_key"].astype(str).map(acct_to_idx).dropna().astype(np.int64)
        in_valid = in_df.loc[in_idx.index]
        in_grp = in_valid.assign(_nid=in_idx.to_numpy()).groupby("_nid")["amount_received_norm"]
        in_deg = in_grp.size()
        in_mean = in_grp.mean()
        in_std = in_grp.std().fillna(0.0)
        in_max = in_grp.max()

        feats[in_deg.index.to_numpy(), col_map["in_degree"]] = in_deg.to_numpy(dtype=np.float32)
        feats[in_mean.index.to_numpy(), col_map["in_amount_mean"]] = in_mean.to_numpy(dtype=np.float32)
        feats[in_std.index.to_numpy(), col_map["in_amount_std"]] = in_std.to_numpy(dtype=np.float32)
        feats[in_max.index.to_numpy(), col_map["in_amount_max"]] = in_max.to_numpy(dtype=np.float32)

    total_deg = feats[:, col_map["in_degree"]] + feats[:, col_map["out_degree"]]
    feats[:, col_map["total_degree"]] = total_deg

    # Raw amount ratio using unnormalized positive amounts
    out_raw_sum = np.zeros(n, dtype=np.float64)
    in_raw_sum = np.zeros(n, dtype=np.float64)
    if len(out_df) > 0:
        out_idx = out_df["from_key"].astype(str).map(acct_to_idx).dropna().astype(np.int64)
        s = out_df.loc[out_idx.index].assign(_nid=out_idx.to_numpy()).groupby("_nid")["Amount Paid"].sum()
        out_raw_sum[s.index.to_numpy()] = s.to_numpy(dtype=np.float64)
    if len(in_df) > 0:
        in_idx = in_df["to_key"].astype(str).map(acct_to_idx).dropna().astype(np.int64)
        s = in_df.loc[in_idx.index].assign(_nid=in_idx.to_numpy()).groupby("_nid")["Amount Received"].sum()
        in_raw_sum[s.index.to_numpy()] = s.to_numpy(dtype=np.float64)

    feats[:, col_map["in_out_amount_ratio"]] = np.log1p(in_raw_sum) - np.log1p(out_raw_sum)

    # Combine account-level event rows for cross-bank, format mix, and UPI-style stats
    events_parts: list[pd.DataFrame] = []
    if len(out_df) > 0:
        out_idx = out_df["from_key"].astype(str).map(acct_to_idx).dropna().astype(np.int64)
        part = out_df.loc[out_idx.index, ["timestamp_sec", "is_cross_logical_bank", "Payment Format", "Amount Paid"]].copy()
        part["_nid"] = out_idx.to_numpy()
        part["_amt"] = part["Amount Paid"]
        part["_dir"] = 1  # out
        events_parts.append(part[["_nid", "timestamp_sec", "is_cross_logical_bank", "Payment Format", "_amt", "_dir"]])
    if len(in_df) > 0:
        in_idx = in_df["to_key"].astype(str).map(acct_to_idx).dropna().astype(np.int64)
        part = in_df.loc[in_idx.index, ["timestamp_sec", "is_cross_logical_bank", "Payment Format", "Amount Received"]].copy()
        part["_nid"] = in_idx.to_numpy()
        part["_amt"] = part["Amount Received"]
        part["_dir"] = 0  # in
        events_parts.append(part[["_nid", "timestamp_sec", "is_cross_logical_bank", "Payment Format", "_amt", "_dir"]])

    if not events_parts:
        return feats, feature_names

    events = pd.concat(events_parts, ignore_index=True)
    ev_grp = events.groupby("_nid")
    cross_mean = ev_grp["is_cross_logical_bank"].mean()
    cross_any = ev_grp["is_cross_logical_bank"].max()
    feats[cross_mean.index.to_numpy(), col_map["cross_bank_edge_ratio"]] = cross_mean.to_numpy(dtype=np.float32)
    feats[cross_any.index.to_numpy(), col_map["has_cross_bank_stub"]] = cross_any.to_numpy(dtype=np.float32)

    # Payment format mix
    ev_counts = ev_grp.size().astype(np.float32)
    for fmt in PAYMENT_FORMATS:
        fmt_col = f"fmt_{fmt.lower().replace(' ', '_')}"
        fmt_counts = (
            events[events["Payment Format"] == fmt]
            .groupby("_nid")
            .size()
            .reindex(ev_counts.index, fill_value=0)
            .astype(np.float32)
        )
        feats[ev_counts.index.to_numpy(), col_map[fmt_col]] = (fmt_counts / ev_counts).to_numpy(dtype=np.float32)

    if include_upi_style:
        # Velocity: events per hour over observed active span (min 1 hour)
        ts_min = ev_grp["timestamp_sec"].min()
        ts_max = ev_grp["timestamp_sec"].max()
        span_hours = np.maximum((ts_max - ts_min) / 3600.0, 1.0)
        feats[ev_counts.index.to_numpy(), col_map["tx_velocity"]] = (ev_counts / span_hours).to_numpy(dtype=np.float32)

        # Round-amount ratio & night-time ratio (00:00-06:00 UTC/local)
        events["_is_round"] = (events["_amt"] > 0) & ((events["_amt"] % 100.0) == 0.0)
        hour = (events["timestamp_sec"] % 86400) // 3600
        events["_is_night"] = (hour >= 0) & (hour < 6)
        round_ratio = ev_grp["_is_round"].mean()
        night_ratio = ev_grp["_is_night"].mean()
        feats[round_ratio.index.to_numpy(), col_map["round_amount_ratio"]] = round_ratio.to_numpy(dtype=np.float32)
        feats[night_ratio.index.to_numpy(), col_map["night_time_ratio"]] = night_ratio.to_numpy(dtype=np.float32)

        # Burstiness: fraction of consecutive transactions per node within 5/15/60 min
        sorted_ev = events.sort_values(["_nid", "timestamp_sec"], kind="mergesort")
        same_nid = sorted_ev["_nid"] == sorted_ev["_nid"].shift(1)
        dt = sorted_ev["timestamp_sec"] - sorted_ev["timestamp_sec"].shift(1)
        sorted_ev["_b5"] = same_nid & (dt <= 300)
        sorted_ev["_b15"] = same_nid & (dt <= 900)
        sorted_ev["_b60"] = same_nid & (dt <= 3600)
        b_grp = sorted_ev.groupby("_nid")
        b5 = b_grp["_b5"].mean()
        b15 = b_grp["_b15"].mean()
        b60 = b_grp["_b60"].mean()
        feats[b5.index.to_numpy(), col_map["burst_5m"]] = b5.to_numpy(dtype=np.float32)
        feats[b15.index.to_numpy(), col_map["burst_15m"]] = b15.to_numpy(dtype=np.float32)
        feats[b60.index.to_numpy(), col_map["burst_60m"]] = b60.to_numpy(dtype=np.float32)

        # Pass-through time: log1p of min gap between an incoming and subsequent outgoing tx
        has_dir_flip = same_nid & (sorted_ev["_dir"] == 1) & (sorted_ev["_dir"].shift(1) == 0)
        if has_dir_flip.any():
            pt_df = sorted_ev.loc[has_dir_flip, ["_nid"]].copy()
            pt_df["_gap"] = np.log1p(np.maximum(dt.loc[has_dir_flip].to_numpy(dtype=np.float64), 0.0))
            pt_min = pt_df.groupby("_nid")["_gap"].min()
            feats[pt_min.index.to_numpy(), col_map["pass_through_min_sec"]] = pt_min.to_numpy(dtype=np.float32)

    return feats, feature_names


def fit_scaler(x_train: NDArray[np.float32], feature_names: list[str]) -> ScalerStats:
    """Fit mean/std strictly on training node features."""
    mean = x_train.mean(axis=0).astype(np.float32)
    std = x_train.std(axis=0).astype(np.float32)
    std = np.where(std < 1e-6, 1.0, std).astype(np.float32)
    return ScalerStats(mean=mean, std=std, feature_names=feature_names)


def apply_scaler(x: NDArray[np.float32], scaler: ScalerStats) -> NDArray[np.float32]:
    """Apply pre-fitted train-only standardisation."""
    out: NDArray[np.float32] = ((x - scaler.mean) / scaler.std).astype(np.float32)
    return out

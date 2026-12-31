"""Two-layer explainability: Gradient x Input attributions + behavioural reason codes."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import torch
from torch import Tensor

from ml.models.gnn import RingRadarGNN


def unscale_node_features(
    x_scaled: np.ndarray[Any, np.dtype[np.float32]],
    mean: list[float],
    std: list[float],
    feature_names: list[str],
) -> dict[str, float]:
    """Invert train-only standardisation back to raw observed-window feature values."""
    m_arr = np.asarray(mean, dtype=np.float32)
    s_arr = np.asarray(std, dtype=np.float32)
    raw = x_scaled * s_arr + m_arr
    return {name: float(raw[i]) for i, name in enumerate(feature_names)}


def derive_reason_codes(raw_feats: dict[str, float]) -> list[dict[str, Any]]:
    """Derive plain-language behavioural reason codes with numeric evidence from raw window features."""
    reasons: list[dict[str, Any]] = []

    in_deg = raw_feats.get("in_degree", 0.0)
    out_deg = raw_feats.get("out_degree", 0.0)
    cross_ratio = raw_feats.get("cross_bank_edge_ratio", 0.0)
    pt_log = raw_feats.get("pass_through_min_sec", 0.0)
    burst_15 = raw_feats.get("burst_15m", 0.0)
    velocity = raw_feats.get("tx_velocity", 0.0)
    round_ratio = raw_feats.get("round_amount_ratio", 0.0)
    night_ratio = raw_feats.get("night_time_ratio", 0.0)

    if pt_log > 0.0 and in_deg >= 1.0 and out_deg >= 1.0:
        pt_min = max(math.expm1(pt_log) / 60.0, 0.1)
        reasons.append(
            {
                "code": "RAPID_PASS_THROUGH",
                "summary": f"Received from {int(round(in_deg))} tx and forwarded within {pt_min:.1f} min",
                "evidence": {"in_degree": round(in_deg, 2), "out_degree": round(out_deg, 2), "pass_through_min": round(pt_min, 2)},
            }
        )

    if cross_ratio >= 0.5:
        reasons.append(
            {
                "code": "HIGH_CROSS_BANK_RATIO",
                "summary": f"Cross-bank transaction ratio {cross_ratio:.2f} across bank boundaries",
                "evidence": {"cross_bank_edge_ratio": round(cross_ratio, 4)},
            }
        )

    if in_deg >= 3.0:
        reasons.append(
            {
                "code": "FAN_IN_CONCENTRATION",
                "summary": f"Fan-in from {int(round(in_deg))} incoming transfers",
                "evidence": {"in_degree": round(in_deg, 2)},
            }
        )

    if burst_15 >= 0.25 or velocity >= 1.0:
        reasons.append(
            {
                "code": "HIGH_VELOCITY_BURST",
                "summary": f"Burst ratio {burst_15:.2f} within 15m (velocity {velocity:.2f} tx/hr)",
                "evidence": {"burst_15m": round(burst_15, 4), "tx_velocity": round(velocity, 4)},
            }
        )

    if round_ratio >= 0.2:
        reasons.append(
            {
                "code": "ROUND_AMOUNT_STRUCTURING",
                "summary": f"Round-amount ratio {round_ratio:.2f}",
                "evidence": {"round_amount_ratio": round(round_ratio, 4)},
            }
        )

    if night_ratio >= 0.25:
        reasons.append(
            {
                "code": "NIGHT_TIME_ACTIVITY",
                "summary": f"Night-time (00:00-06:00) activity ratio {night_ratio:.2f}",
                "evidence": {"night_time_ratio": round(night_ratio, 4)},
            }
        )

    if not reasons:
        reasons.append(
            {
                "code": "GRAPH_NEIGHBORHOOD_RISK",
                "summary": f"Elevated GNN neighborhood risk (total degree {int(round(in_deg + out_deg))})",
                "evidence": {"total_degree": round(in_deg + out_deg, 2)},
            }
        )

    return reasons


def explain_node_ego(
    model: RingRadarGNN,
    sub_x: Tensor,
    sub_ei: Tensor,
    feature_names: list[str],
    scaler_mean: list[float],
    scaler_std: list[float],
    remote_msg: Tensor | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Compute Gradient x Input feature attributions and behavioural reason codes for node 0."""
    model.eval()
    x_in = sub_x.clone().detach().requires_grad_(True)
    logits = model(x_in, sub_ei, remote_msg=remote_msg)
    score = float(torch.sigmoid(logits[0]).item())
    logits[0].backward()

    grad = x_in.grad[0].detach() if x_in.grad is not None else torch.zeros_like(sub_x[0])
    # Gradient x Input attribution on target node 0
    attr = (grad * sub_x[0].detach()).numpy()

    order = np.argsort(np.abs(attr))[::-1][:top_k]
    top_features = [
        {
            "feature": feature_names[int(idx)],
            "attribution": float(attr[int(idx)]),
            "scaled_value": float(sub_x[0, int(idx)].item()),
        }
        for idx in order
    ]

    # Neighbor edge importance via input gradient norm on neighbor rows
    edge_importance: list[dict[str, Any]] = []
    if x_in.grad is not None and sub_ei.size(1) > 0:
        for e_i in range(min(sub_ei.size(1), 10)):
            src_local = int(sub_ei[0, e_i].item())
            imp = float(torch.linalg.vector_norm(x_in.grad[src_local]).item())
            edge_importance.append({"neighbor_local_idx": src_local, "importance": imp})
        edge_importance.sort(key=lambda d: float(d["importance"]), reverse=True)

    raw_feats = unscale_node_features(
        sub_x[0].detach().numpy().astype(np.float32),
        mean=scaler_mean,
        std=scaler_std,
        feature_names=feature_names,
    )
    reason_codes = derive_reason_codes(raw_feats)

    return {
        "score": score,
        "top_features": top_features,
        "edge_importance": edge_importance[:5],
        "reason_codes": reason_codes,
        "raw_features": raw_feats,
    }

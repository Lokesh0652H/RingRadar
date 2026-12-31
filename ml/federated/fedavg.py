"""FedAvg weighted aggregation, FedProx proximal term, and state_dict HTTP serialization."""

from __future__ import annotations

import base64
import io

import torch
from torch import Tensor


def weighted_average_state_dicts(
    updates: list[tuple[dict[str, Tensor], int]],
) -> dict[str, Tensor]:
    """Compute sample-count weighted average of model state_dicts."""
    if not updates:
        raise ValueError("Cannot aggregate empty list of client updates.")

    total_samples = sum(n for _, n in updates)
    if total_samples <= 0:
        raise ValueError(f"Total sample count must be positive, got {total_samples}")

    first_state = updates[0][0]
    avg_state: dict[str, Tensor] = {}
    for key in first_state:
        acc = torch.zeros_like(first_state[key], dtype=torch.float32)
        for state, n_samples in updates:
            weight = float(n_samples) / float(total_samples)
            acc = acc + state[key].detach().cpu().float() * weight
        avg_state[key] = acc.to(dtype=first_state[key].dtype)
    return avg_state


def fedprox_penalty(
    local_params: list[Tensor],
    global_params: list[Tensor],
    mu: float,
) -> Tensor:
    """Compute FedProx proximal regularization term: (mu / 2) * sum ||w - w_global||^2."""
    if mu <= 0.0:
        return torch.tensor(0.0, device=local_params[0].device)
    prox = torch.tensor(0.0, device=local_params[0].device)
    for w_loc, w_glob in zip(local_params, global_params, strict=True):
        prox = prox + torch.sum((w_loc - w_glob.detach()) ** 2)
    return 0.5 * mu * prox


def state_dict_to_b64(state_dict: dict[str, Tensor]) -> str:
    """Serialize a state_dict into a base64 string for JSON/HTTP transport."""
    buf = io.BytesIO()
    cpu_state = {k: v.detach().cpu() for k, v in state_dict.items()}
    torch.save(cpu_state, buf)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def b64_to_state_dict(payload_b64: str) -> dict[str, Tensor]:
    """Deserialize a base64 string back into a state_dict using weights_only=True."""
    raw = base64.b64decode(payload_b64.encode("ascii"))
    buf = io.BytesIO(raw)
    loaded = torch.load(buf, map_location="cpu", weights_only=True)
    if not isinstance(loaded, dict):
        raise ValueError("Decoded state_dict payload is not a dict.")
    return {str(k): v for k, v in loaded.items()}


def tensor_to_b64(tensor: Tensor) -> str:
    """Serialize a single Tensor into a base64 string for HTTP transport."""
    buf = io.BytesIO()
    torch.save(tensor.detach().cpu(), buf)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def b64_to_tensor(payload_b64: str) -> Tensor:
    """Deserialize a base64 string back into a Tensor using weights_only=True."""
    raw = base64.b64decode(payload_b64.encode("ascii"))
    buf = io.BytesIO(raw)
    loaded = torch.load(buf, map_location="cpu", weights_only=True)
    if not isinstance(loaded, Tensor):
        raise ValueError("Decoded payload is not a Tensor.")
    return loaded

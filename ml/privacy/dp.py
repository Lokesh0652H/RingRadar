"""Differential privacy primitives for Boundary Embedding Exchange (BEE) and RDP accounting."""

from __future__ import annotations

import math

import numpy as np
import torch
from torch import Tensor

DEFAULT_RDP_ORDERS: list[float] = [
    1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0, 20.0, 24.0, 32.0, 48.0, 64.0,
]


def clip_and_noise_embeddings(
    z: Tensor,
    clip_norm: float,
    noise_multiplier: float,
    generator: torch.Generator | None = None,
) -> Tensor:
    """L2-clip each row of `z` to `clip_norm`, then add Gaussian noise N(0, (noise_multiplier * clip_norm)^2 I)."""
    if z.numel() == 0:
        return z
    norms = torch.linalg.vector_norm(z, ord=2, dim=-1, keepdim=True).clamp(min=1e-12)
    scale = torch.clamp(clip_norm / norms, max=1.0)
    z_clipped = z * scale

    if noise_multiplier <= 0.0:
        return z_clipped

    sigma = noise_multiplier * clip_norm
    noise = torch.randn(z_clipped.shape, dtype=z_clipped.dtype, device=z_clipped.device, generator=generator) * sigma
    return z_clipped + noise


class RDPAccountant:
    """Rényi Differential Privacy (Mironov 2017) accountant for repeated Gaussian releases."""

    def __init__(self, orders: list[float] | None = None) -> None:
        self.orders = orders or list(DEFAULT_RDP_ORDERS)
        self.rdp_acc = np.zeros(len(self.orders), dtype=np.float64)
        self.steps = 0

    def step(self, noise_multiplier: float, num_steps: int = 1) -> None:
        """Record `num_steps` Gaussian mechanism releases with L2-sensitivity/sigma = 1/noise_multiplier."""
        if noise_multiplier <= 0.0:
            self.rdp_acc[:] = np.inf
            self.steps += num_steps
            return
        for i, alpha in enumerate(self.orders):
            self.rdp_acc[i] += num_steps * (alpha / (2.0 * (noise_multiplier ** 2)))
        self.steps += num_steps

    def get_epsilon(self, delta: float = 1e-5) -> float:
        """Convert accumulated RDP to (epsilon, delta)-DP via Mironov (2017) Proposition 3."""
        if self.steps == 0:
            return 0.0
        if np.any(np.isinf(self.rdp_acc)):
            return float("inf")
        log_inv_delta = math.log(1.0 / delta)
        eps_candidates = [
            float(rdp + log_inv_delta / (alpha - 1.0))
            for alpha, rdp in zip(self.orders, self.rdp_acc, strict=True)
        ]
        return max(0.0, min(eps_candidates))


def calibrate_noise_multiplier(
    target_epsilon: float | None,
    delta: float = 1e-5,
    steps: int = 10,
) -> float:
    """Find the smallest Gaussian noise_multiplier achieving `target_epsilon` over `steps` rounds."""
    if target_epsilon is None or math.isinf(target_epsilon):
        return 0.0
    if target_epsilon <= 0.0:
        raise ValueError(f"target_epsilon must be positive or inf, got {target_epsilon}")

    lo, hi = 0.05, 50.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        acc = RDPAccountant()
        acc.step(noise_multiplier=mid, num_steps=steps)
        if acc.get_epsilon(delta=delta) <= target_epsilon:
            hi = mid
        else:
            lo = mid
    return hi

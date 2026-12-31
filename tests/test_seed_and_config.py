"""Tests for configuration loading and deterministic seeding."""

from __future__ import annotations

import torch

from ml.config import load_config
from ml.seed import set_seed


def test_load_default_config() -> None:
    """Default YAML config loads with expected defaults."""
    cfg = load_config()
    assert cfg.seed == 42
    assert cfg.dataset.name == "HI-Small"
    assert cfg.partition.num_banks == 4
    assert abs(cfg.split.train_ratio + cfg.split.val_ratio + cfg.split.test_ratio - 1.0) < 1e-6


def test_seed_reproducibility() -> None:
    """Setting the same seed twice produces identical random tensors."""
    set_seed(1234)
    a = torch.randn(4, 4)
    b = torch.randint(0, 100, (10,))

    set_seed(1234)
    a_repeat = torch.randn(4, 4)
    b_repeat = torch.randint(0, 100, (10,))

    assert torch.equal(a, a_repeat)
    assert torch.equal(b, b_repeat)

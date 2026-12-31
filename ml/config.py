"""Configuration loader combining YAML config files and environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent


class DatasetConfig(BaseModel):
    """Dataset location and file names."""

    name: str = "HI-Small"
    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    transactions_file: str = "HI-Small_Trans.csv"
    accounts_file: str = "HI-Small_accounts.csv"
    patterns_file: str = "HI-Small_Patterns.txt"


class PartitionConfig(BaseModel):
    """Bank partitioning parameters."""

    num_banks: int = Field(default=4, ge=3, le=6)
    include_residual_bank: bool = True


class SplitConfig(BaseModel):
    """Temporal split ratios."""

    train_ratio: float = 0.60
    val_ratio: float = 0.20
    test_ratio: float = 0.20


class FeaturesConfig(BaseModel):
    """Feature extraction options."""

    include_upi_style: bool = True


class TrainingConfig(BaseModel):
    """Model and federated training hyperparameters."""

    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16
    rounds: int = 20
    local_epochs: int = 3
    lr: float = 0.005
    fedprox_mu: float = 0.01
    clip_norm: float = 1.0
    epsilon: float = 4.0
    delta: float = 1e-5


class DetectionConfig(BaseModel):
    """Live detection and ring assembly parameters."""

    score_threshold: float = 0.5
    ring_window_seconds: int = 3600
    min_ring_banks: int = 2
    min_ring_accounts: int = 3


class AppConfig(BaseModel):
    """Top-level RingRadar configuration."""

    seed: int = 42
    log_level: str = "INFO"
    consortium_secret: str = "dev-consortium-secret-change-me"
    dataset: DatasetConfig = Field(default_factory=DatasetConfig)
    partition: PartitionConfig = Field(default_factory=PartitionConfig)
    split: SplitConfig = Field(default_factory=SplitConfig)
    features: FeaturesConfig = Field(default_factory=FeaturesConfig)
    training: TrainingConfig = Field(default_factory=TrainingConfig)
    detection: DetectionConfig = Field(default_factory=DetectionConfig)


def load_config(config_path: str | Path | None = None) -> AppConfig:
    """Load configuration from YAML file and override with environment variables."""
    load_dotenv(ROOT_DIR / ".env")

    resolved_path = Path(
        config_path or os.getenv("RINGRADAR_CONFIG") or (ROOT_DIR / "config" / "default.yaml")
    )
    if not resolved_path.is_absolute():
        resolved_path = ROOT_DIR / resolved_path

    raw_data: dict[str, Any] = {}
    if resolved_path.exists():
        with resolved_path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
            if isinstance(loaded, dict):
                raw_data = loaded

    if env_seed := os.getenv("RINGRADAR_SEED"):
        raw_data["seed"] = int(env_seed)
    if env_log_level := os.getenv("RINGRADAR_LOG_LEVEL"):
        raw_data["log_level"] = env_log_level
    if env_secret := os.getenv("RINGRADAR_CONSORTIUM_SECRET"):
        raw_data["consortium_secret"] = env_secret

    return AppConfig.model_validate(raw_data)

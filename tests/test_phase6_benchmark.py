"""Gate 6 tests: benchmark compatibility refusal and doc verification."""

from __future__ import annotations

import pytest

from ml.eval.benchmark import validate_runs_compatibility


def test_benchmark_refuses_mismatched_seeds() -> None:
    """validate_runs_compatibility raises ValueError if runs have different seeds."""
    runs = [
        {"run_id": "a", "seed": 42, "config": {"model_type": "graphsage"}},
        {"run_id": "b", "seed": 43, "config": {"model_type": "graphsage"}},
        {"run_id": "c", "seed": 99, "config": {"model_type": "graphsage"}},
    ]
    with pytest.raises(ValueError, match="Run seed mismatch"):
        validate_runs_compatibility(runs, expected_seeds=(42, 43, 44))


def test_benchmark_refuses_mismatched_model_types() -> None:
    """validate_runs_compatibility raises ValueError if runs mix model types."""
    runs = [
        {"run_id": "a", "seed": 42, "config": {"model_type": "graphsage"}},
        {"run_id": "b", "seed": 43, "config": {"model_type": "gat"}},
        {"run_id": "c", "seed": 44, "config": {"model_type": "graphsage"}},
    ]
    with pytest.raises(ValueError, match="Incompatible model_type"):
        validate_runs_compatibility(runs, expected_seeds=(42, 43, 44))

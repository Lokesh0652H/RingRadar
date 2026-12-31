"""Gate 7 tests: toy-graph ring assembly, window pruning, and SQLite state persistence."""

from __future__ import annotations

from pathlib import Path

from services.coordinator.store import CoordinatorStore
from services.stream.ring_assembler import RingAssembler


def test_ring_assembler_toy_graph() -> None:
    """RingAssembler raises a cross-bank ring on >=2 banks and >=3 flagged accounts."""
    asm = RingAssembler(threshold=0.5, window_seconds=3600, min_banks=2, min_accounts=3)

    # Hop 1: tok_a (bank_0) -> tok_b (bank_1): only 2 accounts -> no ring yet
    r1 = asm.ingest_event("tok_a", "tok_b", "bank_0", "bank_1", 0.85, 0.75, 1000.0, 1000)
    assert r1 is None

    # Hop 2: tok_b (bank_1) -> tok_c (bank_2): 3 accounts across 3 banks -> ring!
    r2 = asm.ingest_event("tok_b", "tok_c", "bank_1", "bank_2", 0.75, 0.90, 950.0, 1120)
    assert r2 is not None
    assert len(r2.accounts) == 3
    assert len(r2.banks) == 3
    assert r2.ring_score > 0.5


def test_ring_assembler_single_bank_ignored() -> None:
    """A 3-account component inside a single bank does not trigger a cross-bank ring."""
    asm = RingAssembler(threshold=0.5, window_seconds=3600, min_banks=2, min_accounts=3)
    assert asm.ingest_event("a1", "a2", "bank_0", "bank_0", 0.9, 0.8, 100.0, 1000) is None
    assert asm.ingest_event("a2", "a3", "bank_0", "bank_0", 0.8, 0.9, 100.0, 1050) is None


def test_stream_state_persists_across_restart(tmp_path: Path) -> None:
    """Stream state, rings, and alerts persist in SQLite across CoordinatorStore restarts."""
    db_path = tmp_path / "coord.db"
    store1 = CoordinatorStore(db_path)
    store1.save_stream_state(
        {
            "status": "COMPLETED",
            "run_id": "bee_eps8_42",
            "speed": "max",
            "threshold": 0.5,
            "local_only": False,
            "events_processed": 500,
            "alerts_count": 3,
            "latency_ms": {"p50": 4.2, "p95": 8.9, "p99": 12.1},
        }
    )
    store1.upsert_ring(
        {
            "ring_id": "ring_abc",
            "ring_score": 0.88,
            "num_accounts": 4,
            "num_banks": 3,
            "amount_at_risk": 5000.0,
        }
    )

    store2 = CoordinatorStore(db_path)
    st = store2.get_stream_state()
    assert st["events_processed"] == 500
    assert st["alerts_count"] == 3
    assert store2.get_ring("ring_abc") is not None

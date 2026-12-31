"""SQLite persistence for coordinator training runs and round metrics."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Float, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class TrainingRunRow(Base):
    """Persistent record of a training run."""

    __tablename__ = "training_runs"

    run_id: Mapped[str] = mapped_column(String, primary_key=True)
    mode: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, nullable=False)
    metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class RoundMetricRow(Base):
    """Per-round metrics for a training run."""

    __tablename__ = "round_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    round_num: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_train_loss: Mapped[float] = mapped_column(Float, nullable=False)
    val_pr_auc: Mapped[float] = mapped_column(Float, nullable=False)
    val_auc_roc: Mapped[float] = mapped_column(Float, nullable=False)
    epsilon_spent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    bytes_exchanged: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    round_time_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    per_bank_json: Mapped[str] = mapped_column(Text, nullable=False)


class RingRow(Base):
    """Persistent record of an assembled cross-bank ring candidate."""

    __tablename__ = "rings"

    ring_id: Mapped[str] = mapped_column(String, primary_key=True)
    ring_score: Mapped[float] = mapped_column(Float, nullable=False)
    num_accounts: Mapped[int] = mapped_column(Integer, nullable=False)
    num_banks: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_at_risk: Mapped[float] = mapped_column(Float, nullable=False)
    data_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class AlertRow(Base):
    """Persistent record of a live alert event."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ring_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    banks_json: Mapped[str] = mapped_column(Text, nullable=False)
    num_accounts: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_at_risk: Mapped[float] = mapped_column(Float, nullable=False)
    ring_score: Mapped[float] = mapped_column(Float, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    timestamp_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class StreamStateRow(Base):
    """Singleton row persisting stream replay state across restarts."""

    __tablename__ = "stream_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    run_id: Mapped[str] = mapped_column(String, nullable=False)
    speed: Mapped[str] = mapped_column(String, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    local_only: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    events_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    alerts_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class CoordinatorStore:
    """Thread-safe SQLite store for coordinator runs."""

    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

    def create_run(self, run_id: str, mode: str, config: dict[str, Any]) -> None:
        now = datetime.now(UTC).isoformat()
        with self.SessionLocal() as db:
            existing = db.get(TrainingRunRow, run_id)
            if existing is not None:
                existing.mode = mode
                existing.status = "RUNNING"
                existing.config_json = json.dumps(config)
                existing.metrics_json = None
                existing.error_message = None
                existing.updated_at = now
            else:
                db.add(
                    TrainingRunRow(
                        run_id=run_id,
                        mode=mode,
                        status="RUNNING",
                        config_json=json.dumps(config),
                        created_at=now,
                        updated_at=now,
                    )
                )
            db.commit()

    def add_round_metric(
        self,
        run_id: str,
        round_num: int,
        avg_train_loss: float,
        val_pr_auc: float,
        val_auc_roc: float,
        epsilon_spent: float,
        bytes_exchanged: int,
        round_time_sec: float,
        per_bank: dict[str, Any],
    ) -> None:
        with self.SessionLocal() as db:
            db.add(
                RoundMetricRow(
                    run_id=run_id,
                    round_num=round_num,
                    avg_train_loss=avg_train_loss,
                    val_pr_auc=val_pr_auc,
                    val_auc_roc=val_auc_roc,
                    epsilon_spent=epsilon_spent,
                    bytes_exchanged=bytes_exchanged,
                    round_time_sec=round_time_sec,
                    per_bank_json=json.dumps(per_bank),
                )
            )
            db.commit()

    def finish_run(
        self,
        run_id: str,
        status: str,
        metrics: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        with self.SessionLocal() as db:
            row = db.get(TrainingRunRow, run_id)
            if row is not None:
                row.status = status
                row.metrics_json = json.dumps(metrics) if metrics is not None else None
                row.error_message = error_message
                row.updated_at = now
                db.commit()

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.SessionLocal() as db:
            row = db.get(TrainingRunRow, run_id)
            if row is None:
                return None
            rounds = db.execute(
                select(RoundMetricRow)
                .where(RoundMetricRow.run_id == run_id)
                .order_by(RoundMetricRow.round_num)
            ).scalars().all()
            return self._row_to_dict(row, rounds)

    def list_runs(self) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            rows = db.execute(
                select(TrainingRunRow).order_by(TrainingRunRow.created_at.desc())
            ).scalars().all()
            return [self._row_to_dict(r, []) for r in rows]

    @staticmethod
    def _row_to_dict(row: TrainingRunRow, rounds: Sequence[RoundMetricRow]) -> dict[str, Any]:
        return {
            "run_id": row.run_id,
            "mode": row.mode,
            "status": row.status,
            "config": json.loads(row.config_json) if row.config_json else {},
            "metrics": json.loads(row.metrics_json) if row.metrics_json else None,
            "error_message": row.error_message,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
            "rounds": [
                {
                    "round_num": rm.round_num,
                    "avg_train_loss": rm.avg_train_loss,
                    "val_pr_auc": rm.val_pr_auc,
                    "val_auc_roc": rm.val_auc_roc,
                    "epsilon_spent": rm.epsilon_spent,
                    "bytes_exchanged": rm.bytes_exchanged,
                    "round_time_sec": rm.round_time_sec,
                    "per_bank": json.loads(rm.per_bank_json),
                }
                for rm in rounds
            ],
        }

    def upsert_ring(self, ring_dict: dict[str, Any]) -> None:
        now = datetime.now(UTC).isoformat()
        with self.SessionLocal() as db:
            rid = str(ring_dict["ring_id"])
            row = db.get(RingRow, rid)
            if row is None:
                db.add(
                    RingRow(
                        ring_id=rid,
                        ring_score=float(ring_dict["ring_score"]),
                        num_accounts=int(ring_dict["num_accounts"]),
                        num_banks=int(ring_dict["num_banks"]),
                        amount_at_risk=float(ring_dict["amount_at_risk"]),
                        data_json=json.dumps(ring_dict),
                        updated_at=now,
                    )
                )
            else:
                row.ring_score = float(ring_dict["ring_score"])
                row.num_accounts = int(ring_dict["num_accounts"])
                row.num_banks = int(ring_dict["num_banks"])
                row.amount_at_risk = float(ring_dict["amount_at_risk"])
                row.data_json = json.dumps(ring_dict)
                row.updated_at = now
            db.commit()

    def add_alert(self, alert: dict[str, Any]) -> None:
        now = datetime.now(UTC).isoformat()
        with self.SessionLocal() as db:
            db.add(
                AlertRow(
                    ring_id=str(alert["ring_id"]),
                    banks_json=json.dumps(alert["banks"]),
                    num_accounts=int(alert["num_accounts"]),
                    amount_at_risk=float(alert["amount_at_risk"]),
                    ring_score=float(alert["ring_score"]),
                    latency_ms=float(alert["latency_ms"]),
                    timestamp_sec=int(alert["timestamp_sec"]),
                    created_at=now,
                )
            )
            db.commit()

    def list_rings(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            rows = db.execute(
                select(RingRow).order_by(RingRow.ring_score.desc()).limit(limit)
            ).scalars().all()
            return [json.loads(r.data_json) for r in rows]

    def get_ring(self, ring_id: str) -> dict[str, Any] | None:
        with self.SessionLocal() as db:
            row = db.get(RingRow, ring_id)
            if row is None:
                return None
            res: dict[str, Any] = json.loads(row.data_json)
            return res

    def list_alerts(self, limit: int = 200) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            rows = db.execute(
                select(AlertRow).order_by(AlertRow.id.desc()).limit(limit)
            ).scalars().all()
            return [
                {
                    "id": r.id,
                    "ring_id": r.ring_id,
                    "banks": json.loads(r.banks_json),
                    "num_accounts": r.num_accounts,
                    "amount_at_risk": r.amount_at_risk,
                    "ring_score": r.ring_score,
                    "latency_ms": r.latency_ms,
                    "timestamp_sec": r.timestamp_sec,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    def save_stream_state(self, state_dict: dict[str, Any]) -> None:
        now = datetime.now(UTC).isoformat()
        with self.SessionLocal() as db:
            row = db.get(StreamStateRow, 1)
            lat_json = json.dumps(state_dict.get("latency_ms", {}))
            if row is None:
                db.add(
                    StreamStateRow(
                        id=1,
                        status=str(state_dict["status"]),
                        run_id=str(state_dict["run_id"]),
                        speed=str(state_dict["speed"]),
                        threshold=float(state_dict["threshold"]),
                        local_only=1 if state_dict.get("local_only") else 0,
                        events_processed=int(state_dict.get("events_processed", 0)),
                        alerts_count=int(state_dict.get("alerts_count", 0)),
                        latency_json=lat_json,
                        updated_at=now,
                    )
                )
            else:
                row.status = str(state_dict["status"])
                row.run_id = str(state_dict["run_id"])
                row.speed = str(state_dict["speed"])
                row.threshold = float(state_dict["threshold"])
                row.local_only = 1 if state_dict.get("local_only") else 0
                row.events_processed = int(state_dict.get("events_processed", 0))
                row.alerts_count = int(state_dict.get("alerts_count", 0))
                row.latency_json = lat_json
                row.updated_at = now
            db.commit()

    def clear_stream_data(self) -> None:
        """Clear rings and alerts before a fresh replay."""
        with self.SessionLocal() as db:
            db.query(AlertRow).delete()
            db.query(RingRow).delete()
            db.commit()

    def get_stream_state(self) -> dict[str, Any]:
        with self.SessionLocal() as db:
            row = db.get(StreamStateRow, 1)
            if row is None:
                return {
                    "status": "IDLE",
                    "run_id": "",
                    "speed": "max",
                    "threshold": 0.5,
                    "local_only": False,
                    "events_processed": 0,
                    "alerts_count": 0,
                    "latency_ms": {"p50": 0.0, "p95": 0.0, "p99": 0.0},
                }
            return {
                "status": row.status,
                "run_id": row.run_id,
                "speed": row.speed,
                "threshold": row.threshold,
                "local_only": bool(row.local_only),
                "events_processed": row.events_processed,
                "alerts_count": row.alerts_count,
                "latency_ms": json.loads(row.latency_json),
            }


def get_session_status(db: Session, run_id: str) -> str | None:
    row = db.get(TrainingRunRow, run_id)
    return str(row.status) if row is not None else None

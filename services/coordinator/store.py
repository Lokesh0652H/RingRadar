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


def get_session_status(db: Session, run_id: str) -> str | None:
    row = db.get(TrainingRunRow, run_id)
    return str(row.status) if row is not None else None

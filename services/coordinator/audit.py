"""Append-only, SHA-256 hash-chained audit log."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class AuditBase(DeclarativeBase):
    pass


class AuditLogRow(AuditBase):
    """Immutable append-only audit log entry."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp_utc: Mapped[str] = mapped_column(String, nullable=False)
    actor: Mapped[str] = mapped_column(String, nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)
    target: Mapped[str] = mapped_column(String, nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False)
    prev_hash: Mapped[str] = mapped_column(String, nullable=False)
    entry_hash: Mapped[str] = mapped_column(String, nullable=False)


GENESIS_HASH = "0" * 64


def compute_entry_hash(
    prev_hash: str,
    timestamp_utc: str,
    actor: str,
    action: str,
    target: str,
    details_json: str,
) -> str:
    """Compute SHA-256 link hash for an audit log row."""
    payload = "|".join([prev_hash, timestamp_utc, actor, action, target, details_json])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditStore:
    """SQLite-backed hash-chained audit log."""

    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        AuditBase.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

    def append(
        self,
        actor: str,
        action: str,
        target: str,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append a new hash-chained entry to the audit log."""
        ts = datetime.now(UTC).isoformat()
        details_json = json.dumps(details or {}, sort_keys=True)
        with self.SessionLocal() as db:
            last = db.execute(
                select(AuditLogRow).order_by(AuditLogRow.id.desc()).limit(1)
            ).scalar_one_or_none()
            prev_hash = last.entry_hash if last is not None else GENESIS_HASH
            entry_hash = compute_entry_hash(prev_hash, ts, actor, action, target, details_json)
            row = AuditLogRow(
                timestamp_utc=ts,
                actor=actor,
                action=action,
                target=target,
                details_json=details_json,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return self._to_dict(row)

    def list_entries(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        """Return paged audit log entries (newest first)."""
        with self.SessionLocal() as db:
            rows = db.execute(
                select(AuditLogRow)
                .order_by(AuditLogRow.id.desc())
                .offset(offset)
                .limit(limit)
            ).scalars().all()
            return [self._to_dict(r) for r in rows]

    def verify_chain(self) -> dict[str, Any]:
        """Re-compute the full SHA-256 hash chain and detect any tampering."""
        with self.SessionLocal() as db:
            rows = db.execute(select(AuditLogRow).order_by(AuditLogRow.id.asc())).scalars().all()
            expected_prev = GENESIS_HASH
            for r in rows:
                if r.prev_hash != expected_prev:
                    return {"valid": False, "entries": len(rows), "broken_at_id": r.id, "reason": "prev_hash_mismatch"}
                recomputed = compute_entry_hash(
                    r.prev_hash, r.timestamp_utc, r.actor, r.action, r.target, r.details_json
                )
                if r.entry_hash != recomputed:
                    return {"valid": False, "entries": len(rows), "broken_at_id": r.id, "reason": "entry_hash_mismatch"}
                expected_prev = r.entry_hash
            return {"valid": True, "entries": len(rows), "broken_at_id": None}

    @staticmethod
    def _to_dict(row: AuditLogRow) -> dict[str, Any]:
        return {
            "id": row.id,
            "timestamp_utc": row.timestamp_utc,
            "actor": row.actor,
            "action": row.action,
            "target": row.target,
            "details": json.loads(row.details_json),
            "prev_hash": row.prev_hash,
            "entry_hash": row.entry_hash,
        }

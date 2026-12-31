"""Test-period replay streamer with strict timestamp ordering and per-event latency."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd

from ml.config import ROOT_DIR, load_config
from ml.data.load import load_transactions
from ml.data.partition import assign_logical_banks
from ml.data.tokenize import make_key_token
from ml.logging_setup import setup_logging
from services.coordinator.store import CoordinatorStore
from services.stream.ring_assembler import RingAssembler


def prepare_test_stream_file(force: bool = False) -> Path:
    """Extract and cache the held-out test period transactions sorted by timestamp_sec."""
    cfg = load_config()
    processed_dir = ROOT_DIR / cfg.dataset.processed_dir
    out_csv = processed_dir / "test_stream_events.csv"
    if out_csv.exists() and not force:
        return out_csv

    summary = json.loads((processed_dir / "partition_summary.json").read_text(encoding="utf-8"))
    val_end_sec = int(summary["temporal_boundaries"]["val_end_sec"])

    raw_path = ROOT_DIR / cfg.dataset.raw_dir / cfg.dataset.transactions_file
    df = load_transactions(raw_path)
    df_part, _ = assign_logical_banks(
        df,
        num_banks=cfg.partition.num_banks,
        include_residual_bank=cfg.partition.include_residual_bank,
    )
    test_df = df_part[df_part["timestamp_sec"] > val_end_sec].sort_values("timestamp_sec", kind="mergesort")

    test_df["src_token"] = [
        make_key_token(cfg.consortium_secret, str(k)) for k in test_df["from_key"]
    ]
    test_df["dst_token"] = [
        make_key_token(cfg.consortium_secret, str(k)) for k in test_df["to_key"]
    ]

    out_df = pd.DataFrame(
        {
            "timestamp_sec": test_df["timestamp_sec"].astype(int),
            "src_token": test_df["src_token"],
            "dst_token": test_df["dst_token"],
            "src_bank": test_df["from_logical_bank"],
            "dst_bank": test_df["to_logical_bank"],
            "amount": test_df["Amount Paid"].astype(float),
            "amount_norm": test_df["amount_paid_norm"].astype(float),
            "currency": test_df["Payment Currency"].astype(str),
            "payment_format": test_df["Payment Format"].astype(str),
            "is_cross_bank": test_df["is_cross_logical_bank"].astype(bool),
            "is_laundering": test_df["Is Laundering"].astype(int),
        }
    )
    out_df.to_csv(out_csv, index=False)
    return out_csv


def compute_latency_percentiles(latencies_ms: list[float]) -> dict[str, float]:
    """Compute p50, p95, p99 latency percentiles in milliseconds."""
    if not latencies_ms:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0}
    arr = np.asarray(latencies_ms, dtype=np.float64)
    return {
        "p50": float(np.percentile(arr, 50)),
        "p95": float(np.percentile(arr, 95)),
        "p99": float(np.percentile(arr, 99)),
    }


class ReplayController:
    """Manages background replay execution, speed, threshold, and WebSocket broadcast."""

    def __init__(self, bank_urls: dict[str, str], store: CoordinatorStore) -> None:
        self.bank_urls = bank_urls
        self.store = store
        self.log = setup_logging()
        self.status = "IDLE"
        self.run_id = "bee_eps8_42"
        self.speed = "max"
        self.threshold = 0.5
        self.local_only = False
        self.events_processed = 0
        self.alerts_count = 0
        self.latencies_ms: list[float] = []
        self.events_per_sec = 0.0
        self._stop_flag = False
        self._assembler = RingAssembler(threshold=0.5)
        self.ws_clients: set[Any] = set()

    def set_speed(self, speed: str) -> None:
        self.speed = speed

    def set_threshold(self, threshold: float) -> None:
        self.threshold = threshold
        self._assembler.set_threshold(threshold)

    def stop(self) -> None:
        self._stop_flag = True
        if self.status == "RUNNING":
            self.status = "STOPPED"
            self._persist()

    def _persist(self) -> None:
        self.store.save_stream_state(
            {
                "status": self.status,
                "run_id": self.run_id,
                "speed": self.speed,
                "threshold": self.threshold,
                "local_only": self.local_only,
                "events_processed": self.events_processed,
                "alerts_count": self.alerts_count,
                "latency_ms": compute_latency_percentiles(self.latencies_ms),
            }
        )

    def get_state(self) -> dict[str, Any]:
        if self.events_processed == 0 and self.status == "IDLE":
            persisted = self.store.get_stream_state()
            persisted["events_per_sec"] = 0.0
            return persisted
        return {
            "status": self.status,
            "run_id": self.run_id,
            "speed": self.speed,
            "threshold": self.threshold,
            "local_only": self.local_only,
            "events_processed": self.events_processed,
            "alerts_count": self.alerts_count,
            "events_per_sec": self.events_per_sec,
            "latency_ms": compute_latency_percentiles(self.latencies_ms),
        }

    async def _broadcast(self, msg: dict[str, Any]) -> None:
        dead: list[Any] = []
        payload = json.dumps(msg)
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    async def run_replay(
        self,
        run_id: str,
        speed: str = "max",
        threshold: float = 0.5,
        local_only: bool = False,
        max_events: int = 2000,
        window_seconds: int = 14400,
        reset: bool = True,
    ) -> None:
        """Replay held-out test transactions in timestamp order."""
        if reset:
            self.store.clear_stream_data()
        self.run_id = run_id
        self.speed = speed
        self.threshold = threshold
        self.local_only = local_only
        self.events_processed = 0
        self.alerts_count = 0
        self.latencies_ms = []
        self._stop_flag = False
        self.status = "RUNNING"
        self._assembler = RingAssembler(threshold=threshold, window_seconds=window_seconds)
        self._persist()

        try:
            stream_csv = await asyncio.to_thread(prepare_test_stream_file)
            df = pd.read_csv(stream_csv, nrows=max_events)
            if "timestamp_sec" in df.columns and len(df) > 1:
                # Guarantee strict timestamp order
                assert df["timestamp_sec"].is_monotonic_increasing, "Stream events must be timestamp-ordered"

            t_start = time.perf_counter()
            prev_ts: int | None = None

            async with httpx.AsyncClient(timeout=10.0) as client:
                for row in df.itertuples(index=False):
                    if self._stop_flag:
                        break

                    ts = int(row.timestamp_sec)
                    if prev_ts is not None and self.speed != "max":
                        mult = {"1x": 1.0, "10x": 10.0, "100x": 100.0}.get(self.speed, 100.0)
                        delta = min((ts - prev_ts) / mult, 0.5)
                        if delta > 0:
                            await asyncio.sleep(delta)
                    prev_ts = ts

                    ev_t0 = time.perf_counter()
                    src_bank = str(row.src_bank)
                    dst_bank = str(row.dst_bank)
                    is_cross = bool(row.is_cross_bank) and (not self.local_only)

                    src_url = self.bank_urls[src_bank]
                    dst_url = self.bank_urls[dst_bank]

                    src_resp = await client.post(
                        f"{src_url}/score_event",
                        json={
                            "run_id": self.run_id,
                            "account_token": str(row.src_token),
                            "is_sender": True,
                            "is_cross_bank": is_cross,
                            "amount_norm": float(row.amount_norm),
                            "return_embedding": is_cross,
                        },
                    )
                    src_resp.raise_for_status()
                    src_data = src_resp.json()
                    src_score = float(src_data["score"])
                    rem_emb = src_data.get("boundary_embedding") if is_cross else None

                    dst_resp = await client.post(
                        f"{dst_url}/score_event",
                        json={
                            "run_id": self.run_id,
                            "account_token": str(row.dst_token),
                            "is_sender": False,
                            "is_cross_bank": is_cross,
                            "amount_norm": float(row.amount_norm),
                            "remote_embedding": rem_emb,
                            "return_embedding": False,
                        },
                    )
                    dst_resp.raise_for_status()
                    dst_score = float(dst_resp.json()["score"])

                    cand = self._assembler.ingest_event(
                        src_token=str(row.src_token),
                        dst_token=str(row.dst_token),
                        src_bank=src_bank,
                        dst_bank=dst_bank,
                        src_score=src_score,
                        dst_score=dst_score,
                        amount=float(row.amount),
                        timestamp_sec=ts,
                        currency=str(row.currency),
                        payment_format=str(row.payment_format),
                    )
                    ev_lat_ms = (time.perf_counter() - ev_t0) * 1000.0
                    self.latencies_ms.append(ev_lat_ms)
                    self.events_processed += 1
                    elapsed = max(time.perf_counter() - t_start, 1e-6)
                    self.events_per_sec = self.events_processed / elapsed

                    if cand is not None:
                        ring_dict = cand.to_dict()
                        self.store.upsert_ring(ring_dict)
                        alert = {
                            "ring_id": cand.ring_id,
                            "banks": cand.banks,
                            "num_accounts": len(cand.accounts),
                            "amount_at_risk": cand.amount_at_risk,
                            "ring_score": cand.ring_score,
                            "latency_ms": round(ev_lat_ms, 2),
                            "timestamp_sec": ts,
                        }
                        self.store.add_alert(alert)
                        self.alerts_count += 1
                        await self._broadcast({"type": "alert", "alert": alert, "ring": ring_dict})

                    if self.events_processed % 100 == 0:
                        self._persist()

            if not self._stop_flag:
                self.status = "COMPLETED"
            self._persist()
            self.log.info(
                "Replay %s: %d events, %d alerts, latency_ms=%s",
                self.status,
                self.events_processed,
                self.alerts_count,
                compute_latency_percentiles(self.latencies_ms),
            )
        except Exception as exc:
            self.status = "FAILED"
            self._persist()
            self.log.error("Replay failed: %s", exc)

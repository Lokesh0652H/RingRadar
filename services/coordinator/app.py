"""Coordinator FastAPI service: orchestrates federated rounds over HTTP without raw data."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ml.config import ROOT_DIR, load_config
from ml.eval.metrics import bootstrap_ci, compute_classification_metrics
from ml.federated.fedavg import b64_to_state_dict, state_dict_to_b64, weighted_average_state_dicts
from ml.logging_setup import setup_logging
from ml.models.gnn import RingRadarGNN
from ml.seed import set_seed
from services.coordinator.store import CoordinatorStore


class StartTrainingRequest(BaseModel):
    """Configuration for starting a federated training run."""

    run_id: str | None = None
    mode: str = "fedavg"
    model_type: str = "graphsage"
    hidden_dim: int = 64
    rounds: int = 10
    local_epochs: int = 3
    lr: float = 0.005
    fedprox_mu: float = 0.01
    seed: int = 42


def parse_bank_urls() -> dict[str, str]:
    """Parse RINGRADAR_BANK_URLS env var or fall back to config num_banks on 8101+."""
    env_val = os.getenv("RINGRADAR_BANK_URLS", "").strip()
    if env_val:
        if env_val.startswith("{"):
            parsed = json.loads(env_val)
            return {str(k): str(v) for k, v in parsed.items()}
        out: dict[str, str] = {}
        for item in env_val.split(","):
            bid, url = item.split("=", 1)
            out[bid.strip()] = url.strip()
        return out

    cfg = load_config()
    base_port = int(os.getenv("BANK_BASE_PORT", "8101"))
    return {f"bank_{i}": f"http://127.0.0.1:{base_port + i}" for i in range(cfg.partition.num_banks)}


def create_coordinator_app(
    bank_urls: dict[str, str] | None = None,
    db_path: Path | None = None,
    runs_dir: Path | None = None,
) -> FastAPI:
    """Create the coordinator FastAPI application."""
    log = setup_logging()
    resolved_banks = bank_urls if bank_urls is not None else parse_bank_urls()
    resolved_db = db_path or Path(
        os.getenv("RINGRADAR_COORDINATOR_DB", str(ROOT_DIR / "artifacts" / "coordinator.db"))
    )
    resolved_runs_dir = runs_dir or (ROOT_DIR / "artifacts" / "runs")
    store = CoordinatorStore(resolved_db)
    cancelled_runs: set[str] = set()

    app = FastAPI(title="RingRadar Coordinator", version="0.1.0")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        bank_statuses: dict[str, Any] = {}
        all_ok = True
        async with httpx.AsyncClient(timeout=2.0) as client:
            for bid, url in resolved_banks.items():
                try:
                    resp = await client.get(f"{url}/health")
                    if resp.status_code == 200:
                        bank_statuses[bid] = resp.json()
                    else:
                        all_ok = False
                        bank_statuses[bid] = {"status": "error", "http_status": resp.status_code}
                except Exception as exc:
                    all_ok = False
                    bank_statuses[bid] = {"status": "unreachable", "error": str(exc)}
        return {
            "status": "ok" if all_ok else "degraded",
            "coordinator": "ok",
            "banks": bank_statuses,
        }

    async def _execute_federated_run(run_id: str, req: StartTrainingRequest) -> None:
        set_seed(req.seed)
        try:
            # Query one bank for feature_dim via /health (no raw data)
            feature_dim = 0
            async with httpx.AsyncClient(timeout=5.0) as client:
                for _bid, url in resolved_banks.items():
                    resp = await client.get(f"{url}/health")
                    resp.raise_for_status()
                    info = resp.json()
                    feature_dim = int(info.get("feature_dim", 0))
                    if feature_dim > 0:
                        break
            if feature_dim <= 0:
                raise RuntimeError("No bank reported a valid feature_dim > 0.")

            global_model = RingRadarGNN(
                in_dim=feature_dim,
                hidden_dim=req.hidden_dim,
                model_type=req.model_type,
            )
            global_b64 = state_dict_to_b64(global_model.state_dict())

            async with httpx.AsyncClient(timeout=180.0) as client:
                for rnd in range(1, req.rounds + 1):
                    if run_id in cancelled_runs:
                        store.finish_run(run_id, status="CANCELLED")
                        return

                    t0 = time.perf_counter()
                    updates: list[tuple[dict[str, Any], int]] = []
                    per_bank_rnd: dict[str, Any] = {}
                    bytes_round = 0

                    for bid, url in resolved_banks.items():
                        payload = {
                            "run_id": run_id,
                            "round_num": rnd,
                            "model_type": req.model_type,
                            "hidden_dim": req.hidden_dim,
                            "lr": req.lr,
                            "local_epochs": req.local_epochs,
                            "fedprox_mu": req.fedprox_mu,
                            "seed": req.seed,
                            "global_weights_b64": global_b64,
                        }
                        bytes_round += len(json.dumps(payload).encode("utf-8"))
                        try:
                            resp = await client.post(f"{url}/train_round", json=payload)
                            resp.raise_for_status()
                        except httpx.HTTPError as exc:
                            raise RuntimeError(
                                f"Bank '{bid}' failed during round {rnd}: {exc}"
                            ) from exc

                        bytes_round += len(resp.content)
                        data = resp.json()
                        w_state = b64_to_state_dict(data["weights_b64"])
                        n_samples = int(data["num_samples"])
                        updates.append((w_state, n_samples))
                        per_bank_rnd[bid] = {
                            "num_samples": n_samples,
                            "train_loss": float(data["train_loss"]),
                            "val_pr_auc": float(data["val_pr_auc"]),
                            "val_auc_roc": float(data["val_auc_roc"]),
                        }

                    avg_state = weighted_average_state_dicts(updates)
                    global_b64 = state_dict_to_b64(avg_state)
                    round_time = time.perf_counter() - t0

                    total_n = sum(v["num_samples"] for v in per_bank_rnd.values())
                    avg_loss = sum(v["train_loss"] * v["num_samples"] for v in per_bank_rnd.values()) / max(total_n, 1)
                    avg_val_pr = sum(v["val_pr_auc"] * v["num_samples"] for v in per_bank_rnd.values()) / max(total_n, 1)
                    avg_val_auc = sum(v["val_auc_roc"] * v["num_samples"] for v in per_bank_rnd.values()) / max(total_n, 1)

                    store.add_round_metric(
                        run_id=run_id,
                        round_num=rnd,
                        avg_train_loss=avg_loss,
                        val_pr_auc=avg_val_pr,
                        val_auc_roc=avg_val_auc,
                        epsilon_spent=0.0,
                        bytes_exchanged=bytes_round,
                        round_time_sec=round_time,
                        per_bank=per_bank_rnd,
                    )
                    log.info(
                        "[%s] Round %d/%d | loss=%.4f | val_pr_auc=%.4f | val_auc=%.4f | %.2fs",
                        run_id,
                        rnd,
                        req.rounds,
                        avg_loss,
                        avg_val_pr,
                        avg_val_auc,
                        round_time,
                    )

                # Final test evaluation across banks
                all_y: list[np.ndarray[Any, np.dtype[np.int64]]] = []
                all_p: list[np.ndarray[Any, np.dtype[np.float64]]] = []
                per_bank_test: dict[str, Any] = {}
                thresholds: list[float] = []

                for bid, url in resolved_banks.items():
                    resp = await client.post(
                        f"{url}/evaluate",
                        json={
                            "model_type": req.model_type,
                            "hidden_dim": req.hidden_dim,
                            "weights_b64": global_b64,
                        },
                    )
                    resp.raise_for_status()
                    ev = resp.json()
                    per_bank_test[bid] = {
                        "val_tuned_threshold": ev["val_tuned_threshold"],
                        "test_metrics": ev["test_metrics"],
                    }
                    thresholds.append(float(ev["val_tuned_threshold"]))
                    all_y.append(np.array(ev["y_test"], dtype=np.int64))
                    all_p.append(np.array(ev["p_test"], dtype=np.float64))

                y_pooled = np.concatenate(all_y)
                p_pooled = np.concatenate(all_p)
                mean_thr = float(np.mean(thresholds))
                pooled_metrics = await asyncio.to_thread(
                    compute_classification_metrics, y_pooled, p_pooled, threshold=mean_thr
                )
                pooled_ci = await asyncio.to_thread(
                    bootstrap_ci, y_pooled, p_pooled, threshold=mean_thr, n_resamples=1000, seed=req.seed
                )

                run_dir = resolved_runs_dir / run_id
                run_dir.mkdir(parents=True, exist_ok=True)
                import torch

                torch.save(b64_to_state_dict(global_b64), run_dir / "global_model.pt")
                np.savez_compressed(run_dir / "test_predictions.npz", y_true=y_pooled, y_prob=p_pooled)

                run_data = store.get_run(run_id)
                result_doc = {
                    "run_id": run_id,
                    "mode": req.mode,
                    "seed": req.seed,
                    "config": req.model_dump(),
                    "pooled_test_metrics": pooled_metrics,
                    "pooled_bootstrap_ci": pooled_ci,
                    "per_bank": per_bank_test,
                    "rounds": run_data["rounds"] if run_data else [],
                }
                with (run_dir / "metrics.json").open("w", encoding="utf-8") as fh:
                    json.dump(result_doc, fh, indent=2)

                store.finish_run(run_id, status="COMPLETED", metrics=result_doc)
                log.info(
                    "[%s COMPLETED] AUC-ROC=%.4f | PR-AUC=%.4f | P@R10=%.4f",
                    run_id,
                    pooled_metrics["auc_roc"],
                    pooled_metrics["pr_auc"],
                    pooled_metrics["p_at_r10"],
                )
        except Exception as exc:
            log.error("[%s FAILED] %s", run_id, exc)
            store.finish_run(run_id, status="FAILED", error_message=str(exc))

    @app.post("/training/runs")
    async def start_run(req: StartTrainingRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
        run_id = req.run_id or f"{req.mode}_{req.seed}_{int(time.time())}"
        cancelled_runs.discard(run_id)
        store.create_run(run_id=run_id, mode=req.mode, config=req.model_dump())
        background_tasks.add_task(_execute_federated_run, run_id, req)
        return {"run_id": run_id, "status": "RUNNING"}

    @app.get("/training/runs")
    def list_runs() -> list[dict[str, Any]]:
        return store.list_runs()

    @app.get("/training/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        row = store.get_run(run_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
        return row

    @app.post("/training/runs/{run_id}/cancel")
    def cancel_run(run_id: str) -> dict[str, str]:
        cancelled_runs.add(run_id)
        return {"run_id": run_id, "status": "CANCELLING"}

    @app.get("/training/runs/{run_id}/stream")
    async def stream_run(run_id: str) -> StreamingResponse:
        async def event_gen() -> AsyncGenerator[str, None]:
            sent_rounds = 0
            while True:
                row = store.get_run(run_id)
                if row is None:
                    yield f"event: error\ndata: {json.dumps({'detail': 'Run not found'})}\n\n"
                    return
                rounds = row.get("rounds", [])
                while sent_rounds < len(rounds):
                    yield f"event: round\ndata: {json.dumps(rounds[sent_rounds])}\n\n"
                    sent_rounds += 1
                if row["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    yield f"event: done\ndata: {json.dumps({'status': row['status'], 'error': row.get('error_message')})}\n\n"
                    return
                await asyncio.sleep(0.5)

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    return app


app = create_coordinator_app()

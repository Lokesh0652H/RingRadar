"""RingRadar Gateway API (port 8000): unified REST/WebSocket facade for the frontend."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from typing import Any

import httpx
import pandas as pd
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from ml.config import ROOT_DIR, load_config
from ml.data.prepare import prepare_all
from ml.eval.benchmark import generate_benchmark_report
from ml.logging_setup import setup_logging
from ml.privacy.attacks import run_all_privacy_attacks


class DataPrepareRequest(BaseModel):
    """Parameters for running data partitioning, split, and feature extraction."""

    dataset: str = "HI-Small"
    num_banks: int = 4
    train_ratio: float = 0.60
    val_ratio: float = 0.20
    test_ratio: float = 0.20


class SettingsUpdateRequest(BaseModel):
    """Configurable runtime settings."""

    num_banks: int | None = None
    score_threshold: float | None = None
    ring_window_seconds: int | None = None
    seed: int | None = None


def create_gateway_app(coordinator_url: str | None = None) -> FastAPI:
    """Create the RingRadar Gateway FastAPI application."""
    log = setup_logging()
    coord_url: str = coordinator_url or os.getenv("RINGRADAR_COORDINATOR_URL") or "http://127.0.0.1:8001"
    job_state: dict[str, Any] = {
        "data_prepare": {"status": "IDLE", "message": ""},
        "benchmark": {"status": "IDLE", "message": ""},
        "privacy_attack": {"status": "IDLE", "message": ""},
    }
    runtime_settings: dict[str, Any] = {
        "num_banks": load_config().partition.num_banks,
        "score_threshold": load_config().detection.score_threshold,
        "ring_window_seconds": load_config().detection.ring_window_seconds,
        "seed": load_config().seed,
    }

    app = FastAPI(title="RingRadar Gateway API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{coord_url}/health")
                coord_data = r.json() if r.status_code == 200 else {"status": "error"}
        except Exception as exc:
            coord_data = {"status": "unreachable", "error": str(exc), "banks": {}}
        return {
            "status": "ok" if coord_data.get("status") == "ok" else "degraded",
            "gateway": "ok",
            "coordinator": coord_data.get("coordinator", coord_data.get("status")),
            "banks": coord_data.get("banks", {}),
        }

    @app.get("/datasets")
    def get_datasets() -> dict[str, Any]:
        cfg = load_config()
        raw_dir = ROOT_DIR / cfg.dataset.raw_dir
        manifest_path = raw_dir / "MANIFEST.json"
        profile_path = ROOT_DIR / "artifacts" / "data_profile.json"
        part_path = ROOT_DIR / cfg.dataset.processed_dir / "partition_summary.json"
        trans_path = raw_dir / cfg.dataset.transactions_file

        preview_rows: list[dict[str, Any]] = []
        if trans_path.exists():
            df_prev = pd.read_csv(trans_path, nrows=20)
            preview_rows = df_prev.to_dict(orient="records")

        return {
            "dataset": cfg.dataset.name,
            "manifest": json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None,
            "profile": json.loads(profile_path.read_text(encoding="utf-8")) if profile_path.exists() else None,
            "partition": json.loads(part_path.read_text(encoding="utf-8")) if part_path.exists() else None,
            "preview_rows": preview_rows,
            "prepare_status": job_state["data_prepare"],
        }

    async def _run_prepare(req: DataPrepareRequest) -> None:
        job_state["data_prepare"] = {"status": "RUNNING", "message": "Preparing shards..."}
        try:
            cfg = load_config()
            cfg.partition.num_banks = req.num_banks
            cfg.split.train_ratio = req.train_ratio
            cfg.split.val_ratio = req.val_ratio
            cfg.split.test_ratio = req.test_ratio
            await asyncio.to_thread(prepare_all, cfg)
            job_state["data_prepare"] = {"status": "COMPLETED", "message": "Partitioned and extracted features."}
        except Exception as exc:
            log.error("Data prepare failed: %s", exc)
            job_state["data_prepare"] = {"status": "FAILED", "message": str(exc)}

    @app.post("/data/prepare")
    async def post_data_prepare(req: DataPrepareRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
        background_tasks.add_task(_run_prepare, req)
        return {"status": "RUNNING"}

    @app.get("/partition/summary")
    def get_partition_summary() -> dict[str, Any]:
        cfg = load_config()
        part_path = ROOT_DIR / cfg.dataset.processed_dir / "partition_summary.json"
        if not part_path.exists():
            raise HTTPException(status_code=404, detail="Partition summary not found.")
        res: dict[str, Any] = json.loads(part_path.read_text(encoding="utf-8"))
        return res

    @app.get("/training/runs")
    async def list_training_runs() -> list[dict[str, Any]]:
        runs_by_id: dict[str, dict[str, Any]] = {}
        # Load all stored runs from artifacts/runs/*/metrics.json
        runs_dir = ROOT_DIR / "artifacts" / "runs"
        if runs_dir.exists():
            for mfile in sorted(runs_dir.glob("*/metrics.json")):
                try:
                    data = json.loads(mfile.read_text(encoding="utf-8"))
                    rid = str(data.get("run_id", mfile.parent.name))
                    runs_by_id[rid] = {
                        "run_id": rid,
                        "mode": data.get("mode", "unknown"),
                        "status": "COMPLETED",
                        "seed": data.get("seed", 42),
                        "config": data.get("config", {}),
                        "metrics": data,
                    }
                except Exception:
                    pass

        # Overlay live/queued runs from coordinator
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{coord_url}/training/runs")
                if r.status_code == 200:
                    for item in r.json():
                        rid = str(item["run_id"])
                        if item.get("status") != "COMPLETED" or rid not in runs_by_id:
                            runs_by_id[rid] = item
        except Exception:
            pass

        return sorted(runs_by_id.values(), key=lambda x: str(x["run_id"]))

    @app.get("/training/runs/{run_id}")
    async def get_training_run(run_id: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{coord_url}/training/runs/{run_id}")
                if r.status_code == 200:
                    data: dict[str, Any] = r.json()
                    return data
        except Exception:
            pass
        mfile = ROOT_DIR / "artifacts" / "runs" / run_id / "metrics.json"
        if mfile.exists():
            mdata = json.loads(mfile.read_text(encoding="utf-8"))
            return {
                "run_id": run_id,
                "mode": mdata.get("mode", "unknown"),
                "status": "COMPLETED",
                "config": mdata.get("config", {}),
                "metrics": mdata,
                "rounds": mdata.get("rounds", []),
            }
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

    @app.post("/training/runs")
    async def start_training_run(request: Request) -> Any:
        body = await request.json()
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(f"{coord_url}/training/runs", json=body)
            if r.status_code >= 400:
                raise HTTPException(status_code=r.status_code, detail=r.text)
            return r.json()

    @app.post("/training/runs/{run_id}/cancel")
    async def cancel_training_run(run_id: str) -> Any:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.post(f"{coord_url}/training/runs/{run_id}/cancel")
            return r.json()

    @app.get("/training/runs/{run_id}/stream")
    async def stream_training_run(run_id: str) -> StreamingResponse:
        async def proxy_sse() -> Any:
            async with httpx.AsyncClient(timeout=None) as client, client.stream(
                "GET", f"{coord_url}/training/runs/{run_id}/stream"
            ) as resp:
                async for chunk in resp.aiter_text():
                    yield chunk

        return StreamingResponse(proxy_sse(), media_type="text/event-stream")

    async def _proxy_coord(method: str, path: str, body: Any = None) -> Any:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.request(method, f"{coord_url}{path}", json=body)
            if r.status_code >= 400:
                raise HTTPException(status_code=r.status_code, detail=r.text)
            return r.json()

    @app.post("/stream/start")
    async def stream_start(request: Request) -> Any:
        return await _proxy_coord("POST", "/stream/start", await request.json())

    @app.post("/stream/stop")
    async def stream_stop() -> Any:
        return await _proxy_coord("POST", "/stream/stop")

    @app.post("/stream/speed")
    async def stream_speed(request: Request) -> Any:
        return await _proxy_coord("POST", "/stream/speed", await request.json())

    @app.get("/stream/state")
    async def stream_state() -> Any:
        return await _proxy_coord("GET", "/stream/state")

    @app.get("/alerts")
    async def get_alerts(limit: int = 200) -> Any:
        return await _proxy_coord("GET", f"/alerts?limit={limit}")

    @app.get("/rings")
    async def get_rings(limit: int = 100) -> Any:
        return await _proxy_coord("GET", f"/rings?limit={limit}")

    @app.get("/rings/{ring_id}")
    async def get_ring(ring_id: str) -> Any:
        return await _proxy_coord("GET", f"/rings/{ring_id}")

    @app.get("/accounts/{token}")
    async def get_account(token: str, run_id: str = "bee_eps8_42") -> Any:
        return await _proxy_coord("GET", f"/accounts/{token}?run_id={run_id}")

    @app.post("/accounts/{token}/reveal")
    async def reveal_account(token: str) -> Any:
        return await _proxy_coord("POST", f"/accounts/{token}/reveal")

    @app.post("/rings/{ring_id}/freeze-recommendation")
    async def freeze_rec(ring_id: str, request: Request) -> Any:
        return await _proxy_coord("POST", f"/rings/{ring_id}/freeze-recommendation", await request.json())

    @app.get("/advisories")
    async def list_advisories(bank_id: str | None = None) -> Any:
        q = f"?bank_id={bank_id}" if bank_id else ""
        return await _proxy_coord("GET", f"/advisories{q}")

    @app.patch("/advisories/{advisory_id}")
    async def patch_advisory(advisory_id: str, request: Request) -> Any:
        return await _proxy_coord("PATCH", f"/advisories/{advisory_id}", await request.json())

    @app.get("/audit")
    async def get_audit(limit: int = 100, offset: int = 0) -> Any:
        return await _proxy_coord("GET", f"/audit?limit={limit}&offset={offset}")

    @app.get("/audit/verify")
    async def verify_audit() -> Any:
        return await _proxy_coord("GET", "/audit/verify")

    async def _run_benchmark_bg() -> None:
        job_state["benchmark"] = {"status": "RUNNING", "message": "Running benchmark..."}
        try:
            await asyncio.to_thread(generate_benchmark_report, None, None, True)
            job_state["benchmark"] = {"status": "COMPLETED", "message": "Benchmark complete."}
        except Exception as exc:
            job_state["benchmark"] = {"status": "FAILED", "message": str(exc)}

    @app.post("/benchmark/run")
    async def run_benchmark(background_tasks: BackgroundTasks) -> dict[str, Any]:
        background_tasks.add_task(_run_benchmark_bg)
        return {"status": "RUNNING"}

    @app.get("/benchmark/results")
    def get_benchmark_results() -> dict[str, Any]:
        summary_path = ROOT_DIR / "artifacts" / "benchmark" / "summary.json"
        stream_eval_path = ROOT_DIR / "artifacts" / "stream_eval.json"
        return {
            "status": job_state["benchmark"],
            "summary": json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else None,
            "stream_eval": json.loads(stream_eval_path.read_text(encoding="utf-8")) if stream_eval_path.exists() else None,
        }

    async def _run_privacy_bg() -> None:
        job_state["privacy_attack"] = {"status": "RUNNING", "message": "Running leakage attacks..."}
        try:
            await asyncio.to_thread(run_all_privacy_attacks, None)
            job_state["privacy_attack"] = {"status": "COMPLETED", "message": "Attacks complete."}
        except Exception as exc:
            job_state["privacy_attack"] = {"status": "FAILED", "message": str(exc)}

    @app.post("/privacy/attack")
    async def run_privacy_attack(background_tasks: BackgroundTasks) -> dict[str, Any]:
        background_tasks.add_task(_run_privacy_bg)
        return {"status": "RUNNING"}

    @app.get("/privacy/results")
    def get_privacy_results() -> dict[str, Any]:
        leakage_path = ROOT_DIR / "artifacts" / "privacy" / "leakage_results.json"
        return {
            "status": job_state["privacy_attack"],
            "results": json.loads(leakage_path.read_text(encoding="utf-8")) if leakage_path.exists() else None,
        }

    @app.get("/export/report/{run_id}")
    def export_report(run_id: str) -> FileResponse:
        reports_dir = ROOT_DIR / "artifacts" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = reports_dir / f"{run_id}_report.pdf"

        mfile = ROOT_DIR / "artifacts" / "runs" / run_id / "metrics.json"
        if not mfile.exists() and run_id != "benchmark":
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

        c = canvas.Canvas(str(pdf_path), pagesize=letter)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, 750, f"RingRadar Verification Report: {run_id}")
        c.setFont("Helvetica", 10)
        c.drawString(50, 730, "Dataset: HI-Small (Synthetic, UPI-style benchmark - not real Indian bank data)")

        y = 700
        if mfile.exists():
            data = json.loads(mfile.read_text(encoding="utf-8"))
            pm = data.get("pooled_test_metrics", {})
            c.setFont("Helvetica-Bold", 12)
            c.drawString(50, y, "Pooled Test Metrics:")
            y -= 20
            c.setFont("Helvetica", 10)
            for k in ("auc_roc", "pr_auc", "p_at_r10", "p_at_k50", "f1", "threshold"):
                if k in pm:
                    c.drawString(65, y, f"{k}: {float(pm[k]):.4f}")
                    y -= 15

        summary_path = ROOT_DIR / "artifacts" / "benchmark" / "summary.json"
        if summary_path.exists():
            y -= 15
            c.setFont("Helvetica-Bold", 12)
            c.drawString(50, y, "Benchmark Summary (Mean +/- Std across 3 seeds):")
            y -= 18
            c.setFont("Helvetica", 9)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            for g in summary.get("groups", []):
                m = g["metrics"]
                line = (
                    f"{g['label']} (eps={g['epsilon']}): "
                    f"AUC={m['auc_roc']['mean']:.4f}, PR-AUC={m['pr_auc']['mean']:.4f}, "
                    f"P@R10={m['p_at_r10']['mean']:.4f}"
                )
                c.drawString(60, y, line[:95])
                y -= 14
                if y < 80:
                    c.showPage()
                    y = 750

        c.save()
        return FileResponse(str(pdf_path), media_type="application/pdf", filename=pdf_path.name)

    @app.get("/settings")
    def get_settings() -> dict[str, Any]:
        return runtime_settings

    @app.patch("/settings")
    def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
        for k, v in req.model_dump(exclude_none=True).items():
            runtime_settings[k] = v
        return runtime_settings

    @app.post("/settings/reset")
    def reset_all_runs() -> dict[str, str]:
        runs_dir = ROOT_DIR / "artifacts" / "runs"
        if runs_dir.exists():
            for child in runs_dir.iterdir():
                if child.is_dir():
                    shutil.rmtree(child)
        return {"status": "reset_complete"}

    @app.websocket("/ws/alerts")
    async def ws_alerts(websocket: WebSocket) -> None:
        await websocket.accept()
        ws_coord = coord_url.replace("http://", "ws://").replace("https://", "wss://") + "/ws/alerts"
        try:
            import websockets

            async with websockets.connect(ws_coord) as upstream:
                async def fwd_up() -> None:
                    async for msg in upstream:
                        await websocket.send_text(str(msg))

                async def fwd_down() -> None:
                    while True:
                        txt = await websocket.receive_text()
                        await upstream.send(txt)

                await asyncio.gather(fwd_up(), fwd_down())
        except WebSocketDisconnect:
            pass
        except Exception:
            await websocket.close()

    return app


app = create_gateway_app()

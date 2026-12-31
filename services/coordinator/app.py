"""Coordinator FastAPI service: orchestrates federated rounds over HTTP without raw data."""

from __future__ import annotations

import asyncio
import json
import math
import os
import time
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import torch
from fastapi import BackgroundTasks, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ml.config import ROOT_DIR, load_config
from ml.eval.metrics import bootstrap_ci, compute_classification_metrics
from ml.federated.fedavg import (
    b64_to_state_dict,
    b64_to_tensor,
    state_dict_to_b64,
    tensor_to_b64,
    weighted_average_state_dicts,
)
from ml.logging_setup import setup_logging
from ml.models.gnn import RingRadarGNN
from ml.privacy.dp import RDPAccountant, calibrate_noise_multiplier
from ml.seed import set_seed
from services.coordinator.audit import AuditStore
from services.coordinator.store import CoordinatorStore
from services.stream.replay import ReplayController


class FreezeRequest(BaseModel):
    """Optional note when generating freeze recommendations for a ring."""

    note: str = ""
    run_id: str = "bee_eps8_42"


class AdvisoryPatchRequest(BaseModel):
    """Forward advisory status update to the owning bank."""

    bank_id: str | None = None
    status: str
    note: str | None = None


class StreamStartRequest(BaseModel):
    """Configuration for starting live test-period replay."""

    run_id: str = "bee_eps8_42"
    speed: str = "max"
    threshold: float = 0.45
    local_only: bool = False
    max_events: int = 3000
    window_seconds: int = 14400


class StreamSpeedRequest(BaseModel):
    """Update replay speed or threshold live."""

    speed: str | None = None
    threshold: float | None = None


class StartTrainingRequest(BaseModel):
    """Configuration for starting a federated training run."""

    run_id: str | None = None
    mode: str = "fedavg"  # "fedavg" or "federated" (FedAvg + BEE + DP)
    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16
    rounds: int = 10
    local_epochs: int = 3
    lr: float = 0.005
    fedprox_mu: float = 0.01
    epsilon: float | None = 4.0
    delta: float = 1e-5
    clip_norm: float = 1.0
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
    audit_store = AuditStore(resolved_db)
    cancelled_runs: set[str] = set()
    replay = ReplayController(bank_urls=resolved_banks, store=store)

    def _lookup_token_bank(token: str) -> str | None:
        tok_dir_path = ROOT_DIR / "data" / "processed" / "token_directory.json"
        if tok_dir_path.exists():
            if not hasattr(app.state, "token_dir"):
                app.state.token_dir = json.loads(tok_dir_path.read_text(encoding="utf-8"))
            found = app.state.token_dir.get(token)
            if found is not None:
                return str(found)
        return None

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

    async def _exchange_boundary_embeddings(
        client: httpx.AsyncClient,
        req: StartTrainingRequest,
        global_b64: str,
        noise_multiplier: float,
        split: str,
        seed_offset: int,
    ) -> tuple[dict[str, tuple[list[str], str]], int]:
        """Collect DP boundary embeddings from all banks and route requested tokens back."""
        token_to_vec: dict[str, torch.Tensor] = {}
        needed_by_bank: dict[str, list[str]] = {}
        total_bytes = 0

        for bid, url in resolved_banks.items():
            payload = {
                "model_type": req.model_type,
                "hidden_dim": req.hidden_dim,
                "embed_dim": req.embed_dim,
                "weights_b64": global_b64,
                "clip_norm": req.clip_norm,
                "noise_multiplier": noise_multiplier,
                "seed": req.seed + seed_offset,
                "split": split,
            }
            resp = await client.post(f"{url}/boundary_embeddings", json=payload)
            resp.raise_for_status()
            total_bytes += len(resp.content)
            data = resp.json()
            needed_by_bank[bid] = list(data["needed_remote_tokens"])
            emb = b64_to_tensor(data["embeddings_b64"])
            for idx, tok in enumerate(data["tokens"]):
                token_to_vec[str(tok)] = emb[idx]

        routed: dict[str, tuple[list[str], str]] = {}
        for bid, needed in needed_by_bank.items():
            matched_toks: list[str] = []
            matched_vecs: list[torch.Tensor] = []
            for tok in needed:
                vec = token_to_vec.get(tok)
                if vec is not None:
                    matched_toks.append(tok)
                    matched_vecs.append(vec)
            if matched_vecs:
                stacked = torch.stack(matched_vecs, dim=0)
                routed[bid] = (matched_toks, tensor_to_b64(stacked))
            else:
                routed[bid] = ([], "")
        return routed, total_bytes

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
                embed_dim=req.embed_dim,
                model_type=req.model_type,
            )
            global_b64 = state_dict_to_b64(global_model.state_dict())

            use_bee = req.mode == "federated"
            noise_mult = (
                calibrate_noise_multiplier(req.epsilon, delta=req.delta, steps=req.rounds)
                if use_bee
                else 0.0
            )
            accountant = RDPAccountant()

            async with httpx.AsyncClient(timeout=180.0) as client:
                for rnd in range(1, req.rounds + 1):
                    if run_id in cancelled_runs:
                        store.finish_run(run_id, status="CANCELLED")
                        return

                    t0 = time.perf_counter()
                    updates: list[tuple[dict[str, Any], int]] = []
                    per_bank_rnd: dict[str, Any] = {}
                    bytes_round = 0

                    routed_tr: dict[str, tuple[list[str], str]] = {}
                    routed_va: dict[str, tuple[list[str], str]] = {}
                    if use_bee:
                        routed_tr, b_tr = await _exchange_boundary_embeddings(
                            client, req, global_b64, noise_mult, split="train", seed_offset=rnd * 10
                        )
                        routed_va, b_va = await _exchange_boundary_embeddings(
                            client, req, global_b64, noise_mult, split="val", seed_offset=rnd * 10 + 1
                        )
                        bytes_round += b_tr + b_va
                        accountant.step(noise_multiplier=noise_mult, num_steps=1)

                    for bid, url in resolved_banks.items():
                        rem_tok_tr, rem_emb_tr = routed_tr.get(bid, ([], ""))
                        rem_tok_va, rem_emb_va = routed_va.get(bid, ([], ""))
                        payload = {
                            "run_id": run_id,
                            "round_num": rnd,
                            "model_type": req.model_type,
                            "hidden_dim": req.hidden_dim,
                            "embed_dim": req.embed_dim,
                            "lr": req.lr,
                            "local_epochs": req.local_epochs,
                            "fedprox_mu": req.fedprox_mu,
                            "seed": req.seed,
                            "global_weights_b64": global_b64,
                            "remote_tokens": rem_tok_tr or None,
                            "remote_embeddings_b64": rem_emb_tr or None,
                            "val_remote_tokens": rem_tok_va or None,
                            "val_remote_embeddings_b64": rem_emb_va or None,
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
                    eps_spent = (
                        accountant.get_epsilon(delta=req.delta)
                        if (use_bee and noise_mult > 0.0)
                        else (float("inf") if use_bee else 0.0)
                    )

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
                        epsilon_spent=0.0 if math.isinf(eps_spent) else eps_spent,
                        bytes_exchanged=bytes_round,
                        round_time_sec=round_time,
                        per_bank=per_bank_rnd,
                    )
                    log.info(
                        "[%s] Round %d/%d | loss=%.4f | val_pr_auc=%.4f | val_auc=%.4f | eps=%.2f | %.2fs",
                        run_id,
                        rnd,
                        req.rounds,
                        avg_loss,
                        avg_val_pr,
                        avg_val_auc,
                        eps_spent,
                        round_time,
                    )

                # Final test evaluation across banks
                routed_val_final: dict[str, tuple[list[str], str]] = {}
                routed_test_final: dict[str, tuple[list[str], str]] = {}
                if use_bee:
                    routed_val_final, _ = await _exchange_boundary_embeddings(
                        client, req, global_b64, noise_mult, split="val", seed_offset=9991
                    )
                    routed_test_final, _ = await _exchange_boundary_embeddings(
                        client, req, global_b64, noise_mult, split="test", seed_offset=9992
                    )

                all_y: list[np.ndarray[Any, np.dtype[np.int64]]] = []
                all_p: list[np.ndarray[Any, np.dtype[np.float64]]] = []
                per_bank_test: dict[str, Any] = {}
                thresholds: list[float] = []

                for bid, url in resolved_banks.items():
                    v_tok, v_emb = routed_val_final.get(bid, ([], ""))
                    t_tok, t_emb = routed_test_final.get(bid, ([], ""))
                    resp = await client.post(
                        f"{url}/evaluate",
                        json={
                            "model_type": req.model_type,
                            "hidden_dim": req.hidden_dim,
                            "embed_dim": req.embed_dim,
                            "weights_b64": global_b64,
                            "val_remote_tokens": v_tok or None,
                            "val_remote_embeddings_b64": v_emb or None,
                            "test_remote_tokens": t_tok or None,
                            "test_remote_embeddings_b64": t_emb or None,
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
                    bootstrap_ci, y_pooled, p_pooled, threshold=mean_thr, n_resamples=200, seed=req.seed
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

    @app.post("/stream/start")
    async def stream_start(req: StreamStartRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
        background_tasks.add_task(
            replay.run_replay,
            run_id=req.run_id,
            speed=req.speed,
            threshold=req.threshold,
            local_only=req.local_only,
            max_events=req.max_events,
            window_seconds=req.window_seconds,
        )
        return {"status": "STARTING", "run_id": req.run_id}

    @app.post("/stream/stop")
    def stream_stop() -> dict[str, Any]:
        replay.stop()
        return replay.get_state()

    @app.post("/stream/speed")
    def stream_speed(req: StreamSpeedRequest) -> dict[str, Any]:
        if req.speed is not None:
            replay.set_speed(req.speed)
        if req.threshold is not None:
            replay.set_threshold(req.threshold)
        return replay.get_state()

    @app.get("/stream/state")
    def stream_state() -> dict[str, Any]:
        return replay.get_state()

    @app.get("/alerts")
    def get_alerts(limit: int = 200) -> list[dict[str, Any]]:
        return store.list_alerts(limit=limit)

    @app.get("/rings")
    def get_rings(limit: int = 100) -> list[dict[str, Any]]:
        return store.list_rings(limit=limit)

    @app.get("/rings/{ring_id}")
    def get_ring(ring_id: str) -> dict[str, Any]:
        ring = store.get_ring(ring_id)
        if ring is None:
            raise HTTPException(status_code=404, detail=f"Ring not found: {ring_id}")
        return ring

    @app.websocket("/ws/alerts")
    async def ws_alerts(websocket: WebSocket) -> None:
        await websocket.accept()
        replay.ws_clients.add(websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            replay.ws_clients.discard(websocket)

    @app.get("/accounts/{token}")
    async def get_account_profile(token: str, run_id: str = "bee_eps8_42") -> dict[str, Any]:
        bank_id = _lookup_token_bank(token)
        async with httpx.AsyncClient(timeout=10.0) as client:
            if bank_id and bank_id in resolved_banks:
                resp = await client.post(
                    f"{resolved_banks[bank_id]}/explain",
                    json={"run_id": run_id, "account_token": token},
                )
                if resp.status_code == 200:
                    data: dict[str, Any] = resp.json()
                    return data
            for bid, url in resolved_banks.items():
                resp = await client.post(f"{url}/explain", json={"run_id": run_id, "account_token": token})
                if resp.status_code == 200:
                    data = resp.json()
                    data["bank_id"] = bid
                    return data
        raise HTTPException(status_code=404, detail=f"Account token not found: {token}")

    @app.post("/accounts/{token}/reveal")
    async def reveal_account(token: str, actor: str = "investigator") -> dict[str, Any]:
        bank_id = _lookup_token_bank(token)
        async with httpx.AsyncClient(timeout=10.0) as client:
            if bank_id and bank_id in resolved_banks:
                resp = await client.post(f"{resolved_banks[bank_id]}/accounts/{token}/reveal")
                if resp.status_code == 200:
                    res: dict[str, Any] = resp.json()
                    audit_store.append(
                        actor=actor,
                        action="ACCOUNT_REVEAL",
                        target=token,
                        details={"bank_id": bank_id},
                    )
                    return res
            for bid, url in resolved_banks.items():
                resp = await client.post(f"{url}/accounts/{token}/reveal")
                if resp.status_code == 200:
                    res = resp.json()
                    audit_store.append(
                        actor=actor,
                        action="ACCOUNT_REVEAL",
                        target=token,
                        details={"bank_id": bid},
                    )
                    return res
        raise HTTPException(status_code=404, detail=f"Account token not found: {token}")

    @app.post("/rings/{ring_id}/freeze-recommendation")
    async def freeze_recommendation(ring_id: str, req: FreezeRequest) -> dict[str, Any]:
        ring = store.get_ring(ring_id)
        if ring is None:
            raise HTTPException(status_code=404, detail=f"Ring not found: {ring_id}")

        node_banks: dict[str, str] = ring.get("node_banks", {})
        by_bank: dict[str, list[str]] = {}
        for tok in ring.get("accounts", []):
            bid = node_banks.get(tok) or _lookup_token_bank(tok) or "bank_0"
            by_bank.setdefault(bid, []).append(tok)

        created: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=10.0) as client:
            for bid, accts in by_bank.items():
                url = resolved_banks.get(bid)
                if not url:
                    continue
                # Fetch reason codes for the first account at this bank
                reasons: list[dict[str, Any]] = []
                expl_resp = await client.post(
                    f"{url}/explain",
                    json={"run_id": req.run_id, "account_token": accts[0]},
                )
                if expl_resp.status_code == 200:
                    reasons = expl_resp.json().get("reason_codes", [])

                adv_resp = await client.post(
                    f"{url}/advisories",
                    json={
                        "ring_id": ring_id,
                        "accounts": accts,
                        "confidence": float(ring["ring_score"]),
                        "amount_at_risk": float(ring["amount_at_risk"]),
                        "reason_codes": reasons,
                        "note": req.note,
                    },
                )
                adv_resp.raise_for_status()
                adv_data = adv_resp.json()
                created.append(adv_data)
                audit_store.append(
                    actor="investigator",
                    action="FREEZE_RECOMMENDATION_CREATED",
                    target=adv_data["advisory_id"],
                    details={"ring_id": ring_id, "bank_id": bid, "accounts": accts},
                )

        return {"ring_id": ring_id, "advisories": created}

    @app.get("/advisories")
    async def list_all_advisories(bank_id: str | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=5.0) as client:
            for bid, url in resolved_banks.items():
                if bank_id and bid != bank_id:
                    continue
                try:
                    r = await client.get(f"{url}/advisories")
                    if r.status_code == 200:
                        out.extend(r.json())
                except Exception:
                    pass
        return sorted(out, key=lambda d: str(d.get("created_at", "")), reverse=True)

    @app.patch("/advisories/{advisory_id}")
    async def patch_advisory(advisory_id: str, req: AdvisoryPatchRequest) -> dict[str, Any]:
        targets = (
            {req.bank_id: resolved_banks[req.bank_id]}
            if req.bank_id and req.bank_id in resolved_banks
            else resolved_banks
        )
        async with httpx.AsyncClient(timeout=5.0) as client:
            for bid, url in targets.items():
                r = await client.patch(
                    f"{url}/advisories/{advisory_id}",
                    json={"status": req.status, "note": req.note},
                )
                if r.status_code == 200:
                    updated: dict[str, Any] = r.json()
                    audit_store.append(
                        actor=bid,
                        action="ADVISORY_STATE_CHANGE",
                        target=advisory_id,
                        details={"status": updated["status"]},
                    )
                    return updated
                if r.status_code == 409:
                    raise HTTPException(status_code=409, detail=r.json().get("detail", "Illegal transition"))
        raise HTTPException(status_code=404, detail=f"Advisory not found: {advisory_id}")

    @app.get("/audit")
    def get_audit(limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        return audit_store.list_entries(limit=limit, offset=offset)

    @app.get("/audit/verify")
    def verify_audit() -> dict[str, Any]:
        return audit_store.verify_chain()

    return app


app = create_coordinator_app()

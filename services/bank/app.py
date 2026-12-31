"""Bank FastAPI service: isolated to its own data/processed/<bank_id> shard."""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import Float, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from torch import nn
from torch_geometric.data import Data

from ml.config import ROOT_DIR
from ml.eval.metrics import compute_classification_metrics, find_best_f1_threshold
from ml.explain.explainer import explain_node_ego
from ml.federated.fedavg import b64_to_state_dict, b64_to_tensor, state_dict_to_b64, tensor_to_b64
from ml.models.gnn import RingRadarGNN
from ml.privacy.dp import clip_and_noise_embeddings
from ml.seed import set_seed


class BankBase(DeclarativeBase):
    pass


class AdvisoryRow(BankBase):
    """Bank-local freeze advisory persisted in the bank's private SQLite DB."""

    __tablename__ = "advisories"

    advisory_id: Mapped[str] = mapped_column(String, primary_key=True)
    ring_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    bank_id: Mapped[str] = mapped_column(String, nullable=False)
    accounts_json: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    amount_at_risk: Mapped[float] = mapped_column(Float, nullable=False)
    reason_codes_json: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String, nullable=False, default="PENDING")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


ALLOWED_ADVISORY_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"ACKNOWLEDGED", "REJECTED"},
    "ACKNOWLEDGED": {"FROZEN", "REJECTED"},
    "FROZEN": set(),
    "REJECTED": set(),
}


class BoundaryEmbedRequest(BaseModel):
    """Request to compute DP-protected boundary embeddings."""

    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16
    weights_b64: str
    clip_norm: float = 1.0
    noise_multiplier: float = 0.0
    seed: int = 42
    split: str = "train"


class BoundaryEmbedResponse(BaseModel):
    """Strictly allow-listed BEE payload: ONLY bank_id, tokens, and DP embeddings."""

    bank_id: str
    embed_dim: int
    tokens: list[str]
    needed_remote_tokens: list[str]
    embeddings_b64: str


class TrainRoundRequest(BaseModel):
    """Payload sent from coordinator to a bank for one federated training round."""

    run_id: str
    round_num: int
    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16
    lr: float = 0.005
    local_epochs: int = 3
    fedprox_mu: float = 0.01
    seed: int = 42
    global_weights_b64: str
    remote_tokens: list[str] | None = None
    remote_embeddings_b64: str | None = None
    val_remote_tokens: list[str] | None = None
    val_remote_embeddings_b64: str | None = None


class TrainRoundResponse(BaseModel):
    """Payload returned by a bank to the coordinator: ONLY weights and scalar metrics."""

    bank_id: str
    num_samples: int
    train_loss: float
    val_pr_auc: float
    val_auc_roc: float
    weights_b64: str


class ScoreEventRequest(BaseModel):
    """Incremental single-event scoring request for live stream detection."""

    run_id: str = "bee_eps8_42"
    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16
    account_token: str
    is_sender: bool = True
    is_cross_bank: bool = False
    amount_norm: float = 0.0
    remote_embedding: list[float] | None = None
    return_embedding: bool = False
    clip_norm: float = 1.0
    noise_multiplier: float = 0.0


class CreateAdvisoryRequest(BaseModel):
    """Advisory sent to a bank recommending hold/freeze on flagged accounts."""

    advisory_id: str | None = None
    ring_id: str
    accounts: list[str]
    confidence: float
    amount_at_risk: float
    reason_codes: list[dict[str, Any]] = []
    note: str = ""


class UpdateAdvisoryRequest(BaseModel):
    """State transition request for a bank advisory."""

    status: str
    note: str | None = None


class ExplainRequest(BaseModel):
    """Request for local two-layer explanation of a flagged account token."""

    run_id: str = "bee_eps8_42"
    account_token: str
    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16


class EvaluateRequest(BaseModel):
    """Payload to evaluate a global model on this bank's validation/test splits."""

    model_type: str = "graphsage"
    hidden_dim: int = 64
    embed_dim: int = 16
    weights_b64: str
    threshold: float | None = None
    val_remote_tokens: list[str] | None = None
    val_remote_embeddings_b64: str | None = None
    test_remote_tokens: list[str] | None = None
    test_remote_embeddings_b64: str | None = None


def create_bank_app(bank_id: str | None = None, shard_dir: Path | None = None) -> FastAPI:
    """Create a FastAPI app strictly scoped to a single bank's shard directory."""
    resolved_bank_id: str = bank_id or os.getenv("RINGRADAR_BANK_ID") or "bank_0"
    env_shard = os.getenv("RINGRADAR_BANK_SHARD_DIR")
    resolved_shard_dir: Path = shard_dir or (
        Path(env_shard) if env_shard else (ROOT_DIR / "data" / "processed" / resolved_bank_id)
    )

    # Bank-local SQLite DB
    resolved_shard_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{resolved_shard_dir / 'bank.db'}",
        connect_args={"check_same_thread": False},
    )
    BankBase.metadata.create_all(engine)
    bank_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = FastAPI(title=f"RingRadar Bank Service ({resolved_bank_id})", version="0.1.0")
    state: dict[str, Any] = {"bank_id": resolved_bank_id, "shard_dir": resolved_shard_dir}

    def _load_split(name: str) -> Data:
        path = resolved_shard_dir / f"{name}.pt"
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Shard split not found: {path}")
        if name not in state:
            state[name] = torch.load(path, map_location="cpu", weights_only=False)
        data: Data = state[name]
        return data

    @app.get("/health")
    def health() -> dict[str, Any]:
        train_path = resolved_shard_dir / "train.pt"
        ready = train_path.exists()
        num_nodes = 0
        feature_dim = 0
        if ready:
            tr = _load_split("train")
            num_nodes = int(tr.num_nodes or tr.x.size(0))
            feature_dim = int(tr.x.size(1))
        return {
            "status": "ok" if ready else "no_data",
            "bank_id": resolved_bank_id,
            "num_nodes": num_nodes,
            "feature_dim": feature_dim,
        }

    def _build_remote_msg(
        data: Data,
        remote_tokens: list[str] | None,
        remote_embeddings_b64: str | None,
        embed_dim: int,
        device: torch.device,
    ) -> torch.Tensor | None:
        if not remote_tokens or not remote_embeddings_b64:
            return None
        if not hasattr(data, "cross_local_idx") or not hasattr(data, "cross_remote_tokens"):
            return None
        if len(data.cross_remote_tokens) == 0:
            return None

        rem_tensor = b64_to_tensor(remote_embeddings_b64).float()
        tok_to_row = {t: i for i, t in enumerate(remote_tokens)}

        local_indices: list[int] = []
        rem_rows: list[int] = []
        for loc_idx, r_tok in zip(data.cross_local_idx.tolist(), data.cross_remote_tokens, strict=False):
            row = tok_to_row.get(str(r_tok))
            if row is not None:
                local_indices.append(int(loc_idx))
                rem_rows.append(row)

        num_nodes = int(data.num_nodes or data.x.size(0))
        agg = torch.zeros((num_nodes, embed_dim), dtype=torch.float32)
        if local_indices:
            loc_t = torch.tensor(local_indices, dtype=torch.long)
            src_t = rem_tensor[torch.tensor(rem_rows, dtype=torch.long)]
            agg.index_add_(0, loc_t, src_t)
            counts = torch.zeros(num_nodes, dtype=torch.float32)
            counts.index_add_(0, loc_t, torch.ones(len(local_indices), dtype=torch.float32))
            agg = agg / counts.clamp(min=1.0).unsqueeze(-1)
        return agg.to(device)

    @app.post("/boundary_embeddings", response_model=BoundaryEmbedResponse)
    def boundary_embeddings(req: BoundaryEmbedRequest) -> BoundaryEmbedResponse:
        d = _load_split(req.split)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = RingRadarGNN(
            in_dim=int(d.x.size(1)),
            hidden_dim=req.hidden_dim,
            embed_dim=req.embed_dim,
            model_type=req.model_type,
        ).to(device)
        model.load_state_dict(b64_to_state_dict(req.weights_b64))
        model.eval()

        with torch.no_grad():
            h1 = model.encode_layer1(d.x.to(device), d.edge_index.to(device))
            b_mask = d.is_boundary.to(device)
            z = model.project_boundary(h1[b_mask])
            gen = torch.Generator(device=device).manual_seed(req.seed)
            z_dp = clip_and_noise_embeddings(
                z, clip_norm=req.clip_norm, noise_multiplier=req.noise_multiplier, generator=gen
            )

        tokens_all = list(d.tokens) if hasattr(d, "tokens") else []
        b_indices = torch.nonzero(d.is_boundary, as_tuple=False).squeeze(-1).tolist()
        b_tokens = [tokens_all[i] for i in b_indices] if tokens_all else []
        needed_remote = sorted(set(str(t) for t in getattr(d, "cross_remote_tokens", [])))

        return BoundaryEmbedResponse(
            bank_id=resolved_bank_id,
            embed_dim=req.embed_dim,
            tokens=b_tokens,
            needed_remote_tokens=needed_remote,
            embeddings_b64=tensor_to_b64(z_dp.half()),
        )

    @app.post("/train_round", response_model=TrainRoundResponse)
    def train_round(req: TrainRoundRequest) -> TrainRoundResponse:
        set_seed(req.seed + req.round_num)
        tr = _load_split("train")
        va = _load_split("val")

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = RingRadarGNN(
            in_dim=int(tr.x.size(1)),
            hidden_dim=req.hidden_dim,
            embed_dim=req.embed_dim,
            model_type=req.model_type,
        ).to(device)

        global_state = b64_to_state_dict(req.global_weights_b64)
        model.load_state_dict(global_state)
        global_params = [p.detach().clone().to(device) for p in model.parameters()]

        x_tr = tr.x.to(device)
        ei_tr = tr.edge_index.to(device)
        y_tr = tr.y.float().to(device)
        m_tr = tr.mask.to(device)
        rem_tr = _build_remote_msg(tr, req.remote_tokens, req.remote_embeddings_b64, req.embed_dim, device)
        rem_va = _build_remote_msg(va, req.val_remote_tokens, req.val_remote_embeddings_b64, req.embed_dim, device)

        num_pos = float(y_tr[m_tr].sum().item())
        num_neg = float(m_tr.sum().item()) - num_pos
        pos_weight_val = min(num_neg / max(num_pos, 1.0), 50.0)
        criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_weight_val], device=device))
        optimizer = torch.optim.Adam(model.parameters(), lr=req.lr, weight_decay=1e-4)

        last_loss = 0.0
        for _ in range(req.local_epochs):
            model.train()
            optimizer.zero_grad()
            logits = model(x_tr, ei_tr, remote_msg=rem_tr)
            loss = criterion(logits[m_tr], y_tr[m_tr])
            if req.fedprox_mu > 0.0:
                prox = torch.tensor(0.0, device=device)
                for p_loc, p_glob in zip(model.parameters(), global_params, strict=True):
                    prox = prox + torch.sum((p_loc - p_glob) ** 2)
                loss = loss + 0.5 * req.fedprox_mu * prox
            loss.backward()
            optimizer.step()
            last_loss = float(loss.item())

        model.eval()
        with torch.no_grad():
            x_va = va.x.to(device)
            ei_va = va.edge_index.to(device)
            m_va = va.mask.to(device)
            val_probs = torch.sigmoid(model(x_va, ei_va, remote_msg=rem_va)[m_va]).cpu().numpy().astype(np.float64)
        y_va_np = va.y[va.mask].cpu().numpy().astype(np.int64)
        val_m = compute_classification_metrics(y_va_np, val_probs)

        return TrainRoundResponse(
            bank_id=resolved_bank_id,
            num_samples=int(m_tr.sum().item()),
            train_loss=last_loss,
            val_pr_auc=float(val_m["pr_auc"]),
            val_auc_roc=float(val_m["auc_roc"]),
            weights_b64=state_dict_to_b64(model.state_dict()),
        )

    def _get_live_context(req: ScoreEventRequest) -> dict[str, Any]:
        ctx_key = f"live:{req.run_id}"
        if ctx_key not in state:
            te = _load_split("test")
            tok_map = {str(t): i for i, t in enumerate(getattr(te, "tokens", []))}
            model = RingRadarGNN(
                in_dim=int(te.x.size(1)),
                hidden_dim=req.hidden_dim,
                embed_dim=req.embed_dim,
                model_type=req.model_type,
            )
            # Load model weights from artifacts/runs/<run_id>/global_model.pt or <bank_id>_model.pt
            runs_dir = ROOT_DIR / "artifacts" / "runs" / req.run_id
            ckpt = runs_dir / "global_model.pt"
            if not ckpt.exists():
                ckpt = runs_dir / f"{resolved_bank_id}_model.pt"
            if ckpt.exists():
                model.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=True), strict=False)
            model.eval()

            # Build adjacency list for O(1) 1-hop ego-subgraph extraction
            ei = te.edge_index
            n_nodes = int(te.num_nodes or te.x.size(0))
            adj_in: list[list[int]] = [[] for _ in range(n_nodes)]
            src_list = ei[0].tolist()
            dst_list = ei[1].tolist()
            for s_idx, d_idx in zip(src_list, dst_list, strict=False):
                adj_in[d_idx].append(s_idx)

            state[ctx_key] = {
                "x": te.x.clone(),
                "adj_in": adj_in,
                "tok_map": tok_map,
                "model": model,
            }
        ctx: dict[str, Any] = state[ctx_key]
        return ctx

    @app.post("/score_event")
    def score_event(req: ScoreEventRequest) -> dict[str, Any]:
        ctx = _get_live_context(req)
        tok_map: dict[str, int] = ctx["tok_map"]
        node_idx = tok_map.get(req.account_token)
        if node_idx is None:
            return {"bank_id": resolved_bank_id, "score": 0.0, "boundary_embedding": None}

        x_mat: torch.Tensor = ctx["x"]
        # Incremental local feature update (degree nudge on live event)
        if req.is_sender:
            x_mat[node_idx, 1] += 0.05  # out_degree
        else:
            x_mat[node_idx, 0] += 0.05  # in_degree
        x_mat[node_idx, 2] += 0.05  # total_degree

        # 1-hop ego-subgraph for fast <2ms inference
        neighbors = ctx["adj_in"][node_idx][:32]
        sub_nodes = [node_idx, *neighbors]
        local_pos = {g_id: l_id for l_id, g_id in enumerate(sub_nodes)}
        sub_x = x_mat[sub_nodes]
        if neighbors:
            src_l = [local_pos[nb] for nb in neighbors]
            dst_l = [0] * len(neighbors)
            sub_ei = torch.tensor([src_l, dst_l], dtype=torch.long)
        else:
            sub_ei = torch.zeros((2, 0), dtype=torch.long)

        model: RingRadarGNN = ctx["model"]
        rem_msg: torch.Tensor | None = None
        if req.remote_embedding is not None and len(req.remote_embedding) == req.embed_dim:
            rem_msg = torch.zeros((len(sub_nodes), req.embed_dim), dtype=torch.float32)
            rem_msg[0] = torch.tensor(req.remote_embedding, dtype=torch.float32)

        with torch.no_grad():
            h1 = model.encode_layer1(sub_x, sub_ei)
            logits = model(sub_x, sub_ei, remote_msg=rem_msg)
            score = float(torch.sigmoid(logits[0]).item())
            emb_out: list[float] | None = None
            if req.return_embedding:
                z = model.project_boundary(h1[0:1])
                z_dp = clip_and_noise_embeddings(
                    z, clip_norm=req.clip_norm, noise_multiplier=req.noise_multiplier
                )
                emb_out = [float(v) for v in z_dp[0].tolist()]

        return {
            "bank_id": resolved_bank_id,
            "score": score,
            "boundary_embedding": emb_out,
        }

    @app.post("/explain")
    def explain_account(req: ExplainRequest) -> dict[str, Any]:
        score_req = ScoreEventRequest(
            run_id=req.run_id,
            model_type=req.model_type,
            hidden_dim=req.hidden_dim,
            embed_dim=req.embed_dim,
            account_token=req.account_token,
        )
        ctx = _get_live_context(score_req)
        tok_map: dict[str, int] = ctx["tok_map"]
        node_idx = tok_map.get(req.account_token)
        if node_idx is None:
            raise HTTPException(status_code=404, detail=f"Token not owned by {resolved_bank_id}")

        scaler_path = resolved_shard_dir / "scaler_stats.json"
        scaler = json.loads(scaler_path.read_text(encoding="utf-8"))

        x_mat: torch.Tensor = ctx["x"]
        neighbors = ctx["adj_in"][node_idx][:32]
        sub_nodes = [node_idx, *neighbors]
        local_pos = {g_id: l_id for l_id, g_id in enumerate(sub_nodes)}
        sub_x = x_mat[sub_nodes]
        if neighbors:
            src_l = [local_pos[nb] for nb in neighbors]
            dst_l = [0] * len(neighbors)
            sub_ei = torch.tensor([src_l, dst_l], dtype=torch.long)
        else:
            sub_ei = torch.zeros((2, 0), dtype=torch.long)

        expl = explain_node_ego(
            model=ctx["model"],
            sub_x=sub_x,
            sub_ei=sub_ei,
            feature_names=scaler["feature_names"],
            scaler_mean=scaler["mean"],
            scaler_std=scaler["std"],
        )
        expl["bank_id"] = resolved_bank_id
        expl["token"] = req.account_token
        return expl

    @app.post("/accounts/{token}/reveal")
    def reveal_account(token: str) -> dict[str, str]:
        priv_path = resolved_shard_dir / "accounts_private.json"
        if not priv_path.exists():
            raise HTTPException(status_code=404, detail="Private account mapping not found")
        if "priv_map" not in state:
            priv = json.loads(priv_path.read_text(encoding="utf-8"))
            state["priv_map"] = dict(zip(priv["tokens"], priv["accounts"], strict=True))
        raw_id = state["priv_map"].get(token)
        if raw_id is None:
            raise HTTPException(status_code=404, detail=f"Token {token} not owned by {resolved_bank_id}")
        return {"token": token, "bank_id": resolved_bank_id, "raw_account_id": str(raw_id)}

    def _adv_to_dict(row: AdvisoryRow) -> dict[str, Any]:
        return {
            "advisory_id": row.advisory_id,
            "ring_id": row.ring_id,
            "bank_id": row.bank_id,
            "accounts": json.loads(row.accounts_json),
            "confidence": row.confidence,
            "amount_at_risk": row.amount_at_risk,
            "reason_codes": json.loads(row.reason_codes_json),
            "note": row.note,
            "status": row.status,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    @app.post("/advisories")
    def create_advisory(req: CreateAdvisoryRequest) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        adv_id = req.advisory_id or f"adv_{resolved_bank_id}_{uuid.uuid4().hex[:8]}"
        with bank_session() as db:
            row = AdvisoryRow(
                advisory_id=adv_id,
                ring_id=req.ring_id,
                bank_id=resolved_bank_id,
                accounts_json=json.dumps(req.accounts),
                confidence=req.confidence,
                amount_at_risk=req.amount_at_risk,
                reason_codes_json=json.dumps(req.reason_codes),
                note=req.note,
                status="PENDING",
                created_at=now,
                updated_at=now,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _adv_to_dict(row)

    @app.get("/advisories")
    def list_advisories() -> list[dict[str, Any]]:
        with bank_session() as db:
            rows = db.execute(
                select(AdvisoryRow).order_by(AdvisoryRow.created_at.desc())
            ).scalars().all()
            return [_adv_to_dict(r) for r in rows]

    @app.patch("/advisories/{advisory_id}")
    def update_advisory(advisory_id: str, req: UpdateAdvisoryRequest) -> dict[str, Any]:
        target_status = req.status.upper()
        with bank_session() as db:
            row = db.get(AdvisoryRow, advisory_id)
            if row is None:
                raise HTTPException(status_code=404, detail=f"Advisory not found: {advisory_id}")
            allowed = ALLOWED_ADVISORY_TRANSITIONS.get(row.status, set())
            if target_status not in allowed:
                raise HTTPException(
                    status_code=409,
                    detail=f"Illegal advisory transition {row.status} -> {target_status}",
                )
            row.status = target_status
            if req.note is not None:
                row.note = req.note
            row.updated_at = datetime.now(UTC).isoformat()
            db.commit()
            db.refresh(row)
            return _adv_to_dict(row)

    @app.post("/evaluate")
    def evaluate(req: EvaluateRequest) -> dict[str, Any]:
        va = _load_split("val")
        te = _load_split("test")
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        model = RingRadarGNN(
            in_dim=int(te.x.size(1)),
            hidden_dim=req.hidden_dim,
            embed_dim=req.embed_dim,
            model_type=req.model_type,
        ).to(device)
        model.load_state_dict(b64_to_state_dict(req.weights_b64))
        model.eval()

        rem_va = _build_remote_msg(va, req.val_remote_tokens, req.val_remote_embeddings_b64, req.embed_dim, device)
        rem_te = _build_remote_msg(te, req.test_remote_tokens, req.test_remote_embeddings_b64, req.embed_dim, device)

        with torch.no_grad():
            val_probs = (
                torch.sigmoid(model(va.x.to(device), va.edge_index.to(device), remote_msg=rem_va)[va.mask.to(device)])
                .cpu()
                .numpy()
                .astype(np.float64)
            )
            test_probs = (
                torch.sigmoid(model(te.x.to(device), te.edge_index.to(device), remote_msg=rem_te)[te.mask.to(device)])
                .cpu()
                .numpy()
                .astype(np.float64)
            )

        y_va_np = va.y[va.mask].cpu().numpy().astype(np.int64)
        y_te_np = te.y[te.mask].cpu().numpy().astype(np.int64)
        thr = req.threshold if req.threshold is not None else find_best_f1_threshold(y_va_np, val_probs)[0]
        test_m = compute_classification_metrics(y_te_np, test_probs, threshold=thr)

        return {
            "bank_id": resolved_bank_id,
            "val_tuned_threshold": float(thr),
            "test_metrics": test_m,
            "y_test": y_te_np.tolist(),
            "p_test": test_probs.tolist(),
        }

    return app


app = create_bank_app()

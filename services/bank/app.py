"""Bank FastAPI service: isolated to its own data/processed/<bank_id> shard."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase
from torch import nn
from torch_geometric.data import Data

from ml.config import ROOT_DIR
from ml.eval.metrics import compute_classification_metrics, find_best_f1_threshold
from ml.federated.fedavg import b64_to_state_dict, state_dict_to_b64
from ml.models.gnn import RingRadarGNN
from ml.seed import set_seed


class BankBase(DeclarativeBase):
    pass


class TrainRoundRequest(BaseModel):
    """Payload sent from coordinator to a bank for one federated training round."""

    run_id: str
    round_num: int
    model_type: str = "graphsage"
    hidden_dim: int = 64
    lr: float = 0.005
    local_epochs: int = 3
    fedprox_mu: float = 0.01
    seed: int = 42
    global_weights_b64: str


class TrainRoundResponse(BaseModel):
    """Payload returned by a bank to the coordinator: ONLY weights and scalar metrics."""

    bank_id: str
    num_samples: int
    train_loss: float
    val_pr_auc: float
    val_auc_roc: float
    weights_b64: str


class EvaluateRequest(BaseModel):
    """Payload to evaluate a global model on this bank's validation/test splits."""

    model_type: str = "graphsage"
    hidden_dim: int = 64
    weights_b64: str
    threshold: float | None = None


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

    @app.post("/train_round", response_model=TrainRoundResponse)
    def train_round(req: TrainRoundRequest) -> TrainRoundResponse:
        set_seed(req.seed + req.round_num)
        tr = _load_split("train")
        va = _load_split("val")

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = RingRadarGNN(
            in_dim=int(tr.x.size(1)),
            hidden_dim=req.hidden_dim,
            model_type=req.model_type,
        ).to(device)

        global_state = b64_to_state_dict(req.global_weights_b64)
        model.load_state_dict(global_state)
        global_params = [p.detach().clone().to(device) for p in model.parameters()]

        x_tr = tr.x.to(device)
        ei_tr = tr.edge_index.to(device)
        y_tr = tr.y.float().to(device)
        m_tr = tr.mask.to(device)

        num_pos = float(y_tr[m_tr].sum().item())
        num_neg = float(m_tr.sum().item()) - num_pos
        pos_weight_val = min(num_neg / max(num_pos, 1.0), 50.0)
        criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([pos_weight_val], device=device))
        optimizer = torch.optim.Adam(model.parameters(), lr=req.lr, weight_decay=1e-4)

        last_loss = 0.0
        for _ in range(req.local_epochs):
            model.train()
            optimizer.zero_grad()
            logits = model(x_tr, ei_tr)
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
            val_probs = torch.sigmoid(model(x_va, ei_va)[m_va]).cpu().numpy().astype(np.float64)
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

    @app.post("/evaluate")
    def evaluate(req: EvaluateRequest) -> dict[str, Any]:
        va = _load_split("val")
        te = _load_split("test")
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        model = RingRadarGNN(
            in_dim=int(te.x.size(1)),
            hidden_dim=req.hidden_dim,
            model_type=req.model_type,
        ).to(device)
        model.load_state_dict(b64_to_state_dict(req.weights_b64))
        model.eval()

        with torch.no_grad():
            val_probs = torch.sigmoid(model(va.x.to(device), va.edge_index.to(device))[va.mask.to(device)]).cpu().numpy().astype(np.float64)
            test_probs = torch.sigmoid(model(te.x.to(device), te.edge_index.to(device))[te.mask.to(device)]).cpu().numpy().astype(np.float64)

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

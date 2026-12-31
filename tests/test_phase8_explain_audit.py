"""Gate 8 tests: 20-account explanation spot-check, ablation sanity, advisories, audit chain, reveal."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import torch
from fastapi.testclient import TestClient

from ml.config import ROOT_DIR
from ml.explain.explainer import unscale_node_features
from ml.models.gnn import RingRadarGNN
from services.bank.app import create_bank_app
from services.coordinator.audit import AuditStore


def test_20_account_explanation_and_attribution_sanity() -> None:
    """Spot-check 20 accounts on bank_0: raw-window recomputation + top-feature ablation drop > random."""
    shard_dir = ROOT_DIR / "data" / "processed" / "bank_0"
    if not (shard_dir / "test.pt").exists():
        return

    app = create_bank_app("bank_0", shard_dir)
    client = TestClient(app)

    te = torch.load(shard_dir / "test.pt", map_location="cpu", weights_only=False)
    scaler = json.loads((shard_dir / "scaler_stats.json").read_text(encoding="utf-8"))
    fnames: list[str] = scaler["feature_names"]

    # Pick 20 positive/boundary accounts
    pos_idx = torch.nonzero(te.y == 1, as_tuple=False).squeeze(-1).tolist()[:20]
    if len(pos_idx) < 20:
        pos_idx = list(range(20))

    model = RingRadarGNN(in_dim=int(te.x.size(1)), hidden_dim=64, embed_dim=16)
    ckpt = ROOT_DIR / "artifacts" / "runs" / "bee_eps8_42" / "global_model.pt"
    if ckpt.exists():
        model.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=True))
    model.eval()

    top_drops: list[float] = []
    rand_drops: list[float] = []
    rng = np.random.default_rng(42)

    for idx in pos_idx:
        tok = str(te.tokens[idx])
        resp = client.post("/explain", json={"run_id": "bee_eps8_42", "account_token": tok})
        assert resp.status_code == 200
        expl = resp.json()
        assert len(expl["top_features"]) == 5
        assert len(expl["reason_codes"]) >= 1

        # Recompute raw features from test.pt + scaler_stats.json
        recomputed = unscale_node_features(
            te.x[idx].numpy().astype(np.float32),
            mean=scaler["mean"],
            std=scaler["std"],
            feature_names=fnames,
        )
        for fn in ("in_degree", "out_degree", "cross_bank_edge_ratio"):
            assert abs(expl["raw_features"][fn] - recomputed[fn]) < 1e-4

        # Ablation sanity: zeroing top-3 positively-attributed features vs 3 random features
        x_orig = te.x[idx : idx + 1].clone()
        empty_ei = torch.zeros((2, 0), dtype=torch.long)
        with torch.no_grad():
            base_s = float(torch.sigmoid(model(x_orig, empty_ei)[0]).item())

        top_names = [f["feature"] for f in expl["top_features"][:3]]
        top_cols = [fnames.index(n) for n in top_names]
        x_top = x_orig.clone()
        x_top[0, top_cols] = 0.0
        with torch.no_grad():
            s_top = float(torch.sigmoid(model(x_top, empty_ei)[0]).item())
        top_drops.append(abs(base_s - s_top))

        rand_cols = rng.choice(len(fnames), size=3, replace=False).tolist()
        x_rand = x_orig.clone()
        x_rand[0, rand_cols] = 0.0
        with torch.no_grad():
            s_rand = float(torch.sigmoid(model(x_rand, empty_ei)[0]).item())
        rand_drops.append(abs(base_s - s_rand))

    mean_top = float(np.mean(top_drops))
    mean_rand = float(np.mean(rand_drops))
    print(f"Attribution sanity (20 accts): mean_top_delta={mean_top:.4f} vs mean_rand_delta={mean_rand:.4f}")
    assert mean_top > mean_rand


def test_advisory_state_machine_and_illegal_transitions(tmp_path: Path) -> None:
    """Advisories follow PENDING -> ACKNOWLEDGED -> FROZEN|REJECTED; illegal transitions return 409."""
    shard_dir = tmp_path / "bank_0"
    shard_dir.mkdir(parents=True, exist_ok=True)
    app = create_bank_app("bank_0", shard_dir)
    client = TestClient(app)

    r = client.post(
        "/advisories",
        json={
            "ring_id": "ring_1",
            "accounts": ["tok_a", "tok_b"],
            "confidence": 0.91,
            "amount_at_risk": 12000.0,
        },
    )
    assert r.status_code == 200
    adv_id = r.json()["advisory_id"]
    assert r.json()["status"] == "PENDING"

    # Illegal: PENDING -> FROZEN directly
    r_bad = client.patch(f"/advisories/{adv_id}", json={"status": "FROZEN"})
    assert r_bad.status_code == 409

    # Valid: PENDING -> ACKNOWLEDGED -> FROZEN
    r_ack = client.patch(f"/advisories/{adv_id}", json={"status": "ACKNOWLEDGED"})
    assert r_ack.status_code == 200
    assert r_ack.json()["status"] == "ACKNOWLEDGED"

    r_frz = client.patch(f"/advisories/{adv_id}", json={"status": "FROZEN"})
    assert r_frz.status_code == 200
    assert r_frz.json()["status"] == "FROZEN"

    # Illegal: FROZEN -> REJECTED
    r_bad2 = client.patch(f"/advisories/{adv_id}", json={"status": "REJECTED"})
    assert r_bad2.status_code == 409


def test_audit_hash_chain_and_tamper_detection(tmp_path: Path) -> None:
    """AuditStore verifies clean chain and detects single-row tampering."""
    db_path = tmp_path / "audit.db"
    store = AuditStore(db_path)
    store.append("investigator", "FREEZE_RECOMMENDATION_CREATED", "adv_1", {"ring": "r1"})
    store.append("bank_0", "ADVISORY_STATE_CHANGE", "adv_1", {"status": "ACKNOWLEDGED"})
    store.append("investigator", "ACCOUNT_REVEAL", "tok_123", {"bank": "bank_0"})

    v1 = store.verify_chain()
    assert v1["valid"] is True
    assert v1["entries"] == 3

    # Tamper with row 2 directly in SQLite
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE audit_log SET details_json = '{\"tampered\":true}' WHERE id = 2")
    conn.commit()
    conn.close()

    v2 = store.verify_chain()
    assert v2["valid"] is False
    assert v2["broken_at_id"] == 2


def test_reveal_only_at_owning_bank(tmp_path: Path) -> None:
    """Reveal works only at the bank that owns the token."""
    s0 = tmp_path / "bank_0"
    s1 = tmp_path / "bank_1"
    s0.mkdir(parents=True, exist_ok=True)
    s1.mkdir(parents=True, exist_ok=True)
    (s0 / "accounts_private.json").write_text(json.dumps({"tokens": ["tok_0"], "accounts": ["010:ACC_0"]}), encoding="utf-8")
    (s1 / "accounts_private.json").write_text(json.dumps({"tokens": ["tok_1"], "accounts": ["020:ACC_1"]}), encoding="utf-8")

    c0 = TestClient(create_bank_app("bank_0", s0))
    c1 = TestClient(create_bank_app("bank_1", s1))

    ok = c0.post("/accounts/tok_0/reveal")
    assert ok.status_code == 200
    assert ok.json()["raw_account_id"] == "010:ACC_0"

    denied = c1.post("/accounts/tok_0/reveal")
    assert denied.status_code == 404

"""Gate 4 tests: FedAvg weighting, HTTP isolation proof, and mid-run bank failure."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import httpx
import pytest
import torch
from fastapi.testclient import TestClient
from torch_geometric.data import Data

from ml.federated.fedavg import b64_to_state_dict, state_dict_to_b64, weighted_average_state_dicts
from services.bank.app import create_bank_app
from services.coordinator.app import create_coordinator_app


def _write_tiny_shard(shard_dir: Path, seed: int) -> None:
    shard_dir.mkdir(parents=True, exist_ok=True)
    g = torch.Generator().manual_seed(seed)
    x = torch.randn((20, 8), generator=g)
    ei = torch.tensor([[i for i in range(19)], [i + 1 for i in range(19)]], dtype=torch.long)
    y = torch.zeros(20, dtype=torch.long)
    y[[1, 5, 10, 15]] = 1
    mask = torch.ones(20, dtype=torch.bool)
    d = Data(x=x, edge_index=ei, y=y, mask=mask, num_nodes=20)
    for split in ("train", "val", "test"):
        torch.save(d, shard_dir / f"{split}.pt")


def test_fedavg_weighted_average() -> None:
    """weighted_average_state_dicts computes exact sample-count weighted average."""
    s1 = {"w": torch.tensor([1.0, 3.0])}
    s2 = {"w": torch.tensor([5.0, 7.0])}
    avg = weighted_average_state_dicts([(s1, 1), (s2, 3)])
    # (1*1 + 5*3)/4 = 4.0; (3*1 + 7*3)/4 = 6.0
    assert torch.allclose(avg["w"], torch.tensor([4.0, 6.0]))


def test_state_dict_b64_roundtrip() -> None:
    """state_dict_to_b64 and b64_to_state_dict preserve tensor values."""
    orig = {"layer.weight": torch.randn(4, 3), "layer.bias": torch.randn(4)}
    b64 = state_dict_to_b64(orig)
    restored = b64_to_state_dict(b64)
    for k in orig:
        assert torch.allclose(orig[k], restored[k])


def test_bank_payload_isolation_and_schema(tmp_path: Path) -> None:
    """Coordinator receives ONLY weight tensors and scalar metrics — no features, edges, or IDs."""
    shard_dir = tmp_path / "bank_0"
    _write_tiny_shard(shard_dir, seed=1)
    bank_app = create_bank_app("bank_0", shard_dir)
    client = TestClient(bank_app)

    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    from ml.models.gnn import RingRadarGNN

    model = RingRadarGNN(in_dim=8, hidden_dim=16)
    resp = client.post(
        "/train_round",
        json={
            "run_id": "test_iso",
            "round_num": 1,
            "model_type": "graphsage",
            "hidden_dim": 16,
            "lr": 0.01,
            "local_epochs": 1,
            "fedprox_mu": 0.01,
            "seed": 42,
            "global_weights_b64": state_dict_to_b64(model.state_dict()),
        },
    )
    assert resp.status_code == 200
    payload: dict[str, Any] = resp.json()
    allowed_keys = {"bank_id", "num_samples", "train_loss", "val_pr_auc", "val_auc_roc", "weights_b64"}
    assert set(payload.keys()) == allowed_keys
    assert "x" not in payload
    assert "edge_index" not in payload
    assert "accounts" not in payload


def test_unreachable_bank_fails_gracefully_no_hang(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """If a bank service is down mid-run, coordinator marks run FAILED cleanly without hanging."""
    # Point bank_1 to a closed port (no server listening)
    shard0 = tmp_path / "bank_0"
    _write_tiny_shard(shard0, seed=1)
    bank0 = create_bank_app("bank_0", shard0)

    # Patch httpx.AsyncClient to route bank_0 to ASGI and bank_1 to ConnectError
    orig_client = httpx.AsyncClient

    class MixedClient(httpx.AsyncClient):
        async def get(self, url: str, **kwargs: Any) -> httpx.Response:  # type: ignore[override]
            if "8101" in str(url):
                async with orig_client(transport=httpx.ASGITransport(app=bank0), base_url="http://bank0") as c:
                    return await c.get(str(url).replace("http://127.0.0.1:8101", ""))
            raise httpx.ConnectError("Simulated bank_1 crash")

        async def post(self, url: str, **kwargs: Any) -> httpx.Response:  # type: ignore[override]
            if "8101" in str(url):
                async with orig_client(transport=httpx.ASGITransport(app=bank0), base_url="http://bank0") as c:
                    return await c.post(str(url).replace("http://127.0.0.1:8101", ""), **kwargs)
            raise httpx.ConnectError("Simulated bank_1 crash")

    monkeypatch.setattr(httpx, "AsyncClient", MixedClient)

    coord_app = create_coordinator_app(
        bank_urls={"bank_0": "http://127.0.0.1:8101", "bank_1": "http://127.0.0.1:8199"},
        db_path=tmp_path / "coord.db",
        runs_dir=tmp_path / "runs",
    )
    client = TestClient(coord_app)
    r = client.post("/training/runs", json={"run_id": "fail_test", "rounds": 2, "hidden_dim": 16})
    assert r.status_code == 200

    deadline = time.time() + 10.0
    status = "RUNNING"
    data: dict[str, Any] = {}
    while time.time() < deadline:
        data = client.get("/training/runs/fail_test").json()
        status = data["status"]
        if status != "RUNNING":
            break
        time.sleep(0.2)
    assert status == "FAILED"
    assert "bank_1" in (data.get("error_message") or "")

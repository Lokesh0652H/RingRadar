"""Gate 5 tests: DP clipping/noise, RDP accountant vs Mironov (2017), and BEE payload allow-list."""

from __future__ import annotations

import math
from pathlib import Path

import torch
from fastapi.testclient import TestClient
from torch_geometric.data import Data

from ml.federated.fedavg import b64_to_tensor, state_dict_to_b64
from ml.models.gnn import RingRadarGNN
from ml.privacy.dp import RDPAccountant, calibrate_noise_multiplier, clip_and_noise_embeddings
from services.bank.app import create_bank_app


def test_clipping_bounds_l2_norm() -> None:
    """Clipped embedding L2 norm never exceeds clip_norm C."""
    z = torch.randn(100, 16) * 20.0
    for c in (0.5, 1.0, 2.5):
        z_clipped = clip_and_noise_embeddings(z, clip_norm=c, noise_multiplier=0.0)
        norms = torch.linalg.vector_norm(z_clipped, ord=2, dim=-1)
        assert torch.all(norms <= c + 1e-5)


def test_empirical_noise_std_matches_sigma() -> None:
    """Empirical noise std matches sigma = noise_multiplier * clip_norm within tolerance."""
    z = torch.zeros(2000, 16)
    c = 1.5
    nm = 2.0
    expected_sigma = c * nm
    gen = torch.Generator().manual_seed(42)
    z_noised = clip_and_noise_embeddings(z, clip_norm=c, noise_multiplier=nm, generator=gen)
    empirical_std = float(z_noised.std().item())
    assert abs(empirical_std - expected_sigma) < 0.08


def test_rdp_accountant_matches_mironov_reference() -> None:
    """RDPAccountant matches Mironov (2017) Prop. 3 & 7 closed-form Gaussian bound at T=1."""
    # Mironov (2017) "Rényi Differential Privacy", Prop. 3 & Prop. 7:
    # For T=1 step with Gaussian noise sigma_mult, optimal order alpha* = 1 + sigma * sqrt(2*ln(1/delta))
    # gives eps* = 1/(2*sigma^2) + sqrt(2*ln(1/delta))/sigma.
    sigma_mult = 3.0
    delta = 1e-5
    acc = RDPAccountant()
    acc.step(noise_multiplier=sigma_mult, num_steps=1)
    eps_grid = acc.get_epsilon(delta=delta)

    exact_ref = (1.0 / (2.0 * sigma_mult**2)) + (math.sqrt(2.0 * math.log(1.0 / delta)) / sigma_mult)
    assert eps_grid >= exact_ref - 1e-6
    assert abs(eps_grid - exact_ref) / exact_ref < 0.02

    # Composition increases epsilon monotonically
    acc.step(noise_multiplier=sigma_mult, num_steps=9)
    assert acc.get_epsilon(delta=delta) > eps_grid


def test_calibrate_noise_multiplier_hits_target_epsilon() -> None:
    """calibrate_noise_multiplier returns sigma achieving epsilon <= target_epsilon."""
    for target in (8.0, 4.0, 2.0, 1.0):
        nm = calibrate_noise_multiplier(target_epsilon=target, delta=1e-5, steps=10)
        acc = RDPAccountant()
        acc.step(noise_multiplier=nm, num_steps=10)
        spent = acc.get_epsilon(delta=1e-5)
        assert spent <= target + 1e-4
        assert spent >= target * 0.90


def test_bee_payload_allow_list(tmp_path: Path) -> None:
    """Coordinator BEE payload contains ONLY allow-listed keys (tokens, bank_id, embed_dim, DP embeddings)."""
    shard = tmp_path / "bank_0"
    shard.mkdir(parents=True, exist_ok=True)
    x = torch.randn(10, 8)
    ei = torch.tensor([[0, 1, 2], [1, 2, 3]], dtype=torch.long)
    y = torch.zeros(10, dtype=torch.long)
    mask = torch.ones(10, dtype=torch.bool)
    is_b = torch.tensor([True, False, True, False, False, False, False, False, False, False])
    tokens = [f"tok_{i}" for i in range(10)]
    d = Data(
        x=x,
        edge_index=ei,
        y=y,
        mask=mask,
        is_boundary=is_b,
        tokens=tokens,
        cross_local_idx=torch.tensor([0, 2], dtype=torch.long),
        cross_remote_tokens=["remote_a", "remote_b"],
        cross_remote_banks=["bank_1", "bank_2"],
        num_nodes=10,
    )
    for sp in ("train", "val", "test"):
        torch.save(d, shard / f"{sp}.pt")

    app = create_bank_app("bank_0", shard)
    client = TestClient(app)
    model = RingRadarGNN(in_dim=8, hidden_dim=16, embed_dim=16)

    resp = client.post(
        "/boundary_embeddings",
        json={
            "model_type": "graphsage",
            "hidden_dim": 16,
            "embed_dim": 16,
            "weights_b64": state_dict_to_b64(model.state_dict()),
            "clip_norm": 1.0,
            "noise_multiplier": 1.5,
            "seed": 42,
            "split": "train",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    allow_list = {"bank_id", "embed_dim", "tokens", "needed_remote_tokens", "embeddings_b64"}
    assert set(payload.keys()) == allow_list
    assert payload["tokens"] == ["tok_0", "tok_2"]
    assert payload["needed_remote_tokens"] == ["remote_a", "remote_b"]
    emb = b64_to_tensor(payload["embeddings_b64"])
    assert emb.shape == (2, 16)

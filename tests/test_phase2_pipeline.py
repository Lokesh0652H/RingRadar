"""Gate 2 tests: isolation, temporal split, feature window, label-leak guard, tokenization."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import torch

from ml.config import ROOT_DIR
from ml.data.features import apply_scaler, extract_node_features, fit_scaler
from ml.data.load import EXPECTED_TRANS_COLUMNS
from ml.data.partition import build_bank_shards
from ml.data.split import compute_temporal_boundaries, split_window_edges
from ml.data.tokenize import make_account_token


def _make_sample_df() -> pd.DataFrame:
    """Create a small in-memory DataFrame with the exact 11-column schema for unit tests."""
    rows = [
        ["2022/09/01 00:00", "010", "A1", "010", "A2", 100.0, "US Dollar", 100.0, "US Dollar", "Wire", 0],
        ["2022/09/01 00:05", "010", "A2", "020", "B1", 200.0, "US Dollar", 200.0, "US Dollar", "ACH", 0],
        ["2022/09/01 01:00", "020", "B1", "030", "C1", 300.0, "US Dollar", 300.0, "US Dollar", "Wire", 1],
        ["2022/09/01 02:00", "030", "C1", "010", "A1", 250.0, "US Dollar", 250.0, "US Dollar", "Cheque", 1],
        ["2022/09/01 03:00", "010", "A1", "020", "B2", 50.0, "US Dollar", 50.0, "US Dollar", "Cash", 0],
        ["2022/09/01 04:00", "040", "D1", "040", "D2", 900.0, "US Dollar", 900.0, "US Dollar", "Wire", 0],
    ]
    df = pd.DataFrame(rows, columns=EXPECTED_TRANS_COLUMNS)
    df["timestamp_dt"] = pd.to_datetime(df["Timestamp"], format="%Y/%m/%d %H:%M")
    df["timestamp_sec"] = df["timestamp_dt"].astype("int64") // 10**9
    df["from_key"] = df["From Bank"] + ":" + df["Account"]
    df["to_key"] = df["To Bank"] + ":" + df["Account.1"]
    df["is_cross_bank"] = df["From Bank"] != df["To Bank"]
    df["amount_paid_norm"] = (df["Amount Paid"] - df["Amount Paid"].mean()) / df["Amount Paid"].std()
    df["amount_received_norm"] = df["amount_paid_norm"]
    return df


def test_tokenization_determinism_and_bank_separation() -> None:
    """HMAC tokens are deterministic and differ across banks for the same account number."""
    t1 = make_account_token("secret", "bank_0", "8000123")
    t1_again = make_account_token("secret", "bank_0", "8000123")
    t2 = make_account_token("secret", "bank_1", "8000123")
    assert t1 == t1_again
    assert t1 != t2
    assert len(t1) == 32


def test_partition_isolation_on_shards() -> None:
    """No bank shard contains any raw account ID owned by another bank."""
    df = _make_sample_df()
    shards, token_dir = build_bank_shards(df, num_banks=3, secret="test-secret")
    assert len(shards) == 3
    all_own_sets = [set(s.own_accounts) for s in shards.values()]
    for i, s_i in enumerate(all_own_sets):
        for j, s_j in enumerate(all_own_sets):
            if i != j:
                assert s_i.isdisjoint(s_j)

    for bank_id, shard in shards.items():
        other_raw = set().union(*(set(s.own_accounts) for bid, s in shards.items() if bid != bank_id))
        if len(shard.cross_edges_local) > 0:
            remote_toks = set(shard.cross_edges_local["remote_token"].astype(str))
            assert remote_toks.isdisjoint(other_raw)
            assert all(tok in token_dir for tok in remote_toks)


def test_temporal_split_strict_ordering() -> None:
    """max(train) < min(val) < min(test)."""
    df = _make_sample_df()
    b = compute_temporal_boundaries(df["timestamp_sec"], train_ratio=0.5, val_ratio=0.25)
    train_df, val_df, test_df = split_window_edges(df, b)
    assert len(train_df) > 0 and len(val_df) > 0 and len(test_df) > 0
    assert b.train_max_sec < b.val_min_sec <= b.val_max_sec < b.test_min_sec
    assert int(train_df["timestamp_sec"].max()) < int(val_df["timestamp_sec"].min())
    assert int(val_df["timestamp_sec"].max()) < int(test_df["timestamp_sec"].min())


def test_feature_window_no_future_leak() -> None:
    """Features for train window match recomputing on a truncated file with future rows removed."""
    df = _make_sample_df()
    b = compute_temporal_boundaries(df["timestamp_sec"], train_ratio=0.5, val_ratio=0.25)
    shards_full, _ = build_bank_shards(df, num_banks=3, secret="test-secret")

    train_only_raw = df[df["timestamp_sec"] <= b.train_end_sec].copy()
    shards_trunc, _ = build_bank_shards(train_only_raw, num_banks=3, secret="test-secret")

    for bank_id, shard in shards_trunc.items():
        train_slice, _, _ = split_window_edges(shards_full[bank_id].all_local_tx, b)
        x_from_full, _ = extract_node_features(shard.own_accounts, train_slice, bank_id)
        x_from_trunc, _ = extract_node_features(
            shard.own_accounts, shards_trunc[bank_id].all_local_tx, bank_id
        )
        assert np.allclose(x_from_full, x_from_trunc, atol=1e-6)


def test_train_only_scaler() -> None:
    """Scaler statistics depend only on train features, not val/test."""
    rng = np.random.default_rng(0)
    x_train = rng.normal(0.0, 1.0, size=(50, 4)).astype(np.float32)
    x_val = rng.normal(100.0, 50.0, size=(20, 4)).astype(np.float32)
    scaler = fit_scaler(x_train, ["f0", "f1", "f2", "f3"])
    x_train_scaled = apply_scaler(x_train, scaler)
    x_val_scaled = apply_scaler(x_val, scaler)
    assert np.allclose(x_train_scaled.mean(axis=0), 0.0, atol=1e-5)
    assert x_val_scaled.mean() > 10.0


def test_label_leak_guard_imports() -> None:
    """Patterns file must never be referenced by ml/data, ml/models, or ml/federated."""
    for sub in ("data", "models", "federated"):
        sub_dir = ROOT_DIR / "ml" / sub
        if not sub_dir.exists():
            continue
        for py_file in sub_dir.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            assert "Patterns.txt" not in content, f"Patterns.txt referenced in {py_file}"
            assert "patterns_file" not in content, f"patterns_file referenced in {py_file}"


def test_processed_shards_if_present() -> None:
    """Verify real processed shards on disk (isolation, temporal order, no |corr| > 0.95)."""
    summary_path = ROOT_DIR / "data" / "processed" / "partition_summary.json"
    if not summary_path.exists():
        return
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    tb = summary["temporal_boundaries"]
    assert tb["train_max_sec"] < tb["val_min_sec"] <= tb["val_max_sec"] < tb["test_min_sec"]
    assert summary["num_banks"] >= 3

    all_tokens: list[set[str]] = []
    for bank_id in summary["banks"]:
        bank_dir = ROOT_DIR / "data" / "processed" / bank_id
        train_data = torch.load(bank_dir / "train.pt", weights_only=False)
        val_data = torch.load(bank_dir / "val.pt", weights_only=False)
        test_data = torch.load(bank_dir / "test.pt", weights_only=False)
        assert train_data.edge_index.size(1) <= val_data.edge_index.size(1) <= test_data.edge_index.size(1)
        all_tokens.append(set(train_data.tokens))

        # Check no feature has |correlation| > 0.95 with label
        x_np = train_data.x[train_data.mask].numpy()
        y_np = train_data.y[train_data.mask].numpy().astype(np.float32)
        if y_np.std() > 0:
            for j in range(x_np.shape[1]):
                col = x_np[:, j]
                if col.std() > 1e-6:
                    corr = abs(float(np.corrcoef(col, y_np)[0, 1]))
                    assert corr <= 0.95, f"Feature {j} in {bank_id} has suspicious corr={corr}"

    for i in range(len(all_tokens)):
        for j in range(i + 1, len(all_tokens)):
            assert all_tokens[i].isdisjoint(all_tokens[j])

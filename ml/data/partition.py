"""Partition transactions into K isolated bank shards with pseudonymous boundary stubs."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ml.data.tokenize import make_key_token


@dataclass
class BankShardData:
    """Private data view for a single bank before feature extraction."""

    bank_id: str
    own_accounts: list[str]
    own_tokens: list[str]
    intra_edges: pd.DataFrame
    cross_edges_local: pd.DataFrame
    all_local_tx: pd.DataFrame


def assign_logical_banks(
    df: pd.DataFrame,
    num_banks: int = 4,
    include_residual_bank: bool = True,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Map raw bank IDs to K logical banks (top K-1 by account count + residual bucket)."""
    if num_banks < 3 or num_banks > 6:
        raise ValueError(f"num_banks must be between 3 and 6, got {num_banks}")

    from_pairs = df[["From Bank", "from_key"]].rename(columns={"From Bank": "bank", "from_key": "acct"})
    to_pairs = df[["To Bank", "to_key"]].rename(columns={"To Bank": "bank", "to_key": "acct"})
    all_pairs = pd.concat([from_pairs, to_pairs], ignore_index=True).drop_duplicates()

    bank_counts = all_pairs.groupby("bank")["acct"].nunique().sort_values(ascending=False)
    top_n = num_banks - 1 if include_residual_bank else num_banks
    top_banks = list(bank_counts.index[:top_n])

    raw_to_logical: dict[str, str] = {
        str(raw_b): f"bank_{i}" for i, raw_b in enumerate(top_banks)
    }

    out = df.copy()
    residual_name = f"bank_{num_banks - 1}"
    if include_residual_bank:
        out["from_logical_bank"] = out["From Bank"].map(lambda b: raw_to_logical.get(str(b), residual_name))
        out["to_logical_bank"] = out["To Bank"].map(lambda b: raw_to_logical.get(str(b), residual_name))
    else:
        out = out[
            out["From Bank"].astype(str).isin(raw_to_logical)
            & out["To Bank"].astype(str).isin(raw_to_logical)
        ].copy()
        out["from_logical_bank"] = out["From Bank"].map(lambda b: raw_to_logical[str(b)])
        out["to_logical_bank"] = out["To Bank"].map(lambda b: raw_to_logical[str(b)])

    out["is_cross_logical_bank"] = out["from_logical_bank"] != out["to_logical_bank"]
    return out, raw_to_logical


def build_bank_shards(
    df: pd.DataFrame,
    num_banks: int,
    secret: str,
    include_residual_bank: bool = True,
) -> tuple[dict[str, BankShardData], dict[str, str]]:
    """Create isolated per-bank views where remote accounts appear only as HMAC tokens."""
    partitioned, _ = assign_logical_banks(
        df, num_banks=num_banks, include_residual_bank=include_residual_bank
    )

    # Precompute tokens for all unique account keys deterministically
    unique_keys = pd.unique(pd.concat([partitioned["from_key"], partitioned["to_key"]]))
    key_to_token: dict[str, str] = {str(k): make_key_token(secret, str(k)) for k in unique_keys}

    partitioned["from_token"] = partitioned["from_key"].map(key_to_token)
    partitioned["to_token"] = partitioned["to_key"].map(key_to_token)

    bank_ids = [f"bank_{i}" for i in range(num_banks)]
    token_directory: dict[str, str] = {}
    shards: dict[str, BankShardData] = {}

    for bank_id in bank_ids:
        from_mine = partitioned["from_logical_bank"] == bank_id
        to_mine = partitioned["to_logical_bank"] == bank_id

        own_from = partitioned.loc[from_mine, "from_key"]
        own_to = partitioned.loc[to_mine, "to_key"]
        own_accounts = sorted(set(own_from.astype(str)).union(set(own_to.astype(str))))
        own_tokens = [key_to_token[k] for k in own_accounts]
        for tok in own_tokens:
            token_directory[tok] = bank_id

        intra = partitioned.loc[from_mine & to_mine].copy()

        # Outgoing cross-bank: bank knows its own from_key, only remote to_token & to_logical_bank
        cross_out = partitioned.loc[from_mine & (~to_mine)].copy()
        cross_out["local_key"] = cross_out["from_key"]
        cross_out["local_token"] = cross_out["from_token"]
        cross_out["remote_token"] = cross_out["to_token"]
        cross_out["remote_bank"] = cross_out["to_logical_bank"]
        cross_out["direction"] = "out"

        # Incoming cross-bank: bank knows its own to_key, only remote from_token & from_logical_bank
        cross_in = partitioned.loc[(~from_mine) & to_mine].copy()
        cross_in["local_key"] = cross_in["to_key"]
        cross_in["local_token"] = cross_in["to_token"]
        cross_in["remote_token"] = cross_in["from_token"]
        cross_in["remote_bank"] = cross_in["from_logical_bank"]
        cross_in["direction"] = "in"

        cross_cols = [
            "timestamp_sec",
            "local_key",
            "local_token",
            "remote_token",
            "remote_bank",
            "direction",
            "Amount Received",
            "Receiving Currency",
            "Amount Paid",
            "Payment Currency",
            "Payment Format",
            "amount_paid_norm",
            "amount_received_norm",
            "Is Laundering",
        ]
        cross_local = pd.concat(
            [cross_out[cross_cols], cross_in[cross_cols]], ignore_index=True
        )

        # Strip remote raw IDs from all_local_tx so a shard never holds another bank's raw ID
        sanitized_intra = intra.copy()
        sanitized_cross_out = cross_out.copy()
        sanitized_cross_out["to_key"] = sanitized_cross_out["to_token"]
        sanitized_cross_out["Account.1"] = sanitized_cross_out["to_token"]
        sanitized_cross_in = cross_in.copy()
        sanitized_cross_in["from_key"] = sanitized_cross_in["from_token"]
        sanitized_cross_in["Account"] = sanitized_cross_in["from_token"]

        all_local_tx = pd.concat(
            [sanitized_intra, sanitized_cross_out, sanitized_cross_in], ignore_index=True
        ).sort_values("timestamp_sec", kind="mergesort")

        shards[bank_id] = BankShardData(
            bank_id=bank_id,
            own_accounts=own_accounts,
            own_tokens=own_tokens,
            intra_edges=intra,
            cross_edges_local=cross_local,
            all_local_tx=all_local_tx,
        )

    return shards, token_directory

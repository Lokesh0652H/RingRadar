"""Strict temporal splitting with observed-window node labeling."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray


@dataclass
class TemporalBoundaries:
    """Strict timestamp boundaries separating train, validation, and test windows."""

    train_end_sec: int
    val_end_sec: int
    train_max_sec: int
    val_min_sec: int
    val_max_sec: int
    test_min_sec: int
    test_max_sec: int


def compute_temporal_boundaries(
    timestamps_sec: pd.Series,
    train_ratio: float = 0.60,
    val_ratio: float = 0.20,
) -> TemporalBoundaries:
    """Compute strict timestamp cutoffs so max(train) < min(val) < min(test)."""
    sorted_ts = np.sort(timestamps_sec.to_numpy(dtype=np.int64))
    n = len(sorted_ts)
    if n < 3:
        raise ValueError("Need at least 3 transactions for temporal split.")

    raw_train_idx = int(n * train_ratio)
    raw_val_idx = int(n * (train_ratio + val_ratio))

    t_train = int(sorted_ts[min(max(raw_train_idx, 0), n - 2)])
    # Advance val_min past t_train so max(train) < min(val)
    val_start_candidates = sorted_ts[sorted_ts > t_train]
    if len(val_start_candidates) == 0:
        raise ValueError("Cannot separate train and validation timestamps strictly.")
    val_min = int(val_start_candidates[0])

    t_val = int(sorted_ts[min(max(raw_val_idx, 1), n - 1)])
    if t_val < val_min:
        t_val = val_min
    test_start_candidates = sorted_ts[sorted_ts > t_val]
    if len(test_start_candidates) == 0:
        # Step back one unique timestamp if raw_val_idx landed on the max timestamp
        unique_ts = np.unique(sorted_ts)
        if len(unique_ts) < 3:
            raise ValueError("Need at least 3 distinct timestamps for temporal split.")
        t_val = int(unique_ts[-2])
        test_start_candidates = sorted_ts[sorted_ts > t_val]

    test_min = int(test_start_candidates[0])
    return TemporalBoundaries(
        train_end_sec=t_train,
        val_end_sec=t_val,
        train_max_sec=int(sorted_ts[sorted_ts <= t_train].max()),
        val_min_sec=val_min,
        val_max_sec=int(sorted_ts[(sorted_ts > t_train) & (sorted_ts <= t_val)].max()),
        test_min_sec=test_min,
        test_max_sec=int(sorted_ts.max()),
    )


def split_window_edges(
    df: pd.DataFrame, boundaries: TemporalBoundaries
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Slice a DataFrame into strictly disjoint train, val, and test transaction windows."""
    ts = df["timestamp_sec"]
    train_df = df[ts <= boundaries.train_end_sec].copy()
    val_df = df[(ts > boundaries.train_end_sec) & (ts <= boundaries.val_end_sec)].copy()
    test_df = df[ts > boundaries.val_end_sec].copy()
    return train_df, val_df, test_df


def compute_window_labels(
    own_accounts: list[str],
    window_tx: pd.DataFrame,
    own_bank_id: str,
) -> tuple[NDArray[np.int64], NDArray[np.bool_]]:
    """Compute binary node labels and active-node mask from the observed window only.

    An account is positive (1) if it participates in any laundering transaction
    (Is Laundering == 1) within `window_tx` as either sender or receiver at `own_bank_id`.
    """
    acct_to_idx = {a: i for i, a in enumerate(own_accounts)}
    n = len(own_accounts)
    y = np.zeros(n, dtype=np.int64)
    active = np.zeros(n, dtype=bool)

    if len(window_tx) == 0:
        return y, active

    from_mine = window_tx["from_logical_bank"] == own_bank_id
    to_mine = window_tx["to_logical_bank"] == own_bank_id

    active_accts = set(window_tx.loc[from_mine, "from_key"].astype(str)).union(
        set(window_tx.loc[to_mine, "to_key"].astype(str))
    )
    for acct in active_accts:
        idx = acct_to_idx.get(acct)
        if idx is not None:
            active[idx] = True

    illicit = window_tx[window_tx["Is Laundering"] == 1]
    if len(illicit) > 0:
        illicit_from = illicit.loc[illicit["from_logical_bank"] == own_bank_id, "from_key"].astype(str)
        illicit_to = illicit.loc[illicit["to_logical_bank"] == own_bank_id, "to_key"].astype(str)
        for acct in set(illicit_from).union(set(illicit_to)):
            idx = acct_to_idx.get(acct)
            if idx is not None:
                y[idx] = 1

    return y, active

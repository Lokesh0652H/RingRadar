"""Dataset loader and schema validator for IBM AMLworld transactions."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EXPECTED_TRANS_COLUMNS: list[str] = [
    "Timestamp",
    "From Bank",
    "Account",
    "To Bank",
    "Account.1",
    "Amount Received",
    "Receiving Currency",
    "Amount Paid",
    "Payment Currency",
    "Payment Format",
    "Is Laundering",
]


def validate_transactions_schema(df: pd.DataFrame) -> None:
    """Validate that a DataFrame has the exact 11 expected IBM AMLworld columns."""
    cols = list(df.columns)
    if cols != EXPECTED_TRANS_COLUMNS:
        raise ValueError(
            f"Invalid transactions schema. Expected {EXPECTED_TRANS_COLUMNS}, got {cols}"
        )


def load_transactions(csv_path: str | Path, nrows: int | None = None) -> pd.DataFrame:
    """Load transactions CSV, validate schema, parse timestamps, and add account keys + scaled amounts."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Transactions file not found: {path}")

    header_df = pd.read_csv(path, nrows=0)
    validate_transactions_schema(header_df)

    df = pd.read_csv(
        path,
        nrows=nrows,
        dtype={
            "From Bank": "string",
            "Account": "string",
            "To Bank": "string",
            "Account.1": "string",
            "Receiving Currency": "string",
            "Payment Currency": "string",
            "Payment Format": "string",
            "Amount Received": "float64",
            "Amount Paid": "float64",
            "Is Laundering": "int64",
        },
    )

    df["timestamp_dt"] = pd.to_datetime(df["Timestamp"], format="%Y/%m/%d %H:%M", errors="coerce")
    if df["timestamp_dt"].isna().any():
        df["timestamp_dt"] = pd.to_datetime(df["Timestamp"], errors="raise")

    df["timestamp_sec"] = df["timestamp_dt"].astype("int64") // 10**9
    df["from_key"] = df["From Bank"].str.strip() + ":" + df["Account"].str.strip()
    df["to_key"] = df["To Bank"].str.strip() + ":" + df["Account.1"].str.strip()
    df["is_cross_bank"] = df["From Bank"].str.strip() != df["To Bank"].str.strip()

    # Normalise amounts per currency using z-score of log1p(amount) within each currency
    # (no external FX table is present in the dataset; currency remains a categorical feature).
    for col_amt, col_cur, out_col in [
        ("Amount Paid", "Payment Currency", "amount_paid_norm"),
        ("Amount Received", "Receiving Currency", "amount_received_norm"),
    ]:
        log_amt = df[col_amt].clip(lower=0.0).map(lambda x: float(__import__("math").log1p(x)))
        grp = log_amt.groupby(df[col_cur])
        mean = grp.transform("mean")
        std = grp.transform("std").fillna(1.0).replace(0.0, 1.0)
        df[out_col] = (log_amt - mean) / std

    return df

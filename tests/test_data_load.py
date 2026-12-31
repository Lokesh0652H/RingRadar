"""Tests for raw data schema validation and loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from ml.data.load import EXPECTED_TRANS_COLUMNS, load_transactions


def test_schema_validation_fails_on_wrong_columns(tmp_path: Path) -> None:
    """load_transactions raises ValueError when CSV columns do not match the 11-column schema."""
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("col_a,col_b,col_c\n1,2,3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid transactions schema"):
        load_transactions(bad_csv)


def test_load_transactions_parses_valid_csv(tmp_path: Path) -> None:
    """load_transactions parses a valid CSV matching the 11-column schema."""
    valid_csv = tmp_path / "valid.csv"
    header = ",".join(EXPECTED_TRANS_COLUMNS)
    row1 = "2022/09/01 00:20,010,8000EBD30,010,8000EBD30,3697.34,US Dollar,3697.34,US Dollar,Reinvestment,0"
    row2 = "2022/09/01 00:25,010,8000EBD30,020,8001F0001,500.00,US Dollar,500.00,US Dollar,Wire,1"
    valid_csv.write_text(f"{header}\n{row1}\n{row2}\n", encoding="utf-8")

    df = load_transactions(valid_csv)
    assert len(df) == 2
    assert list(df["from_key"]) == ["010:8000EBD30", "010:8000EBD30"]
    assert list(df["is_cross_bank"]) == [False, True]
    assert int(df["Is Laundering"].sum()) == 1

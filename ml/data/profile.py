"""Generate dataset profile JSON and Markdown summary from the raw IBM AMLworld CSV."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ml.config import ROOT_DIR, load_config
from ml.data.load import load_transactions
from ml.logging_setup import setup_logging


def compute_profile(df: pd.DataFrame, dataset_name: str) -> dict[str, object]:
    """Compute real summary statistics from a loaded transactions DataFrame."""
    unique_accounts = int(pd.concat([df["from_key"], df["to_key"]]).nunique())
    unique_banks = int(pd.concat([df["From Bank"], df["To Bank"]]).nunique())
    illicit_count = int((df["Is Laundering"] == 1).sum())
    total_rows = int(len(df))
    cross_bank_count = int(df["is_cross_bank"].sum())

    currencies = sorted(
        set(df["Payment Currency"].dropna().unique()).union(
            set(df["Receiving Currency"].dropna().unique())
        )
    )
    payment_formats = {
        str(k): int(v) for k, v in df["Payment Format"].value_counts().items()
    }

    return {
        "dataset": dataset_name,
        "row_count": total_rows,
        "unique_accounts": unique_accounts,
        "unique_banks": unique_banks,
        "time_min": str(df["timestamp_dt"].min()),
        "time_max": str(df["timestamp_dt"].max()),
        "illicit_count": illicit_count,
        "illicit_ratio": illicit_count / total_rows if total_rows else 0.0,
        "cross_bank_count": cross_bank_count,
        "cross_bank_share": cross_bank_count / total_rows if total_rows else 0.0,
        "currencies": currencies,
        "payment_formats": payment_formats,
    }


def write_profile_docs(profile: dict[str, object], json_out: Path, md_out: Path) -> None:
    """Persist profile JSON and human-readable Markdown report."""
    json_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.parent.mkdir(parents=True, exist_ok=True)

    with json_out.open("w", encoding="utf-8") as fh:
        json.dump(profile, fh, indent=2)

    pf_dict = profile["payment_formats"]
    pf_lines = (
        "\n".join(f"- **{k}**: {v:,}" for k, v in pf_dict.items())
        if isinstance(pf_dict, dict)
        else ""
    )
    currencies = ", ".join(profile["currencies"]) if isinstance(profile["currencies"], list) else ""

    md_text = f"""# Data Profile ({profile["dataset"]})

> **Note:** Synthetic UPI-style benchmark dataset (IBM AMLworld). Never claim as real Indian bank data.

| Metric | Value |
|---|---|
| Transactions | {profile["row_count"]:,} |
| Unique accounts | {profile["unique_accounts"]:,} |
| Unique banks | {profile["unique_banks"]:,} |
| Time range | {profile["time_min"]} to {profile["time_max"]} |
| Illicit transactions | {profile["illicit_count"]:,} ({float(str(profile["illicit_ratio"])) * 100:.4f}%) |
| Cross-bank transactions | {profile["cross_bank_count"]:,} ({float(str(profile["cross_bank_share"])) * 100:.2f}%) |
| Currencies ({len(profile["currencies"]) if isinstance(profile["currencies"], list) else 0}) | {currencies} |

## Payment Formats
{pf_lines}
"""
    with md_out.open("w", encoding="utf-8") as fh:
        fh.write(md_text)


def main() -> int:
    """Load the configured raw dataset and write artifacts/data_profile.json and docs/DATA_PROFILE.md."""
    cfg = load_config()
    log = setup_logging(cfg.log_level)
    trans_path = ROOT_DIR / cfg.dataset.raw_dir / cfg.dataset.transactions_file
    log.info("Profiling %s...", trans_path)
    df = load_transactions(trans_path)
    profile = compute_profile(df, dataset_name=cfg.dataset.name)
    json_out = ROOT_DIR / "artifacts" / "data_profile.json"
    md_out = ROOT_DIR / "docs" / "DATA_PROFILE.md"
    write_profile_docs(profile, json_out, md_out)
    log.info("Wrote %s and %s", json_out, md_out)
    print(json.dumps(profile, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

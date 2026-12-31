"""Verify that every metric in docs/BENCHMARK.md matches artifacts/benchmark/summary.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ml.config import ROOT_DIR


def verify_docs(
    summary_path: Path | None = None,
    md_path: Path | None = None,
) -> bool:
    """Check that every group's formatted numbers in summary.json appear verbatim in docs/BENCHMARK.md."""
    s_path = summary_path or (ROOT_DIR / "artifacts" / "benchmark" / "summary.json")
    m_path = md_path or (ROOT_DIR / "docs" / "BENCHMARK.md")

    summary = json.loads(s_path.read_text(encoding="utf-8"))
    md_text = m_path.read_text(encoding="utf-8")

    for g in summary["groups"]:
        m = g["metrics"]
        expected_snippets = [
            g["label"],
            f"{m['auc_roc']['mean']:.4f} ± {m['auc_roc']['std']:.4f}",
            f"{m['pr_auc']['mean']:.4f} ± {m['pr_auc']['std']:.4f}",
            f"{m['p_at_r10']['mean']:.4f} ± {m['p_at_r10']['std']:.4f}",
            f"{m['f1']['mean']:.4f} ± {m['f1']['std']:.4f}",
        ]
        for snip in expected_snippets:
            if snip not in md_text:
                print(f"MISMATCH: '{snip}' not found in {m_path}", file=sys.stderr)
                return False

    for lk in summary["privacy_attacks"]:
        expected = [
            lk["run_id"],
            f"{lk['inversion_r2']:.4f}",
            f"{lk['attribute_inference_acc']:.4f}",
            f"{lk['membership_inference_auc']:.4f}",
            f"{lk['leakage_score']:.4f}",
        ]
        for snip in expected:
            if snip not in md_text:
                print(f"MISMATCH: '{snip}' not found in {m_path}", file=sys.stderr)
                return False

    print("VERIFIED: All numbers in docs/BENCHMARK.md match artifacts/benchmark/summary.json.")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if verify_docs() else 1)

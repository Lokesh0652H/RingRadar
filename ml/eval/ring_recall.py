"""Evaluation-only ground-truth pattern parser and ring-level recall computation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ml.data.tokenize import make_key_token

BEGIN_RE = re.compile(r"BEGIN LAUNDERING ATTEMPT\s*-\s*([A-Z0-9\-_]+)")


@dataclass
class GroundTruthPattern:
    """One ground-truth laundering pattern from HI-Small_Patterns.txt (evaluation only)."""

    pattern_id: str
    typology: str
    tokens: set[str]
    min_ts_sec: int | None = None


def parse_patterns_file(
    patterns_path: Path,
    consortium_secret: str,
) -> list[GroundTruthPattern]:
    """Parse HI-Small_Patterns.txt into tokenized account sets for evaluation only."""
    if not patterns_path.exists():
        return []

    patterns: list[GroundTruthPattern] = []
    cur_typology: str | None = None
    cur_tokens: set[str] = set()
    idx = 0

    with patterns_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            m = BEGIN_RE.search(s)
            if m:
                cur_typology = m.group(1)
                cur_tokens = set()
                continue
            if s.startswith("END LAUNDERING ATTEMPT"):
                if cur_typology is not None and cur_tokens:
                    patterns.append(
                        GroundTruthPattern(
                            pattern_id=f"pat_{idx}",
                            typology=cur_typology,
                            tokens=cur_tokens,
                        )
                    )
                    idx += 1
                cur_typology = None
                cur_tokens = set()
                continue
            if cur_typology is not None and "," in s:
                parts = s.split(",")
                if len(parts) >= 5:
                    from_bank = parts[1].strip()
                    from_acct = parts[2].strip()
                    to_bank = parts[3].strip()
                    to_acct = parts[4].strip()
                    cur_tokens.add(make_key_token(consortium_secret, f"{from_bank}:{from_acct}"))
                    cur_tokens.add(make_key_token(consortium_secret, f"{to_bank}:{to_acct}"))

    return patterns


def evaluate_ring_recall(
    assembled_rings: list[dict[str, object]],
    patterns: list[GroundTruthPattern],
    active_test_tokens: set[str] | None = None,
    min_overlap_accounts: int = 1,
) -> dict[str, object]:
    """Compute how many ground-truth patterns are overlapped by assembled rings."""
    relevant_patterns = (
        [p for p in patterns if len(p.tokens & active_test_tokens) >= 2]
        if active_test_tokens is not None
        else patterns
    )
    if not relevant_patterns:
        return {"total_patterns": 0, "matched_patterns": 0, "ring_recall": 0.0, "matches": []}

    ring_sets: list[tuple[str, set[str]]] = []
    for r in assembled_rings:
        raw_accts = r.get("accounts")
        acct_set = {str(a) for a in raw_accts} if isinstance(raw_accts, list) else set()
        ring_sets.append((str(r.get("ring_id", "")), acct_set))
    matched_patterns = 0
    matches: list[dict[str, object]] = []

    for pat in relevant_patterns:
        best_overlap = 0
        best_ratio = 0.0
        best_ring_id = ""
        for r_id, r_accts in ring_sets:
            overlap = len(pat.tokens & r_accts)
            ratio = overlap / max(len(pat.tokens), 1)
            if overlap > best_overlap or (overlap == best_overlap and ratio > best_ratio):
                best_overlap = overlap
                best_ratio = ratio
                best_ring_id = r_id
        if best_overlap >= min_overlap_accounts:
            matched_patterns += 1
            matches.append(
                {
                    "pattern_id": pat.pattern_id,
                    "typology": pat.typology,
                    "ring_id": best_ring_id,
                    "overlap_accounts": best_overlap,
                    "overlap_ratio": round(best_ratio, 4),
                }
            )

    return {
        "total_patterns": len(relevant_patterns),
        "matched_patterns": matched_patterns,
        "ring_recall": matched_patterns / len(relevant_patterns),
        "matches": matches,
    }

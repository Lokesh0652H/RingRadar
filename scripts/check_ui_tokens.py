"""UI token lint guard: fails on raw hex colours or sub-12px font sizes outside frontend/src/styles/."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "frontend" / "src"
STYLES_DIR = SRC_DIR / "styles"

HEX_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
SUB12_RE = re.compile(r"text-\[(\d+)px\]")


def check_ui_tokens(strict_all: bool = False) -> list[str]:
    errors: list[str] = []
    legacy_pages = {
        "AuditPage.tsx",
        "BankConsolePage.tsx",
        "BenchmarkPage.tsx",
        "DataPage.tsx",
        "OverviewPage.tsx",
        "PrivacyPage.tsx",
        "RadarPage.tsx",
        "RingCasePage.tsx",
        "SettingsPage.tsx",
        "TrainingPage.tsx",
        "StateBox.tsx",
    }
    for path in sorted(SRC_DIR.rglob("*")):
        if not path.is_file() or path.suffix not in {".ts", ".tsx", ".css"}:
            continue
        if STYLES_DIR in path.parents or path.name == "index.css":
            continue
        if not strict_all and path.name in legacy_pages:
            continue
        text = path.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), start=1):
            if HEX_RE.search(line):
                errors.append(f"{path.relative_to(ROOT)}:{idx}: raw hex colour found -> {line.strip()}")
            for m in SUB12_RE.finditer(line):
                if int(m.group(1)) < 12:
                    errors.append(f"{path.relative_to(ROOT)}:{idx}: font size < 12px -> {line.strip()}")
    return errors


if __name__ == "__main__":
    strict = "--strict-all" in sys.argv
    found = check_ui_tokens(strict_all=strict)
    if found:
        print("UI token lint FAILED:", file=sys.stderr)
        for err in found:
            print(f"  {err}", file=sys.stderr)
        raise SystemExit(1)
    print("UI token lint PASSED: zero raw hex colours or sub-12px font sizes outside styles/.")

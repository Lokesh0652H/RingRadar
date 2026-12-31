"""Cross-platform task runner mirroring Makefile targets for Windows & POSIX."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = ROOT / ".venv"


def get_python() -> str:
    """Return the path to the virtualenv Python interpreter."""
    if os.name == "nt":
        candidate = VENV_DIR / "Scripts" / "python.exe"
    else:
        candidate = VENV_DIR / "bin" / "python"
    return str(candidate) if candidate.exists() else sys.executable


def run(cmd: list[str]) -> int:
    """Run a command from the project root and return its exit code."""
    print(f"+ {' '.join(cmd)}", flush=True)
    return subprocess.call(cmd, cwd=ROOT)


def task_setup() -> int:
    """Create .venv and install editable package with dev dependencies."""
    uv = shutil.which("uv")
    if uv:
        code = run([uv, "venv", str(VENV_DIR), "--python", "3.11"])
        if code != 0:
            return code
        return run([uv, "pip", "install", "--python", get_python(), "-e", ".[dev]"])

    code = run([sys.executable, "-m", "venv", str(VENV_DIR)])
    if code != 0:
        return code
    py = get_python()
    code = run([py, "-m", "pip", "install", "--upgrade", "pip"])
    if code != 0:
        return code
    return run([py, "-m", "pip", "install", "-e", ".[dev]"])


def task_lint() -> int:
    """Run ruff and mypy."""
    py = get_python()
    code = run([py, "-m", "ruff", "check", "ml", "services", "scripts", "tests"])
    if code != 0:
        return code
    return run([py, "-m", "mypy", "ml", "services"])


def task_test() -> int:
    """Run pytest."""
    return run([get_python(), "-m", "pytest", "tests"])


def main() -> int:
    """CLI entrypoint."""
    if len(sys.argv) < 2:
        print("Usage: python scripts/run_task.py <setup|lint|test|data|benchmark>")
        return 2

    target = sys.argv[1]
    dispatch = {
        "setup": task_setup,
        "lint": task_lint,
        "test": task_test,
        "data": lambda: run([get_python(), "scripts/download_data.py"]),
        "benchmark": lambda: run([get_python(), "-m", "ml.eval.benchmark"]),
    }
    fn = dispatch.get(target)
    if fn is None:
        print(f"Unknown target: {target}")
        return 2
    return fn()


if __name__ == "__main__":
    raise SystemExit(main())

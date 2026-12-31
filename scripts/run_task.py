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


def task_dev() -> int:
    """Launch K bank services and the coordinator as separate processes."""
    import json
    import time

    import httpx

    from ml.config import load_config

    cfg = load_config()
    py = get_python()
    num_banks = cfg.partition.num_banks
    coord_port = int(os.getenv("COORDINATOR_PORT", "8001"))
    bank_base_port = int(os.getenv("BANK_BASE_PORT", "8101"))

    procs: list[subprocess.Popen[bytes]] = []
    bank_urls: dict[str, str] = {}

    try:
        for i in range(num_banks):
            bid = f"bank_{i}"
            port = bank_base_port + i
            bank_urls[bid] = f"http://127.0.0.1:{port}"
            env = os.environ.copy()
            env["RINGRADAR_BANK_ID"] = bid
            env["RINGRADAR_BANK_SHARD_DIR"] = str(ROOT / cfg.dataset.processed_dir / bid)
            p = subprocess.Popen(
                [py, "-m", "uvicorn", "services.bank.app:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env=env,
            )
            procs.append(p)

        coord_env = os.environ.copy()
        coord_env["RINGRADAR_BANK_URLS"] = json.dumps(bank_urls)
        p_coord = subprocess.Popen(
            [py, "-m", "uvicorn", "services.coordinator.app:app", "--host", "127.0.0.1", "--port", str(coord_port)],
            cwd=ROOT,
            env=coord_env,
        )
        procs.append(p_coord)

        gw_port = int(os.getenv("GATEWAY_PORT", "8000"))
        gw_env = os.environ.copy()
        gw_env["RINGRADAR_COORDINATOR_URL"] = f"http://127.0.0.1:{coord_port}"
        p_gw = subprocess.Popen(
            [py, "-m", "uvicorn", "services.gateway.app:app", "--host", "127.0.0.1", "--port", str(gw_port)],
            cwd=ROOT,
            env=gw_env,
        )
        procs.append(p_gw)

        coord_url = f"http://127.0.0.1:{gw_port}/health"
        for _ in range(30):
            try:
                r = httpx.get(coord_url, timeout=2.0)
                if r.status_code == 200 and r.json().get("status") == "ok":
                    print(f"RingRadar stack ready at http://127.0.0.1:{coord_port}", flush=True)
                    break
            except Exception:
                pass
            time.sleep(1.0)

        while all(p.poll() is None for p in procs):
            time.sleep(1.0)
        return 1
    except KeyboardInterrupt:
        print("Shutting down RingRadar services...", flush=True)
        return 0
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> int:
    """CLI entrypoint."""
    if len(sys.argv) < 2:
        print("Usage: python scripts/run_task.py <setup|lint|test|data|dev|benchmark>")
        return 2

    target = sys.argv[1]
    dispatch = {
        "setup": task_setup,
        "lint": task_lint,
        "test": task_test,
        "data": lambda: run([get_python(), "scripts/download_data.py"]),
        "dev": task_dev,
        "benchmark": lambda: run([get_python(), "-m", "ml.eval.benchmark"]),
    }
    fn = dispatch.get(target)
    if fn is None:
        print(f"Unknown target: {target}")
        return 2
    return fn()


if __name__ == "__main__":
    raise SystemExit(main())

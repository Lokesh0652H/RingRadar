"""Launch full stack (4 banks + coordinator + gateway + Vite) and run Playwright E2E."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import httpx

from ml.config import ROOT_DIR, load_config


def main() -> int:
    cfg = load_config()
    py = sys.executable
    num_banks = cfg.partition.num_banks
    coord_port = 8001
    gw_port = int(os.getenv("GATEWAY_PORT", "8010"))
    bank_base_port = 8101

    procs: list[subprocess.Popen[bytes]] = []
    bank_urls: dict[str, str] = {}

    try:
        for i in range(num_banks):
            bid = f"bank_{i}"
            port = bank_base_port + i
            bank_urls[bid] = f"http://127.0.0.1:{port}"
            env = os.environ.copy()
            env["RINGRADAR_BANK_ID"] = bid
            env["RINGRADAR_BANK_SHARD_DIR"] = str(ROOT_DIR / cfg.dataset.processed_dir / bid)
            procs.append(
                subprocess.Popen(
                    [py, "-m", "uvicorn", "services.bank.app:app", "--host", "127.0.0.1", "--port", str(port)],
                    cwd=ROOT_DIR,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )

        coord_env = os.environ.copy()
        coord_env["RINGRADAR_BANK_URLS"] = json.dumps(bank_urls)
        procs.append(
            subprocess.Popen(
                [py, "-m", "uvicorn", "services.coordinator.app:app", "--host", "127.0.0.1", "--port", str(coord_port)],
                cwd=ROOT_DIR,
                env=coord_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )

        gw_env = os.environ.copy()
        gw_env["RINGRADAR_COORDINATOR_URL"] = f"http://127.0.0.1:{coord_port}"
        procs.append(
            subprocess.Popen(
                [py, "-m", "uvicorn", "services.gateway.app:app", "--host", "127.0.0.1", "--port", str(gw_port)],
                cwd=ROOT_DIR,
                env=gw_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )

        npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
        vite_env = os.environ.copy()
        vite_env["VITE_API_TARGET"] = f"http://127.0.0.1:{gw_port}"
        procs.append(
            subprocess.Popen(
                [npm_cmd, "run", "dev"],
                cwd=ROOT_DIR / "frontend",
                env=vite_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )

        for _ in range(40):
            try:
                r1 = httpx.get(f"http://127.0.0.1:{gw_port}/health", timeout=2.0)
                r2 = httpx.get("http://127.0.0.1:5173/", timeout=2.0)
                if r1.status_code == 200 and r1.json().get("status") == "ok" and r2.status_code == 200:
                    print("Full stack + Vite ready.", flush=True)
                    break
            except Exception:
                pass
            time.sleep(1.0)

        env_node = os.environ.copy()
        env_node["NODE_PATH"] = str(ROOT_DIR / "frontend" / "node_modules")
        res = subprocess.run(["node", "scripts/e2e_playwright.mjs"], cwd=ROOT_DIR, env=env_node, check=False)
        return res.returncode
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    raise SystemExit(main())

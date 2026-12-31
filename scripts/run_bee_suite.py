"""Run BEE (no-DP and DP eps in {8,4,2,1}) x 3 seeds over live HTTP bank+coordinator services."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import httpx

from ml.config import ROOT_DIR, load_config

SETTINGS: list[tuple[str, float | None]] = [
    ("bee_nodp", None),
    ("bee_eps8", 8.0),
    ("bee_eps4", 4.0),
    ("bee_eps2", 2.0),
    ("bee_eps1", 1.0),
]
SEEDS = (42, 43, 44)


def main() -> int:
    cfg = load_config()
    py = sys.executable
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
            env["RINGRADAR_BANK_SHARD_DIR"] = str(ROOT_DIR / cfg.dataset.processed_dir / bid)
            p = subprocess.Popen(
                [py, "-m", "uvicorn", "services.bank.app:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT_DIR,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            procs.append(p)

        coord_env = os.environ.copy()
        coord_env["RINGRADAR_BANK_URLS"] = json.dumps(bank_urls)
        p_coord = subprocess.Popen(
            [py, "-m", "uvicorn", "services.coordinator.app:app", "--host", "127.0.0.1", "--port", str(coord_port)],
            cwd=ROOT_DIR,
            env=coord_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(p_coord)

        coord_url = f"http://127.0.0.1:{coord_port}"
        healthy = False
        for _ in range(40):
            try:
                r = httpx.get(f"{coord_url}/health", timeout=3.0)
                if r.status_code == 200 and r.json().get("status") == "ok":
                    healthy = True
                    break
            except Exception:
                pass
            time.sleep(1.0)

        if not healthy:
            print("ERROR: Coordinator/banks did not become healthy.", flush=True)
            return 1

        for prefix, eps in SETTINGS:
            for seed in SEEDS:
                run_id = f"{prefix}_{seed}"
                metrics_path = ROOT_DIR / "artifacts" / "runs" / run_id / "metrics.json"
                if metrics_path.exists():
                    print(f"[SKIP] {run_id} already exists.", flush=True)
                    continue

                r = httpx.post(
                    f"{coord_url}/training/runs",
                    json={
                        "run_id": run_id,
                        "mode": "federated",
                        "model_type": cfg.training.model_type,
                        "hidden_dim": cfg.training.hidden_dim,
                        "embed_dim": cfg.training.embed_dim,
                        "rounds": 10,
                        "local_epochs": 2,
                        "lr": cfg.training.lr,
                        "fedprox_mu": cfg.training.fedprox_mu,
                        "epsilon": eps,
                        "delta": cfg.training.delta,
                        "clip_norm": cfg.training.clip_norm,
                        "seed": seed,
                    },
                    timeout=10.0,
                )
                r.raise_for_status()

                while True:
                    sr = httpx.get(f"{coord_url}/training/runs/{run_id}", timeout=10.0)
                    sr.raise_for_status()
                    doc = sr.json()
                    if doc["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                        break
                    time.sleep(5.0)

                if doc["status"] != "COMPLETED":
                    print(f"ERROR: {run_id} failed: {doc.get('error_message')}", flush=True)
                    return 1

                pm = doc["metrics"]["pooled_test_metrics"]
                last_rnd = doc["rounds"][-1]
                print(
                    f"{run_id}: AUC={pm['auc_roc']:.4f} | PR-AUC={pm['pr_auc']:.4f} | "
                    f"P@R10={pm['p_at_r10']:.4f} | eps_spent={last_rnd['epsilon_spent']:.2f} | "
                    f"bytes/rnd={last_rnd['bytes_exchanged']:,}",
                    flush=True,
                )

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


if __name__ == "__main__":
    raise SystemExit(main())

"""Spin up separate bank + coordinator processes, verify /health, and run FedAvg over HTTP."""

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
        )
        procs.append(p_coord)

        coord_url = f"http://127.0.0.1:{coord_port}"
        healthy = False
        for _ in range(40):
            try:
                r = httpx.get(f"{coord_url}/health", timeout=3.0)
                if r.status_code == 200 and r.json().get("status") == "ok":
                    print("HEALTH:", json.dumps(r.json(), indent=2), flush=True)
                    healthy = True
                    break
            except Exception:
                pass
            time.sleep(1.0)

        if not healthy:
            print("ERROR: Coordinator/banks did not become healthy in time.", flush=True)
            return 1

        for seed in (42, 43, 44):
            run_id = f"fedavg_{seed}"
            print(f"\n=== Starting {run_id} (10 rounds over HTTP) ===", flush=True)
            r = httpx.post(
                f"{coord_url}/training/runs",
                json={
                    "run_id": run_id,
                    "mode": "fedavg",
                    "model_type": cfg.training.model_type,
                    "hidden_dim": cfg.training.hidden_dim,
                    "rounds": 10,
                    "local_epochs": 2,
                    "lr": cfg.training.lr,
                    "fedprox_mu": cfg.training.fedprox_mu,
                    "seed": seed,
                },
                timeout=10.0,
            )
            r.raise_for_status()

            while True:
                status_resp = httpx.get(f"{coord_url}/training/runs/{run_id}", timeout=10.0)
                status_resp.raise_for_status()
                run_doc = status_resp.json()
                if run_doc["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
                    break
                time.sleep(5.0)

            if run_doc["status"] != "COMPLETED":
                print(f"ERROR: {run_id} ended with {run_doc['status']}: {run_doc.get('error_message')}")
                return 1

            rounds = run_doc["rounds"]
            print(
                f"{run_id}: Round 1 val_pr_auc={rounds[0]['val_pr_auc']:.4f} -> "
                f"Round {len(rounds)} val_pr_auc={rounds[-1]['val_pr_auc']:.4f}",
                flush=True,
            )
            pm = run_doc["metrics"]["pooled_test_metrics"]
            print(
                f"{run_id} TEST: AUC-ROC={pm['auc_roc']:.4f}, PR-AUC={pm['pr_auc']:.4f}, "
                f"P@R10={pm['p_at_r10']:.4f}, F1={pm['f1']:.4f}",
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

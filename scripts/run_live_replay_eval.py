"""Run live HTTP replay on the test period: local-only vs federated, latency, and ring recall."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import httpx
import pandas as pd

from ml.config import ROOT_DIR, load_config
from ml.eval.ring_recall import evaluate_ring_recall, parse_patterns_file
from services.stream.replay import prepare_test_stream_file


def _run_replay_mode(
    coord_url: str,
    run_id: str,
    local_only: bool,
    max_events: int,
    threshold: float,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    r = httpx.post(
        f"{coord_url}/stream/start",
        json={
            "run_id": run_id,
            "speed": "max",
            "threshold": threshold,
            "local_only": local_only,
            "max_events": max_events,
        },
        timeout=10.0,
    )
    r.raise_for_status()

    while True:
        st = httpx.get(f"{coord_url}/stream/state", timeout=10.0).json()
        if st["status"] == "FAILED":
            raise RuntimeError(f"Replay failed for {run_id}: {st}")
        if st["status"] in ("COMPLETED", "STOPPED") and st["events_processed"] > 0:
            break
        time.sleep(1.0)

    rings = httpx.get(f"{coord_url}/rings?limit=500", timeout=10.0).json()
    return st, rings


def main() -> int:
    cfg = load_config()
    py = sys.executable
    num_banks = cfg.partition.num_banks
    coord_port = int(os.getenv("COORDINATOR_PORT", "8001"))
    bank_base_port = int(os.getenv("BANK_BASE_PORT", "8101"))

    print("Preparing test stream CSV...", flush=True)
    stream_csv = prepare_test_stream_file()
    max_events = 10000
    threshold = 0.35
    df_ev = pd.read_csv(stream_csv, nrows=max_events)
    active_tokens = set(df_ev["src_token"].astype(str)).union(set(df_ev["dst_token"].astype(str)))

    patterns_path = ROOT_DIR / cfg.dataset.raw_dir / cfg.dataset.patterns_file
    patterns = parse_patterns_file(patterns_path, cfg.consortium_secret)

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
        for _ in range(40):
            try:
                r = httpx.get(f"{coord_url}/health", timeout=3.0)
                if r.status_code == 200 and r.json().get("status") == "ok":
                    break
            except Exception:
                pass
            time.sleep(1.0)

        # 1. Local-only replay
        st_loc, rings_loc = _run_replay_mode(
            coord_url, run_id="local_42", local_only=True, max_events=max_events, threshold=threshold
        )
        recall_loc = evaluate_ring_recall(rings_loc, patterns, active_test_tokens=active_tokens)

        # 2. Federated BEE replay (runs second so assembled rings remain in coordinator.db)
        st_fed, rings_fed = _run_replay_mode(
            coord_url, run_id="bee_eps8_42", local_only=False, max_events=max_events, threshold=threshold
        )
        recall_fed = evaluate_ring_recall(rings_fed, patterns, active_test_tokens=active_tokens)

        report = {
            "events_replayed": max_events,
            "federated": {
                "state": st_fed,
                "rings_count": len(rings_fed),
                "ring_recall": recall_fed,
            },
            "local_only": {
                "state": st_loc,
                "rings_count": len(rings_loc),
                "ring_recall": recall_loc,
            },
        }
        out_path = ROOT_DIR / "artifacts" / "stream_eval.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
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

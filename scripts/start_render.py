"""Single-container entrypoint for Render: launches 4 bank services, coordinator, and gateway."""

from __future__ import annotations

import os
import subprocess
import sys
import time


def main() -> None:
    port = os.getenv("PORT", "8000")
    env = os.environ.copy()
    env["GATEWAY_PORT"] = port

    # Ensure dataset shards exist if starting on a fresh Render filesystem
    if not os.path.exists("data/processed/bank_0"):
        subprocess.run([sys.executable, "scripts/run_task.py", "data"], env=env, check=False)

    procs = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "services.bank.app:create_app_from_env", "--factory", "--host", "127.0.0.1", "--port", "8101"], env={**env, "RINGRADAR_BANK_ID": "bank_0"}),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "services.bank.app:create_app_from_env", "--factory", "--host", "127.0.0.1", "--port", "8102"], env={**env, "RINGRADAR_BANK_ID": "bank_1"}),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "services.bank.app:create_app_from_env", "--factory", "--host", "127.0.0.1", "--port", "8103"], env={**env, "RINGRADAR_BANK_ID": "bank_2"}),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "services.bank.app:create_app_from_env", "--factory", "--host", "127.0.0.1", "--port", "8104"], env={**env, "RINGRADAR_BANK_ID": "bank_3"}),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "services.coordinator.app:app", "--host", "127.0.0.1", "--port", "8001"], env=env),
    ]
    time.sleep(3)
    gw = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "services.gateway.app:app", "--host", "0.0.0.0", "--port", port],
        env=env,
    )
    gw.wait()
    for p in procs:
        p.terminate()


if __name__ == "__main__":
    main()

"""Single-process entrypoint for Render Free (512 MiB): prepares compact real HI-Small shards if missing and runs all 6 FastAPI apps in one asyncio loop."""

from __future__ import annotations

import asyncio
import gc
import hashlib
import json
import os
import urllib.request
from pathlib import Path

import uvicorn


HF_BASE = "https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI/resolve/main"


def ensure_compact_dataset() -> None:
    """Download a compact real slice (25,000 rows) of HI-Small if processed shards are absent."""
    if Path("data/processed/bank_0").exists():
        return

    raw_dir = Path("data/raw")
    raw_dir.mkdir(parents=True, exist_ok=True)
    files_meta: dict[str, dict[str, object]] = {}

    # Stream first 25,000 rows of HI-Small_Trans.csv so Render 512 MiB never OOMs
    trans_path = raw_dir / "HI-Small_Trans.csv"
    if not trans_path.exists():
        req = urllib.request.Request(f"{HF_BASE}/HI-Small_Trans.csv", headers={"User-Agent": "RingRadar"})
        h = hashlib.sha256()
        count = 0
        with urllib.request.urlopen(req, timeout=60) as resp, trans_path.open("wb") as out:
            for line in resp:
                out.write(line)
                h.update(line)
                count += 1
                if count >= 25001:
                    break
        files_meta["HI-Small_Trans.csv"] = {
            "size_bytes": trans_path.stat().st_size,
            "sha256": h.hexdigest(),
            "line_count": count,
        }

    for fname in ("HI-Small_accounts.csv", "HI-Small_Patterns.txt"):
        fpath = raw_dir / fname
        if not fpath.exists():
            req = urllib.request.Request(f"{HF_BASE}/{fname}", headers={"User-Agent": "RingRadar"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            fpath.write_bytes(data)
            files_meta[fname] = {
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "line_count": data.count(b"\n"),
            }

    (raw_dir / "MANIFEST.json").write_text(json.dumps({"dataset": "HI-Small", "files": files_meta}, indent=2))

    from ml.config import load_config
    from ml.data.prepare import prepare_all

    prepare_all(load_config())
    gc.collect()


async def serve_all() -> None:
    port = int(os.getenv("PORT", "8000"))

    from services.bank.app import create_bank_app
    from services.coordinator.app import create_coordinator_app
    from services.gateway.app import create_gateway_app

    servers = [
        uvicorn.Server(uvicorn.Config(create_bank_app("bank_0"), host="127.0.0.1", port=8101, log_level="warning")),
        uvicorn.Server(uvicorn.Config(create_bank_app("bank_1"), host="127.0.0.1", port=8102, log_level="warning")),
        uvicorn.Server(uvicorn.Config(create_bank_app("bank_2"), host="127.0.0.1", port=8103, log_level="warning")),
        uvicorn.Server(uvicorn.Config(create_bank_app("bank_3"), host="127.0.0.1", port=8104, log_level="warning")),
        uvicorn.Server(uvicorn.Config(create_coordinator_app(), host="127.0.0.1", port=8001, log_level="warning")),
        uvicorn.Server(uvicorn.Config(create_gateway_app(), host="0.0.0.0", port=port, log_level="info")),
    ]
    await asyncio.gather(*(s.serve() for s in servers))


def main() -> None:
    ensure_compact_dataset()
    asyncio.run(serve_all())


if __name__ == "__main__":
    main()

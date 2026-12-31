"""Download and verify the IBM AMLworld dataset (Kaggle primary, Hugging Face mirror fallback)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

from ml.config import ROOT_DIR, load_config
from ml.logging_setup import setup_logging

HF_MIRROR_BASE = "https://huggingface.co/datasets/OsamaMIT/IBM-AML-HI/resolve/main"
KAGGLE_DATASET = "ealtman2019/ibm-transactions-for-anti-money-laundering-aml"
EXPECTED_TRANS_HEADERS = {
    (
        "Timestamp,From Bank,Account,To Bank,Account,"
        "Amount Received,Receiving Currency,Amount Paid,Payment Currency,"
        "Payment Format,Is Laundering"
    ),
    (
        "Timestamp,From Bank,Account,To Bank,Account.1,"
        "Amount Received,Receiving Currency,Amount Paid,Payment Currency,"
        "Payment Format,Is Laundering"
    ),
}


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using streaming reads."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def has_kaggle_credentials() -> bool:
    """Return True if Kaggle credentials are configured via env vars or ~/.kaggle/kaggle.json."""
    if os.getenv("KAGGLE_USERNAME") and os.getenv("KAGGLE_KEY"):
        return True
    kaggle_json = Path.home() / ".kaggle" / "kaggle.json"
    return kaggle_json.exists()


def print_manual_kaggle_instructions(raw_dir: Path) -> None:
    """Print step-by-step instructions to configure Kaggle credentials."""
    print(
        "\n[Kaggle credentials not found]\n"
        "To download directly from Kaggle:\n"
        "  1. Sign in at https://www.kaggle.com -> Settings -> API -> Create New Token.\n"
        "  2. Save the downloaded kaggle.json to ~/.kaggle/kaggle.json "
        "(or set KAGGLE_USERNAME and KAGGLE_KEY env vars).\n"
        f"  3. Re-run: python scripts/download_data.py (target dir: {raw_dir})\n",
        flush=True,
    )


def download_from_kaggle(raw_dir: Path, files: list[str], logger_name: str = "download") -> bool:
    """Attempt to download required files via the Kaggle CLI/API."""
    log = setup_logging()
    if not has_kaggle_credentials():
        return False

    log.info("Attempting Kaggle download for %s...", KAGGLE_DATASET)
    for fname in files:
        target = raw_dir / fname
        if target.exists():
            continue
        cmd = [
            sys.executable,
            "-m",
            "kaggle",
            "datasets",
            "download",
            "-d",
            KAGGLE_DATASET,
            "-f",
            fname,
            "-p",
            str(raw_dir),
            "--force",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            log.warning("Kaggle download failed for %s: %s", fname, result.stderr.strip())
            return False
        zip_path = raw_dir / f"{fname}.zip"
        if zip_path.exists():
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(raw_dir)
            zip_path.unlink()
    return all((raw_dir / f).exists() for f in files)


def download_from_hf_mirror(raw_dir: Path, files: list[str]) -> bool:
    """Download required files from the public Hugging Face mirror."""
    log = setup_logging()
    for fname in files:
        target = raw_dir / fname
        if target.exists():
            continue
        url = f"{HF_MIRROR_BASE}/{fname}"
        log.info("Downloading %s from Hugging Face mirror: %s", fname, url)
        tmp_path = raw_dir / f"{fname}.part"
        try:
            with (
                httpx.Client(follow_redirects=True, timeout=120.0) as client,
                client.stream("GET", url) as resp,
            ):
                if resp.status_code != 200:
                    log.warning("Mirror returned HTTP %d for %s", resp.status_code, url)
                    return False
                total = int(resp.headers.get("content-length", "0"))
                downloaded = 0
                with tmp_path.open("wb") as out:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total > 0 and downloaded % (50 * 1024 * 1024) < len(chunk):
                            pct = (downloaded / total) * 100
                            log.info("  %s: %.1f%% (%d MB)", fname, pct, downloaded // (1024 * 1024))
            tmp_path.replace(target)
        except Exception as exc:
            log.warning("Failed downloading %s from mirror: %s", fname, exc)
            if tmp_path.exists():
                tmp_path.unlink()
            return False
    return all((raw_dir / f).exists() for f in files)


def verify_trans_header(trans_path: Path) -> None:
    """Verify the first line of the transactions CSV matches the expected 11-column schema."""
    with trans_path.open("r", encoding="utf-8") as fh:
        header = fh.readline().strip()
    if header not in EXPECTED_TRANS_HEADERS:
        raise ValueError(
            f"Schema mismatch in {trans_path.name}: unexpected header '{header}'"
        )


def load_manifest(manifest_path: Path) -> dict[str, object]:
    """Load existing MANIFEST.json if present."""
    if not manifest_path.exists():
        return {}
    with manifest_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
        return data if isinstance(data, dict) else {}


def is_verified_by_manifest(raw_dir: Path, files: list[str], manifest: dict[str, object]) -> bool:
    """Return True if all files exist and match sizes & SHA-256 recorded in MANIFEST.json."""
    file_entries = manifest.get("files")
    if not isinstance(file_entries, dict):
        return False
    for fname in files:
        fpath = raw_dir / fname
        entry = file_entries.get(fname)
        if not fpath.exists() or not isinstance(entry, dict):
            return False
        if fpath.stat().st_size != entry.get("size_bytes"):
            return False
        if sha256_file(fpath) != entry.get("sha256"):
            return False
    return True


def write_manifest(raw_dir: Path, files: list[str], source: str, dataset_name: str) -> Path:
    """Compute checksums and row counts and write data/raw/MANIFEST.json."""
    entries: dict[str, dict[str, object]] = {}
    for fname in files:
        fpath = raw_dir / fname
        with fpath.open("rb") as fh:
            line_count = sum(1 for _ in fh)
        entries[fname] = {
            "size_bytes": fpath.stat().st_size,
            "sha256": sha256_file(fpath),
            "line_count": line_count,
        }

    manifest = {
        "dataset": dataset_name,
        "source": source,
        "verified_at_utc": datetime.now(UTC).isoformat(),
        "files": entries,
    }
    manifest_path = raw_dir / "MANIFEST.json"
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    return manifest_path


def main() -> int:
    """Download dataset files if missing/unverified and write MANIFEST.json."""
    cfg = load_config()
    log = setup_logging(cfg.log_level)

    raw_dir = ROOT_DIR / cfg.dataset.raw_dir
    raw_dir.mkdir(parents=True, exist_ok=True)
    files = [
        cfg.dataset.transactions_file,
        cfg.dataset.accounts_file,
        cfg.dataset.patterns_file,
    ]
    manifest_path = raw_dir / "MANIFEST.json"
    existing_manifest = load_manifest(manifest_path)

    if is_verified_by_manifest(raw_dir, files, existing_manifest):
        log.info("All dataset files already present and verified by %s. Skipping download.", manifest_path)
        return 0

    source = "local"
    if not all((raw_dir / f).exists() for f in files):
        if download_from_kaggle(raw_dir, files):
            source = f"kaggle:{KAGGLE_DATASET}"
        else:
            print_manual_kaggle_instructions(raw_dir)
            log.info("Trying public Hugging Face mirror fallback...")
            if download_from_hf_mirror(raw_dir, files):
                source = f"huggingface:{HF_MIRROR_BASE}"
            else:
                log.error("Could not acquire dataset from Kaggle or Hugging Face mirror.")
                return 1

    verify_trans_header(raw_dir / cfg.dataset.transactions_file)
    written = write_manifest(raw_dir, files, source=source, dataset_name=cfg.dataset.name)
    log.info("Dataset verified and manifest written to %s", written)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

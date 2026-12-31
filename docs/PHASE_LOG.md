# RingRadar — Phased Build Log

| Phase | Name | Status | Date | Commit / Tag |
|---|---|---|---|---|
| 0 | Foundations | PASSED | 2027-01-01 | `phase-0-passed` |
| 1 | Real data acquired and verified | PASSED | 2027-01-01 | `phase-1-passed` |
| 2 | Bank partition, temporal split, features | NOT_STARTED | - | - |
| 3 | Single-bank baseline | NOT_STARTED | - | - |
| 4 | Federated learning (FedAvg/FedProx) over real services | NOT_STARTED | - | - |
| 5 | Boundary Embedding Exchange + differential privacy | NOT_STARTED | - | - |
| 6 | Benchmark, ablations and privacy-leakage attacks | NOT_STARTED | - | - |
| 7 | Live detection engine and ring assembly | NOT_STARTED | - | - |
| 8 | Explainability, freeze advisories, audit log | NOT_STARTED | - | - |
| 9 | Frontend, page by page | NOT_STARTED | - | - |
| 10 | Hardening, docs and final acceptance | NOT_STARTED | - | - |

---

## Phase 0: Foundations

### Plan
1. Initialize the `ringradar` directory layout (`ml/`, `services/`, `scripts/`, `tests/`, `docs/`, `data/`, `artifacts/`, `frontend/`).
2. Create `pyproject.toml` with pinned dependencies (PyTorch, PyG, FastAPI, Uvicorn, SQLAlchemy, Pydantic v2, ruff, mypy, pytest), `.env.example`, `.gitignore`, `Makefile`, `config/default.yaml`, and `.github/workflows/ci.yml`.
3. Implement `ml/config.py` (YAML + env config loader), `ml/seed.py` (deterministic seeding across `random`, `numpy`, `torch`), and `ml/logging_setup.py`.
4. Add unit tests in `tests/test_seed_and_config.py` verifying deterministic tensor generation and config loading.
5. Run `setup`, `lint`, `test`, and `torch`/`torch_geometric`/`fastapi` import verification, then commit, tag `phase-0-passed`, and push to `origin`.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `pyproject.toml`, `Makefile`, `scripts/run_task.py`, `.env.example`, `.gitignore`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `config/default.yaml`, `ml/config.py`, `ml/seed.py`, `ml/logging_setup.py`, `tests/test_seed_and_config.py`, `docs/DECISIONS.md`, `docs/PHASE_LOG.md`, and package directories (`ml/`, `services/`, `data/`, `artifacts/`, `frontend/`).
- **Gate 0 output:**
  - `setup`: `uv venv .venv --python 3.11` + `uv pip install -e .[dev]` -> `Installed 88 packages`
  - Imports: `2.5.1+cpu 2.6.1 0.115.6` (`torch`, `torch_geometric`, `fastapi`)
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 15 source files`
  - `test`: `pytest tests` -> `2 passed in 5.37s`
  - Stub scan (`TODO|FIXME|NotImplemented|mock|dummy|fake|lorem`): 0 matches outside `tests/`

---

## Phase 1: Real data acquired and verified

### Plan
1. Implement `scripts/download_data.py` with idempotent manifest verification (`data/raw/MANIFEST.json`), Kaggle API primary download, public Hugging Face mirror fallback (`OsamaMIT/IBM-AML-HI`), schema validation, and manual Kaggle fallback instructions.
2. Implement `ml/data/load.py` with strict 11-column schema validation, timestamp parsing, unique account key (`bank_id:account_id`), and per-currency amount normalisation.
3. Implement `ml/data/profile.py` to compute dataset statistics (rows, unique accounts, banks, time range, illicit ratio, currencies, payment formats, cross-bank share) and write `artifacts/data_profile.json` and `docs/DATA_PROFILE.md`.
4. Add unit tests in `tests/test_data_load.py` asserting schema validation and failure on malformed files.
5. Download `HI-Small`, run idempotency check, generate profile, run `lint` + `test`, commit, tag `phase-1-passed`, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `scripts/download_data.py`, `ml/data/load.py`, `ml/data/profile.py`, `tests/test_data_load.py`, `data/raw/MANIFEST.json`, `artifacts/data_profile.json`, `docs/DATA_PROFILE.md`.
- **Gate 1 output:**
  - `data/raw/MANIFEST.json`:
    - `HI-Small_Trans.csv`: 475,664,283 bytes, 5,078,346 lines, SHA-256 `b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040`
    - `HI-Small_accounts.csv`: 34,053,187 bytes, 518,582 lines, SHA-256 `786808526e33cfc441212dd6fccda7edfc24172149bed59c6ef59b186836b014`
    - `HI-Small_Patterns.txt`: 323,844 bytes, 4,319 lines, SHA-256 `2c546b5ce6009e73851f0139af053cf845f08bf92f3bc82fe1eb937dec2ef39b`
  - Idempotency: second run of `scripts/download_data.py` logged `All dataset files already present and verified by ...MANIFEST.json. Skipping download.`
  - Profile (`artifacts/data_profile.json`): 5,078,345 rows, 515,088 unique accounts, 30,528 unique banks, time range `2022-09-01 00:00:00` to `2022-09-18 16:18:00`, 5,177 illicit transactions (0.1019%), 4,387,090 cross-bank transactions (86.39%), 15 currencies, 7 payment formats.
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 17 source files`
  - `test`: `pytest tests` -> `4 passed in 5.50s`
  - Stub scan: 0 matches outside `tests/`

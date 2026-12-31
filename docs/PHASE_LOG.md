# RingRadar — Phased Build Log

| Phase | Name | Status | Date | Commit / Tag |
|---|---|---|---|---|
| 0 | Foundations | PASSED | 2027-01-01 | `phase-0-passed` |
| 1 | Real data acquired and verified | NOT_STARTED | - | - |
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

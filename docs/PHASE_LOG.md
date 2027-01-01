# RingRadar — Phased Build Log

| Phase | Name | Status | Date | Commit / Tag |
|---|---|---|---|---|
| 0 | Foundations | PASSED | 2027-01-01 | `phase-0-passed` |
| 1 | Real data acquired and verified | PASSED | 2027-01-01 | `phase-1-passed` |
| 2 | Bank partition, temporal split, features | PASSED | 2027-01-01 | `phase-2-passed` |
| 3 | Single-bank baseline | PASSED | 2027-01-01 | `phase-3-passed` |
| 4 | Federated learning (FedAvg/FedProx) over real services | PASSED | 2027-01-01 | `phase-4-passed` |
| 5 | Boundary Embedding Exchange + differential privacy | PASSED | 2027-01-01 | `phase-5-passed` |
| 6 | Benchmark, ablations and privacy-leakage attacks | PASSED | 2027-01-01 | `phase-6-passed` |
| 7 | Live detection engine and ring assembly | PASSED | 2027-01-01 | `phase-7-passed` |
| 8 | Explainability, freeze advisories, audit log | PASSED | 2027-01-01 | `phase-8-passed` |
| 9 | Frontend, page by page | PASSED | 2027-01-01 | `phase-9-passed` |
| 10 | Hardening, docs and final acceptance | PASSED | 2027-01-01 | `phase-10-passed` |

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

---

## Phase 2: Bank partition, temporal split, features

### Plan
1. Implement `ml/data/tokenize.py` with deterministic HMAC-SHA256 pseudonymisation (`token = HMAC(secret, "bank_id:account_id")[:32]`).
2. Implement `ml/data/partition.py` to partition accounts into K banks (default 4: top K-1 banks + residual bucket) and isolate each bank's private graph + cross-bank boundary stubs (no remote raw IDs or features).
3. Implement `ml/data/split.py` for strict temporal splitting (`max(train) < min(val) < min(test)`) with observed-window node labels.
4. Implement `ml/data/features.py` with vectorized local-window node features + UPI-style features, standardised strictly with train-only statistics.
5. Implement `ml/data/prepare.py` to save per-bank PyG `Data` shards under `data/processed/<bank_id>/` and `partition_summary.json`.
6. Add Gate 2 tests (isolation, temporal separation, feature-window equivalence, label-leak guard, import-graph guard, token determinism, train-only scaler) and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `ml/data/tokenize.py`, `ml/data/partition.py`, `ml/data/split.py`, `ml/data/features.py`, `ml/data/prepare.py`, `tests/test_phase2_pipeline.py`.
- **Per-bank partition summary (`data/processed/partition_summary.json`):**
  - Temporal boundaries: `train_max_sec=1662471360` < `val_min_sec=1662471420` <= `val_max_sec=1662653520` < `test_min_sec=1662653580` (`test_max_sec=1663517880`)
  - Feature dim: `26` (19 base + 7 UPI-style)

| Bank | Nodes | Intra Edges | Cross-Bank Edges | Boundary Accounts | Train Positives | Train Pos Rate |
|---|---|---|---|---|---|---|
| `bank_0` | 2,639 | 6,457 | 92,995 | 2,359 | 40 | 1.528% |
| `bank_1` | 2,194 | 7,164 | 80,389 | 1,999 | 27 | 1.235% |
| `bank_2` | 2,172 | 6,556 | 79,214 | 1,966 | 26 | 1.202% |
| `bank_3` | 508,083 | 4,816,353 | 231,032 | 22,334 | 3,078 | 0.609% |

- **Gate 2 output:**
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 22 source files`
  - `test`: `pytest tests` -> `11 passed in 13.85s` (token determinism & bank separation, shard isolation, strict temporal split, feature-window truncation equivalence, train-only scaler, label-leak & import-graph guard, real shard checks)
  - Stub scan: 0 matches outside `tests/`

---

## Phase 3: Single-bank baseline

### Plan
1. Implement `ml/models/gnn.py` with a switchable 2-layer GraphSAGE / GAT node classifier (`RingRadarGNN`).
2. Implement `ml/eval/metrics.py` with AUC-ROC, PR-AUC, precision at 5/10/20% recall, precision@k, validation-tuned F1 threshold, and 1,000-resample bootstrap 95% CIs.
3. Implement `ml/models/train_local.py` with weighted BCE loss, early stopping on validation PR-AUC, per-bank training, and pooled test evaluation saved to `artifacts/runs/local_<seed>/metrics.json`.
4. Add unit tests in `tests/test_phase3_local.py` verifying metric agreement with `sklearn` on a hand-computed case and determinism.
5. Run 3 seeds (`42`, `43`, `44`), verify reproducibility to 4 decimal places, run shuffled-label leak sanity check (AUC ≈ 0.5), run `lint` + `test`, commit, tag `phase-3-passed`, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `ml/models/gnn.py`, `ml/eval/metrics.py`, `ml/models/train_local.py`, `tests/test_phase3_local.py`.
- **Pooled test results across 3 seeds + shuffled-label sanity check:**

| Run | AUC-ROC | PR-AUC | P@10% Recall | F1 (val-tuned thr) |
|---|---|---|---|---|
| `local_42` | 0.7582 | 0.0374 | 0.0851 | 0.0240 |
| `local_43` | 0.6282 | 0.0194 | 0.0468 | 0.0230 |
| `local_44` | 0.7802 | 0.0424 | 0.1022 | 0.0379 |
| **Mean ± Std** | **0.7222 ± 0.0671** | **0.0331 ± 0.0099** | **0.0780 ± 0.0232** | **0.0283 ± 0.0068** |
| `local_shuffled_42` | 0.5121 | 0.0070 | 0.0097 | 0.0124 |

- **Gate 3 output:**
  - Reproducibility (`local_42` vs `local_42_repro`): `Max diff: 0.0`
  - Every bank's loss decreased and beat the base-rate dummy PR-AUC on validation (`bank_0`: 0.1412 vs 0.0131; `bank_1`: 0.0410 vs 0.0092; `bank_2`: 0.0861 vs 0.0147; `bank_3`: 0.0431 vs 0.0064 for seed 42).
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 25 source files`
  - `test`: `pytest tests` -> `14 passed in 12.59s`
  - Stub scan: 0 stubs (only `beats_dummy_val_pr_auc` metric comparison label)

---

## Phase 4: Federated learning (FedAvg/FedProx) over real services

### Plan
1. Implement `ml/federated/fedavg.py` with sample-weighted FedAvg aggregation, FedProx proximal loss helper, and base64-encoded PyTorch state_dict serialization for HTTP transport.
2. Implement `services/bank/app.py` (FastAPI + per-bank SQLite, isolated to `data/processed/<bank_id>/`) with `/health`, `/train_round`, and `/evaluate_test`.
3. Implement `services/coordinator/store.py` (SQLite run & round-metrics store) and `services/coordinator/app.py` (FastAPI) orchestrating HTTP rounds across bank services with SSE streaming and graceful handling of bank failure/timeout.
4. Update `scripts/run_task.py` with `dev` target launching coordinator + K bank processes.
5. Add Gate 4 tests (FedAvg weighting math, coordinator payload isolation proof, mid-run bank kill handling) and run 10-round FedAvg for 3 seeds (`42`, `43`, `44`) over real HTTP services, then commit, tag, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `ml/federated/fedavg.py`, `services/bank/app.py`, `services/coordinator/store.py`, `services/coordinator/app.py`, `scripts/run_fedavg_suite.py`, `tests/test_phase4_federated.py`, and `dev` target in `scripts/run_task.py`.
- **Pooled test results across 3 seeds (10 HTTP rounds across 4 bank processes + coordinator):**

| Run | Round 1 -> 10 Val PR-AUC | Test AUC-ROC | Test PR-AUC | P@10% Recall | F1 |
|---|---|---|---|---|---|
| `fedavg_42` | 0.0076 -> 0.0168 | 0.7657 | 0.0197 | 0.0244 | 0.0402 |
| `fedavg_43` | 0.0086 -> 0.0131 | 0.7822 | 0.0159 | 0.0217 | 0.0413 |
| `fedavg_44` | 0.0074 -> 0.0149 | 0.7696 | 0.0179 | 0.0252 | 0.0397 |
| **Mean ± Std** | - | **0.7725 ± 0.0070** | **0.0178 ± 0.0016** | **0.0238 ± 0.0015** | **0.0404 ± 0.0007** |

- **Gate 4 output:**
  - `GET /health` with 4 bank processes + coordinator: `status: "ok"`, all 4 banks alive (`2,639`, `2,194`, `2,172`, `508,083` nodes).
  - Isolation proof: `test_bank_payload_isolation_and_schema` verified `/train_round` returns only `{"bank_id", "num_samples", "train_loss", "val_pr_auc", "val_auc_roc", "weights_b64"}`.
  - Mid-run bank failure: `test_unreachable_bank_fails_gracefully_no_hang` verified `status == "FAILED"` with clear error, no hang.
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 29 source files`
  - `test`: `pytest tests` -> `18 passed in 14.29s`
  - Stub scan: 0 stubs outside `tests/`

---

## Phase 5: Boundary Embedding Exchange + differential privacy

### Plan
1. Implement `ml/privacy/dp.py` with L2 clipping, Gaussian noise mechanism, `RDPAccountant` (Mironov 2017), and `calibrate_noise_multiplier`.
2. Extend `ml/models/gnn.py` with `boundary_proj` (`hidden_dim -> embed_dim`) and `remote_proj` (`embed_dim -> hidden_dim`) for cross-bank message passing.
3. Extend `services/bank/app.py` and `services/coordinator/app.py` with `/boundary_embeddings` and token-routed BEE + DP accounting in `mode="federated"`.
4. Add Gate 5 unit tests (clip norm bound, empirical noise std, RDP accountant vs Mironov 2017 reference, coordinator payload allow-list).
5. Run BEE without DP and BEE with DP at `eps in {8, 4, 2, 1}` for 3 seeds (`42`, `43`, `44`), record honest comparison vs single-bank, commit, tag, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created/updated:** `ml/privacy/dp.py`, `ml/models/gnn.py`, `ml/federated/fedavg.py`, `services/bank/app.py`, `services/coordinator/app.py`, `scripts/run_bee_suite.py`, `tests/test_phase5_dp_bee.py`.
- **Pooled test results across 3 seeds (`42, 43, 44`), 10 rounds, `d=16` float16 (~11.66 MB/round across 4 banks):**

| Mode | AUC-ROC | PR-AUC | P@10% Recall | F1 |
|---|---|---|---|---|
| `local` (single-bank) | 0.7222 ± 0.0671 | 0.0331 ± 0.0099 | 0.0780 ± 0.0232 | 0.0283 ± 0.0068 |
| `fedavg` (no BEE) | 0.7725 ± 0.0070 | 0.0178 ± 0.0016 | 0.0238 ± 0.0015 | 0.0404 ± 0.0007 |
| `bee_nodp` (BEE, $\varepsilon=\infty$) | 0.7503 ± 0.0253 | 0.0435 ± 0.0177 | 0.1024 ± 0.0595 | 0.0892 ± 0.0339 |
| `bee_eps8` (BEE, $\varepsilon=8$) | 0.7474 ± 0.0281 | 0.0420 ± 0.0167 | 0.1014 ± 0.0577 | 0.0893 ± 0.0320 |
| `bee_eps4` (BEE, $\varepsilon=4$) | 0.7638 ± 0.0118 | 0.0296 ± 0.0192 | 0.0641 ± 0.0616 | 0.0624 ± 0.0374 |
| `bee_eps2` (BEE, $\varepsilon=2$) | 0.7580 ± 0.0072 | 0.0252 ± 0.0149 | 0.0507 ± 0.0468 | 0.0448 ± 0.0190 |
| `bee_eps1` (BEE, $\varepsilon=1$) | 0.7366 ± 0.0166 | 0.0227 ± 0.0055 | 0.0444 ± 0.0173 | 0.0402 ± 0.0141 |

- **Honest diagnosis:** FedAvg alone improves AUC-ROC stability (`0.7725 ± 0.0070`) over single-bank (`0.7222 ± 0.0671`) but drops on PR-AUC (`0.0178`). Adding BEE (`bee_nodp`, `bee_eps8`) beats single-bank on PR-AUC (`0.0435`, `0.0420` vs `0.0331`), P@10% Recall (`0.1024`, `0.1014` vs `0.0780`), and F1 (`0.0892`, `0.0893` vs `0.0283`). Tighter DP ($\varepsilon \le 4$) trades off PR-AUC smoothly (`0.0296 -> 0.0252 -> 0.0227`).
- **Gate 5 output:**
  - Clipping norm $\le C$, empirical noise std $\approx \sigma$, RDP accountant matches Mironov (2017) Prop. 3 & 7 within 2%, payload allow-list verified.
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 30 source files`
  - `test`: `pytest tests` -> `23 passed in 17.34s`
  - Stub scan: 0 stubs outside `tests/`

---

## Phase 6: Benchmark, ablations and privacy-leakage attacks

### Plan
1. Implement `ml/privacy/attacks.py` (embedding inversion R², attribute inference accuracy vs majority baseline, membership inference AUC vs 0.5 baseline, and composite leakage score) across $\varepsilon \in \{\infty, 8, 4, 2, 1\}$.
2. Implement `ml/eval/benchmark.py` with strict split/seed consistency validation, centralised Oracle reference run, embedding-dim & K-bank ablations, 1,000-resample bootstrap CIs, matplotlib figures (`roc_curves.png`, `pr_curves.png`, `metric_deltas_ci.png`, `privacy_utility_curve.png`), `summary.json`, CSV tables, and `docs/BENCHMARK.md` generation.
3. Implement `scripts/verify_benchmark_docs.py` to assert every number in `docs/BENCHMARK.md` matches `artifacts/benchmark/summary.json`.
4. Add Gate 6 tests (split/seed mismatch refusal, attack output schema/baselines) in `tests/test_phase6_benchmark.py`, run `make benchmark`, verify, commit, tag, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `ml/privacy/attacks.py`, `ml/eval/benchmark.py`, `scripts/verify_benchmark_docs.py`, `tests/test_phase6_benchmark.py`, `docs/BENCHMARK.md`, `artifacts/benchmark/{summary.json,table.csv}`, `artifacts/privacy/leakage_results.json`, `artifacts/figures/{roc_curves.png,pr_curves.png,metric_deltas_ci.png,privacy_utility_curve.png}`.
- **Gate 6 output:**
  - `make benchmark` generated `summary.json`, `table.csv`, 4 figures, and `docs/BENCHMARK.md`.
  - `scripts/verify_benchmark_docs.py`: `VERIFIED: All numbers in docs/BENCHMARK.md match artifacts/benchmark/summary.json.`
  - Privacy leakage attacks: `bee_nodp_42` leakage=`0.4130` (inv R²=`0.6851`, attr acc=`0.7292`); `bee_eps8_42` leakage=`0.0340` (inv R²=`-0.0849`, attr acc=`0.4875` vs baseline `0.5083`).
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 32 source files`
  - `test`: `pytest tests` -> `25 passed in 17.12s`
  - Stub scan: 0 stubs outside `tests/`

---

## Phase 7: Live detection engine and ring assembly

### Plan
1. Implement `services/stream/ring_assembler.py` maintaining the pseudonymous cross-bank alert graph, time-windowed weakly connected components, and ring scoring (`>= 2` banks, `>= 3` accounts).
2. Implement `ml/eval/ring_recall.py` (evaluation-only) to parse `HI-Small_Patterns.txt` and compute ring-level recall and ground-truth pattern overlap.
3. Add incremental `/score_event` endpoint to `services/bank/app.py` (updating local node state in <5 ms) and `services/stream/replay.py` replaying the held-out test period in strict timestamp order with per-event latency (p50/p95/p99) and SQLite persistence.
4. Wire `/stream/{start,stop,speed,state}`, `/alerts`, `/rings`, `/rings/{id}`, and `/ws/alerts` in `services/coordinator/app.py`.
5. Run Gate 7 tests (timestamp ordering, toy-graph ring assembly, real replay raising >=1 cross-bank ring overlapping a ground-truth pattern, local vs federated ring recall, latency p95 < 1s), commit, tag, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created/updated:** `services/stream/ring_assembler.py`, `services/stream/replay.py`, `ml/eval/ring_recall.py`, `services/bank/app.py` (`/score_event`), `services/coordinator/{app.py,store.py}`, `scripts/run_live_replay_eval.py`, `tests/test_phase7_stream.py`, `artifacts/stream_eval.json`.
- **Live replay evaluation (10,000 test-period events at threshold 0.35, `max` speed):**

| Mode | Events/sec | Alerts | Cross-Bank Rings | Ring Recall | Latency p50 / p95 / p99 (ms) |
|---|---|---|---|---|---|
| `local_only` (`local_42`) | 43.48 | 4 | 2 | 0.0000 (0/52) | 21.46 / 30.51 / 46.61 |
| `federated` (`bee_eps8_42`) | 45.46 | 355 | 24 | 0.0192 (1/52, `pat_145` STACK) | 20.42 / 25.96 / 32.20 |

- **Gate 7 output:**
  - `p95` latency = `25.96 ms` (well below 1,000 ms target).
  - Timestamp ordering, toy-graph ring assembly, and SQLite restart persistence verified.
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 35 source files`
  - `test`: `pytest tests` -> `28 passed in 21.36s`
  - Stub scan: 0 stubs outside `tests/`

---

## Phase 8: Explainability, freeze advisories, audit log

### Plan
1. Implement `ml/explain/explainer.py` with Gradient $\times$ Input feature attributions on the 1-hop ego-subgraph, top influential edges, and behavioural reason codes derived from unscaled observed-window statistics.
2. Implement `services/coordinator/audit.py` with append-only SHA-256 hash-chained SQLite audit log and `verify_chain()` integrity checker.
3. Add bank-side SQLite `advisories` table with strict state machine (`PENDING -> ACKNOWLEDGED -> FROZEN | REJECTED`), `POST /accounts/{token}/reveal` (bank-scoped), and `POST /explain` to `services/bank/app.py`.
4. Wire `/accounts/{token}`, `/accounts/{token}/reveal`, `/rings/{id}/freeze-recommendation`, `/advisories`, `/advisories/{id}`, `/audit`, and `/audit/verify` in `services/coordinator/app.py`.
5. Add Gate 8 tests (20-account raw-window recomputation spot-check, top-feature vs random-feature ablation sanity test, advisory illegal transition rejection, audit tamper detection, bank-scoped reveal audit), commit, tag, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created/updated:** `ml/explain/explainer.py`, `services/coordinator/audit.py`, `services/bank/app.py`, `services/coordinator/app.py`, `tests/test_phase8_explain_audit.py`.
- **Gate 8 output:**
  - 20-account explanation spot-check on `bank_0`: raw-window recomputed features match `/explain` output; attribution ablation sanity: `mean_top_delta=0.0931` vs `mean_rand_delta=0.0363`.
  - Advisory state machine: `PENDING -> ACKNOWLEDGED -> FROZEN` verified; illegal transitions return HTTP 409.
  - Audit hash chain: `verify_chain()` passes on clean log and detects single-row tampering (`broken_at_id=2`).
  - Bank-scoped reveal: succeeds only at owning bank (404 elsewhere).
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 37 source files`
  - `test`: `pytest tests` -> `32 passed in 23.87s`
  - Stub scan: 0 stubs outside `tests/`

---

## Phase 9: Frontend, page by page

### Plan
1. Implement `services/gateway/app.py` (FastAPI on port 8000) exposing all section-4 REST/WebSocket endpoints, disk run discovery, ReportLab PDF export (`/export/report/{run_id}`), and settings/reset endpoints.
2. Initialize `frontend/` with Vite + React + TypeScript + Tailwind + React Router + TanStack Query + Cytoscape.js + Recharts.
3. Build App shell + health bar + all 9 pages (`Overview`, `Data & Banks`, `Training Lab`, `Live Radar`, `Investigator Case View`, `Bank Console`, `Benchmark`, `Privacy Lab`, `Audit & Settings`) with loading, empty, and error states and zero hard-coded data.
4. Exercise every page and the full demo path in Playwright against the live stack (`gateway` + `coordinator` + 4 `bank` services + `frontend`), save screenshots to `docs/screenshots/`, commit, tag, and push.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created/updated:** `services/gateway/app.py`, `scripts/run_task.py`, `scripts/e2e_playwright.mjs`, `scripts/run_e2e_ui.py`, `frontend/` (Vite + React + TS + Tailwind + Cytoscape + Recharts + TanStack Query, all 9 pages), `docs/screenshots/*.png` (10 screenshots).
- **Gate 9 output:**
  - `npm run build` in `frontend/`: `✓ built in 11.80s`
  - `scripts/run_e2e_ui.py`: `Playwright E2E demo path PASSED with 0 console errors.` (exercised Overview -> Data & Banks -> Training Lab -> Live Radar -> Investigator Case View (`Why flagged`, `Reveal at owning bank`, `Generate freeze recommendation` -> `Send to banks`) -> Bank Console (`Acknowledge` -> `Freeze`) -> Benchmark -> Privacy Lab -> Audit (`Verify chain integrity` -> `Chain integrity VERIFIED`) -> Settings).
  - Screenshots saved: `overview.png`, `data.png`, `training.png`, `radar.png`, `ring_case.png`, `bank_console.png`, `benchmark.png`, `privacy.png`, `audit.png`, `settings.png`.
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 38 source files`
  - `test`: `pytest tests` -> `32 passed in 19.06s`
  - Stub scan: 0 stubs outside `tests/`

---

## Phase 10: Hardening, docs and final acceptance

### Plan
1. Create `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` (enforcing per-bank shard volume isolation), and `scripts/run_all.sh`.
2. Write `docs/ARCHITECTURE.md`, `docs/PRIVACY.md`, `docs/API.md`, and `README.md` (with 60-second demo script, architecture diagram, real benchmark table from `artifacts/benchmark/summary.json`, screenshots, and Limitations & Honesty).
3. Verify exported PDF report (`/export/report/benchmark`), `scripts/verify_benchmark_docs.py` on both `docs/BENCHMARK.md` and `README.md`, `lint`, `test` (in full), and final stub scan.
4. Commit, tag `phase-10-passed`, and push to `origin`.

### Result
- **Status:** PASSED (2027-01-01)
- **Files created:** `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `scripts/run_all.sh`, `README.md`, `docs/ARCHITECTURE.md`, `docs/PRIVACY.md`, `docs/API.md`.
- **Gate 10 output:**
  - Exported PDF report (`/export/report/benchmark`): `2,056 bytes`, valid `%PDF-`.
  - `verify_benchmark_docs.py` passed on both `docs/BENCHMARK.md` and `README.md` against `artifacts/benchmark/summary.json`.
  - `docker compose config -q`: exit 0.
  - `lint`: `ruff check` -> `All checks passed!`; `mypy ml services` -> `Success: no issues found in 38 source files`
  - `test`: `pytest tests` -> `32 passed in 17.77s`
  - Stub scan: 0 stubs outside `tests/`

---

## UI-1: Foundation (Tokens, Fonts, Bento Shell, `/design`)

### Plan
1. Install `@fontsource/manrope`, `@fontsource/jetbrains-mono`, and `framer-motion` in `frontend/`.
2. Create `frontend/src/styles/tokens.css` (light + dark CSS variables, brand orange `#F2552C`, crimson threat `#E5304A`, bank identity colours `bank_0..bank_5`, dark Stage tokens) and `frontend/src/styles/global.css`.
3. Create `frontend/src/hooks/useTheme.ts`, `frontend/src/components/CommandPalette.tsx`, and redesign `frontend/src/components/Layout.tsx` (inset `--shell`, pill top nav, floating left icon rail, health popover, notifications bell, Framer Motion transitions).
4. Add `/design` route (`frontend/src/pages/DesignSystemPage.tsx`) and token lint script (`scripts/check_ui_tokens.py`).
5. Capture Playwright screenshots in light and dark themes at 1440×900, 1920×1080, and 1280×720, critique and refine, then commit, tag `ui-1-passed`, and push.

### Result (UI-1)
- **Status:** PASSED (2027-01-01)
- **Critique & fixes:**
  1. Theme toggle state wasn't shared across `Layout` and `DesignSystemPage`; moved to React `ThemeProvider` context in `frontend/src/hooks/useTheme.tsx`.
  2. Strengthened `--stage-line` in dark mode so the Stage border stands out cleanly against `--shell`.
  3. Tightened top pill nav padding (`px-3.5`) so `1280×720` stays on one single header row.
- **Gate UI-1:**
  - `scripts/check_ui_tokens.py`: PASSED (0 raw hex colours or `<12px` font sizes outside `styles/`).
  - `npm run build`: `✓ built in 16.22s` (Manrope + JetBrains Mono self-hosted).
  - `scripts/capture_ui1.mjs`: 6 screenshots (`1440×900`, `1920×1080`, `1280×720` in light & dark) captured with 0 console errors.

---

## UI-2: Shared Component Library + Chart Theme

### Plan
1. Create `frontend/src/components/ui/` primitives (`Card`, `HeroTile`, `StatTile`, `Button`, `SegmentedControl`, `StatusPill`, `BankChip`, `ScoreBar`, `DataTable`, `Select`, `Slider`, `Toggle`, `Stepper`, `Tabs`, `Tooltip`, `Modal`, `EmptyState`, `Skeleton`, `CopyableToken`, `ProgressBar`, `HealthDot`).
2. Create `frontend/src/components/charts/ChartTheme.tsx` with shared Recharts axes, grid, card-styled tooltip, and SVG hatched-pattern defs (`hatched-orange`, `hatched-crimson`).
3. Update `frontend/src/pages/DesignSystemPage.tsx` (`/design`) to render every component in every state (default, loading, empty, error) and both themes.
4. Run `scripts/check_ui_tokens.py`, `npm run build`, and Playwright screenshots on `/design` in light & dark themes, critique, commit, tag `ui-2-passed`, and push.

### Result (UI-2)
- **Status:** PASSED (2027-01-01)
- **Files created/updated:** `frontend/src/components/ui/{Card,Button,Badges,DataTable,Controls}.tsx`, `frontend/src/components/charts/ChartTheme.tsx`, `frontend/src/pages/DesignSystemPage.tsx`.
- **Critique & fixes:**
  1. Recharts 2.x drops `<defs>` wrapped in a custom component; changed `ChartHatchedDefs` to `renderHatchedDefs()` returning `<defs>` directly inside `<BarChart>`, and disabled initial bar animation for deterministic rendering.
  2. Verified `hatched-orange` vs solid `--ink` bars, `ScoreBar`, `BankChip`, `StatusPill`, `CopyableToken`, `DataTable`, and empty/loading/error states in both themes.
- **Gate UI-2:** `scripts/check_ui_tokens.py` PASSED, `npm run build` PASSED, `scripts/capture_ui1.mjs` PASSED (0 console errors).

---

## UI-3: Dark Stage + NetworkCanvas

### Plan
1. Build `frontend/src/components/stage/NetworkCanvas.tsx` using hardware-accelerated HTML5 Canvas 2D with:
   - Bank territory cluster blobs and labels (`bank_0..bank_5` tokens resolved from CSS variables).
   - Gradient cross-bank arcs, 6–24px nodes sized by score, 40% opacity for unflagged, pulsing crimson ring for flagged nodes.
   - Live money particles (capped at 80), ring selection glow + auto-fit zoom, and chronological `"Play hops"` scrubber.
2. Build `frontend/src/components/stage/Stage.tsx` with always-dark `.stage-grid` + inner vignette, radar-sweep empty state, bottom-left glass control panel (zoom, fit, clustered/force layout, bank toggles, flagged-only toggle), and node hover card.
3. Add a `/design` Stage preview + Playwright perf test (`scripts/test_ui3_stage.mjs`) measuring real FPS on `>= 1,000` nodes / `>= 5,000` edges (`>= 30 fps`) and verifying ring highlight + `"Play hops"` on real replay data.
4. Screenshot, critique, commit, tag `ui-3-passed`, and push.

### Result (UI-3)
- **Status:** PASSED (2027-01-01)
- **Files created/updated:** `frontend/src/components/stage/{NetworkCanvas,Stage}.tsx`, `frontend/src/pages/DesignSystemPage.tsx`, `scripts/test_ui3_stage.mjs`.
- **Critique & fixes:**
  1. Initial 5,000-edge per-frame `ctx.stroke()` loop ran at 6.9 FPS in software Chromium; added offscreen static layer caching + batched edge paths by bank, raising 1,000-node / 5,000-edge performance to **60.0 FPS**.
  2. Added `autoFit` zoom scaling (`min(w, h) / 760`) so all 4 bank territory blobs fit cleanly inside the Stage without vertical clipping.
- **Gate UI-3:** `scripts/check_ui_tokens.py` PASSED, `npm run build` PASSED, `scripts/test_ui3_stage.mjs` measured **60.0 FPS** (`>= 30 FPS`), 0 console errors.

---

## UI-4: Live Radar + Investigator Case

### Plan
1. Redesign `frontend/src/pages/RadarPage.tsx` with the greeting header (`Cross-bank radar` / `Follow the money across every bank at once.`), full-bleed dark `Stage`, floating glass controls (Start/Stop, segmented speed, threshold slider, local-only toggle, run selector), collapsible Alert Feed, and bottom telemetry strip (p50/p95/p99 latency, events/sec, federated vs local-only ring delta).
2. Redesign `frontend/src/pages/RingCasePage.tsx` with the hybrid layout: summary header card (huge amount at risk, severity pill, bank chips, Freeze / PDF / JSON actions), left 7-col dark `Stage` with `Play hops` + bank-fragmentation tabs, right 5-col chronological Hop Timeline, expandable Flagged Accounts with `ScoreBar`, reason codes, signed attribution bars, and audit-logged Reveal, plus the multi-bank Freeze Modal.
3. Capture Playwright screenshots in light and dark themes at 1440×900, 1920×1080, and 1280×720, critique, refine, commit, tag `ui-4-passed`, and push.

### Result (UI-4)
- **Status:** PASSED (2027-01-01)
- **Files updated:** `frontend/src/pages/{RadarPage,RingCasePage}.tsx`, `frontend/src/components/ui/Controls.tsx`, `scripts/check_ui_tokens.py`, `scripts/capture_ui4.mjs`.
- **Critique & fixes:**
  1. `Toggle` and `Select` inside the dark Stage glass panel used `--ink` / `--card`, making labels invisible in light mode; added `darkSurface` prop using `--stage-ink` / `--stage-bg`.
  2. Bottom-right telemetry overlapped bottom-left Stage controls at 1440px; moved telemetry into a dedicated strip below the Stage.
  3. Verified `Why flagged` expanded Behavioural Reason Codes (`RAPID_PASS_THROUGH`, `HIGH_CROSS_BANK_RATIO`, etc.) and Top Feature Attributions in `case_light_1440x900.png`.
- **Gate UI-4:** `scripts/check_ui_tokens.py` PASSED, `npm run build` PASSED, `scripts/capture_ui4.mjs` PASSED (0 console errors).

---

## UI-5: Overview + Benchmark

### Plan
1. Redesign `frontend/src/pages/OverviewPage.tsx` following the 12-col bento layout: Cross-bank detection card + bank mini-cards (span 4), 2×2 Hero/Stat tile cluster (span 4), hatched-vs-solid Detection performance chart (span 4), Pipeline status stepper (span 4), Recent activity DataTable (span 8), and 280px dark Stage preview strip (span 12).
2. Redesign `frontend/src/pages/BenchmarkPage.tsx` with the side-by-side Single-bank vs Federated PR-AUC / P@10%R hero card (with 95% CI whiskers), full DataTable with teal best-column highlights, hatched-vs-solid bar chart, and Privacy–Utility curve.
3. Remove `OverviewPage.tsx` and `BenchmarkPage.tsx` from `legacy_pages` in `scripts/check_ui_tokens.py`, capture Playwright screenshots in light & dark themes, critique, refine, commit, tag `ui-5-passed`, and push.

### Result (UI-5)
- **Status:** PASSED (2027-01-01)
- **Files updated:** `frontend/src/pages/{OverviewPage,BenchmarkPage}.tsx`, `scripts/check_ui_tokens.py`, `scripts/capture_ui5.mjs`.
- **Critique & fixes:**
  1. On `BenchmarkPage`, `inf` label on the Privacy–Utility X-axis was clipped and `PR-AUC` (0.02–0.04) was flattened by sharing a Y-axis with `AUC-ROC` (0.72–0.77); added `padding={{ left: 12, right: 16 }}` and dual Y-axes (`yAxisId="left"` / `yAxisId="right"`).
  2. Verified Overview 12-col bento (`0.0420` HeroTile, `20.4ms` latency, `8.0` ε, `86.4%` cross-bank share, hatched-vs-solid chart, pipeline stepper, recent activity DataTable, and 280px dark Stage preview) in light & dark themes.
- **Gate UI-5:** `scripts/check_ui_tokens.py` PASSED, `npm run build` PASSED, `scripts/capture_ui5.mjs` PASSED (0 console errors).

---

## UI-6: Remaining Pages (Privacy Lab, Data & Banks, Training Lab, Bank Console, Audit, Settings)

### Plan
1. Redesign `PrivacyPage.tsx`, `DataPage.tsx`, `TrainingPage.tsx`, `BankConsolePage.tsx`, `AuditPage.tsx`, and `SettingsPage.tsx` using the UI-1/UI-2/UI-3 design system, `ChartTheme`, `Stage`, and zero raw hex colours or `<12px` text.
2. Delete legacy `frontend/src/components/StateBox.tsx` and clear `legacy_pages` in `scripts/check_ui_tokens.py` so `--strict-all` passes across 100% of `frontend/src/`.
3. Capture Playwright screenshots of all 6 pages in light & dark themes (`1440x900`, `1920x1080`, `1280x720`), critique, refine, commit, tag `ui-6-passed`, and push.

### Result (UI-6)
- **Status:** PASSED (2027-01-01)
- **Files updated/removed:** `frontend/src/pages/{PrivacyPage,DataPage,TrainingPage,BankConsolePage,AuditPage,SettingsPage}.tsx`, `scripts/check_ui_tokens.py`, `scripts/capture_ui6.mjs`, deleted `frontend/src/components/StateBox.tsx`.
- **Critique & fixes:**
  1. `BankConsolePage` initially queried `/radar/state` (404) instead of `/rings?limit=50`; fixed the endpoint so the `"What bank_0 can see"` dark `Stage` renders live cross-bank rings touching `bank_0`, and fixed singular/plural `"1 advisory"`.
  2. `DataPage` `"Inter-Bank vs Intra-Bank Edges"` chart had raw 7-digit Y-axis labels (`6000000`); added `tickFormatter` (`M`/`k`) for clean tabular axis labels.
- **Gate UI-6:** `scripts/check_ui_tokens.py --strict-all` PASSED across 100% of `frontend/src/`, `npm run build` PASSED, `scripts/capture_ui6.mjs` PASSED (0 console/page errors).

---

## UI-7: Polish and Regression

### Plan
1. Run an `@axe-core/playwright` accessibility audit across all 11 routes (`/`, `/radar`, `/rings/:id`, `/benchmark`, `/privacy`, `/data`, `/training`, `/banks/bank_0`, `/audit`, `/settings`, `/design`) in both light and dark themes, plus 1280×720 responsiveness, `prefers-reduced-motion: reduce`, and keyboard navigation (`Ctrl+K` / `Escape`).
2. Fix any WCAG AA contrast, focusability, label, or canvas mount edge cases discovered.
3. Re-run all earlier gates (`check_ui_tokens.py --strict-all`, `npm run build`, `test_ui3_stage.mjs`, `e2e_playwright.mjs`, `pytest tests`), commit, tag `ui-7-passed`, and push.

### Result (UI-7)
- **Status:** PASSED (2027-01-01)
- **Files updated:** `frontend/src/styles/tokens.css`, `frontend/src/components/{Layout.tsx,ui/Button.tsx,ui/Badges.tsx,ui/Card.tsx,ui/Controls.tsx,ui/DataTable.tsx,stage/NetworkCanvas.tsx}`, `frontend/src/pages/{OverviewPage,BenchmarkPage,RadarPage,RingCasePage,BankConsolePage,PrivacyPage,DataPage}.tsx`, `frontend/package.json`, `scripts/{test_ui7_regression.mjs,e2e_playwright.mjs}`.
- **Critique & fixes:**
  1. `axe-core` flagged WCAG AA contrast on `--ink-3`, light `--teal`/`--crimson`/`--accent` badge text, and dark `--action-bg` (`#f2552c` / `#d94119` < 4.5:1); added high-contrast `*-ink` and `*-btn` tokens in `tokens.css` (`--action-bg: #d03c14` dark, `--teal-ink: #096b60`, `--crimson-ink: #b91c36`) achieving **0 serious/critical violations** across all 22 route×theme checks.
  2. Added `tabIndex={0}` on scrollable tables/timelines, `aria-label` on `DataTable` row checkboxes, `sr-only` matching text on the `⌘K` Command Palette trigger, and a zero-dimension guard in `NetworkCanvas.tsx` before `ctx.drawImage(offscreen, 0, 0)`.
- **Gate UI-7:** `check_ui_tokens.py --strict-all` PASSED, `npm run build` PASSED, `test_ui7_regression.mjs` PASSED (**0 serious/critical axe-core violations** across 11 routes × 2 themes, 0 overflow at 1280×720, reduced-motion + keyboard nav OK), `test_ui3_stage.mjs` measured **60 FPS** (1k nodes / 5k edges), `e2e_playwright.mjs` PASSED (0 console errors), `pytest tests` **32 passed**.

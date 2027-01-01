<div align="center">

# RingRadar

**Federated Cross-Bank Mule-Ring Detection & Privacy-Preserving Intelligence Platform**

*"Fraud crosses bank boundaries in seconds. Raw customer data never should."*

<p align="center">
  <img src="docs/screenshots/ui5/overview_light_1440x900.png" alt="RingRadar Bento Operations Overview" width="760" />
</p>

[![Python](https://img.shields.io/badge/Python-3.11–3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.5.1-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)](https://pytorch.org/)
[![PyG](https://img.shields.io/badge/PyTorch_Geometric-2.6.1-3C2179?style=flat-square)](https://pytorch-geometric.readthedocs.io/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.6-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19.0.0-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7.2-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-6.0.6-646CFF?style=flat-square&logo=vite&logoColor=white)](https://vite.dev/)
[![Tests](https://img.shields.io/badge/Tests-32_Pytest_Passing-14B8A6?style=flat-square)](tests/)
[![Accessibility](https://img.shields.io/badge/Axe--Core-0_Serious_Violations-14B8A6?style=flat-square)](scripts/test_ui7_regression.mjs)

<p align="center">
  <a href="#section-02--overview">Overview</a> •
  <a href="#section-03--core-capabilities">Capabilities</a> •
  <a href="#section-04--feature-deep-dives">Deep Dives</a> •
  <a href="#section-05--system-architecture">Architecture</a> •
  <a href="#section-06--benchmark--privacy-results">Benchmarks</a> •
  <a href="#section-07--technology-stack">Tech Stack</a> •
  <a href="#section-08--project-structure">Structure</a> •
  <a href="#section-09--installation-and-setup">Quickstart</a> •
  <a href="#section-10--api-documentation">API</a> •
  <a href="#section-11--security-and-privacy">Privacy</a> •
  <a href="#section-12--screenshots-and-product-walkthrough">Screenshots</a>
</p>

---

</div>

## SECTION 01 — EXECUTIVE SUMMARY

RingRadar is a **cross-bank boundary intelligence layer** engineered to detect coordinated multi-bank money-mule rings without centralizing raw transactions, raw account identifiers, or raw node feature vectors. Built to complement intra-bank fraud engines (such as RBI's MuleHunter.ai), RingRadar couples **federated Graph Neural Networks (FedAvg / FedProx)** with differentially private **Boundary Embedding Exchange (BEE)**, real-time cross-bank ring assembly, Gradient × Input explainability, and a tamper-evident **SHA-256 hash-chained audit log**.

> **Dataset Honesty Notice:** All experiments and live replay metrics use the synthetic IBM AMLworld (`HI-Small`) dataset (`5,078,345` transactions across `515,088` accounts, `86.39%` cross-bank edge share) framed as a **UPI-style synthetic benchmark**. Results may not transfer directly to production banking or live UPI traffic.

---

## SECTION 02 — OVERVIEW

Modern mule networks exploit institutional silos: funds enter at Bank A, split across Bank B and Bank C within minutes, and cash out at Bank D. Because each institution sees only its own ledger slice, single-bank detectors miss the multi-hop topology of cross-bank rings, while naive data pooling violates banking secrecy and data-localization mandates.

RingRadar resolves this tension around three engineering tenets:

1. **Strict Enclave Isolation**: Each bank runs as an independent service (`bank_0..bank_3`) holding its own private graph shard. Raw account IDs, transaction histories, and 26-dimensional node features never leave the bank boundary.
2. **Differentially Private Boundary Exchange (BEE + RDP)**: Instead of sharing raw neighbor features, banks exchange **L2-clipped, float16-compressed, Gaussian-noised 16-D boundary embeddings** alongside HMAC-SHA256 pseudonymous tokens (`16-byte` truncated), tracked by a Rényi Differential Privacy (`RDPAccountant`) budget.
3. **Actionable Investigation & Bank Sovereignty**: The coordinator assembles cross-bank ring candidates in real time (`p95 = 25.96 ms`) and issues freeze advisories, while final account reveal and freeze execution remain strictly bank-side decisions recorded in an append-only SHA-256 audit chain.

### Who RingRadar is Built For
- **Consortium Fraud & AML Teams**: Trace multi-bank pass-through rings across institutional boundaries in real time.
- **Bank Risk & Compliance Officers**: Review incoming freeze advisories from an isolated bank-local enclave (`Bank Console`) without exposing peer customer identities.
- **Privacy & ML Researchers**: Benchmark federated GNNs (`GraphSAGE`, `GAT`) against local-only, FedAvg, and oracle baselines, and run empirical embedding inversion, attribute inference, and membership inference attacks.

---

## SECTION 03 — CORE CAPABILITIES

RingRadar's capabilities span six operational pillars, validated end-to-end against the live multi-service stack:

| Capability Pillar | Feature | Status | Description |
|---|---|---|---|
| **Federated Graph ML** | Boundary Embedding Exchange (BEE) | :white_check_mark: Production | Exchanges clipped, DP-noised 16-D neighbor embeddings across banks during GNN message passing. |
| | FedAvg / FedProx Training | :white_check_mark: Production | Orchestrated multi-round federated training across isolated bank FastAPI services. |
| | Rényi DP Accountant | :white_check_mark: Production | Formal `(ε, δ)` privacy budget tracking across rounds (`ε ∈ {∞, 8, 4, 2, 1}`). |
| **Live Stream & Assembly** | Timestamp-Ordered Stream Replay | :white_check_mark: Production | Streams held-out test transactions at configurable speed (`1×`, `10×`, `100×`, `max`) with local-only comparison mode. |
| | Cross-Bank Ring Assembly | :white_check_mark: Production | Sliding-window (`ring_window_seconds`) connected-component ring assembly with amount-at-risk and latency telemetry. |
| **Privacy Evaluation** | Empirical Leakage Attack Suite | :white_check_mark: Production | Automated embedding inversion (`R²`), attribute inference accuracy, and membership inference (`AUC`) evaluators. |
| **Explainability & Cases** | Gradient × Input Attributions | :white_check_mark: Production | Per-account signed feature attributions paired with deterministic behavioural reason codes (`RAPID_PASS_THROUGH`, `HIGH_CROSS_BANK_RATIO`). |
| | Audit-Logged Raw ID Reveal | :white_check_mark: Production | Resolves HMAC pseudonyms only at the owning bank's enclave with mandatory SHA-256 audit logging. |
| **Governance & Console** | Bank Freeze Advisories | :white_check_mark: Production | Multi-bank freeze recommendation workflow (`PENDING → ACKNOWLEDGED → FROZEN / REJECTED`). |
| | Tamper-Evident Audit Chain | :white_check_mark: Production | SQLite append-only SHA-256 hash-chained log with one-click chain verification. |
| **Visual Intelligence** | Bento Dashboard + Dark Stage | :white_check_mark: Production | Light/dark WCAG AA bento UI with an always-dark `#0C0D10` 60 FPS network canvas (`Stage`). |

---

## SECTION 04 — FEATURE DEEP DIVES

### 1. Differentially Private Boundary Embedding Exchange (BEE)
- **Purpose**: Enable a bank's 2-layer GNN (`GraphSAGE` / `GAT`) to see cross-bank neighborhood risk without transferring raw peer transactions or node features.
- **Mechanism**: Boundary nodes emit 16-dimensional embeddings (`float16`), clipped to a bounded L2 norm and perturbed with calibrated Gaussian noise via `RDPAccountant` before crossing the wire to the coordinator and peer banks.
- **Implementation**: `ml/federated/`, `ml/privacy/dp.py`, and `services/bank/`.

### 2. Real-Time Live Radar & Ring Assembly
- **Purpose**: Surface emerging multi-bank mule rings as transactions arrive, and measure detection latency and federated lift against local-only scoring.
- **Interaction**: In **Live Radar** (`/radar`), operators control replay speed (`1×`–`max`), adjust the score threshold slider, toggle **Local-only mode** to verify which rings single-bank models miss, inspect the live Alert Feed, and replay transfer hops chronologically on the dark `Stage`.
- **Measured Result**: Over 10,000 held-out test events at threshold `0.35`, Federated BEE raised **24 cross-bank rings** (`p95 = 25.96 ms`, overlapping ground-truth `pat_145` STACK) versus **2 rings** in local-only mode.

### 3. Investigator Case View & Bank Sovereignty
- **Purpose**: Give consortium investigators full cross-bank context while preserving bank-side authority over customer PII and account freezes.
- **Interaction**: Clicking any ring opens `/rings/:id` with side-by-side **Cross-bank vs Single-bank** fragmentation tabs, chronological **Hop Timeline**, expandable **Flagged Accounts** (`ScoreBar`, reason codes, signed attribution bars), audit-logged **Reveal at owning bank**, PDF/JSON export, and the multi-bank **Freeze recommendation** modal.
- **Technologies**: `ml/explain/`, `services/coordinator/`, `reportlab` PDF export.

### 4. Empirical Privacy Attack Lab
- **Purpose**: Verify empirically—not just theoretically—how much information an adversary can recover from shared boundary embeddings.
- **Attack Suite**: Evaluates **Embedding Inversion (`R²` vs `0.0` baseline)**, **Attribute Inference (`Acc` vs majority baseline)**, and **Membership Inference (`AUC` vs `0.5` random guess)** across `ε ∈ {∞, 8, 4, 2, 1}` in `Privacy Lab` (`/privacy`).

---

## SECTION 05 — SYSTEM ARCHITECTURE

RingRadar runs as a decoupled multi-service consortium architecture with strict HTTP/JSON boundaries between each bank enclave, the coordinator, the API gateway, and the React frontend:

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                 Frontend (React 19 + TypeScript + Vite :5173)                │
│     Bento Dashboard (Light/Dark) • Dark Stage (60 FPS Canvas) • Recharts     │
└───────────────────────────────────────┬──────────────────────────────────────┘
                                        │ REST / WebSocket (/api)
                                        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                        Gateway API (FastAPI :8000 / :8010)                   │
│             Unified Proxy • Settings • Dataset Manifest • Exports            │
└───────────────────────────────────────┬──────────────────────────────────────┘
                                        │
                                        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                         Coordinator (FastAPI :8001)                          │
│   FedAvg / BEE Orchestrator • Stream Replay • Ring Assembly • Audit Chain    │
└───────────┬───────────────────┬───────────────────┬───────────────────┬──────┘
            │                   │                   │                   │
            ▼                   ▼                   ▼                   ▼
   ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
   │  bank_0 (:8101) │ │  bank_1 (:8102) │ │  bank_2 (:8103) │ │  bank_3 (:8104) │
   │  2,639 accts    │ │  2,194 accts    │ │  2,172 accts    │ │  508,083 accts  │
   │  Private Graph  │ │  Private Graph  │ │  Private Graph  │ │  Private Graph  │
   └─────────────────┘ └─────────────────┘ └─────────────────┘ └─────────────────┘
```

### Boundary Data Contract
- **What Leaves a Bank**: HMAC-SHA256 pseudonymous tokens (`16-byte` truncated), FedAvg/FedProx weight deltas, L2-clipped + DP-noised boundary embeddings (`d = 16`, `float16`), and alert-time account risk scores.
- **What Never Leaves a Bank**: Raw account IDs (revealed only on explicit audit-logged investigator call), raw transaction records/amounts/timestamps, raw 26-D node feature vectors, and intra-bank graph topology.

---

## SECTION 06 — BENCHMARK & PRIVACY RESULTS

All benchmark metrics below are **real measured 3-seed results** (`seeds: 42, 43, 44`) on the held-out `HI-Small` test split (`artifacts/benchmark/summary.json`):

### Main Detection Comparison (Mean ± Std over 3 Seeds)

| Method | ε | AUC-ROC | PR-AUC | P@10% Recall | F1 | Leakage Score |
|---|---|---|---|---|---|---|
| Single-bank (Local) | n/a | 0.7222 ± 0.0671 | 0.0331 ± 0.0099 | 0.0780 ± 0.0232 | 0.0283 ± 0.0068 | — |
| FedAvg (No BEE) | n/a | 0.7725 ± 0.0070 | 0.0178 ± 0.0016 | 0.0238 ± 0.0015 | 0.0404 ± 0.0007 | — |
| RingRadar BEE (No DP) | inf | 0.7503 ± 0.0253 | **0.0435 ± 0.0177** | **0.1024 ± 0.0595** | 0.0892 ± 0.0339 | 0.4130 |
| **RingRadar BEE (ε=8)** | **8.0** | 0.7474 ± 0.0281 | **0.0420 ± 0.0167** | **0.1014 ± 0.0577** | **0.0893 ± 0.0320** | **0.0340** |
| RingRadar BEE (ε=4) | 4.0 | 0.7638 ± 0.0118 | 0.0296 ± 0.0192 | 0.0641 ± 0.0616 | 0.0624 ± 0.0374 | 0.0660 |
| RingRadar BEE (ε=2) | 2.0 | 0.7580 ± 0.0072 | 0.0252 ± 0.0149 | 0.0507 ± 0.0468 | 0.0448 ± 0.0190 | 0.0622 |
| RingRadar BEE (ε=1) | 1.0 | 0.7366 ± 0.0166 | 0.0227 ± 0.0055 | 0.0444 ± 0.0173 | 0.0402 ± 0.0141 | 0.0338 |
| Oracle (Not privacy-preserving, reference only) | n/a | 0.7198 ± 0.0245 | 0.0217 ± 0.0097 | 0.0324 ± 0.0251 | 0.0452 ± 0.0242 | — |

### Empirical Privacy Leakage Attacks (`artifacts/privacy/leakage_results.json`)

| Run | ε | Inversion R² (base 0.0) | Attr Inf Acc | Attr Baseline | Membership AUC (base 0.5) | Leakage Score |
|---|---|---|---|---|---|---|
| `bee_nodp_42` | inf | 0.6851 | 0.7292 | 0.5083 | 0.4476 | 0.4130 |
| `bee_eps8_42` | 8.0 | -0.0849 | 0.4875 | 0.5083 | 0.4490 | 0.0340 |
| `bee_eps4_42` | 4.0 | -0.0886 | 0.4867 | 0.5083 | 0.4009 | 0.0660 |
| `bee_eps2_42` | 2.0 | -0.0865 | 0.4917 | 0.5083 | 0.4067 | 0.0622 |
| `bee_eps1_42` | 1.0 | -0.0769 | 0.4867 | 0.5083 | 0.4493 | 0.0338 |

> Adding DP (`ε = 8.0`) cuts composite leakage by **91.8%** (`0.4130 → 0.0340`) and collapses embedding inversion `R²` from `0.6851` to `< 0` while preserving **+27.0% PR-AUC** over single-bank training.

---

## SECTION 07 — TECHNOLOGY STACK

| Layer | Technologies | Purpose |
|---|---|---|
| **ML & Graph Engine** | Python 3.11–3.12, PyTorch `2.5.1`, PyTorch Geometric `2.6.1`, scikit-learn `1.6.1` | 2-layer GraphSAGE/GAT models, FedAvg/BEE training, RDP privacy accounting, leakage attacks |
| **Backend Services** | FastAPI `0.115.6`, Uvicorn `0.34.0`, SQLAlchemy `2.0.36`, Pydantic `2.10.4`, httpx | Isolated bank enclaves, coordinator, gateway proxy, SQLite audit chain, ReportLab PDF export |
| **Frontend & Design** | React `19.0.0`, TypeScript `5.7.2`, Vite `6.0.6`, Tailwind CSS `v4`, Framer Motion `15.1` | Light/dark bento dashboard, design tokens (`tokens.css`), Command Palette, WCAG AA accessibility |
| **Visualization** | Custom HTML5 Canvas (`NetworkCanvas` / `Stage`), Recharts `2.15.0`, Lucide React | 60 FPS clustered bank-territory network graph with particles & hop replay; themed charts |
| **Quality & Testing** | Pytest `8.3.4`, Playwright `1.49.1`, `@axe-core/playwright`, Ruff, Mypy | 32 unit/isolation/audit tests, E2E Playwright demo verification, token lint, WCAG AA audit |

---

## SECTION 08 — PROJECT STRUCTURE

```text
RINGRADAR/
├── ml/                              # Core ML, federated, privacy & explainability modules
│   ├── data/                        # HI-Small ingestion, bank partitioning, HMAC tokenization
│   ├── models/                      # GraphSAGE & GAT architectures
│   ├── federated/                   # FedAvg, FedProx, and BEE exchange logic
│   ├── privacy/                     # RDPAccountant, DP clipping/noise, leakage attack suite
│   ├── explain/                     # Gradient × Input attributions & behavioural reason codes
│   └── eval/                        # Benchmark runner & 3-seed metric aggregation
├── services/                        # Multi-service FastAPI architecture
│   ├── bank/                        # Bank enclave service (:8101..:8104)
│   ├── coordinator/                 # Consortium coordinator (:8001) + audit chain + replay
│   └── gateway/                     # Unified REST/WS gateway (:8000 / :8010)
├── frontend/                        # React 19 + TypeScript + Vite bento web application
│   └── src/
│       ├── styles/                  # tokens.css (light/dark CSS variables) & global.css
│       ├── components/ui/           # Card, HeroTile, StatTile, Button, DataTable, Controls
│       ├── components/charts/       # Shared Recharts theme & hatched/solid SVG defs
│       ├── components/stage/        # Always-dark Stage & 60 FPS NetworkCanvas
│       └── pages/                   # Overview, Radar, RingCase, Benchmark, Privacy, Data, Training, BankConsole, Audit, Settings, DesignSystem
├── scripts/                         # Task runner, E2E Playwright, FPS & axe-core verification
├── tests/                           # 32 pytest unit, isolation, leak-guard, and audit tests
├── docs/                            # PHASE_LOG.md, BENCHMARK.md, and verified UI screenshots
├── docker-compose.yml               # Full multi-container stack
├── Makefile                         # Linux/macOS task shortcuts
└── pyproject.toml                   # Python dependencies and package config
```

---

## SECTION 09 — INSTALLATION AND SETUP

### Local Development (Windows / macOS / Linux)

```bash
# 1. Create virtualenv & install Python dependencies
make setup            # Windows: python scripts/run_task.py setup

# 2. Download & verify HI-Small dataset (Kaggle or Hugging Face mirror)
make data             # Windows: python scripts/run_task.py data

# 3. Run unit, isolation, leak-guard, and audit tests
make test             # Windows: python scripts/run_task.py test

# 4. Start all backend services (4 banks + coordinator + gateway)
make dev              # Windows: python scripts/run_task.py dev

# 5. Start the frontend (in a second terminal)
cd frontend && npm install && npm run dev
```

### Containerized Deployment

```bash
docker compose up --build
```

> **Note (Port Override):** If port `8000` is already bound on your host, set `GATEWAY_PORT=8010` for the backend and `VITE_API_TARGET=http://127.0.0.1:8010` for Vite.

---

## SECTION 10 — API DOCUMENTATION

All frontend traffic flows through the **Gateway API** (`/api/*` proxied to FastAPI):

| Endpoint | Method | Description |
|---|---|---|
| `/health` | `GET` | Aggregated health and node counts for `coordinator` and `bank_0..bank_3`. |
| `/datasets`, `/data/prepare` | `GET` / `POST` | Inspect verified `HI-Small` manifest/preview and partition shards across `3–6` banks. |
| `/training/runs` | `GET` / `POST` | List stored runs or launch a new FedAvg / Federated BEE+DP training job. |
| `/stream/state`, `/stream/start`, `/stream/stop` | `GET` / `POST` | Control timestamp-ordered replay (`speed`, `threshold`, `local_only`, `run_id`). |
| `/rings`, `/rings/{ring_id}` | `GET` | List assembled cross-bank ring candidates or inspect hop edges, scores, and attributions. |
| `/rings/{ring_id}/reveal`, `/rings/{ring_id}/freeze` | `POST` | Audit-logged raw ID reveal at owning bank and freeze recommendation dispatch. |
| `/advisories`, `/advisories/{id}` | `GET` / `PATCH` | Bank-side freeze advisory inbox (`PENDING → ACKNOWLEDGED → FROZEN / REJECTED`). |
| `/benchmark/results`, `/benchmark/run` | `GET` / `POST` | Retrieve or recompute 3-seed benchmark comparison summaries. |
| `/privacy/results`, `/privacy/attack` | `GET` / `POST` | Retrieve or execute empirical inversion, attribute, and membership inference attacks. |
| `/audit`, `/audit/verify` | `GET` | Read append-only audit entries and verify SHA-256 hash-chain integrity. |

---

## SECTION 11 — SECURITY AND PRIVACY

- **Zero Raw Data Leakage**: Automated leak-guard tests (`tests/`) verify that no raw account IDs, raw transaction amounts/timestamps, or raw node feature vectors ever appear in coordinator payloads or cross-bank messages.
- **Tamper-Evident Audit Chain**: Every account reveal, freeze recommendation, and bank advisory transition is appended to an immutable SQLite log where each entry stores `SHA-256(prev_hash || payload)`, verifiable via `/audit/verify`.
- **Honest Scope & Limitations**:
  - **Simulated Banks**: Banks run as isolated FastAPI processes on local shards; production consortium deployment requires institutional PKI, mTLS, and regulatory governance (e.g., RBI/NPCI).
  - **Pseudonymisation vs PSI**: HMAC-SHA256 prevents raw ID exposure to the coordinator; production deployments should pair BEE with Private Set Intersection (PSI) and Secure Aggregation for model weight updates.
  - **DP Scope**: `RDPAccountant` bounds shared boundary embeddings (`BEE`); model weight updates use standard FedAvg/FedProx.

---

## SECTION 12 — SCREENSHOTS AND PRODUCT WALKTHROUGH

### Primary Bento & Dark Stage Views (Light Mode)

| Operations Overview | Live Cross-Bank Radar | Investigator Case View |
|---|---|---|
| ![Overview](docs/screenshots/ui5/overview_light_1440x900.png) | ![Live Radar](docs/screenshots/ui4/radar_light_1440x900.png) | ![Investigator Case](docs/screenshots/ui4/case_light_1440x900.png) |

### Proof, Privacy & Bank Sovereignty

| Benchmark Proof | Privacy Attack Lab | Bank Console (`bank_0`) |
|---|---|---|
| ![Benchmark](docs/screenshots/ui5/benchmark_light_1440x900.png) | ![Privacy Lab](docs/screenshots/ui6/privacy_light_1440x900.png) | ![Bank Console](docs/screenshots/ui6/bank_console_light_1440x900.png) |

### Data, Training, Audit & Dark Theme

| Data & Bank Partitions | Training Lab | Dark Theme (`1280×720`) |
|---|---|---|
| ![Data & Banks](docs/screenshots/ui6/data_light_1440x900.png) | ![Training Lab](docs/screenshots/ui6/training_light_1440x900.png) | ![Overview Dark](docs/screenshots/ui7/overview_dark_1280x720.png) |

---

## SECTION 13 — PERFORMANCE AND VERIFICATION

| Verification Gate | Script / Command | Measured Result |
|---|---|---|
| **Token & Typography Lint** | `python scripts/check_ui_tokens.py --strict-all` | **PASSED** — 0 raw hex colours or `<12px` font sizes outside `styles/` |
| **Stage Graph Rendering** | `node scripts/test_ui3_stage.mjs` | **60 FPS** measured on `1,000` nodes / `5,000` edges |
| **WCAG AA Accessibility** | `node scripts/test_ui7_regression.mjs` | **0 serious/critical `axe-core` violations** across all 11 routes × light & dark themes, 0 overflow at `1280×720`, `prefers-reduced-motion` & `Ctrl+K` verified |
| **End-to-End Demo Flow** | `node scripts/e2e_playwright.mjs` | **PASSED** — 0 console errors across Overview → Radar → Case → Bank Console → Benchmark → Privacy → Audit |
| **Backend & ML Test Suite** | `python scripts/run_task.py test` | **32 passed** (unit, bank isolation, leak-guard, and audit-chain integrity) |

---

## SECTION 14 — 60-SECOND DEMO SCRIPT

1. Open `http://localhost:5173/` (**Overview**) to inspect the verified `HI-Small` metrics (`5,078,345` transactions, `515,088` accounts, `86.39%` cross-bank share) and live health dots for `Coordinator` + `bank_0..bank_3`.
2. Open **Live Radar** (`/radar`), select `bee_eps8_42`, and click **Start replay** to stream held-out transactions in timestamp order (`p95 = 25.96 ms`).
3. Click any cross-bank ring in the **Alert Feed** to open **Investigator Case View** (`/rings/:id`), toggle **Cross-bank vs Bank-only**, inspect **Why flagged** (Gradient × Input attributions + reason codes), click **Reveal at owning bank**, and click **Generate freeze recommendation → Send to banks**.
4. Open **Bank Console** (`/banks/bank_0`) and transition the advisory `PENDING → ACKNOWLEDGED → FROZEN`.
5. Open **Audit Log** (`/audit`) and click **Verify chain integrity** (`Chain integrity VERIFIED`).
6. Open **Benchmark** (`/benchmark`) and **Privacy Lab** (`/privacy`) to inspect 3-seed metrics and empirical leakage reduction.

# RingRadar — Cross-Bank Mule-Ring Detection Platform

RingRadar is a **cross-bank boundary layer** for detecting multi-bank mule rings without sharing raw transactions, raw account IDs, or raw node features. It complements intra-bank fraud systems (such as RBI's MuleHunter.ai) using federated Graph Neural Networks (FedAvg/FedProx) and differentially private **Boundary Embedding Exchange (BEE)**.

> **Dataset Notice:** All experiments use the synthetic IBM AMLworld (`HI-Small`) dataset framed as a **UPI-style synthetic benchmark**. Results may not transfer to real Indian banking or UPI traffic.

## Architecture

```
frontend (React + Vite + TS + Cytoscape)  <--REST/WS-->  gateway-api (FastAPI :8000)
                                                               │
                                                               ▼
                                                   coordinator (FastAPI :8001)
                                                     ├── bank_0 (FastAPI :8101)
                                                     ├── bank_1 (FastAPI :8102)
                                                     ├── bank_2 (FastAPI :8103)
                                                     └── bank_3 (FastAPI :8104)
```

## Quickstart

```bash
# 1. Create virtualenv & install dependencies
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

Or run the entire pipeline end-to-end with Docker Compose:

```bash
docker compose up --build
```

## 60-Second Demo Script

1. Open `http://localhost:5173/` (**Overview**) to inspect the verified `HI-Small` dataset stats (`5,078,345` transactions, `515,088` accounts, `86.39%` cross-bank share) and green health dots for `Coordinator` + `bank_0..bank_3`.
2. Open **Live Radar** (`/radar`), select `bee_eps8_42`, and click **Start replay** to stream held-out test transactions in timestamp order (`p95 = 25.96 ms`).
3. Click any cross-bank ring in the **Alert Feed** to open **Investigator Case View** (`/rings/:id`), toggle **Single-bank vs Cross-bank**, click **Why flagged** (Gradient × Input attributions + behavioural reason codes), click **Reveal at owning bank** (audit-logged), and click **Generate freeze recommendation → Send to banks**.
4. Open **Bank Console** (`/banks/bank_0`) and transition the advisory `PENDING → ACKNOWLEDGED → FROZEN`.
5. Open **Audit Log** (`/audit`) and click **Verify chain integrity** (`Chain integrity VERIFIED`).
6. Open **Benchmark** (`/benchmark`) and **Privacy Lab** (`/privacy`) to inspect 3-seed metrics and empirical leakage reduction.

## Real Benchmark Results (`HI-Small`, 3 Seeds: 42, 43, 44)

| Method | ε | AUC-ROC | PR-AUC | P@10% Recall | F1 | Leakage Score |
|---|---|---|---|---|---|---|
| Single-bank (Local) | n/a | 0.7222 ± 0.0671 | 0.0331 ± 0.0099 | 0.0780 ± 0.0232 | 0.0283 ± 0.0068 | - |
| FedAvg (No BEE) | n/a | 0.7725 ± 0.0070 | 0.0178 ± 0.0016 | 0.0238 ± 0.0015 | 0.0404 ± 0.0007 | - |
| RingRadar BEE (No DP) | inf | 0.7503 ± 0.0253 | 0.0435 ± 0.0177 | 0.1024 ± 0.0595 | 0.0892 ± 0.0339 | 0.4130 |
| RingRadar BEE (eps=8) | 8.0 | 0.7474 ± 0.0281 | 0.0420 ± 0.0167 | 0.1014 ± 0.0577 | 0.0893 ± 0.0320 | 0.0340 |
| RingRadar BEE (eps=4) | 4.0 | 0.7638 ± 0.0118 | 0.0296 ± 0.0192 | 0.0641 ± 0.0616 | 0.0624 ± 0.0374 | 0.0660 |
| RingRadar BEE (eps=2) | 2.0 | 0.7580 ± 0.0072 | 0.0252 ± 0.0149 | 0.0507 ± 0.0468 | 0.0448 ± 0.0190 | 0.0622 |
| RingRadar BEE (eps=1) | 1.0 | 0.7366 ± 0.0166 | 0.0227 ± 0.0055 | 0.0444 ± 0.0173 | 0.0402 ± 0.0141 | 0.0338 |
| Oracle (Not privacy-preserving, reference only) | n/a | 0.7198 ± 0.0245 | 0.0217 ± 0.0097 | 0.0324 ± 0.0251 | 0.0452 ± 0.0242 | - |

Live replay (10,000 test events at threshold `0.35`): Federated BEE raised **24 cross-bank rings** (`p95 = 25.96 ms`, overlapping ground-truth `pat_145` STACK) vs **2 rings** in local-only mode.

### Privacy Leakage Attacks (Boundary Embeddings)

| Run | ε | Inversion R² (base 0.0) | Attr Inf Acc | Attr Baseline | Membership AUC (base 0.5) | Leakage Score |
|---|---|---|---|---|---|---|
| `bee_nodp_42` | inf | 0.6851 | 0.7292 | 0.5083 | 0.4476 | 0.4130 |
| `bee_eps8_42` | 8.0 | -0.0849 | 0.4875 | 0.5083 | 0.4490 | 0.0340 |
| `bee_eps4_42` | 4.0 | -0.0886 | 0.4867 | 0.5083 | 0.4009 | 0.0660 |
| `bee_eps2_42` | 2.0 | -0.0865 | 0.4917 | 0.5083 | 0.4067 | 0.0622 |
| `bee_eps1_42` | 1.0 | -0.0769 | 0.4867 | 0.5083 | 0.4493 | 0.0338 |

## Screenshots

| Overview | Live Radar | Investigator Case |
|---|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Radar](docs/screenshots/radar.png) | ![Ring Case](docs/screenshots/ring_case.png) |

| Benchmark | Privacy Lab | Bank Console |
|---|---|---|
| ![Benchmark](docs/screenshots/benchmark.png) | ![Privacy](docs/screenshots/privacy.png) | ![Bank Console](docs/screenshots/bank_console.png) |

## Limitations & Honesty
- **Synthetic dataset:** `HI-Small` is generated by IBM's AMLSim simulator and does not represent real Indian bank or UPI transaction distributions.
- **Simulated banks:** Banks run as separate FastAPI processes on local shards; a production deployment requires institutional PKI, mTLS, and a regulatory/legal framework (e.g., RBI/NPCI governance).
- **Pseudonymisation is not full PSI:** HMAC-SHA256 with a consortium key prevents raw ID exposure to the coordinator, but a production system should use Private Set Intersection (PSI) and Secure Aggregation for model updates.
- **DP scope:** Differential privacy (`RDPAccountant`) applies specifically to the shared boundary embeddings (`BEE`); model weight updates use standard FedAvg/FedProx.

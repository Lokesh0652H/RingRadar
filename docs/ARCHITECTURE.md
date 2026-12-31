# RingRadar Architecture

RingRadar is a **cross-bank boundary layer** that complements intra-bank fraud engines (such as RBI's MuleHunter.ai).

```
frontend (React + Vite + TS + Cytoscape + Recharts)
        │  REST / WebSocket (/api, /ws)
        ▼
gateway-api (FastAPI :8000) ──────────► artifacts/ & SQLite
        │
        ▼
coordinator (FastAPI :8001, zero raw data)
  ├── bank_0 (FastAPI :8101, data/processed/bank_0/ + bank.db)
  ├── bank_1 (FastAPI :8102, data/processed/bank_1/ + bank.db)
  ├── bank_2 (FastAPI :8103, data/processed/bank_2/ + bank.db)
  └── bank_3 (FastAPI :8104, data/processed/bank_3/ + bank.db)
```

## Key Components
- **Data Pipeline (`ml/data/`):** Strict temporal split (`max(train) < min(val) < min(test)`), per-bank graph sharding, train-only standardisation, and HMAC-SHA256 pseudonymisation (`token = HMAC(secret, "bank_id:account_id")[:32]`).
- **Federated GNN + BEE (`ml/models/`, `ml/federated/`, `ml/privacy/`):** 2-layer GraphSAGE/GAT with FedAvg/FedProx weight aggregation and Boundary Embedding Exchange (projection to `d=16`, L2 clipping, Gaussian DP noise, Mironov 2017 RDP accounting).
- **Live Detection (`services/stream/`):** Timestamp-ordered test replay, <2ms 1-hop ego-subgraph incremental scoring per bank, and sliding-window cross-bank ring assembly (`>= 2` banks, `>= 3` accounts).
- **Investigator & Audit (`ml/explain/`, `services/coordinator/audit.py`):** Gradient × Input attributions, behavioural reason codes, bank-scoped raw ID reveal, freeze advisory state machine (`PENDING -> ACKNOWLEDGED -> FROZEN | REJECTED`), and SHA-256 hash-chained audit log.

# RingRadar Gateway API

Full interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` when the gateway is running.

| Endpoint | Description |
|---|---|
| `GET /health` | Coordinator and per-bank service health |
| `GET /datasets` | Manifest, profile, partition summary, and 20-row CSV preview |
| `POST /data/prepare` | Run partition, temporal split, and feature extraction |
| `GET /partition/summary` | Per-bank node, edge, boundary, and positive-rate stats |
| `POST /training/runs` / `GET /training/runs` | Start and list local/federated training runs |
| `GET /training/runs/{id}/stream` | SSE stream of per-round loss, val PR-AUC, and ε spent |
| `POST /stream/start` / `stop` / `speed` / `GET /stream/state` | Live test-period replay controls and latency percentiles |
| `GET /alerts`, `GET /rings`, `GET /rings/{id}` | Live alerts and cross-bank ring candidates |
| `GET /accounts/{token}`, `POST /accounts/{token}/reveal` | Two-layer explanation and audit-logged bank-scoped raw ID reveal |
| `POST /rings/{id}/freeze-recommendation`, `PATCH /advisories/{id}` | Bank-side freeze advisory workflow |
| `POST /benchmark/run`, `GET /benchmark/results` | Benchmark comparison and bootstrap CIs |
| `POST /privacy/attack`, `GET /privacy/results` | Empirical leakage attack suite |
| `GET /audit`, `GET /audit/verify` | Paged audit log and SHA-256 hash-chain verification |
| `GET /export/report/{run_id}` | Downloadable ReportLab PDF report |

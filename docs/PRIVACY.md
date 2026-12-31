# RingRadar Privacy Architecture & Empirical Leakage

## Privacy Boundary
| Shared Across Boundary | Never Leaves a Bank |
|---|---|
| HMAC-SHA256 pseudonymous tokens (16-byte truncated) | Raw account IDs (revealed only via audit-logged bank endpoint) |
| Model weight updates (FedAvg / FedProx) | Raw transactions, amounts, timestamps, currencies |
| Projected (`d=16`), L2-clipped (`C=1.0`), Gaussian-noised boundary embeddings | Raw or standardised node feature vectors |
| Live risk scores during alerts | Intra-bank graph topology |

## Differential Privacy Accounting
- Mechanism: L2 clipping to `C` followed by additive Gaussian noise `N(0, (sigma * C)^2 I)`.
- Accountant: Rényi Differential Privacy (`RDPAccountant`, Mironov 2017) composed across `R` federated rounds and converted to `(epsilon, delta=1e-5)`.

## Empirical Leakage Measurements (`artifacts/privacy/leakage_results.json`)
- Without DP (`bee_nodp_42`, `eps=inf`): Inversion R² = `0.6851`, Attribute Inference Acc = `0.7292` (baseline `0.5083`), Composite Leakage = `0.4130`.
- With DP (`bee_eps8_42`, `eps=8.0`): Inversion R² = `-0.0849`, Attribute Inference Acc = `0.4875` (at baseline), Composite Leakage = `0.0340` (91.8% reduction).

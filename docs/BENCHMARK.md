# RingRadar Benchmark Report

> **Honesty Notice:** Dataset is synthetic (`HI-Small`, IBM AMLworld, UPI-style benchmark); results may not transfer to real UPI traffic.

## Main Comparison (Mean ± Std over 3 Seeds: 42, 43, 44)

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

## Privacy Leakage Attacks (Boundary Embeddings)

| Run | ε | Inversion R² (base 0.0) | Attr Inf Acc | Attr Baseline | Membership AUC (base 0.5) | Leakage Score |
|---|---|---|---|---|---|---|
| bee_nodp_42 | inf | 0.6851 | 0.7292 | 0.5083 | 0.4476 | 0.4130 |
| bee_eps8_42 | 8.0 | -0.0849 | 0.4875 | 0.5083 | 0.4490 | 0.0340 |
| bee_eps4_42 | 4.0 | -0.0886 | 0.4867 | 0.5083 | 0.4009 | 0.0660 |
| bee_eps2_42 | 2.0 | -0.0865 | 0.4917 | 0.5083 | 0.4067 | 0.0622 |
| bee_eps1_42 | 1.0 | -0.0769 | 0.4867 | 0.5083 | 0.4493 | 0.0338 |

#!/usr/bin/env bash
set -euo pipefail

python scripts/download_data.py
python -m ml.data.prepare
python -m ml.models.train_local --seed 42 --epochs 30
python -m ml.models.train_local --seed 43 --epochs 30
python -m ml.models.train_local --seed 44 --epochs 30
python scripts/run_fedavg_suite.py
python scripts/run_bee_suite.py
python -m ml.eval.benchmark
python scripts/verify_benchmark_docs.py
python scripts/run_task.py dev

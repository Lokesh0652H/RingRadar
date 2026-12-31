# RingRadar — Engineering Decisions

This file records design and implementation decisions made during the build where requirements allowed reasonable choices or environment-specific adaptations.

## D0.1: Windows + Cross-Platform `Makefile` and `uv` Virtual Environment
- **Context:** The development host is Windows 11 with Python 3.11.9, `uv`, Node 24, and Docker 29, without GNU `make` pre-installed on PATH.
- **Decision:** Provide a standard POSIX `Makefile` (for Linux/macOS/CI/Git Bash/WSL) using `.venv` managed by `uv` (or `python -m venv` fallback), plus `scripts/run_task.py` as a zero-dependency cross-platform task runner on Windows if GNU `make` is unavailable.
- **Consequence:** CI (`ubuntu-latest`) and Linux users run `make setup`, `make lint`, `make test`, `make data`, `make dev`, while Windows PowerShell users can run either `make` (if installed via winget `GnuWin32.Make` / `ezwinports.make`) or `python scripts/run_task.py <target>`.

## D0.2: Package Layout & Python Version
- **Context:** Master prompt specifies Python 3.11, PyTorch, PyTorch Geometric, FastAPI, Uvicorn, SQLAlchemy, WebSockets, Pydantic v2.
- **Decision:** Use `pyproject.toml` with `ml` and `services` as top-level importable packages (`packages = ["ml", "services"]`), pinned dependency versions, and strict `ruff` + `mypy` configuration.

## D1.1: Raw CSV Duplicate Column Name & Hugging Face Mirror Fallback
- **Context:** On the host without Kaggle credentials, `scripts/download_data.py` fell back to the public Hugging Face mirror `OsamaMIT/IBM-AML-HI`. In the raw `HI-Small_Trans.csv` file, the receiver account column header is literally `Account` (same as sender `Account`), which `pandas.read_csv` automatically disambiguates as `Account.1`.
- **Decision:** Accept both the raw header (`...,To Bank,Account,...`) and pandas-disambiguated header (`...,To Bank,Account.1,...`) in `verify_trans_header`, while `ml/data/load.py` validates the pandas column list with `Account.1`.

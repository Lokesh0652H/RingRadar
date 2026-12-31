.PHONY: setup data lint test dev benchmark clean

VENV_DIR := .venv
ifeq ($(OS),Windows_NT)
  PYTHON := $(VENV_DIR)/Scripts/python.exe
  PIP := $(VENV_DIR)/Scripts/pip.exe
else
  PYTHON := $(VENV_DIR)/bin/python
  PIP := $(VENV_DIR)/bin/pip
endif

setup:
	@if command -v uv >/dev/null 2>&1; then \
		uv venv $(VENV_DIR) --python 3.11 && \
		uv pip install --python $(PYTHON) -e ".[dev]"; \
	else \
		python3 -m venv $(VENV_DIR) && \
		$(PIP) install --upgrade pip && \
		$(PIP) install -e ".[dev]"; \
	fi

data:
	$(PYTHON) scripts/download_data.py

lint:
	$(PYTHON) -m ruff check ml services scripts tests
	$(PYTHON) -m mypy ml services

test:
	$(PYTHON) -m pytest tests

dev:
	$(PYTHON) scripts/run_task.py dev

benchmark:
	$(PYTHON) -m ml.eval.benchmark

clean:
	rm -rf $(VENV_DIR) .pytest_cache .mypy_cache .ruff_cache

PY ?= python3
VENV := .venv
BIN := $(VENV)/bin

setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -r requirements.txt
	$(BIN)/pip install -e .

test:
	$(BIN)/python -m pytest -q -W error

universe:
	$(BIN)/python scripts/build_candidates.py
	$(BIN)/python scripts/select_universe.py
	$(BIN)/python scripts/fetch_universe_prices.py

results:
	$(BIN)/python -W error scripts/run_all.py

.PHONY: setup test universe results

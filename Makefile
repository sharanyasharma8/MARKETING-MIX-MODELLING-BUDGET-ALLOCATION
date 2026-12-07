.PHONY: install install-core test lint validate spark-validate baseline run reproduce-clean-room

install:
	python -m pip install -e ".[mmm,dev]"

install-core:
	python -m pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check .

validate:
	mmm-lab validate

spark-validate:
	mmm-lab validate --engine spark

baseline:
	mmm-lab run --baseline-only

run:
	mmm-lab run --profile standard

reproduce-clean-room:
	python scripts/run_clean_room_reproduction.py

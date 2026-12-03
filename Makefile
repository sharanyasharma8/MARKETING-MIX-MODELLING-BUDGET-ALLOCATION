.PHONY: install test lint validate baseline run

install:
	python -m pip install -e ".[mmm,dev]"

test:
	pytest -q

lint:
	ruff check .

validate:
	mmm-lab validate

baseline:
	mmm-lab run --baseline-only

run:
	mmm-lab run --profile standard

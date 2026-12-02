.PHONY: install lint types test validate check site

install:
	pip install -e ".[dev]"

lint:
	ruff check src tests

types:
	mypy

test:
	pytest -q --cov

validate:
	crucible validate

# everything CI runs
check: lint types test validate

site:
	crucible site --results results --out site

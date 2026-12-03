UV ?= uv
export UV_LINK_MODE := hardlink
export UV_NO_PYTHON_DOWNLOADS := 1

.DEFAULT_GOAL := help
.PHONY: help bootstrap doc-guard lint test check build release

help:
	@echo "make bootstrap | doc-guard | check | release"

bootstrap:
	$(UV) sync --all-packages --offline --python 3.12

doc-guard:
	$(UV) run --no-sync python scripts/doc_guard.py

lint:
	$(UV) run --no-sync ruff check src scripts tests
	$(UV) run --no-sync ruff format --check src scripts tests

test:
	$(UV) run --no-sync pytest -q

check: doc-guard lint test

build:
	$(UV) build --all-packages --offline --out-dir dist

release: check build

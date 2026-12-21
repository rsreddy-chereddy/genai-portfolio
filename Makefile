P ?= p01-gcp-agentic-rag-security

.PHONY: install test test-all build

install:
	pip install -e libs/aicommon[openai]
	pip install -r projects/$(P)/requirements.txt

test:
	cd projects/$(P) && PYTHONPATH=. python -m pytest -q tests

test-all:
	python -m pytest -q libs/aicommon/tests
	for p in projects/*/; do (cd $$p && PYTHONPATH=. python -m pytest -q tests) || exit 1; done

build:
	docker build -f projects/$(P)/Dockerfile -t $(P):latest .

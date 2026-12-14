.PHONY: install install-dev lint format typecheck test test-unit test-integration \
	run-api run-worker migrate seed baseline reconcile health audit

install:
	python -m pip install -r requirements.txt

install-dev:
	python -m pip install -r requirements.txt -r requirements-dev.txt
	pre-commit install

lint:
	ruff check app tests scripts evals

architecture:
	lint-imports

format:
	ruff format app tests scripts

typecheck:
	mypy app/settings.py app/middleware.py app/health.py

test:
	pytest

test-unit:
	pytest tests/unit

test-integration:
	pytest tests/integration

run-api:
	python -m uvicorn app.api:app --reload --port 8000

run-worker:
	@echo "The durable worker arrives in Week 6. The API still uses the in-process path for now."

migrate:
	alembic upgrade head

checkpoints:
	python scripts/setup_checkpoints.py

evals:
	python evals/run_eval.py --fake --check

review-sample:
	python scripts/sample_reviews.py

publish-canary:
	python scripts/publish_canary.py --job-id "$(JOB)" --platform "$(PLATFORM)" --yes

seed:
	python scripts/seed_dev.py

baseline:
	python scripts/baseline_metrics.py

reconcile:
	python scripts/reconcile_payments.py

health:
	curl -fsS http://localhost:8000/healthz

audit:
	pip-audit -r requirements.txt

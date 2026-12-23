.PHONY: install install-dev lint format typecheck test test-unit test-integration \
	test-security test-chaos run-api run-worker migrate seed baseline reconcile \
	health audit sast secrets alerts-test load-seed load-smoke dr-postgres dr-object parity \
	observability-up observability-down terraform-validate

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
	mypy app/settings.py app/middleware.py app/health.py app/services/logging_service.py app/observability

test:
	pytest

test-unit:
	pytest tests/unit

test-integration:
	pytest tests/integration

test-security:
	pytest tests/security

test-chaos:
	pytest tests/chaos

run-api:
	python -m uvicorn app.api:app --reload --port 8000

run-worker:
	arq workers.generation_worker.WorkerSettings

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
	pip-audit -r requirements.txt --ignore-vuln CVE-2026-137940

sast:
	bandit -q -c pyproject.toml -r app workers scripts

secrets:
	gitleaks dir . --config .gitleaks.toml --no-banner

alerts-test:
	promtool test rules infra/prometheus/tests.yml

dr-object:
	python scripts/dr/object_storage_restore_drill.py --bucket "$(BUCKET)" \
		--endpoint-url "$(ENDPOINT)" --region "$(REGION)"

load-seed:
	python scripts/load/seed_load_users.py --users "$(USERS)" --credits "$(CREDITS)"

load-smoke:
	LOAD_HOST="$(HOST)" locust -f scripts/load/locustfile.py HealthUser \
		--headless -u $(USERS) -r 10 -t 30s --only-summary

dr-postgres:
	scripts/dr/postgres_restore_drill.sh

parity:
	python scripts/check_parity.py \
		--left-env "$(LEFT_ENV)" --right-env "$(RIGHT_ENV)" \
		--left-url "$(LEFT_URL)" --right-url "$(RIGHT_URL)"

observability-up:
	docker compose -f infra/docker-compose.observability.yml up -d

observability-down:
	docker compose -f infra/docker-compose.observability.yml down

terraform-validate:
	terraform -chdir=infra/terraform init -backend=false
	terraform -chdir=infra/terraform validate

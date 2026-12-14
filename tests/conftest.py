import os
import tempfile

from cryptography.fernet import Fernet

# Configure the environment before importing the application modules.
_TEST_DIR = tempfile.mkdtemp(prefix="authograph-tests-")
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-tests"
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TEST_DIR, 'test.db')}"
os.environ["ALLOWED_ORIGINS"] = "http://testserver"
os.environ["PUBLIC_APP_URL"] = "http://testserver"
os.environ["PUBLIC_API_URL"] = "http://testserver"
os.environ["GOOGLE_CLIENT_ID"] = "test-google-client-id"

# Optional real-Redis tests. CI sets TEST_REDIS_URL and starts a Redis service;
# local runs without Redis skip those tests.
if os.environ.get("TEST_REDIS_URL"):
    os.environ["REDIS_URL"] = os.environ["TEST_REDIS_URL"]

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    from app.database import create_db_and_tables

    create_db_and_tables()
    yield


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    from app.rate_limit import limiter

    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture(autouse=True)
def _reset_checkpointer():
    from app.graph.checkpoint import reset_checkpointer

    reset_checkpointer()
    yield
    reset_checkpointer()


@pytest.fixture(autouse=True)
def _reset_storage_adapter():
    from app.services import storage_service

    storage_service.reset_adapter()
    yield
    storage_service.reset_adapter()


@pytest.fixture()
def client():
    from app.api import app

    with TestClient(app) as test_client:
        yield test_client

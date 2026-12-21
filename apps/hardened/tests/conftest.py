"""Shared test setup: every test that asks for `client` starts from freshly seeded data."""

import os
import secrets

# The hardened app refuses to start without a strong signing key (F02 fix), so the
# tests generate a throwaway one before the app is imported. Never a literal in code.
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture
def client():
    seed()
    # raise_server_exceptions=False: see the 500 the caller would get, like a real client.
    return TestClient(app, raise_server_exceptions=False)


def login(client, username: str, password: str) -> str:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]

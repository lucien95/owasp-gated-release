"""Every Chapter 1 attack, replayed as a test.

Each test performs the attack and asserts that it FAILS. So:
- against the HARDENED app, every test must pass (every attack is stopped);
- against the VULNERABLE app, every test must fail (every attack still works).
The pipeline runs this file against both apps and checks both results (ADR-0007).

Tests use only the HTTP API, the database and the requirements file, so the same
file runs against either app.
"""

import base64
import hashlib
import pickle
from datetime import datetime, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.db import SessionLocal, engine
from tests.conftest import login

APP_DIR = Path(__file__).resolve().parent.parent


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client(client):
    """Freshly seeded app (from conftest), seen the way an attacker sees it: a server
    error comes back as a 500 response instead of crashing the test. So a failing test
    here always means "the attack worked", never "the test broke"."""
    return TestClient(client.app, raise_server_exceptions=False)


# F01 · A04 Cryptographic Failures (Chapter 1, attack 7) ------------------------------
def test_f01_passwords_are_not_stored_as_unsalted_md5(client):
    with SessionLocal() as session:
        stored = session.execute(text("SELECT password_hash FROM users WHERE username = 'alice'")).scalar_one()
    assert stored != hashlib.md5(b"alice123").hexdigest()
    assert stored.startswith("$argon2id$")


# F02 · A04 Cryptographic Failures (attack 3): forge a token with the key "changeme"
def test_f02_token_signed_with_the_old_hardcoded_key_is_rejected(client):
    forged = jwt.encode({"sub": "3", "role": "finance"}, "changeme", algorithm="HS256")
    assert client.get("/auth/me", headers=bearer(forged)).status_code == 401


# F03 · A07 Authentication Failures (attack 6): tokens must expire
def test_f03_login_token_expires_within_an_hour(client):
    token = login(client, "alice", "alice123")
    claims = jwt.decode(token, options={"verify_signature": False})
    assert "exp" in claims
    assert claims["exp"] - datetime.now(timezone.utc).timestamp() <= 3600


# F04 · A10 Mishandling of Exceptional Conditions (attack 4): fail closed
def test_f04_token_signed_with_a_wrong_key_is_rejected(client):
    forged = jwt.encode({"sub": "1", "role": "manager"}, "not-the-key", algorithm="HS256")
    assert client.get("/auth/me", headers=bearer(forged)).status_code == 401


# F05 · A05 Injection (attack 1): x' OR '1'='1 must not return other users' claims
def test_f05_sql_injection_in_status_filter_returns_nothing(client):
    token = login(client, "alice", "alice123")
    response = client.get("/claims", params={"status": "x' OR '1'='1"}, headers=bearer(token))
    # Since Chapter 8 the status must be one of the real statuses: the payload is refused
    # outright (422) instead of being compared as data and matching nothing (200, []).
    assert response.status_code == 422
    assert "owner_id" not in response.text


# F06 · A01 Broken Access Control (attack 2): alice reads bob's claim 3
def test_f06_cannot_read_someone_elses_claim(client):
    token = login(client, "alice", "alice123")
    assert client.get("/claims/3", headers=bearer(token)).status_code == 404


# F07 · A02 Security Misconfiguration (attack 5): errors must not leak internals
def test_f07_server_error_reveals_no_stack_trace(client):
    token = login(client, "alice", "alice123")
    response = client.get("/claims/99999999999999999999", headers=bearer(token))  # overflows the database integer
    assert "Traceback" not in response.text
    assert "File \"" not in response.text


# F08 · A06 Insecure Design (attack 8): a manager approves his own claim
def test_f08_manager_cannot_approve_his_own_claim(client):
    token = login(client, "bob", "bob123")
    assert client.post("/claims/3/approve", headers=bearer(token)).status_code == 403


# F09 · A09 Security Logging and Alerting Failures (attack 8): money actions are recorded
def test_f09_approval_and_payment_leave_an_audit_record(client):
    client.post("/claims/1/approve", headers=bearer(login(client, "bob", "bob123")))
    client.post("/claims/2/pay", headers=bearer(login(client, "carol", "carol123")))
    assert "audit_events" in inspect(engine).get_table_names()
    with SessionLocal() as session:
        rows = session.execute(text("SELECT actor_id, action, claim_id FROM audit_events ORDER BY id")).all()
    assert (1, "claim.approved", 1) in rows
    assert (3, "claim.paid", 2) in rows


# F10 · A08 Software or Data Integrity Failures (attack 9): an import must never run code
class _WriteFile:
    """A pickle that, if unpickled, creates a file: proof that code ran."""

    def __init__(self, path: str):
        self.path = path

    def __reduce__(self):
        return (open, (self.path, "w"))


def test_f10_import_does_not_run_code_from_uploaded_data(client, tmp_path):
    marker = tmp_path / "code-ran"
    payload = base64.b64encode(pickle.dumps(_WriteFile(str(marker)))).decode()
    token = login(client, "carol", "carol123")
    client.post("/claims/import", json={"data": payload}, headers=bearer(token))
    assert not marker.exists()


# F11 · A03 Software Supply Chain Failures (attack 10): no unused vulnerable library
def test_f11_requests_231_is_not_a_dependency():
    requirements = (APP_DIR / "requirements.txt").read_text()
    assert "requests==2.31.0" not in requirements

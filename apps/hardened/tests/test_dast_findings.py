"""Chapter 8: what OWASP ZAP found in the hardened app, turned into tests.

Each test replays an input ZAP sent that made the hardened app answer 500 (evidence
08-02). The fix must turn every one into a clear 4xx, and every response must carry
X-Content-Type-Options: nosniff. Same pattern as test_attacks.py (Chapter 5).
"""

from tests.conftest import login


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_nul_byte_in_login_is_rejected_not_a_server_error(client):
    response = client.post("/auth/login", json={"username": "alice\x00", "password": "alice123"})
    assert response.status_code == 422


def test_nul_byte_in_claim_description_is_rejected(client):
    token = login(client, "alice", "alice123")
    response = client.post("/claims", json={"amount": "10.00", "description": "taxi\x00"}, headers=bearer(token))
    assert response.status_code == 422


def test_nul_byte_in_status_filter_is_rejected(client):
    token = login(client, "alice", "alice123")
    response = client.get("/claims", params={"status": "\x00"}, headers=bearer(token))
    assert response.status_code == 422


def test_claim_number_beyond_database_range_is_rejected(client):
    token = login(client, "alice", "alice123")
    for path in ("/claims/2955711653789107292", "/claims/99999999999999999999"):
        assert client.get(path, headers=bearer(token)).status_code == 422
    assert client.post("/claims/2955711653789107292/approve", headers=bearer(token)).status_code == 422


def test_every_response_says_nosniff(client):
    token = login(client, "alice", "alice123")
    for response in (client.get("/health"), client.get("/claims", headers=bearer(token)), client.get("/claims/1", headers=bearer(token))):
        assert response.headers.get("x-content-type-options") == "nosniff"


def test_status_filter_accepts_only_real_statuses(client):
    """Allow-list: real statuses work; anything else, short or long, gets the same 422.
    (The first fix answered 200 for "claims" and 422 for a long value; ZAP read that
    difference as a Path Traversal.)"""
    token = login(client, "alice", "alice123")
    assert client.get("/claims", params={"status": "submitted"}, headers=bearer(token)).status_code == 200
    for value in ("claims", "x" * 40, "../../etc/passwd"):
        assert client.get("/claims", params={"status": value}, headers=bearer(token)).status_code == 422

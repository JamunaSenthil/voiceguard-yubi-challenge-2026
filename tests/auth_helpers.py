from __future__ import annotations

import secrets

from fastapi.testclient import TestClient


TEST_USER_PASSWORDS = {
    username: secrets.token_urlsafe(32)
    for username in ("admin", "reviewer", "auditor")
}


def auth_header(client: TestClient, username: str) -> dict[str, str]:
    password = TEST_USER_PASSWORDS[username]
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

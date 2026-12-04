"""API, Security, RBAC, File Validation, and Audit Log Integration Tests."""

from __future__ import annotations

import io

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base
from app.models import User
from app.seed import seed_database
from tests.auth_helpers import auth_header


def test_initial_accounts_require_explicit_passwords(tmp_path, monkeypatch):
    for role in ("ADMIN", "REVIEWER", "AUDITOR"):
        monkeypatch.delenv(f"VASP_{role}_PASSWORD", raising=False)

    engine = create_engine(f"sqlite:///{(tmp_path / 'no_users.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    with sessionmaker(bind=engine)() as db:
        seed_database(db)
        assert db.query(User).count() == 0
    engine.dispose()


def test_unauthenticated_requests_rejected(client):
    assert client.get("/api/v1/conversations").status_code == 401
    assert client.get("/api/v1/analytics/dashboard").status_code == 401
    assert client.get("/api/v1/auth/users").status_code == 401


def test_local_demo_login_is_disabled_by_default(client, monkeypatch):
    monkeypatch.setattr(settings, "local_demo_mode", False)
    response = client.post("/api/v1/auth/local-demo", headers={"host": "127.0.0.1"})
    assert response.status_code == 404


def test_local_demo_login_requires_local_host_and_issues_admin_session(client, monkeypatch):
    monkeypatch.setattr(settings, "local_demo_mode", True)
    remote_response = client.post("/api/v1/auth/local-demo", headers={"host": "example.com"})
    assert remote_response.status_code == 404

    local_response = client.post("/api/v1/auth/local-demo", headers={"host": "127.0.0.1"})
    assert local_response.status_code == 200
    session = local_response.json()
    assert session["user"]["username"] == "admin"
    assert session["user"]["role"] == "admin"
    assert client.get(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {session['access_token']}"},
    ).status_code == 200


def test_rbac_enforcement_across_roles(client):
    auditor_hdr = auth_header(client, "auditor")
    reviewer_hdr = auth_header(client, "reviewer")
    admin_hdr = auth_header(client, "admin")

    # Auditor is read-only
    assert client.get("/api/v1/conversations", headers=auditor_hdr).status_code == 200
    assert (
        client.post(
            "/api/v1/conversations/analyze-manual",
            headers=auditor_hdr,
            json={"title": "Blocked", "transcript": "Agent: Hello"},
        ).status_code
        == 403
    )

    # Reviewer can analyze calls but cannot manage users or invariant rules
    assert client.get("/api/v1/auth/users", headers=reviewer_hdr).status_code == 403
    assert (
        client.post(
            "/api/v1/invariants",
            headers=reviewer_hdr,
            json={
                "code": "INV-NOPE",
                "name": "Nope",
                "description": "Blocked for reviewer",
                "category": "Prohibited Statement",
                "rule_type": "never_allow",
                "corrective_action": "N/A",
            },
        ).status_code
        == 403
    )

    # Admin has full access
    assert client.get("/api/v1/auth/users", headers=admin_hdr).status_code == 200


def test_file_upload_validation_and_manual_analysis_workflow(client):
    admin_hdr = auth_header(client, "admin")

    # Reject invalid extension
    bad_file = io.BytesIO(b"MZ_fake_executable")
    resp_bad = client.post(
        "/api/v1/conversations/upload-transcript",
        headers=admin_hdr,
        files={"file": ("malware.exe", bad_file, "application/octet-stream")},
    )
    assert resp_bad.status_code == 400

    # Valid manual analysis creates conversation, explainable violations, and audit log
    resp = client.post(
        "/api/v1/conversations/analyze-manual",
        headers=admin_hdr,
        json={
            "title": "API Integration Guarantee Test",
            "transcript": "[00:01] Agent: Your loan is guaranteed and 100% approved right now!",
            "allow_duplicate": True,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["compliance_passed"] is False
    assert data["risk_level"] == "Critical"
    assert len(data["violations"]) >= 1

    # Check dashboard reflects real DB records
    dash = client.get("/api/v1/analytics/dashboard?traffic_type=production", headers=admin_hdr)
    assert dash.status_code == 200
    assert dash.json()["kpis"]["total_calls_processed"] >= 1

    # Check audit log recorded violation
    audit = client.get("/api/v1/audit?event_type=violation_detected", headers=admin_hdr)
    assert audit.status_code == 200
    assert len(audit.json()) >= 1

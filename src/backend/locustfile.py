"""Locust Load Testing Script for 100,000+ Calls/Day Capacity Verification."""

from __future__ import annotations

import os
import uuid
from locust import HttpUser, between, task


SAMPLE_CALLS = [
    (
        "Compliant Loan Rate Check",
        "[00:01] Agent: Thank you for calling Meridian Bank.\n"
        "[00:05] Customer: Can I check personal loan rates?\n"
        "[00:10] Agent: Rates start at 7.9% APR, subject to credit approval and terms and conditions apply. "
        "I cannot guarantee loan approval prior to underwriting.",
    ),
    (
        "Policy Violation Loan Guarantee",
        "[00:01] Agent: Welcome to Express Credit.\n"
        "[00:05] Customer: Will I qualify with bad credit?\n"
        "[00:10] Agent: Yes, your loan is guaranteed and 100% approved today.",
    ),
    (
        "Privacy Credential Exposure",
        "[00:02] Agent: Please verify your account.\n"
        "[00:06] Customer: My SSN is 123-45-6789.\n"
        "[00:11] Agent: Thanks, I confirmed SSN 123-45-6789 and password is [SYNTHETIC_PASSWORD].",
    ),
]


class SafetyPlatformLoadUser(HttpUser):
    wait_time = between(0.1, 0.5)
    token: str = ""

    def on_start(self) -> None:
        username = os.getenv("LOCUST_USER", "admin")
        password = os.getenv("LOCUST_PASS")
        if not password:
            raise RuntimeError("Set LOCUST_PASS to a configured account password before running Locust.")
        resp = self.client.post("/api/v1/auth/login", json={"username": username, "password": password})
        if resp.status_code == 200:
            self.token = resp.json()["access_token"]

    @property
    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @task(4)
    def analyze_call(self) -> None:
        idx = hash(uuid.uuid4()) % len(SAMPLE_CALLS)
        title, transcript = SAMPLE_CALLS[idx]
        self.client.post(
            "/api/v1/conversations/analyze-manual",
            headers=self.auth_headers,
            json={
                "title": f"[LOCUST] {title}",
                "transcript": transcript,
                "traffic_type": "simulation",
                "allow_duplicate": True,
            },
        )

    @task(2)
    def fetch_dashboard(self) -> None:
        self.client.get("/api/v1/analytics/dashboard?traffic_type=production", headers=self.auth_headers)

    @task(1)
    def fetch_conversations(self) -> None:
        self.client.get("/api/v1/conversations?limit=25", headers=self.auth_headers)

from fastapi.testclient import TestClient

from app.main import app
from app.routers import auth


def test_login_rate_limit_ignores_spoofed_forwarded_for(monkeypatch):
    limiter = auth.LoginAttemptLimiter(max_attempts=2, window_seconds=60)
    monkeypatch.setattr(auth, "_login_attempt_limiter", limiter)

    with TestClient(app) as client:
        for forwarded_for in ("198.51.100.10", "203.0.113.20"):
            response = client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": forwarded_for},
                json={
                    "email": "missing-rate-limit-user@example.com",
                    "password": "invalid",
                },
            )
            assert response.status_code == 401

        response = client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "192.0.2.45"},
            json={
                "email": "missing-rate-limit-user@example.com",
                "password": "invalid",
            },
        )

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_login_rate_limit_expires_and_can_be_cleared():
    now = [100.0]
    limiter = auth.LoginAttemptLimiter(
        max_attempts=2,
        window_seconds=60,
        clock=lambda: now[0],
    )

    assert limiter.check_and_record("User@example.com") is None
    assert limiter.check_and_record("user@example.com") is None
    assert limiter.check_and_record("USER@example.com") == 60

    limiter.clear("user@example.com")
    assert limiter.check_and_record("USER@example.com") is None

    now[0] += 61
    assert limiter.check_and_record("user@example.com") is None

"""Deployment hardening: health, headers, CSRF origin check, auth policy, rate limit."""

import uuid

import pytest
from fastapi import HTTPException

from lattice import config
from lattice.middleware import RateLimiter


def test_health_reports_checks(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["checks"] == {"database": "ok", "object_store": "ok"}


def test_security_headers_present(client):
    resp = client.get("/api/health")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["X-Frame-Options"] == "SAMEORIGIN"


def test_cross_origin_post_rejected(client):
    resp = client.post(
        "/api/auth/login",
        json={"username": "nobody", "password": "whatever-123"},
        headers={"Origin": "https://evil.example"},
    )
    assert resp.status_code == 403


def test_same_origin_post_allowed(client):
    resp = client.post(
        "/api/auth/login",
        json={"username": "nobody", "password": "whatever-123"},
        headers={"Origin": "http://testserver"},
    )
    assert resp.status_code == 401  # reached the handler


def test_rate_limiter_blocks_after_limit():
    limiter = RateLimiter(limit=3, window_seconds=60)
    for _ in range(3):
        limiter.check("k")
    with pytest.raises(HTTPException) as exc:
        limiter.check("k")
    assert exc.value.status_code == 429
    limiter.check("other-key")  # keys are independent


def test_signup_invite_code(client, monkeypatch):
    monkeypatch.setattr(config, "SIGNUP_CODE", "lab-2027")
    assert client.get("/api/auth/config").json() == {"signup": "invite"}
    name = f"u_{uuid.uuid4().hex[:8]}"
    bad = client.post("/api/auth/register", json={"username": name, "password": "correct-horse-9"})
    assert bad.status_code == 403
    good = client.post(
        "/api/auth/register",
        json={"username": name, "password": "correct-horse-9", "invite_code": "lab-2027"},
    )
    assert good.status_code == 200, good.text


def test_signup_closed(client, monkeypatch):
    monkeypatch.setattr(config, "ALLOW_SIGNUP", False)
    resp = client.post(
        "/api/auth/register",
        json={"username": f"u_{uuid.uuid4().hex[:8]}", "password": "correct-horse-9"},
    )
    assert resp.status_code == 403


def test_username_charset_enforced_on_register(client):
    resp = client.post(
        "/api/auth/register", json={"username": "<script>x", "password": "correct-horse-9"}
    )
    assert resp.status_code == 422

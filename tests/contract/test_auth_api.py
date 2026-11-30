from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.auth_audit_log import AuthAuditLog
from src.models.auth_session import UserAuthSession


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def test_api_login_uniform_error_for_bad_password_unknown_and_locked(
    client: TestClient, db_session: Session, seed_test_users
):
    """SC-001: Bad password, non-existent username, and LOCKED account return identical 400 error."""
    res_bad = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "wrong"})
    res_unknown = client.post("/api/v1/auth/login", json={"username": "no_such_user", "password": "password123"})
    res_locked = client.post("/api/v1/auth/login", json={"username": "inactive_test", "password": "password123"})

    for r in (res_bad, res_unknown, res_locked):
        assert r.status_code == 400
        assert r.json()["success"] is False

    assert res_bad.json()["error"] == res_unknown.json()["error"] == res_locked.json()["error"]


def test_api_login_5_failed_attempts_triggers_429_lockout(
    client: TestClient, db_session: Session, seed_test_users
):
    """SC-002 / POL-ADM-001: 5 consecutive failures lock out the 6th attempt with HTTP 429 + Retry-After."""
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "wrong"})
        assert r.status_code == 400

    # Even right password must return 429 during the 15-minute lockout
    blocked = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "password123"})
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    body = blocked.json()
    assert body["success"] is False
    assert "15 phút" in body["error"]
    assert body["meta"]["retry_after_seconds"] > 0


def test_api_session_30min_idle_timeout_and_sliding_extension(
    client: TestClient, db_session: Session, seed_test_users
):
    """SC-003 / NFR-02: Activity inside 30m extends deadline; >30m idle revokes server session -> 401."""
    login_res = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "password123"})
    assert login_res.status_code == 200

    sess = db_session.query(UserAuthSession).order_by(UserAuthSession.id.desc()).first()
    assert sess is not None

    # Simulate 15 minutes of inactivity (still within 30 min window)
    now = _utcnow_naive()
    sess.last_activity_at = now - timedelta(minutes=15)
    sess.expires_at = now + timedelta(minutes=15)
    db_session.commit()

    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    db_session.refresh(sess)
    assert sess.revoked_at is None
    assert sess.expires_at > now + timedelta(minutes=25)

    # Simulate >30 minutes of inactivity (31 minutes)
    sess.last_activity_at = now - timedelta(minutes=31)
    sess.expires_at = now - timedelta(minutes=1)
    db_session.commit()

    expired_res = client.get("/api/v1/auth/me")
    assert expired_res.status_code == 401
    db_session.refresh(sess)
    assert sess.revoked_at is not None
    assert sess.revocation_reason == "IDLE_TIMEOUT"


def test_api_logout_revokes_server_session_and_rejects_cookie_replay(
    client: TestClient, db_session: Session, seed_test_users
):
    """SC-003 / NFR-02: Replaying pre-logout cookie after POST /logout fails immediately with 401."""
    login_res = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "password123"})
    assert login_res.status_code == 200

    saved_cookie = client.cookies.get("freight_session")
    assert saved_cookie

    assert client.get("/api/v1/auth/me").status_code == 200

    logout_res = client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    assert "no-store" in logout_res.headers.get("cache-control", "")

    # Replay pre-logout cookie manually
    client.cookies.set("freight_session", saved_cookie)
    replay_res = client.get("/api/v1/auth/me")
    assert replay_res.status_code == 401


def test_no_public_self_registration_endpoints_exist(client: TestClient):
    """FR-007: Public registration routes/endpoints MUST remain forbidden/non-existent."""
    for path in ("/register", "/signup", "/api/v1/auth/register", "/api/v1/auth/signup"):
        assert client.get(path).status_code in (404, 405)
        assert client.post(path, json={"username": "hacker", "password": "secret"}).status_code in (404, 405)


def test_auth_audit_logs_never_persist_passwords_or_raw_tokens(
    client: TestClient, db_session: Session, seed_test_users
):
    """NFR-08 / SC-005: AuthAuditLog records events without plaintext password, hash, or raw token."""
    res_fail = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "UniqueWrongSecret99!"})
    assert res_fail.status_code == 400

    res_ok = client.post("/api/v1/auth/login", json={"username": "dsp_test", "password": "password123"})
    assert res_ok.status_code == 200
    cookie_val = client.cookies.get("freight_session") or ""
    assert client.post("/api/v1/auth/logout").status_code == 200

    logs = db_session.query(AuthAuditLog).all()
    assert len(logs) >= 3
    for row in logs:
        combined = f"{row.username_input} {row.event_type} {row.detail or ''}"
        assert "UniqueWrongSecret99!" not in combined
        assert "password123" not in combined
        assert "$2b$" not in combined
        if cookie_val:
            assert cookie_val not in combined



import logging
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.auth_session import UserAuthSession


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def test_neg22_immediate_lock_role_change_and_password_reset_revocation(
    client: TestClient, db_session: Session, seed_test_users
):
    """
    NEG-22 / SC-004:
    1. Role downgrade (DSP -> SAL) takes effect on the very next request (<1 req delay) -> 403.
    2. Central session_version increment (e.g. password reset) invalidates active session -> 401 / 303.
    3. Account lock (is_active=False) revokes session immediately -> 401 / 303.
    """
    dsp = seed_test_users["dsp"]
    login_res = client.post("/login", data={"username": "dsp_test", "password": "password123"}, follow_redirects=False)
    assert login_res.status_code == 303

    # DSP can access DSP-only truck creation page
    assert client.get("/admin/trucks/create").status_code == 200

    # (a) Downgrade role from DSP to SAL immediately in DB
    dsp.role = "SAL"
    db_session.commit()

    web_403 = client.get("/admin/trucks/create")
    assert web_403.status_code == 403
    assert "403" in web_403.text
    assert "SAL" in web_403.text

    api_403 = client.post(
        "/api/v1/trucks",
        json={"plate_number": "29C-888.77", "truck_type": "Xe 5T", "capacity_kg": 5000},
    )
    assert api_403.status_code == 403

    # (b) Simulate password reset bumping session_version
    dsp.session_version += 1
    db_session.commit()

    web_revoked = client.get("/dashboard", follow_redirects=False)
    assert web_revoked.status_code == 303
    assert "/login" in web_revoked.headers["location"]

    # (c) Fresh FIN session, then lock account (is_active=False)
    fin = seed_test_users["fin"]
    fin_login = client.post("/login", data={"username": "fin_test", "password": "password123"}, follow_redirects=False)
    assert fin_login.status_code == 303
    assert client.get("/api/v1/auth/me").status_code == 200

    fin.is_active = False
    db_session.commit()

    locked_api = client.get("/api/v1/auth/me")
    assert locked_api.status_code == 401
    locked_web = client.get("/dashboard", follow_redirects=False)
    assert locked_web.status_code == 303
    assert "/login" in locked_web.headers["location"]


def test_web_30min_idle_expiry_redirects_to_login_with_expired_flag(
    client: TestClient, db_session: Session, seed_test_users
):
    """SC-003 / US2 AS1: Idle > 30 minutes redirects web user to /login?expired=true and displays notice."""
    res = client.post("/login", data={"username": "sal_test", "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303

    sess = db_session.query(UserAuthSession).order_by(UserAuthSession.id.desc()).first()
    sess.last_activity_at = _utcnow_naive() - timedelta(minutes=35)
    sess.expires_at = _utcnow_naive() - timedelta(minutes=5)
    db_session.commit()

    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code == 303
    assert "/login" in dash.headers["location"]
    assert "expired=true" in dash.headers["location"]

    login_expired = client.get("/login?expired=true")
    assert login_expired.status_code == 200
    assert "hết hạn" in login_expired.text.lower()


def test_web_logout_replay_cookie_rejected_and_no_cache_headers(
    client: TestClient, db_session: Session, seed_test_users
):
    """NFR-02: Web logout revokes server session (rejecting replayed cookie) and internal pages emit no-store headers."""
    login_res = client.post("/login", data={"username": "whs_test", "password": "password123"}, follow_redirects=False)
    assert login_res.status_code == 303
    saved_cookie = client.cookies.get("freight_session")
    assert saved_cookie

    for path in ("/dashboard", "/warehouse-lots"):
        r = client.get(path)
        assert r.status_code == 200
        assert "no-store" in r.headers.get("cache-control", "")

    logout_res = client.get("/logout", follow_redirects=False)
    assert logout_res.status_code == 303
    assert "no-store" in logout_res.headers.get("cache-control", "")

    # Replay saved cookie -> blocked immediately
    client.cookies.set("freight_session", saved_cookie)
    replay_dash = client.get("/dashboard", follow_redirects=False)
    assert replay_dash.status_code == 303
    assert "/login" in replay_dash.headers["location"]


def test_production_login_hides_default_passwords_and_supports_demo_toggle(
    client: TestClient, monkeypatch
):
    """FR-008 / SC-005: Default SHOW_DEMO_CREDENTIALS=False exposes zero default passwords on /login."""
    assert settings.SHOW_DEMO_CREDENTIALS is False
    prod_html = client.get("/login").text
    assert "password123" not in prod_html
    assert "Mặc định:" not in prod_html
    assert "selectRole(" not in prod_html
    assert "/register" not in prod_html

    # Optional explicit demo toggle works in local/dev when explicitly enabled
    monkeypatch.setattr(settings, "SHOW_DEMO_CREDENTIALS", True)
    dev_html = client.get("/login").text
    assert "selectRole(" in dev_html


def test_open_redirect_blocked_and_xss_escaped_and_logs_clean(
    client: TestClient, db_session: Session, seed_test_users, caplog
):
    """FR-009 / NFR-08 / NFR-12: Blocks external redirects, neutralizes XSS, and logs zero secrets."""
    # External redirect query sanitized on GET /login
    get_ext = client.get("/login?next=https://evil.example/phish")
    assert get_ext.status_code == 200
    assert "https://evil.example" not in get_ext.text

    with caplog.at_level(logging.INFO):
        # XSS script payload rejected as bad credentials and safely escaped
        xss_res = client.post(
            "/login",
            data={"username": "<script>alert(1)</script>", "password": "SecretPassword!777", "next_url": "//evil.example"},
            follow_redirects=False,
        )
        assert xss_res.status_code == 400
        assert "<script>alert(1)</script>" not in xss_res.text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in xss_res.text

        # Open redirect attempts on valid login default safely to /dashboard (not //evil or https://evil)
        for bad_next in ("//evil.example/steal", "https://evil.example", "/\\evil.example"):
            ok_res = client.post(
                "/login",
                data={"username": "dsp_test", "password": "password123", "next_url": bad_next},
                follow_redirects=False,
            )
            assert ok_res.status_code == 303
            assert ok_res.headers["location"] == "/dashboard"

        client.get("/logout", follow_redirects=False)

    # Verify Python logs never contain submitted plaintext password or bcrypt hash prefix
    log_blob = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "SecretPassword!777" not in log_blob
    assert "password123" not in log_blob
    assert "$2b$" not in log_blob


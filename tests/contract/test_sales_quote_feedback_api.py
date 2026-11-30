from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.quote import Quote
from src.services.customer_service import CustomerService
from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def test_quote_versioning_feedback_api_br04_nfr07_and_rbac(
    client: TestClient, db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_svc = CustomerService(db_session)
    cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Chị Mai",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng điện tử",
            "estimated_weight_kg": 900,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.transition_status(
        req.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=req.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    _login(client, "sal_test")
    valid_date = (date.today() + timedelta(days=5)).isoformat()
    v1_draft = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req.request_code,
            "scope_summary": "API SAL-05 v1",
            "expected_schedule_summary": "Ngày mai",
            "valid_until": valid_date,
            "conditions": "Chưa VAT",
            "lines": [{"description": "Cước v1", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 2000000}],
        },
    ).json()["data"]
    v1_code = v1_draft["quote_code"]

    # Direct API call to ACCEPTED on DRAFT rejected (BR-04)
    assert (
        client.post(
            f"/api/v1/sales/quotes/{v1_code}/feedback",
            data={"outcome": "ACCEPTED", "contact_channel": "EMAIL", "version": str(v1_draft["version"]), "feedback_content": "Accept draft"},
        ).status_code
        == 400
    )

    # Issue v1 -> revise v2 -> issue v2 (v1 SUPERSEDED)
    v1 = client.post(f"/api/v1/sales/quotes/{v1_code}/issue", json={"version": v1_draft["version"]}).json()["data"]
    v2_draft_res = client.post(f"/api/v1/sales/quotes/{v1_code}/revise")
    assert v2_draft_res.status_code == 201
    v2_draft = v2_draft_res.json()["data"]
    assert v2_draft["parent_quote_code"] == v1_code

    v2 = client.post(f"/api/v1/sales/quotes/{v2_draft['quote_code']}/issue", json={"version": v2_draft["version"]}).json()["data"]
    v2_code = v2["quote_code"]

    # Direct API call to ACCEPTED on SUPERSEDED v1 rejected (BR-04)
    assert (
        client.post(
            f"/api/v1/sales/quotes/{v1_code}/feedback",
            data={"outcome": "ACCEPTED", "contact_channel": "PHONE", "version": "2", "feedback_content": "Accept old v1"},
        ).status_code
        == 400
    )

    # Upload spoofed PDF returns 400 (NFR-07)
    bad_file = client.post(
        f"/api/v1/sales/quotes/{v2_code}/feedback",
        data={"outcome": "ACCEPTED", "contact_channel": "EMAIL", "version": str(v2["version"]), "feedback_content": "Fake PDF"},
        files={"evidence_file": ("bad.pdf", b"<html>fake</html>", "application/pdf")},
    )
    assert bad_file.status_code == 400

    # Stale version returns 409
    assert (
        client.post(
            f"/api/v1/sales/quotes/{v2_code}/feedback",
            data={"outcome": "ACCEPTED", "contact_channel": "EMAIL", "version": str(v2["version"] + 5), "feedback_content": "Stale"},
        ).status_code
        == 409
    )

    # Valid feedback ACCEPTED with real PNG bytes
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake_png_body"
    ok_fb = client.post(
        f"/api/v1/sales/quotes/{v2_code}/feedback",
        data={"outcome": "ACCEPTED", "contact_channel": "EMAIL", "version": str(v2["version"]), "feedback_content": "Chốt qua email"},
        files={"evidence_file": ("../../../bang_chung_ok.png", png_bytes, "image/png")},
    )
    assert ok_fb.status_code == 200
    assert ok_fb.json()["data"]["status"] == "ACCEPTED"
    assert ok_fb.json()["data"]["feedback"]["evidence_original_name"] == "bang_chung_ok.png"

    # Cannot revise or accept again after ACCEPTED
    assert client.post(f"/api/v1/sales/quotes/{v2_code}/revise").status_code == 400

    # Download evidence with X-Content-Type-Options: nosniff
    dl = client.get(f"/api/v1/sales/quotes/{v2_code}/feedback/evidence")
    assert dl.status_code == 200
    assert dl.headers.get("x-content-type-options") == "nosniff"
    assert dl.content == png_bytes

    # RBAC checks: unauthenticated -> 401; DSP/ADM -> 403; MGR -> read/download 200, writes 403
    client.cookies.clear()
    assert client.get(f"/api/v1/sales/quotes/{v2_code}/feedback/evidence").status_code == 401

    for role_user in ("dsp_test", "adm_test"):
        client.cookies.clear()
        _login(client, role_user)
        assert client.get(f"/api/v1/sales/quotes/{v2_code}/feedback/evidence").status_code == 403
        assert client.post(f"/api/v1/sales/quotes/{v2_code}/revise").status_code == 403

    client.cookies.clear()
    _login(client, "mgr_test")
    assert client.get(f"/api/v1/sales/quotes/{v2_code}/feedback/evidence").status_code == 200
    assert client.post(f"/api/v1/sales/quotes/{v2_code}/revise").status_code == 403
    assert (
        client.post(
            f"/api/v1/sales/quotes/{v2_code}/feedback",
            data={"outcome": "REJECTED", "contact_channel": "PHONE", "version": "1", "feedback_content": "MGR blocked"},
        ).status_code
        == 403
    )

    # Also test direct API rejection of expired SENT quote
    _login(client, "sal_test")
    req2 = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Anh Long",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "pickup_location": "A",
            "dropoff_location": "B",
            "cargo_description": "Hàng thử",
            "estimated_weight_kg": 500,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    intake.transition_status(req2.request_code, target_status="CLARIFYING", reason=None, version=req2.version, actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")
    qd = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req2.request_code,
            "scope_summary": "Test expired API",
            "expected_schedule_summary": "Mai",
            "valid_until": valid_date,
            "conditions": "Điều kiện chuẩn",
            "lines": [{"description": "Cước", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 1000000}],
        },
    ).json()["data"]
    qs = client.post(f"/api/v1/sales/quotes/{qd['quote_code']}/issue", json={"version": qd["version"]}).json()["data"]
    row = db_session.query(Quote).filter(Quote.quote_code == qs["quote_code"]).first()
    row.valid_until = date.today() - timedelta(days=1)
    db_session.commit()
    db_session.expire_all()
    assert (
        client.post(
            f"/api/v1/sales/quotes/{qs['quote_code']}/feedback",
            data={"outcome": "ACCEPTED", "contact_channel": "PHONE", "version": str(qs["version"]), "feedback_content": "Accept expired"},
        ).status_code
        == 400
    )

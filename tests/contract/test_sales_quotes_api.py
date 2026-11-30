from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.services.customer_service import CustomerService
from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def test_quotes_api_rbac_crud_issue_conflict_and_pdf(client: TestClient, db_session: Session, seed_test_users):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_svc = CustomerService(db_session)
    cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Anh Bình",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "pickup_location": "Quận 1, TP.HCM",
            "dropoff_location": "Bình Dương",
            "cargo_description": "Hàng tiêu dùng",
            "estimated_weight_kg": 1000,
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

    # Unauthenticated -> 401
    assert client.get("/api/v1/sales/quotes").status_code == 401

    # DSP & ADM blocked -> 403
    for role_user in ("dsp_test", "adm_test"):
        client.cookies.clear()
        _login(client, role_user)
        assert client.get("/api/v1/sales/quotes").status_code == 403
        assert client.post("/api/v1/sales/quotes", json={}).status_code == 403

    # SAL creates DRAFT
    client.cookies.clear()
    _login(client, "sal_test")
    valid_date = (date.today() + timedelta(days=5)).isoformat()
    create_res = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req.request_code,
            "scope_summary": "Vận tải HCM - Bình Dương",
            "expected_schedule_summary": "Ngày mai 08:00",
            "valid_until": valid_date,
            "conditions": "Chưa gồm VAT",
            "lines": [
                {"description": "Cước xe 3.5 tấn", "unit": "Chuyến", "quantity": "1.5", "unit_price_vnd": 1000001}
            ],
        },
    )
    assert create_res.status_code == 201
    detail = create_res.json()["data"]
    qcode = detail["quote_code"]
    assert detail["total_amount_vnd"] == 1500002

    # Stale version PUT -> 409
    stale_put = client.put(
        f"/api/v1/sales/quotes/{qcode}",
        json={
            "version": detail["version"] + 5,
            "scope_summary": "Sửa",
            "expected_schedule_summary": "Mai",
            "valid_until": valid_date,
            "conditions": "Chưa VAT",
            "lines": [{"description": "Cước", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 2000000}],
        },
    )
    assert stale_put.status_code == 409

    # Valid PUT -> 200
    ok_put = client.put(
        f"/api/v1/sales/quotes/{qcode}",
        json={
            "version": detail["version"],
            "scope_summary": "Vận tải HCM - Bình Dương (cập nhật)",
            "expected_schedule_summary": "Ngày mai 08:00",
            "valid_until": valid_date,
            "conditions": "Chưa gồm VAT, thanh toán 15 ngày",
            "lines": [{"description": "Cước trọn gói", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 2200000}],
        },
    )
    assert ok_put.status_code == 200
    detail = ok_put.json()["data"]
    assert detail["total_amount_vnd"] == 2200000

    # Issue DRAFT -> SENT
    issue_res = client.post(
        f"/api/v1/sales/quotes/{qcode}/issue",
        json={"version": detail["version"]},
    )
    assert issue_res.status_code == 200
    assert issue_res.json()["data"]["status"] == "SENT"

    # Editing SENT quote rejected with 400
    edit_after_issue = client.put(
        f"/api/v1/sales/quotes/{qcode}",
        json={
            "version": issue_res.json()["data"]["version"],
            "scope_summary": "Cố sửa",
            "expected_schedule_summary": "Mai",
            "valid_until": valid_date,
            "conditions": "ĐK",
            "lines": [{"description": "X", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 1000}],
        },
    )
    assert edit_after_issue.status_code == 400

    # PDF endpoint -> 200 application/pdf
    pdf_res = client.get(f"/api/v1/sales/quotes/{qcode}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content.startswith(b"%PDF")

    # MGR read-only: GET & PDF allowed, writes blocked 403
    client.cookies.clear()
    _login(client, "mgr_test")
    assert client.get("/api/v1/sales/quotes").status_code == 200
    assert client.get(f"/api/v1/sales/quotes/{qcode}").status_code == 200
    assert client.get(f"/api/v1/sales/quotes/{qcode}/pdf").status_code == 200
    assert client.post("/api/v1/sales/quotes", json={}).status_code == 403
    assert client.put(f"/api/v1/sales/quotes/{qcode}", json={}).status_code == 403
    assert client.post(f"/api/v1/sales/quotes/{qcode}/issue", json={"version": 1}).status_code == 403

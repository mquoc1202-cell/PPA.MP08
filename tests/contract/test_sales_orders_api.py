from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.services.customer_service import CustomerService
from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 48


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def test_confirm_quote_order_api_contract_for_sent_and_accepted(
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
            "contact_name": "Anh Bảo",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Cần Thơ",
            "cargo_description": "Hàng tiêu dùng",
            "estimated_weight_kg": 1500,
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
    valid_until = (date.today() + timedelta(days=5)).isoformat()
    due_date = (date.today() + timedelta(days=10)).isoformat()
    draft_res = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req.request_code,
            "scope_summary": "Vận tải HCM - Cần Thơ",
            "expected_schedule_summary": "Sáng mai 08:00",
            "valid_until": valid_until,
            "conditions": "Thanh toán chuyển khoản",
            "lines": [{"description": "Cước nguyên chuyến", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 5500000}],
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()["data"]
    issued_res = client.post(f"/api/v1/sales/quotes/{draft['quote_code']}/issue", json={"version": draft["version"]})
    assert issued_res.status_code == 200
    issued = issued_res.json()["data"]
    assert issued["can_confirm_order"] is True

    confirm_res = client.post(
        f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(issued["version"]),
            "contact_channel": "EMAIL",
            "feedback_content": "Chấp thuận tạo đơn ngay",
            "shipper_name": "Kho HCM",
            "shipper_phone": "0901112223",
            "consignee_name": "Kho Cần Thơ",
            "consignee_phone": "0904445556",
        },
        files={"evidence_file": ("sign.png", PNG_BYTES, "image/png")},
    )
    assert confirm_res.status_code == 201
    body = confirm_res.json()
    assert body["success"] is True
    order = body["data"]
    assert order["order_code"].startswith("ORD-")
    assert order["status"] == "CONFIRMED"
    assert order["operational_status"] == "UNASSIGNED"
    assert order["locked_quote_code"] == issued["quote_code"]
    assert order["locked_amount_vnd"] == 5500000
    assert order["payment_due_date_iso"] == due_date

    # Quote detail now shows linked order_code and disables confirm button
    quote_after = client.get(f"/api/v1/sales/quotes/{issued['quote_code']}").json()["data"]
    assert quote_after["order_code"] == order["order_code"]
    assert quote_after["can_confirm_order"] is False

    # US2 BR-05 idempotent replay returns 200 with existing order
    replay_res = client.post(
        f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(issued["version"]),
            "contact_channel": "EMAIL",
            "feedback_content": "Chấp thuận tạo đơn ngay",
            "shipper_name": "Kho HCM",
            "shipper_phone": "0901112223",
            "consignee_name": "Kho Cần Thơ",
            "consignee_phone": "0904445556",
        },
    )
    assert replay_res.status_code == 200
    assert replay_res.json()["data"]["order_code"] == order["order_code"]
    assert replay_res.json()["data"]["idempotent_replay"] is True

    # US3 Read endpoints & RBAC (NFR-01)
    list_res = client.get(f"/api/v1/sales/orders?search={order['order_code']}")
    assert list_res.status_code == 200
    assert list_res.json()["meta"]["total_items"] == 1
    detail_res = client.get(f"/api/v1/sales/orders/{order['order_code']}")
    assert detail_res.status_code == 200
    assert client.get("/api/v1/sales/orders/ORD-DOES-NOT-EXIST").status_code == 404

    # MGR: allowed read (200), blocked create (403)
    _login(client, "mgr_test")
    assert client.get("/api/v1/sales/orders").status_code == 200
    assert client.get(f"/api/v1/sales/orders/{order['order_code']}").status_code == 200
    assert (
        client.post(
            f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
            data={"payment_due_date": due_date, "quote_version": str(issued["version"])},
        ).status_code
        == 403
    )

    # DSP & ADM blocked from confirm-order and commercial order API (403)
    for denied_user in ("dsp_test", "adm_test"):
        _login(client, denied_user)
        assert client.get("/api/v1/sales/orders").status_code == 403
        assert (
            client.post(
                f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
                data={"payment_due_date": due_date, "quote_version": str(issued["version"])},
            ).status_code
            == 403
        )

    # Unauthenticated returns 401
    client.get("/logout", follow_redirects=False)
    assert client.get("/api/v1/sales/orders").status_code == 401
    assert (
        client.post(
            f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
            data={"payment_due_date": due_date, "quote_version": str(issued["version"])},
        ).status_code
        == 401
    )


def test_confirm_quote_order_api_validation_400_and_conflict_409(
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
            "service_type": "RENTAL",
            "customer_name": cust[0].name,
            "contact_name": "Anh Long",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "desired_vehicle_type": "Xe tải 3.5 tấn",
            "expected_start_time": _future_iso(24),
            "expected_end_time": _future_iso(72),
            "rental_purpose": "Chở thiết bị",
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
    valid_until = (date.today() + timedelta(days=5)).isoformat()
    draft = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req.request_code,
            "scope_summary": "Thuê xe 3.5T",
            "expected_schedule_summary": "Trong 2 ngày",
            "valid_until": valid_until,
            "conditions": "Chưa VAT",
            "lines": [{"description": "Phí thuê xe", "unit": "Ngày", "quantity": "2", "unit_price_vnd": 1800000}],
        },
    ).json()["data"]
    # DRAFT quote cannot be confirmed -> 400
    assert (
        client.post(
            f"/api/v1/sales/quotes/{draft['quote_code']}/confirm-order",
            data={"payment_due_date": valid_until, "quote_version": str(draft["version"]), "feedback_content": "Accept"},
        ).status_code
        == 400
    )

    issued = client.post(f"/api/v1/sales/quotes/{draft['quote_code']}/issue", json={"version": draft["version"]}).json()["data"]
    # Stale version -> 409 Conflict
    assert (
        client.post(
            f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
            data={
                "payment_due_date": valid_until,
                "quote_version": str(issued["version"] + 5),
                "feedback_content": "Conflict",
            },
        ).status_code
        == 409
    )
    # Past due date -> 400 Bad Request
    past_due = (date.today() - timedelta(days=2)).isoformat()
    assert (
        client.post(
            f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
            data={
                "payment_due_date": past_due,
                "quote_version": str(issued["version"]),
                "feedback_content": "Past due date",
            },
        ).status_code
        == 400
    )

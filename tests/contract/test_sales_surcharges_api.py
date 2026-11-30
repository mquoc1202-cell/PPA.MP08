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


def test_surcharges_api_contract_rbac_double_review_and_evidence(
    client: TestClient, db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_list, _ = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")
    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust_list[0].name,
            "contact_name": "Anh Hùng",
            "phone": "0912345678",
            "customer_id": cust_list[0].id,
            "pickup_location": "Quận 7",
            "dropoff_location": "Biên Hòa",
            "cargo_description": "Hàng máy",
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
    draft = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req.request_code,
            "scope_summary": "API SAL-08",
            "expected_schedule_summary": "Ngày mai",
            "valid_until": valid_until,
            "conditions": "Chưa VAT",
            "lines": [{"description": "Cước gốc", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 3000000}],
        },
    ).json()["data"]
    issued = client.post(f"/api/v1/sales/quotes/{draft['quote_code']}/issue", json={"version": draft["version"]}).json()["data"]
    order = client.post(
        f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(issued["version"]),
            "feedback_content": "Chốt",
            "shipper_name": "Kho 7",
            "shipper_phone": "0901112223",
            "consignee_name": "Kho BH",
            "consignee_phone": "0904445556",
        },
    ).json()["data"]
    order_code = order["order_code"]

    # DSP proposes FREIGHT surcharge -> 201 PENDING
    _login(client, "dsp_test")
    create_res = client.post(
        f"/api/v1/sales/orders/{order_code}/surcharges",
        data={"reason": "Phí bốc xếp phát sinh tại cảng", "amount_vnd": "650000", "notes": "Kèm ảnh"},
        files={"evidence_file": ("receipt.png", PNG_BYTES, "image/png")},
    )
    assert create_res.status_code == 201
    sur = create_res.json()["data"]
    sur_code = sur["surcharge_code"]
    assert sur["status"] == "PENDING"
    assert sur["amount_vnd"] == 650000

    # Bad upload / 0 VND / FIN/WHS blocked
    assert (
        client.post(
            f"/api/v1/sales/orders/{order_code}/surcharges",
            data={"reason": "Tệp giả", "amount_vnd": "100000"},
            files={"evidence_file": ("fake.png", b"<script>alert(1)</script>", "image/png")},
        ).status_code
        == 400
    )
    _login(client, "whs_test")
    assert (
        client.post(
            f"/api/v1/sales/orders/{order_code}/surcharges",
            data={"reason": "WHS trên freight", "amount_vnd": "100000"},
            files={"evidence_file": ("r.png", PNG_BYTES, "image/png")},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/sales/surcharges/{sur_code}/evidence").status_code == 403

    _login(client, "fin_test")
    assert (
        client.post(
            f"/api/v1/sales/orders/{order_code}/surcharges",
            data={"reason": "FIN tạo", "amount_vnd": "100000"},
            files={"evidence_file": ("r.png", PNG_BYTES, "image/png")},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/sales/surcharges/{sur_code}/decision",
            json={"decision": "APPROVED", "version": sur["version"]},
        ).status_code
        == 403
    )

    # MGR approves -> 200, nosniff evidence download, BR-13 updates, replay blocked
    _login(client, "mgr_test")
    list_res = client.get(f"/api/v1/sales/surcharges?status=PENDING&order_code={order_code}")
    assert list_res.status_code == 200
    assert list_res.json()["meta"]["total_items"] == 1

    ev_res = client.get(f"/api/v1/sales/surcharges/{sur_code}/evidence")
    assert ev_res.status_code == 200
    assert ev_res.headers.get("x-content-type-options") == "nosniff"
    assert ev_res.content == PNG_BYTES

    dec_res = client.post(
        f"/api/v1/sales/surcharges/{sur_code}/decision",
        json={"decision": "APPROVED", "review_notes": "Đồng ý thu thêm", "version": sur["version"]},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["data"]["status"] == "APPROVED"

    # Re-decision fails cleanly (400/409) without double counting
    dup_res = client.post(
        f"/api/v1/sales/surcharges/{sur_code}/decision",
        json={"decision": "APPROVED", "review_notes": "Lần 2", "version": sur["version"]},
    )
    assert dup_res.status_code in (400, 409)

    order_after = client.get(f"/api/v1/sales/orders/{order_code}").json()["data"]
    assert order_after["financial"]["approved_surcharges_vnd"] == 650000
    assert order_after["financial"]["total_receivable_vnd"] == 3650000

    # Unauthenticated returns 401
    client.get("/logout", follow_redirects=False)
    assert client.get("/api/v1/sales/surcharges").status_code == 401
    assert client.post(f"/api/v1/sales/surcharges/{sur_code}/decision", json={"decision": "APPROVED", "version": 1}).status_code == 401

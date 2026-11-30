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


def test_order_tracking_api_contact_updates_conflict_and_forbidden_fields(
    client: TestClient, db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)
    cust_list, _ = CustomerService(db_session).list_customers(status="ACTIVE", search="CUS-DEMO-001")
    intake = ServiceRequestIntakeService(db_session)
    req = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust_list[0].name,
            "contact_name": "Anh Minh",
            "phone": "0912345678",
            "customer_id": cust_list[0].id,
            "pickup_location": "Quận 7",
            "dropoff_location": "Vũng Tàu",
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

    _login(client, "sal_test")
    valid_until = (date.today() + timedelta(days=5)).isoformat()
    due_date = (date.today() + timedelta(days=10)).isoformat()
    draft = client.post(
        "/api/v1/sales/quotes",
        json={
            "request_code": req.request_code,
            "scope_summary": "API SAL-07 test",
            "expected_schedule_summary": "Ngày mai",
            "valid_until": valid_until,
            "conditions": "Chưa VAT",
            "lines": [{"description": "Cước", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": 4500000}],
        },
    ).json()["data"]
    issued = client.post(f"/api/v1/sales/quotes/{draft['quote_code']}/issue", json={"version": draft["version"]}).json()["data"]
    order = client.post(
        f"/api/v1/sales/quotes/{issued['quote_code']}/confirm-order",
        data={
            "payment_due_date": due_date,
            "quote_version": str(issued["version"]),
            "feedback_content": "Đồng ý",
            "shipper_name": "Kho Q7",
            "shipper_phone": "0901112223",
            "consignee_name": "Kho VT",
            "consignee_phone": "0904445556",
        },
    ).json()["data"]
    order_code = order["order_code"]

    # US1: GET detail returns assignment, financial (BR-13) and milestones
    detail_res = client.get(f"/api/v1/sales/orders/{order_code}")
    assert detail_res.status_code == 200
    detail = detail_res.json()["data"]
    assert detail["financial"]["total_receivable_vnd"] == 4500000
    assert detail["financial"]["payment_status"] == "UNPAID"
    assert detail["assignment"]["operational_status"] == "UNASSIGNED"
    assert detail["can_update_contact_notes"] is True

    # US1: Filter list by payment_status=UNPAID
    unpaid_res = client.get("/api/v1/sales/orders?payment_status=UNPAID")
    assert unpaid_res.status_code == 200
    assert any(o["order_code"] == order_code for o in unpaid_res.json()["data"])

    # US3: Reject forbidden fields sent to PUT /contact-notes
    for forbidden_payload in [
        {"contact_notes": "Thử sửa giá", "version": detail["version"], "locked_amount_vnd": 1},
        {"contact_notes": "Thử đổi TT", "version": detail["version"], "status": "COMPLETED"},
        {"contact_notes": "Thử đổi vận hành", "version": detail["version"], "operational_status": "DELIVERED"},
        {"contact_notes": "Thử thu tiền", "version": detail["version"], "collected_amount_vnd": 4500000},
    ]:
        bad_res = client.put(f"/api/v1/sales/orders/{order_code}/contact-notes", json=forbidden_payload)
        assert bad_res.status_code == 400

    # US2: Valid update succeeds & increments version
    put_res = client.put(
        f"/api/v1/sales/orders/{order_code}/contact-notes",
        json={
            "contact_notes": "Khách nhắc giao trước 10h",
            "contact_channel": "PHONE",
            "entry_type": "CONTACT_NOTE",
            "version": detail["version"],
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()["data"]
    assert updated["contact_notes"] == "Khách nhắc giao trước 10h"
    assert updated["version"] == detail["version"] + 1
    assert len(updated["contact_history"]) == 1

    # US2: Concurrent stale version -> 409 Conflict
    conflict_res = client.put(
        f"/api/v1/sales/orders/{order_code}/contact-notes",
        json={"contact_notes": "Ghi đè âm thầm", "version": detail["version"]},
    )
    assert conflict_res.status_code == 409

    # US3 RBAC: MGR read-only (200 GET, 403 PUT), DSP/ADM blocked (403), anonymous (401)
    _login(client, "mgr_test")
    mgr_detail = client.get(f"/api/v1/sales/orders/{order_code}")
    assert mgr_detail.status_code == 200
    assert mgr_detail.json()["data"]["can_update_contact_notes"] is False
    assert (
        client.put(
            f"/api/v1/sales/orders/{order_code}/contact-notes",
            json={"contact_notes": "MGR thử sửa", "version": updated["version"]},
        ).status_code
        == 403
    )

    for denied in ("dsp_test", "adm_test"):
        _login(client, denied)
        assert (
            client.put(
                f"/api/v1/sales/orders/{order_code}/contact-notes",
                json={"contact_notes": "Trái quyền", "version": updated["version"]},
            ).status_code
            == 403
        )

    client.get("/logout", follow_redirects=False)
    assert (
        client.put(
            f"/api/v1/sales/orders/{order_code}/contact-notes",
            json={"contact_notes": "Anon", "version": updated["version"]},
        ).status_code
        == 401
    )

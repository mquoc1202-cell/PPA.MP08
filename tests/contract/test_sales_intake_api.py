from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_demo_customers, seed_public_contents
from src.schemas.customer import CustomerCreateRequest
from src.services.customer_service import CustomerService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _login(client: TestClient, username: str) -> None:
    res = client.post("/login", data={"username": username, "password": "password123"}, follow_redirects=False)
    assert res.status_code == 303


def test_intake_api_rbac_and_lifecycle_endpoints(client: TestClient, db_session: Session, seed_test_users):
    seed_public_contents(db_session)
    seed_demo_customers(db_session)

    # Unauthenticated -> 401
    assert client.get("/api/v1/sales/intake/requests").status_code == 401

    # DSP & ADM blocked -> 403
    for role_user in ("dsp_test", "adm_test"):
        client.cookies.clear()
        _login(client, role_user)
        assert client.get("/api/v1/sales/intake/requests").status_code == 403
        assert client.post("/api/v1/sales/intake/requests", json={}).status_code == 403

    # SAL logs in and creates INTERNAL request via API
    client.cookies.clear()
    _login(client, "sal_test")
    create_res = client.post(
        "/api/v1/sales/intake/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Công ty API Intake",
            "contact_name": "Anh Tuấn",
            "phone": "0908999111",
            "pickup_location": "Biên Hòa",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Thép cuộn",
            "estimated_weight_kg": 4500,
            "expected_pickup_time": _future_iso(24),
            "issue_lookup_token": True,
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["success"] is True
    detail = body["data"]
    code = detail["request_code"]
    assert detail["source"] == "INTERNAL"
    assert detail["status"] == "NEW"
    assert detail["issued_lookup_token"] is not None

    # List inbox with filters & search
    list_res = client.get(f"/api/v1/sales/intake/requests?source=INTERNAL&search={code}")
    assert list_res.status_code == 200
    assert list_res.json()["meta"]["total_items"] == 1

    # Transition NEW -> CLARIFYING
    trans1 = client.patch(
        f"/api/v1/sales/intake/requests/{code}/status",
        json={"target_status": "CLARIFYING", "version": detail["version"]},
    )
    assert trans1.status_code == 200
    detail = trans1.json()["data"]
    assert detail["status"] == "CLARIFYING"

    # Attempt CLARIFYING -> QUOTING before attaching customer -> 400
    bad_quote = client.patch(
        f"/api/v1/sales/intake/requests/{code}/status",
        json={"target_status": "QUOTING", "version": detail["version"]},
    )
    assert bad_quote.status_code == 400

    # Create INACTIVE customer -> attach returns 400
    cust_svc = CustomerService(db_session)
    inactive = cust_svc.create_customer(
        CustomerCreateRequest(
            customer_type="INDIVIDUAL",
            name="Cá Nhân Ngưng",
            contact_name="Ngưng",
            phone="0977111222",
        ),
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    cust_svc.change_status(
        inactive.id,
        "INACTIVE",
        "Test INACTIVE",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    bad_attach = client.post(
        f"/api/v1/sales/intake/requests/{code}/customer",
        json={"customer_id": inactive.id, "version": detail["version"]},
    )
    assert bad_attach.status_code == 400

    # Attach seeded ACTIVE CUS-DEMO-001
    active_cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    ok_attach = client.post(
        f"/api/v1/sales/intake/requests/{code}/customer",
        json={"customer_id": active_cust[0].id, "version": detail["version"]},
    )
    assert ok_attach.status_code == 200
    detail = ok_attach.json()["data"]
    assert detail["attached_customer_code"] == "CUS-DEMO-001"

    # Stale version conflict returns 409
    stale = client.post(
        f"/api/v1/sales/intake/requests/{code}/clarifications",
        json={"contact_channel": "PHONE", "summary": "Test stale lock", "version": detail["version"] - 1},
    )
    assert stale.status_code == 409

    # Add clarification succeeds
    clar = client.post(
        f"/api/v1/sales/intake/requests/{code}/clarifications",
        json={
            "contact_channel": "EMAIL",
            "summary": "Khách gửi thêm hướng dẫn bốc dỡ tại cổng số 3",
            "supplemental_details": {"dropoff_location": "Cảng Cát Lái - Cổng 3"},
            "version": detail["version"],
        },
    )
    assert clar.status_code == 200
    detail = clar.json()["data"]
    assert detail["original_service_details"]["dropoff_location"] == "Cảng Cát Lái"
    assert detail["effective_service_details"]["dropoff_location"] == "Cảng Cát Lái - Cổng 3"

    # Transition CLARIFYING -> QUOTING succeeds
    ok_quote = client.patch(
        f"/api/v1/sales/intake/requests/{code}/status",
        json={"target_status": "QUOTING", "version": detail["version"]},
    )
    assert ok_quote.status_code == 200
    assert ok_quote.json()["data"]["status"] == "QUOTING"

    # Verified token reissue requires verification_method
    bad_reissue = client.post(
        f"/api/v1/sales/intake/requests/{code}/token/reissue",
        json={"reason": "Quên link"},
    )
    assert bad_reissue.status_code == 400

    ok_reissue = client.post(
        f"/api/v1/sales/intake/requests/{code}/token/reissue",
        json={"verification_method": "Zalo Official xác nhận SĐT", "reason": "Mất token cũ"},
    )
    assert ok_reissue.status_code == 200
    assert ok_reissue.json()["data"]["issued_lookup_token"] is not None

    # MGR read-only: GET works, writes blocked with 403
    client.cookies.clear()
    _login(client, "mgr_test")
    assert client.get("/api/v1/sales/intake/requests").status_code == 200
    assert client.get(f"/api/v1/sales/intake/requests/{code}").status_code == 200
    assert client.post("/api/v1/sales/intake/requests", json={}).status_code == 403
    assert client.post(f"/api/v1/sales/intake/requests/{code}/clarifications", json={"summary": "No", "version": 1}).status_code == 403
    assert client.patch(f"/api/v1/sales/intake/requests/{code}/status", json={"target_status": "CLOSED_LOST", "reason": "No", "version": 1}).status_code == 403
    assert client.post(f"/api/v1/sales/intake/requests/{code}/token/reissue", json={"verification_method": "Phone", "reason": "No"}).status_code == 403

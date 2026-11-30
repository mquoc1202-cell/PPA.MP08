from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str) -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": "password123"})
    assert res.status_code == 200


def test_sales_customer_api_rbac_and_no_store(client: TestClient, db_session: Session, seed_test_users):
    """US4 / NFR-01: Unauth -> 401; DSP/ADM -> 403; MGR -> read-only (200 GET, 403 write); SAL -> full access."""
    # 1. Unauthenticated -> 401
    assert client.get("/api/v1/sales/customers").status_code == 401
    assert client.post("/api/v1/sales/customers", json={}).status_code == 401

    # 2. SAL creates a customer
    _login(client, "sal_test")
    create_res = client.post(
        "/api/v1/sales/customers",
        json={
            "customer_type": "BUSINESS",
            "name": "Công ty API RBAC",
            "contact_name": "Chị Mai",
            "phone": "0912345678",
            "email": "mai@apirbac.vn",
        },
    )
    assert create_res.status_code == 201
    assert "no-store" in create_res.headers.get("cache-control", "").lower()
    cust_id = create_res.json()["data"]["id"]

    # 3. MGR can read list & detail, but CANNOT create, update, or change status (403)
    _login(client, "mgr_test")
    assert client.get("/api/v1/sales/customers").status_code == 200
    assert client.get(f"/api/v1/sales/customers/{cust_id}").status_code == 200
    assert (
        client.post(
            "/api/v1/sales/customers",
            json={
                "customer_type": "BUSINESS",
                "name": "MGR Attempt",
                "contact_name": "A",
                "phone": "0909888777",
            },
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/sales/customers/{cust_id}",
            json={
                "customer_type": "BUSINESS",
                "name": "MGR Edit",
                "contact_name": "A",
                "phone": "0912345678",
                "version": 1,
            },
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/sales/customers/{cust_id}/status",
            json={"status": "INACTIVE", "reason": "MGR cannot deactivate"},
        ).status_code
        == 403
    )

    # 4. DSP and ADM blocked completely on both read and write (403)
    for forbidden in ("dsp_test", "adm_test"):
        _login(client, forbidden)
        assert client.get("/api/v1/sales/customers").status_code == 403
        assert client.get(f"/api/v1/sales/customers/{cust_id}").status_code == 403
        assert client.post("/api/v1/sales/customers", json={}).status_code == 403


def test_sales_customer_api_duplicate_409_version_conflict_and_status(client: TestClient, db_session: Session, seed_test_users):
    """US1, US2, US3: API duplicate 409 warning + separate override, version lock 409, status transition & audit."""
    _login(client, "sal_test")

    r1 = client.post(
        "/api/v1/sales/customers",
        json={
            "customer_type": "BUSINESS",
            "name": "Công ty Giao Nhận 01",
            "contact_name": "Anh Bình",
            "phone": "0933111222",
            "email": "binh@gn01.vn",
        },
    )
    assert r1.status_code == 201
    c1 = r1.json()["data"]

    # Duplicate normalized phone (+84) -> 409 DUPLICATE_CUSTOMER_DETECTED
    dup_res = client.post(
        "/api/v1/sales/customers",
        json={
            "customer_type": "BUSINESS",
            "name": "Công ty Giao Nhận 02",
            "contact_name": "Chị Lan",
            "phone": "+84 933 111 222",
        },
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["data"]["code"] == "DUPLICATE_CUSTOMER_DETECTED"
    assert dup_res.json()["data"]["duplicate_candidates"][0]["customer_code"] == c1["customer_code"]

    # Override with reason -> 201 independent profile
    r2 = client.post(
        "/api/v1/sales/customers",
        json={
            "customer_type": "BUSINESS",
            "name": "Công ty Giao Nhận 02",
            "contact_name": "Chị Lan",
            "phone": "+84 933 111 222",
            "confirm_separate_creation": True,
            "separate_creation_reason": "Cùng tổng đài công ty mẹ",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["data"]["customer_code"] != c1["customer_code"]

    # Update c1 v1 -> v2, stale v1 -> 409 CONCURRENCY_CONFLICT
    u1 = client.put(
        f"/api/v1/sales/customers/{c1['id']}",
        json={
            "customer_type": "BUSINESS",
            "name": "Công ty Giao Nhận 01 Updated",
            "contact_name": "Anh Bình",
            "phone": "0933111222",
            "email": "binh@gn01.vn",
            "version": 1,
        },
    )
    assert u1.status_code == 200
    assert u1.json()["data"]["version"] == 2

    u_stale = client.put(
        f"/api/v1/sales/customers/{c1['id']}",
        json={
            "customer_type": "BUSINESS",
            "name": "Stale Overwrite",
            "contact_name": "Anh Bình",
            "phone": "0933111222",
            "version": 1,
        },
    )
    assert u_stale.status_code == 409
    assert u_stale.json()["data"]["code"] == "CONCURRENCY_CONFLICT"

    # Deactivate with BR-17 reason -> INACTIVE
    st_res = client.patch(
        f"/api/v1/sales/customers/{c1['id']}/status",
        json={"status": "INACTIVE", "reason": "Khách tạm dừng vận chuyển"},
    )
    assert st_res.status_code == 200
    assert st_res.json()["data"]["status"] == "INACTIVE"
    assert st_res.json()["data"]["audit_logs"][0]["action"] == "DEACTIVATED"

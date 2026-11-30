from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _web_login(client: TestClient, username: str, password: str = "password123"):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=False)


def _api_login(client: TestClient, username: str, password: str = "password123"):
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return res


def test_adm02_ssr_workflow_and_nfr01_matrix(client: TestClient, db_session: Session, seed_test_users):
    # 1. GST (unauthenticated) cannot read internal APIs
    assert client.get("/api/v1/admin/users").status_code == 401
    assert client.get("/api/v1/trucks").status_code == 401
    assert client.get("/api/v1/finance/receivables").status_code == 401

    # 2. ADM-only cannot perform business transactions (no collect payment, outbound confirm, truck assign, order edit)
    _api_login(client, "adm_test")
    assert client.post("/api/v1/trucks", json={"plate_number": "29A-123.45", "truck_type": "5T", "capacity_kg": 5000}).status_code == 403
    assert client.post("/api/v1/finance/orders/ORD-NONE/payments", json={}).status_code == 403
    assert client.post("/api/v1/warehouse/outbound-receipts/OUT-NONE/confirm", json={}).status_code == 403
    assert client.post("/api/v1/sales/quotes/QUO-NONE/confirm-order", json={}).status_code == 403

    # 3. NFR-01 cross-role checks: SAL != WHS post, WHS != FIN collect, FIN != DSP assign
    _api_login(client, "sal_test")
    assert client.post("/api/v1/warehouse/inbound-receipts/INB-NONE/confirm", json={}).status_code == 403
    assert client.get("/admin/users").status_code == 403

    _api_login(client, "whs_test")
    assert client.post("/api/v1/finance/orders/ORD-NONE/payments", json={}).status_code == 403

    _api_login(client, "fin_test")
    assert client.post("/api/v1/trips/1/assign", json={}).status_code == 403

    # 4. ADM SSR workflow: list, filter, create user -> first-login redirect to /change-password
    login_adm = _web_login(client, "adm_test")
    assert login_adm.status_code == 303

    list_page = client.get("/admin/users?role=SAL&status=ACTIVE")
    assert list_page.status_code == 200
    assert "sal_test" in list_page.text
    assert "/admin/users" in list_page.text

    create_res = client.post(
        "/admin/users/create",
        data={
            "username": "ssr_staff_01",
            "full_name": "Nhân viên SSR",
            "roles": ["SAL"],
            "status": "ACTIVE",
            "initial_password": "SsrInit123!",
        },
        follow_redirects=False,
    )
    assert create_res.status_code == 303

    # New user logs in via web -> redirected to /change-password and blocked from /dashboard until changed
    client.get("/logout")
    login_new = _web_login(client, "ssr_staff_01", "SsrInit123!")
    assert login_new.status_code == 303
    assert "/change-password" in login_new.headers["location"]

    dash_blocked = client.get("/dashboard", follow_redirects=False)
    assert dash_blocked.status_code == 303
    assert "/change-password" in dash_blocked.headers["location"]

    chg_res = client.post(
        "/change-password",
        data={
            "current_password": "SsrInit123!",
            "new_password": "SsrChanged456!",
            "confirm_password": "SsrChanged456!",
        },
        follow_redirects=False,
    )
    assert chg_res.status_code == 303
    assert client.get("/dashboard").status_code == 200

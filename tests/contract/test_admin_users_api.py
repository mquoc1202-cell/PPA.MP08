from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str, password: str = "password123") -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200


def test_admin_users_api_crud_roles_lock_reset_and_rbac(client: TestClient, db_session: Session, seed_test_users):
    # Non-ADM blocked with 403
    _login(client, "sal_test")
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.post("/api/v1/admin/users", json={}).status_code == 403

    # ADM lists and creates user
    _login(client, "adm_test")
    list_res = client.get("/api/v1/admin/users")
    assert list_res.status_code == 200
    assert list_res.json()["meta"]["total"] >= 4
    # No password_hash leaked
    assert "password_hash" not in list_res.text

    create_res = client.post(
        "/api/v1/admin/users",
        json={
            "username": "staff_api_01",
            "full_name": "Nhân viên API",
            "roles": ["SAL"],
            "status": "ACTIVE",
            "initial_password": "InitApi123!",
        },
    )
    assert create_res.status_code == 201
    uid = create_res.json()["data"]["id"]

    # Update roles with optimistic lock check
    updated_at = create_res.json()["data"]["updated_at"]
    role_res = client.put(
        f"/api/v1/admin/users/{uid}/roles",
        json={"roles": ["SAL", "FIN"], "reason": "Kiêm nhiệm tài chính", "expected_updated_at": updated_at},
    )
    assert role_res.status_code == 200
    assert role_res.json()["data"]["roles"] == ["SAL", "FIN"]

    # Stale updated_at returns 409
    stale_res = client.put(
        f"/api/v1/admin/users/{uid}/roles",
        json={"roles": ["SAL"], "reason": "Stale", "expected_updated_at": updated_at},
    )
    assert stale_res.status_code == 409

    # New user logs in -> must change password before accessing /api/v1/sales/customers
    _login(client, "staff_api_01", "InitApi123!")
    assert client.get("/api/v1/sales/customers").status_code == 403
    chg_res = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "InitApi123!",
            "new_password": "ChangedApi456!",
            "confirm_password": "ChangedApi456!",
        },
    )
    assert chg_res.status_code == 200
    assert client.get("/api/v1/sales/customers").status_code == 200
    # Has FIN role via multi-role assignment
    assert client.get("/api/v1/finance/receivables").status_code == 200

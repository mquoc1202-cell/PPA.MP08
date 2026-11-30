from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str) -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": "password123"})
    assert res.status_code == 200


def test_admin_catalogs_api_rbac_and_lifecycle(client: TestClient, db_session: Session, seed_test_users):
    # Non-ADM blocked
    for role_user in ("sal_test", "dsp_test", "whs_test", "fin_test"):
        _login(client, role_user)
        assert client.get("/api/v1/admin/catalogs").status_code == 403
        assert client.post(
            "/api/v1/admin/catalogs",
            json={"category": "VEHICLE_TYPE", "code": "X", "name": "X"},
        ).status_code == 403

    # ADM CRUD
    _login(client, "adm_test")
    list_res = client.get("/api/v1/admin/catalogs?category=SERVICE_TYPE")
    assert list_res.status_code == 200
    svc_items = list_res.json()["data"]
    assert len(svc_items) == 3

    # Cannot deactivate SERVICE_TYPE -> 409
    lock_res = client.patch(
        f"/api/v1/admin/catalogs/{svc_items[0]['id']}/status",
        json={"status": "INACTIVE", "reason": "Disable"},
    )
    assert lock_res.status_code == 409

    # Create & update CARGO_UNIT
    create_res = client.post(
        "/api/v1/admin/catalogs",
        json={"category": "CARGO_UNIT", "code": "HOP", "name": "Hộp"},
    )
    assert create_res.status_code == 201
    item_id = create_res.json()["data"]["id"]

    upd_res = client.put(
        f"/api/v1/admin/catalogs/{item_id}",
        json={"name": "Hộp carton", "description": "Đơn vị hộp"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["data"]["name"] == "Hộp carton"

    # Update facility config
    fac_res = client.put(
        "/api/v1/admin/catalogs/facility",
        json={
            "facility_name": "Kho Tổng HCM",
            "address": "KCN Vĩnh Lộc",
            "contact_phone": "+84912345678",
        },
    )
    assert fac_res.status_code == 200
    assert fac_res.json()["data"]["facility_name"] == "Kho Tổng HCM"

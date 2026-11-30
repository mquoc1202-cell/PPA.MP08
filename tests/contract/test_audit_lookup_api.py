from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str) -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": "password123"})
    assert res.status_code == 200


def test_audit_lookup_api_rbac_immutability_and_filters(client: TestClient, db_session: Session, seed_test_users):
    # Unauthenticated -> 401
    assert client.get("/api/v1/audit-logs").status_code == 401

    # Non-MGR/ADM blocked with 403
    for role_user in ("sal_test", "dsp_test", "whs_test", "fin_test"):
        _login(client, role_user)
        assert client.get("/api/v1/audit-logs").status_code == 403

    # MGR & ADM can read; no PUT/PATCH/DELETE methods exist
    for auth_user in ("mgr_test", "adm_test"):
        _login(client, auth_user)
        res = client.get("/api/v1/audit-logs?page=1&page_size=10")
        assert res.status_code == 200
        assert res.json()["success"] is True
        assert client.delete("/api/v1/audit-logs/1").status_code in (404, 405)
        assert client.put("/api/v1/audit-logs/1", json={}).status_code in (404, 405)
        assert client.patch("/api/v1/audit-logs/1", json={}).status_code in (404, 405)

    # Invalid date range -> 400
    assert client.get("/api/v1/audit-logs?from_date=2026-12-01&to_date=2026-11-01").status_code == 400

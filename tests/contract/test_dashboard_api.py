from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str) -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": "password123"})
    assert res.status_code == 200


def test_dashboard_api_role_scoping_and_drilldown_rbac(client: TestClient, db_session: Session, seed_test_users):
    # Unauthenticated -> 401
    assert client.get("/api/v1/dashboard/summary").status_code == 401

    # MGR gets full summary
    _login(client, "mgr_test")
    mgr_res = client.get("/api/v1/dashboard/summary")
    assert mgr_res.status_code == 200
    data = mgr_res.json()["data"]
    assert data["finance"] is not None
    assert data["warehouse"] is not None
    assert data["fleet"] is not None
    assert data["orders"]["period_completed_value_label"] == "Tổng giá trị đơn đã hoàn tất"

    # Invalid date range -> 400
    assert client.get("/api/v1/dashboard/summary?from_date=2026-12-10&to_date=2026-12-01").status_code == 400

    # DSP does NOT leak finance in JSON and gets 403 on finance drilldown
    _login(client, "dsp_test")
    dsp_res = client.get("/api/v1/dashboard/summary")
    assert dsp_res.status_code == 200
    assert dsp_res.json()["data"]["finance"] is None
    assert dsp_res.json()["data"]["orders"] is None
    assert client.get("/api/v1/dashboard/drilldown/overdue_receivables").status_code == 403

    # WHS does NOT leak finance and gets 403 on finance drilldown
    _login(client, "whs_test")
    whs_res = client.get("/api/v1/dashboard/summary")
    assert whs_res.status_code == 200
    assert whs_res.json()["data"]["finance"] is None
    assert client.get("/api/v1/dashboard/drilldown/overdue_receivables").status_code == 403

    # ADM does NOT leak finance or ops
    _login(client, "adm_test")
    adm_res = client.get("/api/v1/dashboard/summary")
    assert adm_res.status_code == 200
    assert adm_res.json()["data"]["finance"] is None
    assert adm_res.json()["data"]["orders"] is None

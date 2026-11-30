from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login(client: TestClient, username: str) -> None:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": "password123"})
    assert res.status_code == 200


def test_report_export_api_rbac_and_csv_headers(client: TestClient, db_session: Session, seed_test_users):
    # Unauthenticated -> 401
    assert client.get("/api/v1/reports/export?report_type=ORDERS").status_code == 401

    # DSP can export VEHICLE_SCHEDULE & INVENTORY, blocked on RECEIVABLES & ORDERS
    _login(client, "dsp_test")
    assert client.get("/api/v1/reports/export?report_type=VEHICLE_SCHEDULE").status_code == 200
    assert client.get("/api/v1/reports/export?report_type=INVENTORY").status_code == 200
    assert client.get("/api/v1/reports/export?report_type=RECEIVABLES").status_code == 403
    assert client.get("/api/v1/reports/export?report_type=ORDERS").status_code == 403

    # WHS can export INVENTORY, blocked on RECEIVABLES & VEHICLE_SCHEDULE
    _login(client, "whs_test")
    assert client.get("/api/v1/reports/export?report_type=INVENTORY").status_code == 200
    assert client.get("/api/v1/reports/export?report_type=RECEIVABLES").status_code == 403
    assert client.get("/api/v1/reports/export?report_type=VEHICLE_SCHEDULE").status_code == 403

    # FIN can export RECEIVABLES, blocked on INVENTORY & VEHICLE_SCHEDULE
    _login(client, "fin_test")
    fin_res = client.get("/api/v1/reports/export?report_type=RECEIVABLES")
    assert fin_res.status_code == 200
    assert "text/csv" in fin_res.headers.get("content-type", "")
    assert "attachment;" in fin_res.headers.get("content-disposition", "")
    assert client.get("/api/v1/reports/export?report_type=INVENTORY").status_code == 403

    # ADM-only blocked on all operational exports
    _login(client, "adm_test")
    assert client.get("/api/v1/reports/export?report_type=ORDERS").status_code == 403

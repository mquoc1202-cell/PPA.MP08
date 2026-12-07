from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.trip import Trip


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_idp02_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))

    t = Trip(
        reference_code="TRP-API-IDP02",
        sender_name="Cty API",
        sender_phone="0907111222",
        pickup_address="Kho A",
        delivery_address="Kho B",
        cargo_weight_kg=500,
        cargo_type="Hàng khô",
        status="IN_TRANSIT",
    )
    db_session.add(t)
    db_session.commit()

    # Unauthenticated -> 401
    assert (
        client.post(
            "/api/v1/ai/idp-02/jobs/1/validate",
            json={"target_entity_type": "TRIP", "target_entity_code": "TRP-API-IDP02"},
        ).status_code
        == 401
    )

    _login(client, "dsp_test")
    pdf_bytes = b"%PDF-1.4\nBien ban giao nhan POD TRP-API-IDP02 ngay 03/12/2026"
    ext_resp = client.post(
        "/api/v1/ai/idp-01/extract",
        files={"file": ("pod.pdf", pdf_bytes, "application/pdf")},
    )
    assert ext_resp.status_code == 200
    job_id = ext_resp.json()["data"]["job_id"]

    val_resp = client.post(
        f"/api/v1/ai/idp-02/jobs/{job_id}/validate",
        json={"target_entity_type": "TRIP", "target_entity_code": "TRP-API-IDP02"},
    )
    assert val_resp.status_code == 200
    assert val_resp.json()["data"]["overall_status"] == "PASSED"

    # DSP cannot read metrics -> 403
    assert client.get("/api/v1/ai/idp-02/metrics").status_code == 403

    _login(client, "mgr_test")
    m_resp = client.get("/api/v1/ai/idp-02/metrics")
    assert m_resp.status_code == 200
    assert m_resp.json()["data"]["passed_count"] >= 1

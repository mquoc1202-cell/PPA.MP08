from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_idp01_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))

    pdf_bytes = b"%PDF-1.4\nChung tu thu PAY-2026-101 ngay 03/12/2026 so tien 2500000 chuyen khoan"

    # Unauthenticated -> 401
    assert (
        client.post(
            "/api/v1/ai/idp-01/extract",
            files={"file": ("pay.pdf", pdf_bytes, "application/pdf")},
        ).status_code
        == 401
    )

    _login(client, "fin_test")
    ext_resp = client.post(
        "/api/v1/ai/idp-01/extract",
        files={"file": ("pay.pdf", pdf_bytes, "application/pdf")},
    )
    assert ext_resp.status_code == 200
    data = ext_resp.json()["data"]
    job_id = data["job_id"]
    assert data["doc_type"] == "PAYMENT_RECEIPT"

    # File download/preview works
    f_resp = client.get(f"/api/v1/ai/idp-01/jobs/{job_id}/file")
    assert f_resp.status_code == 200
    assert f_resp.content == pdf_bytes

    # FIN cannot access metrics -> 403
    assert client.get("/api/v1/ai/idp-01/metrics").status_code == 403

    # Review + optimistic lock 409
    rev_resp = client.post(
        f"/api/v1/ai/idp-01/jobs/{job_id}/review",
        json={
            "decision": "CONFIRMED",
            "field_updates": [{"field_name": "amount_vnd", "value": "2600000"}],
            "version": 1,
        },
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["data"]["status"] == "CORRECTED"
    assert rev_resp.json()["data"]["version"] == 2

    assert (
        client.post(
            f"/api/v1/ai/idp-01/jobs/{job_id}/review",
            json={"decision": "CONFIRMED", "version": 1},
        ).status_code
        == 409
    )

    # MGR reads metrics -> 200
    _login(client, "mgr_test")
    m_resp = client.get("/api/v1/ai/idp-01/metrics")
    assert m_resp.status_code == 200
    assert m_resp.json()["data"]["total_jobs"] >= 1
    assert m_resp.json()["data"]["corrected_count"] >= 1

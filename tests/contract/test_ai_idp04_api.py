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


def test_ai_idp04_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))

    assert (
        client.post("/api/v1/ai/idp-04/summarize", json={"job_id": 1}).status_code
        == 401
    )

    _login(client, "dsp_test")
    pdf_bytes = b"%PDF-1.4\nPhieu su co INC-2026-777 ngay 03/12/2026 3 kien"
    ext_resp = client.post(
        "/api/v1/ai/idp-01/extract",
        files={"file": ("inc.pdf", pdf_bytes, "application/pdf")},
    )
    job_id = ext_resp.json()["data"]["job_id"]

    sum_resp = client.post(
        "/api/v1/ai/idp-04/summarize",
        json={"job_id": job_id},
    )
    assert sum_resp.status_code == 200
    s_data = sum_resp.json()["data"]
    summary_id = s_data["summary_id"]
    assert s_data["status"] == "DRAFT"

    # DSP cannot read metrics -> 403
    assert client.get("/api/v1/ai/idp-04/metrics").status_code == 403

    # Save internal note
    save_resp = client.post(
        f"/api/v1/ai/idp-04/summaries/{summary_id}/save-note",
        json={"final_summary_text": "Ghi chú nội bộ đã rà soát INC-2026-777.", "version": 1},
    )
    assert save_resp.status_code == 200
    assert save_resp.json()["data"]["status"] == "SAVED_NOTE"
    assert save_resp.json()["data"]["version"] == 2

    # Stale version -> 409
    assert (
        client.post(
            f"/api/v1/ai/idp-04/summaries/{summary_id}/save-note",
            json={"final_summary_text": "Stale edit", "version": 1},
        ).status_code
        == 409
    )

    _login(client, "mgr_test")
    m_resp = client.get("/api/v1/ai/idp-04/metrics")
    assert m_resp.status_code == 200
    assert m_resp.json()["data"]["saved_note_count"] >= 1

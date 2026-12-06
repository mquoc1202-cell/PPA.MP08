from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.idp_document import IdpDocumentJob, IdpIncidentSummary


def test_idp04_ssr_workflow_summarize_and_save_note(
    client: TestClient, db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))

    client.post(
        "/login",
        data={"username": "dsp_test", "password": "password123"},
        follow_redirects=False,
    )

    pdf_bytes = b"%PDF-1.4\nPhieu su co INC-2026-901 ngay 03/12/2026 4 kien"
    up_resp = client.post(
        "/idp/upload",
        files={"file": ("inc_ssr.pdf", pdf_bytes, "application/pdf")},
        follow_redirects=True,
    )
    assert up_resp.status_code == 200

    job = db_session.query(IdpDocumentJob).order_by(IdpDocumentJob.id.desc()).first()
    assert job is not None

    sum_resp = client.post(f"/idp/jobs/{job.id}/summarize", follow_redirects=True)
    assert sum_resp.status_code == 200
    assert "IDP-04" in sum_resp.text
    assert "INC-2026-901" in sum_resp.text

    summary = db_session.query(IdpIncidentSummary).order_by(IdpIncidentSummary.id.desc()).first()
    assert summary is not None

    save_resp = client.post(
        f"/idp/summaries/{summary.id}/save-note",
        data={
            "version": str(summary.version),
            "job_id": str(job.id),
            "final_summary_text": "Ghi chú nội bộ đã chỉnh sửa: sự cố INC-2026-901.",
        },
        follow_redirects=True,
    )
    assert save_resp.status_code == 200
    assert "SAVED_NOTE" in save_resp.text

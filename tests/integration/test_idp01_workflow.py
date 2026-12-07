from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.idp_document import IdpDocumentJob


def test_idp01_ssr_workflow_upload_and_review(
    client: TestClient, db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))

    client.post(
        "/login",
        data={"username": "whs_test", "password": "password123"},
        follow_redirects=False,
    )

    page = client.get("/idp")
    assert page.status_code == 200
    assert "IDP-01" in page.text

    pdf_bytes = b"%PDF-1.4\nPhieu kho nhap kho LOT-2026-303 ngay 03/12/2026 12 pallet"
    up_resp = client.post(
        "/idp/upload",
        files={"file": ("whs_lot.pdf", pdf_bytes, "application/pdf")},
        data={"hint_text": "Phiếu nhập kho"},
        follow_redirects=True,
    )
    assert up_resp.status_code == 200
    assert "LOT-2026-303" in up_resp.text
    assert "WAREHOUSE_DOC" in up_resp.text

    job = db_session.query(IdpDocumentJob).order_by(IdpDocumentJob.id.desc()).first()
    assert job is not None

    rev_resp = client.post(
        f"/idp/jobs/{job.id}/review",
        data={
            "version": str(job.version),
            "decision": "CONFIRMED",
            "field_val__quantity": "14",
            "review_note": "Kiểm đếm thực tế 14 pallet",
        },
        follow_redirects=True,
    )
    assert rev_resp.status_code == 200
    assert "CORRECTED" in rev_resp.text
    assert "14" in rev_resp.text

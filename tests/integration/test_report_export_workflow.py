from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_report_export_ssr_workflow_and_audit_integration(client: TestClient, db_session: Session, seed_test_users):
    # ADM-only blocked from /reports/export
    client.post("/login", data={"username": "adm_test", "password": "password123"}, follow_redirects=False)
    assert client.get("/reports/export").status_code == 403

    # MGR accesses /reports/export and downloads ORDERS CSV
    client.post("/login", data={"username": "mgr_test", "password": "password123"}, follow_redirects=False)
    page = client.get("/reports/export")
    assert page.status_code == 200
    assert "ORDERS" in page.text
    assert "RECEIVABLES" in page.text

    dl = client.get("/reports/export/download?report_type=ORDERS&export_scope=ALL")
    assert dl.status_code == 200
    assert dl.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM
    text = dl.content.decode("utf-8-sig")
    assert "Loại báo cáo,ORDERS" in text
    assert "TỔNG ĐỐI CHIẾU" in text

    # Audit log appears in ADM-04 (/audit-logs)
    audit_page = client.get("/audit-logs?entity_type=REPORT_EXPORT")
    assert audit_page.status_code == 200
    assert "ORDERS" in audit_page.text
    assert "EXPORT_ALL" in audit_page.text

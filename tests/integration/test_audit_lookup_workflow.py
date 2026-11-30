from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.account_audit_log import AccountAuditAction, AccountAuditLog


def test_audit_lookup_ssr_workflow_rbac_and_xss_escape(client: TestClient, db_session: Session, seed_test_users):
    adm = seed_test_users["adm"]
    sal = seed_test_users["sal"]

    db_session.add(
        AccountAuditLog(
            target_user_id=sal.id,
            actor_user_id=adm.id,
            action=AccountAuditAction.ROLES_UPDATED.value,
            before_value='{"roles":["SAL"]}',
            after_value='{"roles":["SAL"]}',
            reason="<script>alert('xss')</script> Ghi chú an toàn",
        )
    )
    db_session.commit()

    # Non-MGR/ADM blocked with 403
    for role_user in ("sal_test", "dsp_test", "whs_test", "fin_test"):
        client.post("/login", data={"username": role_user, "password": "password123"}, follow_redirects=False)
        assert client.get("/audit-logs").status_code == 403

    # MGR accesses /audit-logs and sees BUSINESS_AUDIT with escaped script
    client.post("/login", data={"username": "mgr_test", "password": "password123"}, follow_redirects=False)
    page = client.get("/audit-logs?entity_type=ACCOUNT")
    assert page.status_code == 200
    assert "BUSINESS_AUDIT" in page.text
    assert "<script>alert" not in page.text
    assert "Ghi chú an toàn" in page.text

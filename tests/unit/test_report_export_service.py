from datetime import date, timedelta
import pytest
from sqlalchemy.orm import Session

from src.core.security import PermissionDeniedError
from src.models.customer import Customer
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.service_request import ServiceRequest
from src.schemas.auth import UserSession
from src.services.report_export_service import ReportExportService, sanitize_csv_cell


def test_csv_formula_injection_neutralization():
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_csv_cell("-1+1") == "'-1+1"
    assert sanitize_csv_cell("@SUM(1,2)") == "'@SUM(1,2)"
    assert sanitize_csv_cell("Normal text") == "Normal text"
    assert sanitize_csv_cell(1500000) == "1500000"


def test_export_orders_receivables_all_scope_and_rbac(db_session: Session, seed_test_users):
    mgr = seed_test_users["mgr"]
    dsp = seed_test_users["dsp"]
    adm = seed_test_users["adm"]

    cust = Customer(
        customer_code="CUS-EXP-01",
        customer_type="BUSINESS",
        name="=HYPERLINK(\"http://evil\",\"Khách\")",
        contact_name="Anh B",
        phone_raw="0902223344",
        phone_normalized="0902223344",
        status="ACTIVE",
    )
    db_session.add(cust)
    db_session.flush()

    req = ServiceRequest(
        request_code="REQ-EXP-01",
        service_type="FREIGHT",
        source="INTERNAL",
        customer_name="Khách",
        contact_name="Anh B",
        phone_raw="0902223344",
        phone_normalized="0902223344",
        submission_key="KEY-EXP-01",
        service_details_json="{}",
        status="CONFIRMED",
    )
    db_session.add(req)
    db_session.flush()

    db_session.add(
        ServiceOrder(
            order_code="ORD-EXP-01",
            service_request_id=req.id,
            quote_id=1,
            customer_id=cust.id,
            customer_snapshot_id=1,
            service_type="FREIGHT",
            status=ServiceOrderStatus.CONFIRMED.value,
            operational_status="UNASSIGNED",
            locked_quote_code="QUO-E1",
            locked_quote_version=1,
            locked_amount_vnd=5_000_000,
            collected_amount_vnd=1_000_000,
            payment_due_date=date.today() + timedelta(days=5),
            scope_summary="Đơn xuất CSV",
            committed_schedule_summary="Ngày mai",
            conditions="Chuẩn",
            service_snapshot_json="{}",
            confirmed_by_user_id=mgr.id,
            confirmed_by_username=mgr.username,
        )
    )
    db_session.commit()

    svc = ReportExportService(db_session)
    mgr_s = UserSession(id=mgr.id, username=mgr.username, full_name=mgr.full_name, role="MGR", roles=["MGR"])
    dsp_s = UserSession(id=dsp.id, username=dsp.username, full_name=dsp.full_name, role="DSP", roles=["DSP"])
    adm_s = UserSession(id=adm.id, username=adm.username, full_name=adm.full_name, role="ADM", roles=["ADM"])

    # Export RECEIVABLES with ALL scope (even if page_size=1)
    filename, csv_bytes = svc.export_csv(
        current_user=mgr_s,
        report_type="RECEIVABLES",
        export_scope="ALL",
        page=1,
        page_size=1,
    )
    assert filename.startswith("report_receivables_")
    text = csv_bytes.decode("utf-8-sig")
    assert "RECEIVABLES" in text
    assert "Asia/Ho_Chi_Minh" in text
    assert "ORD-EXP-01" in text
    assert "TỔNG ĐỐI CHIẾU" in text
    assert "4000000" in text
    # Formula injection neutralized
    assert "'=HYPERLINK" in text
    # Audit recorded
    exports = svc.list_recent_exports()
    assert len(exports) == 1
    assert exports[0].report_type == "RECEIVABLES"

    # DSP cannot export RECEIVABLES; ADM-only cannot export ORDERS
    with pytest.raises(PermissionDeniedError):
        svc.export_csv(current_user=dsp_s, report_type="RECEIVABLES")
    with pytest.raises(PermissionDeniedError):
        svc.export_csv(current_user=adm_s, report_type="ORDERS")

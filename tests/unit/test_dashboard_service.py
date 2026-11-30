from datetime import date, datetime, timedelta
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.security import PermissionDeniedError
from src.models.customer import Customer
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog, ServiceOrderStatus
from src.models.service_request import ServiceRequest
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.schemas.auth import UserSession
from src.services.dashboard_service import DashboardService


def test_dashboard_metrics_distinct_role_scoping_and_drilldown(db_session: Session, seed_test_users):
    mgr = seed_test_users["mgr"]
    dsp = seed_test_users["dsp"]
    whs = seed_test_users["whs"]
    fin = seed_test_users["fin"]

    # Seed customer + 1 completed order + 1 overdue receivable order + 1 lot with 2 lines (different units)
    cust = Customer(
        customer_code="CUS-DASH-01",
        customer_type="BUSINESS",
        name="Khách Dashboard",
        contact_name="Anh A",
        phone_raw="0901112233",
        phone_normalized="0901112233",
        status="ACTIVE",
    )
    db_session.add(cust)
    db_session.flush()

    req = ServiceRequest(
        request_code="REQ-DASH-01",
        service_type="WAREHOUSE",
        source="INTERNAL",
        customer_name="Khách Dashboard",
        contact_name="Anh A",
        phone_raw="0901112233",
        phone_normalized="0901112233",
        submission_key="KEY-DASH-01",
        service_details_json="{}",
        status="NEW",
    )
    db_session.add(req)
    db_session.flush()

    o1 = ServiceOrder(
        order_code="ORD-DASH-01",
        service_request_id=req.id,
        quote_id=1,
        customer_id=cust.id,
        customer_snapshot_id=1,
        service_type="FREIGHT",
        status=ServiceOrderStatus.CONFIRMED.value,
        operational_status="UNASSIGNED",
        locked_quote_code="QUO-D1",
        locked_quote_version=1,
        locked_amount_vnd=10_000_000,
        collected_amount_vnd=2_000_000,
        payment_due_date=date.today() - timedelta(days=3),
        scope_summary="Đơn quá hạn",
        committed_schedule_summary="Hôm nay",
        conditions="Chuẩn",
        service_snapshot_json="{}",
        confirmed_by_user_id=mgr.id,
        confirmed_by_username=mgr.username,
    )
    db_session.add(o1)
    db_session.flush()

    lot = WarehouseLot(
        lot_code="LOT-DASH-01",
        customer_id=cust.id,
        status=WarehouseLotStatus.IN_STORAGE.value,
        cargo_description="Hàng hỗn hợp",
        expected_inbound_time=datetime.now(),
        expected_outbound_time=datetime.now() + timedelta(days=2),
        contact_name="Anh A",
        contact_phone="0901112233",
    )
    db_session.add(lot)
    db_session.flush()
    db_session.add(
        WarehouseLotLine(
            warehouse_lot_id=lot.id,
            item_code="ITEM-1",
            item_description="Thùng A",
            counting_unit="THUNG",
            planned_quantity=10,
            current_stock_quantity=5,
        )
    )
    db_session.add(
        WarehouseLotLine(
            warehouse_lot_id=lot.id,
            item_code="ITEM-2",
            item_description="Pallet B",
            counting_unit="PALLET",
            planned_quantity=4,
            current_stock_quantity=2,
        )
    )
    db_session.commit()

    svc = DashboardService(db_session)
    mgr_s = UserSession(id=mgr.id, username=mgr.username, full_name=mgr.full_name, role="MGR", roles=["MGR"])
    dsp_s = UserSession(id=dsp.id, username=dsp.username, full_name=dsp.full_name, role="DSP", roles=["DSP"])
    whs_s = UserSession(id=whs.id, username=whs.username, full_name=whs.full_name, role="WHS", roles=["WHS"])
    fin_s = UserSession(id=fin.id, username=fin.username, full_name=fin.full_name, role="FIN", roles=["FIN"])

    # MGR sees all 7 domains and DISTINCT lot count = 1 (not 2)
    mgr_summary = svc.get_summary(current_user=mgr_s)
    assert mgr_summary.requests.new_count >= 1
    assert mgr_summary.warehouse.lots_with_stock_count == 1
    assert mgr_summary.finance.total_receivable_vnd == 8_000_000
    assert mgr_summary.finance.overdue_orders_count == 1

    # Drill-down matches card count
    overdue_items = svc.get_drilldown(metric_key="overdue_receivables", current_user=mgr_s)
    assert len(overdue_items) == mgr_summary.finance.overdue_orders_count
    lot_items = svc.get_drilldown(metric_key="lots_with_stock", current_user=mgr_s)
    assert len(lot_items) == mgr_summary.warehouse.lots_with_stock_count

    # DSP & WHS cannot see finance; FIN cannot see fleet/warehouse
    dsp_summary = svc.get_summary(current_user=dsp_s)
    assert dsp_summary.finance is None
    assert dsp_summary.orders is None
    assert dsp_summary.fleet is not None

    whs_summary = svc.get_summary(current_user=whs_s)
    assert whs_summary.finance is None
    assert whs_summary.warehouse is not None

    fin_summary = svc.get_summary(current_user=fin_s)
    assert fin_summary.finance is not None
    assert fin_summary.fleet is None

    with pytest.raises(PermissionDeniedError):
        svc.get_drilldown(metric_key="overdue_receivables", current_user=dsp_s)

    with pytest.raises(BusinessRuleViolationError):
        svc.get_summary(
            current_user=mgr_s,
            from_date=date(2026, 12, 5),
            to_date=date(2026, 12, 1),
        )

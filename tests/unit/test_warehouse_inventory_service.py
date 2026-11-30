from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from pydantic import ValidationError
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.models.service_order import ServiceOrder
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.schemas.warehouse import WarehouseLotCreateRequest, WarehouseLotLineInput
from src.schemas.warehouse_inbound import (
    InboundReceiptConfirmRequest,
    InboundReceiptDraftRequest,
    InboundReceiptLineInput,
)
from src.schemas.warehouse_inventory import AGE_DISCLAIMER, WarehouseInventoryFilter
from src.schemas.warehouse_outbound import (
    OutboundReceiptConfirmRequest,
    OutboundReceiptDraftRequest,
    OutboundReceiptLineInput,
)
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_inventory_service import WarehouseInventoryService
from src.services.warehouse_outbound_service import WarehouseOutboundService
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _create_prepared_lot(
    db_session: Session,
    seed_test_users,
    cancellation_order_factory,
    *,
    planned_kien: int = 20,
    planned_pallet: int = 5,
    prefix: str = "INV",
):
    whs = seed_test_users["whs"]
    detail = cancellation_order_factory("WAREHOUSE", with_booking=False)
    order_row = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == detail.order_code)
        .one()
    )
    if order_row.linked_warehouse_lot_id is not None:
        old_lot = db_session.get(WarehouseLot, order_row.linked_warehouse_lot_id)
        order_row.linked_warehouse_lot_id = None
        db_session.flush()
        if old_lot is not None:
            db_session.delete(old_lot)
        db_session.commit()
        db_session.refresh(order_row)

    whs_svc = WarehouseService(db_session)
    lot_detail = whs_svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=order_row.order_code,
            customer_id=order_row.customer_id,
            expected_inbound_time=_local_hcm(1),
            expected_outbound_time=_local_hcm(48),
            storage_requirements="Kho tiêu chuẩn.",
            lines=[
                WarehouseLotLineInput(
                    item_code=f"{prefix}-KIEN",
                    item_description="Thùng hàng tiêu chuẩn",
                    counting_unit="Kiện",
                    planned_quantity=planned_kien,
                ),
                WarehouseLotLineInput(
                    item_code=f"{prefix}-PALLET",
                    item_description="Pallet thiết bị",
                    counting_unit="Pallet",
                    planned_quantity=planned_pallet,
                ),
            ],
            idempotency_key=f"inv-prep-{order_row.order_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    return whs, order_row, lot_detail


def _post_inbound(
    db_session: Session,
    whs,
    lot_detail,
    *,
    qty_kien: int,
    qty_pallet: int,
    received_at_local: datetime,
    handover: str = "Tài xế Nhập Kho",
):
    inb_svc = WarehouseInboundService(db_session)
    draft = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=received_at_local,
            handover_person=handover,
            cargo_condition="Nguyên vẹn",
            lines=[
                InboundReceiptLineInput(
                    warehouse_lot_line_id=lot_detail.lines[0].id,
                    received_quantity=qty_kien,
                ),
                InboundReceiptLineInput(
                    warehouse_lot_line_id=lot_detail.lines[1].id,
                    received_quantity=qty_pallet,
                ),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    return inb_svc.confirm_receipt(
        draft.receipt_code,
        InboundReceiptConfirmRequest(
            version=draft.version,
            idempotency_key=f"inb-conf-{draft.receipt_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )


def _post_outbound(
    db_session: Session,
    whs,
    lot_detail,
    *,
    qty_kien: int,
    qty_pallet: int,
    issued_at_local: datetime,
    transport_order_code: str | None = None,
    recipient: str = "Người Nhận Hàng",
):
    out_svc = WarehouseOutboundService(db_session)
    lines = []
    if qty_kien > 0:
        lines.append(
            OutboundReceiptLineInput(
                warehouse_lot_line_id=lot_detail.lines[0].id,
                issued_quantity=qty_kien,
            )
        )
    if qty_pallet > 0:
        lines.append(
            OutboundReceiptLineInput(
                warehouse_lot_line_id=lot_detail.lines[1].id,
                issued_quantity=qty_pallet,
            )
        )
    draft = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=issued_at_local,
            recipient_name=recipient,
            destination_unit="Kho Q7",
            linked_transport_order_code=transport_order_code,
            lines=lines,
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    return out_svc.confirm_receipt(
        draft.receipt_code,
        OutboundReceiptConfirmRequest(
            version=draft.version,
            idempotency_key=f"out-conf-{draft.receipt_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )


def test_us1_lot_age_calendar_days_asia_hcm_and_zero_stock_suppression(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    """T004: Tuổi lưu kho tính theo ngày lịch Asia/Ho_Chi_Minh khi stock > 0 và ẩn tuổi khi stock == 0."""
    whs, _, lot_detail = _create_prepared_lot(
        db_session, seed_test_users, cancellation_order_factory, planned_kien=10, planned_pallet=2
    )
    inv_svc = WarehouseInventoryService(db_session)

    # 1. WAITING_RECEIPT -> Chưa nhập kho, lot_age_days=None
    waiting_res, _ = inv_svc.search_inventory(
        WarehouseInventoryFilter(lot_code=lot_detail.lot_code),
        actor_role="WHS",
    )
    assert len(waiting_res) == 1
    assert waiting_res[0].has_current_stock is False
    assert waiting_res[0].lot_age_days is None
    assert "Chưa nhập kho" in waiting_res[0].lot_age_label

    # 2. Post inbound at 2026-11-28 23:59 HCM (= 16:59 UTC), check at 2026-11-29 00:05 HCM (= 17:05 UTC)
    # Calendar day difference in Asia/Ho_Chi_Minh MUST be 1 even though elapsed duration is 6 minutes!
    _post_inbound(
        db_session,
        whs,
        lot_detail,
        qty_kien=10,
        qty_pallet=2,
        received_at_local=_local_hcm(-0.3),
    )
    lot_row = (
        db_session.query(WarehouseLot)
        .filter(WarehouseLot.lot_code == lot_detail.lot_code)
        .one()
    )
    lot_row.first_inbound_at = datetime(2026, 11, 28, 16, 59, 0)  # UTC naive = 23:59 HCM 28/11
    db_session.commit()

    same_day_utc = datetime(2026, 11, 28, 16, 59, 30)  # still 28/11 HCM
    same_items, _ = inv_svc.search_inventory(
        WarehouseInventoryFilter(lot_code=lot_detail.lot_code),
        actor_role="WHS",
        now_utc=same_day_utc,
    )
    assert same_items[0].has_current_stock is True
    assert same_items[0].lot_age_days == 0
    assert "0 ngày" in same_items[0].lot_age_label

    next_hcm_day_utc = datetime(2026, 11, 28, 17, 5, 0)  # 00:05 HCM 29/11 -> +1 calendar day!
    next_items, _ = inv_svc.search_inventory(
        WarehouseInventoryFilter(lot_code=lot_detail.lot_code),
        actor_role="WHS",
        now_utc=next_hcm_day_utc,
    )
    assert next_items[0].has_current_stock is True
    assert next_items[0].lot_age_days == 1
    assert "1 ngày lịch" in next_items[0].lot_age_label

    three_days_later_utc = datetime(2026, 12, 1, 10, 0, 0)  # 01/12 HCM
    detail_three = inv_svc.get_inventory_detail(
        lot_detail.lot_code,
        actor_role="WHS",
        now_utc=three_days_later_utc,
    )
    assert detail_three.lot_age_days == 3
    assert detail_three.age_disclaimer == AGE_DISCLAIMER
    assert "lot age" in detail_three.age_disclaimer.lower()
    assert "fifo" in detail_three.age_disclaimer.lower()

    # Negative clock skew -> clamped to 0
    before_utc = datetime(2026, 11, 28, 10, 0, 0)
    skew_items, _ = inv_svc.search_inventory(
        WarehouseInventoryFilter(lot_code=lot_detail.lot_code),
        actor_role="WHS",
        now_utc=before_utc,
    )
    assert skew_items[0].lot_age_days == 0

    # 3. Deplete stock completely (stock=0) -> age suppressed (`lot_age_days=None`, "Hết tồn (0)")
    _post_outbound(
        db_session,
        whs,
        lot_detail,
        qty_kien=10,
        qty_pallet=2,
        issued_at_local=_local_hcm(-0.1),
    )
    zero_items, _ = inv_svc.search_inventory(
        WarehouseInventoryFilter(lot_code=lot_detail.lot_code),
        actor_role="WHS",
        now_utc=three_days_later_utc,
    )
    assert zero_items[0].has_current_stock is False
    assert zero_items[0].lot_age_days is None
    assert "Hết tồn (0)" in zero_items[0].lot_age_label


def test_us1_search_filters_unit_separation_and_validation(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    """T004: Bộ lọc đa tiêu chí không nhân bản dòng, tách Kiện/Pallet, kiểm tra ngày hợp lệ."""
    whs, _, lot1 = _create_prepared_lot(
        db_session, seed_test_users, cancellation_order_factory, planned_kien=15, planned_pallet=3, prefix="L1"
    )
    _, _, lot2 = _create_prepared_lot(
        db_session, seed_test_users, cancellation_order_factory, planned_kien=8, planned_pallet=1, prefix="L2"
    )
    freight = cancellation_order_factory("FREIGHT", with_booking=False)

    _post_inbound(db_session, whs, lot1, qty_kien=15, qty_pallet=3, received_at_local=_local_hcm(-0.4))
    # Attach TWO outbound receipts of SAME lot1 to SAME FREIGHT order -> lot1 must still appear ONCE!
    _post_outbound(
        db_session,
        whs,
        lot1,
        qty_kien=5,
        qty_pallet=0,
        issued_at_local=_local_hcm(-0.2),
        transport_order_code=freight.order_code,
    )
    _post_outbound(
        db_session,
        whs,
        lot1,
        qty_kien=0,
        qty_pallet=1,
        issued_at_local=_local_hcm(-0.1),
        transport_order_code=freight.order_code,
    )

    inv_svc = WarehouseInventoryService(db_session)

    # Filter by transport_order_code -> lot1 appears once (no duplicate rows from 2 outbound receipts)
    by_freight, total = inv_svc.search_inventory(
        WarehouseInventoryFilter(transport_order_code=freight.order_code),
        actor_role="DSP",
    )
    assert total == 1
    assert len(by_freight) == 1
    assert by_freight[0].lot_code == lot1.lot_code
    assert freight.order_code in by_freight[0].linked_transport_codes

    # Unit separation: Kiện (10 remaining) vs Pallet (2 remaining) NOT combined
    units = {u.counting_unit: u for u in by_freight[0].unit_totals}
    assert units["Kiện"].total_received_quantity == 15
    assert units["Kiện"].total_issued_quantity == 5
    assert units["Kiện"].total_current_stock == 10
    assert units["Pallet"].total_received_quantity == 3
    assert units["Pallet"].total_issued_quantity == 1
    assert units["Pallet"].total_current_stock == 2

    # Filter by status WAITING_RECEIPT -> returns lot2 only
    by_status, total_waiting = inv_svc.search_inventory(
        WarehouseInventoryFilter(status=WarehouseLotStatus.WAITING_RECEIPT.value),
        actor_role="SAL",
    )
    assert any(it.lot_code == lot2.lot_code for it in by_status)
    assert all(it.status == WarehouseLotStatus.WAITING_RECEIPT.value for it in by_status)

    # Filter by inbound date range
    today_hcm = datetime.now(HCM_TZ).date()
    by_date, _ = inv_svc.search_inventory(
        WarehouseInventoryFilter(inbound_from=today_hcm, inbound_to=today_hcm),
        actor_role="MGR",
    )
    assert any(it.lot_code == lot1.lot_code for it in by_date)

    # Invalid date range inbound_from > inbound_to -> ValidationError / BusinessRuleViolationError
    with pytest.raises((ValidationError, BusinessRuleViolationError)):
        inv_svc.search_inventory(
            WarehouseInventoryFilter(
                inbound_from=date(2026, 12, 5),
                inbound_to=date(2026, 12, 1),
            ),
            actor_role="WHS",
        )
    with pytest.raises(BusinessRuleViolationError):
        inv_svc._parse_inbound_range_to_utc(date(2026, 12, 5), date(2026, 12, 1))


def test_us2_inventory_reconciliation_ledger_and_multi_outbound_transport_linkage(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    """T012: Đối chiếu 4 cột tồn kho, sổ chứng từ hợp nhất GRN/GIN, và 1 đơn FREIGHT <-> nhiều phiếu xuất cùng lô."""
    whs, _, lot_detail = _create_prepared_lot(
        db_session,
        seed_test_users,
        cancellation_order_factory,
        planned_kien=30,
        planned_pallet=6,
        prefix="REC",
    )
    freight = cancellation_order_factory("FREIGHT", with_booking=False)

    # Partial inbound 25 Kiện (-5 variance) & 6 Pallet (0 variance)
    inb = _post_inbound(
        db_session,
        whs,
        lot_detail,
        qty_kien=25,
        qty_pallet=6,
        received_at_local=_local_hcm(-0.5),
        handover="Tài xế Nhập Đối Chiếu",
    )

    # Two separate partial outbound releases linked to SAME FREIGHT order
    out1 = _post_outbound(
        db_session,
        whs,
        lot_detail,
        qty_kien=10,
        qty_pallet=2,
        issued_at_local=_local_hcm(-0.3),
        transport_order_code=freight.order_code,
        recipient="Tài xế Đợt 1",
    )
    out2 = _post_outbound(
        db_session,
        whs,
        lot_detail,
        qty_kien=5,
        qty_pallet=0,
        issued_at_local=_local_hcm(-0.1),
        transport_order_code=freight.order_code,
        recipient="Tài xế Đợt 2",
    )

    # Plus 1 DRAFT outbound receipt (unconfirmed -> does not affect stock, not link-locked)
    out_svc = WarehouseOutboundService(db_session)
    draft_out = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.05),
            recipient_name="Tài xế Nháp",
            destination_unit="Kho Q9",
            linked_transport_order_code=freight.order_code,
            lines=[
                OutboundReceiptLineInput(
                    warehouse_lot_line_id=lot_detail.lines[0].id,
                    issued_quantity=2,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    inv_svc = WarehouseInventoryService(db_session)
    detail = inv_svc.get_inventory_detail(lot_detail.lot_code, actor_role="MGR")

    # Line reconciliation
    by_item = {ln.item_code: ln for ln in detail.lines}
    assert by_item["REC-KIEN"].planned_quantity == 30
    assert by_item["REC-KIEN"].total_received_quantity == 25
    assert by_item["REC-KIEN"].total_issued_quantity == 15
    assert by_item["REC-KIEN"].current_stock_quantity == 10
    assert by_item["REC-KIEN"].variance_quantity == -5

    assert by_item["REC-PALLET"].planned_quantity == 6
    assert by_item["REC-PALLET"].total_received_quantity == 6
    assert by_item["REC-PALLET"].total_issued_quantity == 2
    assert by_item["REC-PALLET"].current_stock_quantity == 4
    assert by_item["REC-PALLET"].variance_quantity == 0

    # Unified document ledger (1 INBOUND + 3 OUTBOUND = 4 entries)
    assert len(detail.document_ledger) == 4
    ledger_map = {d.receipt_code: d for d in detail.document_ledger}
    assert ledger_map[inb.receipt_code].doc_type == "INBOUND"
    assert ledger_map[out1.receipt_code].is_transport_link_locked is True
    assert ledger_map[out2.receipt_code].is_transport_link_locked is True
    assert ledger_map[draft_out.receipt_code].is_transport_link_locked is False

    # 1 FREIGHT order <-> 3 outbound receipts (2 POSTED + 1 DRAFT) of SAME lot
    assert len(detail.transport_linkages) == 1
    link = detail.transport_linkages[0]
    assert link.transport_order_code == freight.order_code
    assert link.trip_status == "UNASSIGNED"
    assert "DSP" in link.dsp_independent_status_label
    assert len(link.outbound_receipts) == 3
    ref_map = {r.receipt_code: r for r in link.outbound_receipts}
    assert ref_map[out1.receipt_code].is_link_locked is True
    assert ref_map[draft_out.receipt_code].is_link_locked is False

    # Audit logs (BR-17) populated
    assert len(detail.audit_logs) >= 4

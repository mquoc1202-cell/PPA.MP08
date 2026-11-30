from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction, WarehouseLotAuditLog
from src.models.warehouse_outbound import OutboundReceiptStatus, WarehouseOutboundReceipt
from src.schemas.warehouse import WarehouseLotCreateRequest, WarehouseLotLineInput
from src.schemas.warehouse_inbound import (
    InboundReceiptConfirmRequest,
    InboundReceiptDraftRequest,
    InboundReceiptLineInput,
)
from src.schemas.warehouse_outbound import (
    OutboundReceiptConfirmRequest,
    OutboundReceiptDraftRequest,
    OutboundReceiptLineInput,
)
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_outbound_service import WarehouseOutboundService
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _setup_stocked_lot(
    db_session: Session, seed_test_users, cancellation_order_factory, *, stock1: int = 30, stock2: int = 10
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
            expected_inbound_time=_local_hcm(2),
            expected_outbound_time=_local_hcm(48),
            storage_requirements="Kho mát 18C.",
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-OUT-01",
                    item_description="Kiện thiết bị y tế",
                    counting_unit="Kiện",
                    planned_quantity=max(stock1, 10),
                ),
                WarehouseLotLineInput(
                    item_code="SKU-OUT-02",
                    item_description="Pallet máy bơm",
                    counting_unit="Pallet",
                    planned_quantity=max(stock2, 5),
                ),
            ],
            idempotency_key=f"prep-out-{order_row.order_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    inb_svc = WarehouseInboundService(db_session)
    inb_draft = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.3),
            handover_person="Tài xế Nhập Gốc",
            cargo_condition="Nguyên đai kiện",
            lines=[
                InboundReceiptLineInput(
                    warehouse_lot_line_id=lot_detail.lines[0].id,
                    received_quantity=stock1,
                ),
                InboundReceiptLineInput(
                    warehouse_lot_line_id=lot_detail.lines[1].id,
                    received_quantity=stock2,
                ),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    inb_svc.confirm_receipt(
        inb_draft.receipt_code,
        InboundReceiptConfirmRequest(version=inb_draft.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    db_session.expire_all()
    return order_row, whs_svc.get_lot_detail(lot_detail.lot_code, actor_role="WHS"), whs


def test_us1_draft_non_reserving_posted_deduct_idempotent_and_zero_stock_open_lot(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    order_row, lot_detail, whs = _setup_stocked_lot(
        db_session, seed_test_users, cancellation_order_factory, stock1=30, stock2=10
    )
    out_svc = WarehouseOutboundService(db_session)
    inb_svc = WarehouseInboundService(db_session)
    line1, line2 = lot_detail.lines[0], lot_detail.lines[1]

    # Invalid inputs rejected cleanly
    with pytest.raises(BusinessRuleViolationError):
        out_svc.create_draft_receipt(
            lot_detail.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(1),  # > +15m future clock tolerance
                recipient_name="Nguyễn Văn Nhận",
                destination_unit="Cửa hàng Q1",
                lines=[
                    OutboundReceiptLineInput(
                        warehouse_lot_line_id=line1.id, issued_quantity=5
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    assert db_session.query(WarehouseOutboundReceipt).count() == 0

    # 1. Valid DRAFT shows live stock, does NOT deduct or reserve stock
    d1 = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.15),
            recipient_name="  Lê Văn Nhận  ",
            destination_unit="  Kho Trung Tâm Bình Dương  ",
            notes="  Xuất đợt 1 một phần  ",
            lines=[
                OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=12),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert d1.status == OutboundReceiptStatus.DRAFT.value
    assert d1.receipt_code.startswith("GIN-")
    assert d1.recipient_name == "Lê Văn Nhận"
    assert d1.destination_unit == "Kho Trung Tâm Bình Dương"
    assert "không giữ trước" in d1.non_reserving_notice.lower()
    assert d1.lines[0].live_stock_quantity == 30

    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 30
    assert db_session.get(WarehouseLotLine, line1.id).total_issued_quantity == 0

    # 2. Confirm POSTED deducts stock once; replay does not deduct again
    p1 = out_svc.confirm_receipt(
        d1.receipt_code,
        OutboundReceiptConfirmRequest(version=d1.version, idempotency_key="out-p1"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert p1.status == OutboundReceiptStatus.POSTED.value
    assert p1.idempotent_replay is False
    assert p1.lines[0].live_stock_quantity == 18

    replay = out_svc.confirm_receipt(
        d1.receipt_code,
        OutboundReceiptConfirmRequest(version=p1.version, idempotency_key="out-p1"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert replay.idempotent_replay is True
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 18
    assert db_session.get(WarehouseLotLine, line1.id).total_issued_quantity == 12

    # 3. Partial outbound all remaining stock to 0 keeps lot IN_STORAGE & order IN_PROGRESS!
    d2 = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.1),
            recipient_name="Lê Văn Nhận",
            destination_unit="Kho Trung Tâm Bình Dương",
            lines=[
                OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=18),
                OutboundReceiptLineInput(warehouse_lot_line_id=line2.id, issued_quantity=10),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    p2 = out_svc.confirm_receipt(
        d2.receipt_code,
        OutboundReceiptConfirmRequest(version=d2.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert p2.status == OutboundReceiptStatus.POSTED.value

    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 0
    assert db_session.get(WarehouseLotLine, line1.id).total_issued_quantity == 30
    assert db_session.get(WarehouseLotLine, line2.id).current_stock_quantity == 0
    assert db_session.get(WarehouseLot, lot_detail.id).status == WarehouseLotStatus.IN_STORAGE.value
    assert db_session.get(ServiceOrder, order_row.id).status == ServiceOrderStatus.IN_PROGRESS.value

    # 4. Because stock==0 did NOT auto-complete the lot, WHS-02 can still receive next batch!
    inb2 = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.05),
            handover_person="Tài xế Bổ Sung Sau Xuất Hết",
            cargo_condition="Nguyên kiện",
            has_discrepancy=True,
            discrepancy_reason="Nhập thêm đợt mới sau khi đã giao hết đợt cũ",
            lines=[
                InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=15)
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    inb2_post = inb_svc.confirm_receipt(
        inb2.receipt_code,
        InboundReceiptConfirmRequest(version=inb2.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert inb2_post.status == "POSTED"
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 15

    actions = [
        a.action
        for a in db_session.query(WarehouseLotAuditLog)
        .filter(WarehouseLotAuditLog.warehouse_lot_id == lot_detail.id)
        .all()
    ]
    assert WarehouseAuditAction.RELEASE_DRAFT_CREATED.value in actions
    assert WarehouseAuditAction.RELEASE_POSTED.value in actions


def test_us1_rejects_completed_or_cancelled_lot_and_order_and_404(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    order_row, lot_detail, whs = _setup_stocked_lot(
        db_session, seed_test_users, cancellation_order_factory, stock1=20, stock2=5
    )
    out_svc = WarehouseOutboundService(db_session)
    line1 = lot_detail.lines[0]

    order_obj = db_session.get(ServiceOrder, order_row.id)
    order_obj.status = ServiceOrderStatus.COMPLETED.value
    db_session.commit()

    with pytest.raises(BusinessRuleViolationError):
        out_svc.create_draft_receipt(
            lot_detail.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.1),
                recipient_name="Người nhận A",
                destination_unit="Kho nhận B",
                lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=5)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    order_obj.status = ServiceOrderStatus.IN_PROGRESS.value
    lot_obj = db_session.get(WarehouseLot, lot_detail.id)
    lot_obj.status = WarehouseLotStatus.CANCELLED.value
    db_session.commit()

    with pytest.raises(BusinessRuleViolationError):
        out_svc.create_draft_receipt(
            lot_detail.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.1),
                recipient_name="Người nhận A",
                destination_unit="Kho nhận B",
                lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=5)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    with pytest.raises(EntityNotFoundError):
        out_svc.get_receipt_detail("GIN-NOTFOUND-01", actor_role="WHS")


def test_us2_competing_concurrency_multiline_rollback_draft_edit_cancel_and_transport_link(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from src.core.exceptions import ConflictError
    from src.models.customer import Customer
    from src.schemas.warehouse_outbound import OutboundReceiptCancelRequest

    _, lot_detail, whs = _setup_stocked_lot(
        db_session, seed_test_users, cancellation_order_factory, stock1=15, stock2=8
    )
    out_svc = WarehouseOutboundService(db_session)
    line1, line2 = lot_detail.lines[0], lot_detail.lines[1]

    # Create valid FREIGHT order (same customer, pickup Kho Q7) + Rental + Wrong customer + Non-warehouse pickup
    freight_ok_detail = cancellation_order_factory("FREIGHT", with_booking=False)
    freight_ok_row = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == freight_ok_detail.order_code)
        .one()
    )
    orig_trip_status = freight_ok_row.trip.status
    orig_freight_status = freight_ok_row.status

    rental_detail = cancellation_order_factory("RENTAL", with_booking=False)
    wrong_cust_detail = cancellation_order_factory("FREIGHT", with_booking=False)
    cust2 = (
        db_session.query(Customer).filter(Customer.customer_code == "CUS-DEMO-002").one()
    )
    wrong_cust_row = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == wrong_cust_detail.order_code)
        .one()
    )
    wrong_cust_row.customer_id = cust2.id

    non_whs_pickup_detail = cancellation_order_factory("FREIGHT", with_booking=False)
    non_whs_row = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == non_whs_pickup_detail.order_code)
        .one()
    )
    non_whs_row.trip.pickup_address = "Nhà máy KCN Tân Bình"

    cancelled_freight_detail = cancellation_order_factory("FREIGHT", with_booking=False)
    cancelled_row = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == cancelled_freight_detail.order_code)
        .one()
    )
    cancelled_row.status = ServiceOrderStatus.CANCELLED.value
    db_session.commit()

    # Validate invalid transport links rejected
    for bad_code in (
        rental_detail.order_code,
        wrong_cust_detail.order_code,
        non_whs_pickup_detail.order_code,
        cancelled_freight_detail.order_code,
    ):
        with pytest.raises(BusinessRuleViolationError):
            out_svc.create_draft_receipt(
                lot_detail.lot_code,
                OutboundReceiptDraftRequest(
                    issued_at=_local_hcm(-0.1),
                    recipient_name="Tài xế Liên Kết",
                    destination_unit="Cảng Cát Lái",
                    linked_transport_order_code=bad_code,
                    lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=5)],
                ),
                actor_user_id=whs.id,
                actor_username=whs.username,
                actor_role="WHS",
            )

    # 1. Competing concurrency: 2 DRAFT receipts each requesting 10 out of 15 available!
    draft_a = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.1),
            recipient_name="Đội giao A",
            destination_unit="Kho A",
            linked_transport_order_code=freight_ok_detail.order_code,
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=10)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    draft_b = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.1),
            recipient_name="Đội giao B",
            destination_unit="Kho B",
            linked_transport_order_code=freight_ok_detail.order_code,  # same transport order allowed
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=10)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    engine = db_session.get_bind()
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _confirm_worker(code: str, ver: int):
        s = SessionFactory()
        try:
            svc = WarehouseOutboundService(s)
            return svc.confirm_receipt(
                code,
                OutboundReceiptConfirmRequest(version=ver),
                actor_user_id=whs.id,
                actor_username=whs.username,
                actor_role="WHS",
            )
        except ConflictError as exc:
            return exc
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        res_pair = list(
            pool.map(lambda p: _confirm_worker(p[0], p[1]), [(draft_a.receipt_code, 1), (draft_b.receipt_code, 1)])
        )

    wins = [r for r in res_pair if not isinstance(r, Exception)]
    losses = [r for r in res_pair if isinstance(r, ConflictError)]
    assert len(wins) == 1
    assert len(losses) == 1
    assert "5" in str(losses[0])  # displays refreshed live stock 5

    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 5
    loser_code = draft_b.receipt_code if wins[0].receipt_code == draft_a.receipt_code else draft_a.receipt_code
    loser_row = out_svc.get_receipt_detail(loser_code, actor_role="WHS")
    assert loser_row.status == OutboundReceiptStatus.DRAFT.value
    assert loser_row.lines[0].live_stock_quantity == 5

    # Transport order/trip statuses untouched by outbound link or confirm
    db_session.refresh(freight_ok_row)
    assert freight_ok_row.status == orig_freight_status
    assert freight_ok_row.trip.status == orig_trip_status

    # 2. Multi-line all-or-nothing rollback: line2 ok (3<=8) but line1 short (6>5) -> zero deduction on BOTH lines!
    multi_bad = out_svc.create_draft_receipt(
        lot_detail.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.08),
            recipient_name="Đa dòng thiếu",
            destination_unit="Kho C",
            lines=[
                OutboundReceiptLineInput(warehouse_lot_line_id=line2.id, issued_quantity=3),
                OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=6),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    with pytest.raises(ConflictError, match="5"):
        out_svc.confirm_receipt(
            multi_bad.receipt_code,
            OutboundReceiptConfirmRequest(version=1),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 5
    assert db_session.get(WarehouseLotLine, line2.id).current_stock_quantity == 8

    # 3. Edit DRAFT loser to valid quantity 5 & confirm, then verify POSTED lock (WHS-05) and DRAFT cancel
    upd_loser = out_svc.update_draft_receipt(
        loser_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.05),
            recipient_name="Đội giao đã chỉnh 5",
            destination_unit="Kho B",
            version=loser_row.version,
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=5)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert upd_loser.version == 2
    assert upd_loser.linked_transport_order_code is None

    can_multi = out_svc.cancel_draft_receipt(
        multi_bad.receipt_code,
        OutboundReceiptCancelRequest(version=1, cancel_reason="Hủy phiếu thiếu tồn"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert can_multi.status == OutboundReceiptStatus.CANCELLED.value

    # Cannot edit/cancel POSTED winner (directs to WHS-05)
    with pytest.raises(BusinessRuleViolationError, match="WHS-05"):
        out_svc.update_draft_receipt(
            wins[0].receipt_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.05),
                recipient_name="Sửa sau chốt",
                destination_unit="Kho X",
                version=wins[0].version,
                lines=[OutboundReceiptLineInput(warehouse_lot_line_id=line1.id, issued_quantity=1)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    with pytest.raises(BusinessRuleViolationError, match="WHS-05"):
        out_svc.cancel_draft_receipt(
            wins[0].receipt_code,
            OutboundReceiptCancelRequest(version=wins[0].version),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_us3_cross_lot_line_forgery_guard_rbac_and_coordination_scope(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.core.security import PermissionDeniedError
    from src.schemas.warehouse_outbound import OutboundReceiptCancelRequest

    _, lot_a, whs = _setup_stocked_lot(
        db_session, seed_test_users, cancellation_order_factory, stock1=20, stock2=5
    )
    _, lot_b, _ = _setup_stocked_lot(
        db_session, seed_test_users, cancellation_order_factory, stock1=20, stock2=5
    )
    out_svc = WarehouseOutboundService(db_session)
    lot_b_foreign_line_id = lot_b.lines[0].id

    # Cross-lot line forgery rejected on create (BR-10)
    with pytest.raises(BusinessRuleViolationError, match="BR-10"):
        out_svc.create_draft_receipt(
            lot_a.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.1),
                recipient_name="Xuất nhầm lô khác",
                destination_unit="Kho Z",
                lines=[
                    OutboundReceiptLineInput(
                        warehouse_lot_line_id=lot_b_foreign_line_id, issued_quantity=5
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    assert db_session.get(WarehouseLotLine, lot_b_foreign_line_id).current_stock_quantity == 20

    # Valid DRAFT on lot A, then attempt update swapping in foreign line from lot B -> rejected
    d_a = out_svc.create_draft_receipt(
        lot_a.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.1),
            recipient_name="Người nhận Lot A",
            destination_unit="Kho Đích A",
            lines=[OutboundReceiptLineInput(warehouse_lot_line_id=lot_a.lines[0].id, issued_quantity=4)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    with pytest.raises(BusinessRuleViolationError, match="BR-10"):
        out_svc.update_draft_receipt(
            d_a.receipt_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.1),
                recipient_name="Người nhận Lot A",
                destination_unit="Kho Đích A",
                version=d_a.version,
                lines=[
                    OutboundReceiptLineInput(
                        warehouse_lot_line_id=lot_b_foreign_line_id, issued_quantity=4
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Confirm valid A
    p_a = out_svc.confirm_receipt(
        d_a.receipt_code,
        OutboundReceiptConfirmRequest(version=d_a.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert p_a.status == OutboundReceiptStatus.POSTED.value

    # Role access checks (NFR-01): SAL/MGR read-only; DSP/FIN/ADM blocked on WHS-03
    for ro_role in ("SAL", "MGR"):
        assert len(out_svc.list_lot_outbound_receipts(lot_a.lot_code, actor_role=ro_role)) == 1
        assert (
            out_svc.get_receipt_detail(p_a.receipt_code, actor_role=ro_role).receipt_code
            == p_a.receipt_code
        )
        with pytest.raises(PermissionDeniedError):
            out_svc.create_draft_receipt(
                lot_a.lot_code,
                OutboundReceiptDraftRequest(
                    issued_at=_local_hcm(-0.1),
                    recipient_name="Trái quyền",
                    destination_unit="Kho X",
                    lines=[
                        OutboundReceiptLineInput(
                            warehouse_lot_line_id=lot_a.lines[0].id, issued_quantity=1
                        )
                    ],
                ),
                actor_user_id=1,
                actor_username="ro",
                actor_role=ro_role,
            )
        with pytest.raises(PermissionDeniedError):
            out_svc.cancel_draft_receipt(
                p_a.receipt_code,
                OutboundReceiptCancelRequest(version=p_a.version),
                actor_user_id=1,
                actor_username="ro",
                actor_role=ro_role,
            )

    for denied in ("DSP", "FIN", "ADM", None):
        with pytest.raises(PermissionDeniedError):
            out_svc.list_lot_outbound_receipts(lot_a.lot_code, actor_role=denied)
        with pytest.raises(PermissionDeniedError):
            out_svc.get_receipt_detail(p_a.receipt_code, actor_role=denied)



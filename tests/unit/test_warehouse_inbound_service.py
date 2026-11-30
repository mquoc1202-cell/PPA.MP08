from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session, sessionmaker

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_inbound import InboundReceiptStatus, WarehouseInboundReceipt
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction, WarehouseLotAuditLog
from src.schemas.warehouse import WarehouseLotCreateRequest, WarehouseLotLineInput
from src.schemas.warehouse_inbound import (
    InboundReceiptConfirmRequest,
    InboundReceiptDraftRequest,
    InboundReceiptLineInput,
)
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _setup_lot_and_order(
    db_session: Session, seed_test_users, cancellation_order_factory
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
            storage_requirements="Kho khô, kê pallet chuẩn.",
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-INB-01",
                    item_description="Thùng linh kiện điện",
                    counting_unit="Kiện",
                    planned_quantity=50,
                ),
                WarehouseLotLineInput(
                    item_code="SKU-INB-02",
                    item_description="Pallet phụ tùng nặng",
                    counting_unit="Pallet",
                    planned_quantity=10,
                ),
            ],
            idempotency_key=f"prep-{order_row.order_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    db_session.expire_all()
    return order_row, lot_detail, whs


def test_us1_create_draft_confirm_posted_idempotent_concurrency_and_rollback(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    order_row, lot_detail, whs = _setup_lot_and_order(
        db_session, seed_test_users, cancellation_order_factory
    )
    inb_svc = WarehouseInboundService(db_session)
    line1, line2 = lot_detail.lines[0], lot_detail.lines[1]

    # 1. Invalid inputs rejected cleanly with zero partial insert/stock update
    with pytest.raises(BusinessRuleViolationError):
        inb_svc.create_draft_receipt(
            lot_detail.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(1),  # > +15m future clock tolerance
                handover_person="Nguyen Van A",
                cargo_condition="Nguyên đai nguyên kiện",
                lines=[
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=line1.id, received_quantity=10
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Cross-lot line rejected cleanly
    with pytest.raises(BusinessRuleViolationError):
        inb_svc.create_draft_receipt(
            lot_detail.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.1),
                handover_person="Nguyen Van A",
                cargo_condition="Nguyên kiện",
                lines=[
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=999999, received_quantity=10
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Duplicate lot line in same receipt rejected cleanly
    with pytest.raises(BusinessRuleViolationError):
        inb_svc.create_draft_receipt(
            lot_detail.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.1),
                handover_person="Nguyen Van A",
                cargo_condition="Nguyên kiện",
                lines=[
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=line1.id, received_quantity=5
                    ),
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=line1.id, received_quantity=5
                    ),
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    assert db_session.query(WarehouseInboundReceipt).count() == 0

    # 2. Valid DRAFT keeps stock=0, lot WAITING_RECEIPT, order CONFIRMED
    draft = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.2),
            handover_person="  Trần Văn Giao  ",
            cargo_condition="  Đủ tem niêm phong  ",
            notes="  Đợt 1 sáng nay  ",
            lines=[
                InboundReceiptLineInput(
                    warehouse_lot_line_id=line1.id, received_quantity=30
                ),
                InboundReceiptLineInput(
                    warehouse_lot_line_id=line2.id, received_quantity=4
                ),
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert draft.status == InboundReceiptStatus.DRAFT.value
    assert draft.receipt_code.startswith("GRN-")
    assert draft.handover_person == "Trần Văn Giao"
    assert draft.cargo_condition == "Đủ tem niêm phong"
    assert len(draft.lines) == 2

    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, line1.id).current_stock_quantity == 0
    assert db_session.get(WarehouseLot, lot_detail.id).status == WarehouseLotStatus.WAITING_RECEIPT.value
    assert db_session.get(ServiceOrder, order_row.id).status == ServiceOrderStatus.CONFIRMED.value

    # 3. Confirm POSTED concurrently -> only 1 increments stock, 2nd replays idempotently
    whs_id = whs.id
    whs_username = whs.username
    engine = db_session.get_bind()
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _confirm_worker(idx: int):
        s = SessionFactory()
        try:
            svc = WarehouseInboundService(s)
            return svc.confirm_receipt(
                draft.receipt_code,
                InboundReceiptConfirmRequest(
                    version=draft.version,
                    idempotency_key=f"confirm-race-{idx}",
                ),
                actor_user_id=whs_id,
                actor_username=whs_username,
                actor_role="WHS",
            )
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_confirm_worker, [1, 2]))

    assert all(r.status == InboundReceiptStatus.POSTED.value for r in results)
    assert sum(1 for r in results if not r.idempotent_replay) == 1
    assert sum(1 for r in results if r.idempotent_replay) == 1

    # Explicit repeat confirmation after POSTED never increments stock again
    replay = inb_svc.confirm_receipt(
        draft.receipt_code,
        InboundReceiptConfirmRequest(version=results[0].version, idempotency_key="retry-later"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert replay.idempotent_replay is True
    assert replay.status == InboundReceiptStatus.POSTED.value

    db_session.expire_all()
    l1 = db_session.get(WarehouseLotLine, line1.id)
    l2 = db_session.get(WarehouseLotLine, line2.id)
    assert l1.current_stock_quantity == 30
    assert l1.total_received_quantity == 30
    assert l1.has_transactions is True
    assert l2.current_stock_quantity == 4
    assert l2.total_received_quantity == 4
    assert l2.has_transactions is True

    lot_after = db_session.get(WarehouseLot, lot_detail.id)
    order_after = db_session.get(ServiceOrder, order_row.id)
    assert lot_after.status == WarehouseLotStatus.IN_STORAGE.value
    assert lot_after.first_inbound_at is not None
    assert order_after.status == ServiceOrderStatus.IN_PROGRESS.value
    assert order_after.operational_status == WarehouseLotStatus.IN_STORAGE.value

    actions = [
        a.action
        for a in db_session.query(WarehouseLotAuditLog)
        .filter(WarehouseLotAuditLog.warehouse_lot_id == lot_detail.id)
        .all()
    ]
    assert WarehouseAuditAction.RECEIPT_DRAFT_CREATED.value in actions
    assert WarehouseAuditAction.RECEIPT_POSTED.value in actions
    assert WarehouseAuditAction.LOT_IN_STORAGE.value in actions


def test_us1_rejects_completed_or_cancelled_lot_and_order(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    order_row, lot_detail, whs = _setup_lot_and_order(
        db_session, seed_test_users, cancellation_order_factory
    )
    inb_svc = WarehouseInboundService(db_session)
    line1 = lot_detail.lines[0]

    # Create a DRAFT first, then close order -> confirm must also be blocked!
    draft = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.1),
            handover_person="Nguyen Van A",
            cargo_condition="Nguyên kiện",
            lines=[
                InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=5)
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    order_obj = db_session.get(ServiceOrder, order_row.id)
    order_obj.status = ServiceOrderStatus.COMPLETED.value
    db_session.commit()

    with pytest.raises(BusinessRuleViolationError):
        inb_svc.confirm_receipt(
            draft.receipt_code,
            InboundReceiptConfirmRequest(version=draft.version),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    with pytest.raises(BusinessRuleViolationError):
        inb_svc.create_draft_receipt(
            lot_detail.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.1),
                handover_person="Nguyen Van A",
                cargo_condition="Nguyên kiện",
                lines=[
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=line1.id, received_quantity=5
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Restore order, cancel lot -> blocked
    order_obj.status = ServiceOrderStatus.CONFIRMED.value
    lot_obj = db_session.get(WarehouseLot, lot_detail.id)
    lot_obj.status = WarehouseLotStatus.CANCELLED.value
    db_session.commit()

    with pytest.raises(BusinessRuleViolationError):
        inb_svc.create_draft_receipt(
            lot_detail.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.1),
                handover_person="Nguyen Van A",
                cargo_condition="Nguyên kiện",
                lines=[
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=line1.id, received_quantity=5
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    with pytest.raises(EntityNotFoundError):
        inb_svc.get_receipt_detail("GRN-NOPE-000001", actor_role="WHS")


def test_us2_multi_batch_variance_preserves_order_price_and_draft_edit_cancel_lock(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.core.exceptions import ConflictError
    from src.schemas.warehouse_inbound import InboundReceiptCancelRequest

    order_row, lot_detail, whs = _setup_lot_and_order(
        db_session, seed_test_users, cancellation_order_factory
    )
    orig_locked_amount = int(order_row.locked_amount_vnd)
    orig_scope = order_row.scope_summary
    inb_svc = WarehouseInboundService(db_session)
    line1 = lot_detail.lines[0]  # planned=50

    # Batch 1: 30 units (partial receipt without over-receipt discrepancy)
    d1 = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.3),
            handover_person="Tài xế Đợt 1",
            cargo_condition="Nguyên kiện",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=30)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    p1 = inb_svc.confirm_receipt(
        d1.receipt_code,
        InboundReceiptConfirmRequest(version=d1.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert p1.status == InboundReceiptStatus.POSTED.value

    # Cannot edit or cancel POSTED receipt (must direct to WHS-05)
    with pytest.raises(BusinessRuleViolationError, match="WHS-05"):
        inb_svc.update_draft_receipt(
            p1.receipt_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.2),
                handover_person="Sửa sau chốt",
                cargo_condition="Nguyên kiện",
                version=p1.version,
                lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=25)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    with pytest.raises(BusinessRuleViolationError, match="WHS-05"):
        inb_svc.cancel_draft_receipt(
            p1.receipt_code,
            InboundReceiptCancelRequest(version=p1.version, cancel_reason="Thử hủy sau POSTED"),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Batch 2: cumulative 30 + 25 = 55 > 50 planned -> must require discrepancy_reason (BR-12)
    with pytest.raises(BusinessRuleViolationError, match="BR-12"):
        inb_svc.create_draft_receipt(
            lot_detail.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.15),
                handover_person="Tài xế Đợt 2",
                cargo_condition="Nguyên kiện",
                lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=25)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Create DRAFT with shortage flag + reason, edit DRAFT, then confirm
    d2 = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.15),
            handover_person="Tài xế Đợt 2",
            cargo_condition="Dư 5 kiện so với kế hoạch",
            has_discrepancy=True,
            discrepancy_reason="Khách gửi bù thêm 5 kiện dự phòng",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=25)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    d2_upd = inb_svc.update_draft_receipt(
        d2.receipt_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.1),
            handover_person="Tài xế Đợt 2 (Cập nhật)",
            cargo_condition="Dư 5 kiện đã đối soát",
            has_discrepancy=True,
            discrepancy_reason="Khách xác nhận giao dư 5 kiện, không đổi giá đơn",
            version=d2.version,
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=25)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert d2_upd.version == d2.version + 1
    assert d2_upd.handover_person == "Tài xế Đợt 2 (Cập nhật)"

    # Stale version conflict check on update
    with pytest.raises(ConflictError):
        inb_svc.update_draft_receipt(
            d2.receipt_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.1),
                handover_person="Stale",
                cargo_condition="Stale",
                version=d2.version,
                lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=25)],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    p2 = inb_svc.confirm_receipt(
        d2.receipt_code,
        InboundReceiptConfirmRequest(version=d2_upd.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert p2.status == InboundReceiptStatus.POSTED.value

    # Cancel a 3rd DRAFT receipt cleanly with zero stock change
    d3 = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.05),
            handover_person="Xe nhầm",
            cargo_condition="Nguyên kiện",
            has_discrepancy=True,
            discrepancy_reason="Nhập nhầm xe sẽ hủy",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=2)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    c3 = inb_svc.cancel_draft_receipt(
        d3.receipt_code,
        InboundReceiptCancelRequest(version=d3.version, cancel_reason="Lập nhầm chứng từ"),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert c3.status == InboundReceiptStatus.CANCELLED.value

    db_session.expire_all()
    l1_after = db_session.get(WarehouseLotLine, line1.id)
    assert l1_after.planned_quantity == 50  # unchanged
    assert l1_after.total_received_quantity == 55
    assert l1_after.current_stock_quantity == 55
    lot_after = db_session.get(WarehouseLot, lot_detail.id)
    assert lot_after.status == WarehouseLotStatus.IN_STORAGE.value
    order_after = db_session.get(ServiceOrder, order_row.id)
    assert order_after.locked_amount_vnd == orig_locked_amount  # BR-12 price untouched
    assert order_after.scope_summary == orig_scope


def test_us3_line_identity_lock_after_posted_rbac_and_audit_trail(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.core.security import PermissionDeniedError
    from src.schemas.warehouse import WarehouseLotLineUpdateRequest
    from src.schemas.warehouse_inbound import InboundReceiptCancelRequest

    _, lot_detail, whs = _setup_lot_and_order(
        db_session, seed_test_users, cancellation_order_factory
    )
    whs_svc = WarehouseService(db_session)
    inb_svc = WarehouseInboundService(db_session)
    line1 = lot_detail.lines[0]

    # Pre-POSTED allows WHS-01 identity change
    whs_svc.update_lot_line(
        lot_detail.lot_code,
        line1.id,
        WarehouseLotLineUpdateRequest(
            version=lot_detail.version,
            item_code="SKU-RENAMED-PRE",
            counting_unit="Thùng",
            item_description="Cập nhật trước POSTED",
            planned_quantity=50,
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    draft = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.1),
            handover_person="Tài xế US3",
            cargo_condition="Nguyên kiện",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=10)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    # Confirm POSTED -> locks item_code and counting_unit (BR-10 / FAQ-WHS-001)
    posted = inb_svc.confirm_receipt(
        draft.receipt_code,
        InboundReceiptConfirmRequest(version=draft.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert posted.status == InboundReceiptStatus.POSTED.value

    refreshed_lot = whs_svc.get_lot_detail(lot_detail.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError):
        whs_svc.update_lot_line(
            lot_detail.lot_code,
            line1.id,
            WarehouseLotLineUpdateRequest(
                version=refreshed_lot.version,
                counting_unit="Pallet",
                item_description="Cố đổi đơn vị sau POSTED",
                planned_quantity=50,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    with pytest.raises(BusinessRuleViolationError):
        whs_svc.update_lot_line(
            lot_detail.lot_code,
            line1.id,
            WarehouseLotLineUpdateRequest(
                version=refreshed_lot.version,
                item_code="SKU-ILLEGAL-POST",
                item_description="Cố đổi mã sau POSTED",
                planned_quantity=50,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Service-layer RBAC checks (NFR-01)
    for ro_role in ("SAL", "MGR"):
        assert len(inb_svc.list_lot_receipts(lot_detail.lot_code, actor_role=ro_role)) == 1
        assert inb_svc.get_receipt_detail(posted.receipt_code, actor_role=ro_role).receipt_code == posted.receipt_code
        with pytest.raises(PermissionDeniedError):
            inb_svc.create_draft_receipt(
                lot_detail.lot_code,
                InboundReceiptDraftRequest(
                    received_at=_local_hcm(-0.1),
                    handover_person="Trái quyền",
                    cargo_condition="Nguyên",
                    lines=[InboundReceiptLineInput(warehouse_lot_line_id=line1.id, received_quantity=1)],
                ),
                actor_user_id=1,
                actor_username="ro",
                actor_role=ro_role,
            )
        with pytest.raises(PermissionDeniedError):
            inb_svc.cancel_draft_receipt(
                posted.receipt_code,
                InboundReceiptCancelRequest(version=posted.version),
                actor_user_id=1,
                actor_username="ro",
                actor_role=ro_role,
            )

    for blocked_role in ("DSP", "FIN", "ADM", None):
        with pytest.raises(PermissionDeniedError):
            inb_svc.list_lot_receipts(lot_detail.lot_code, actor_role=blocked_role)
        with pytest.raises(PermissionDeniedError):
            inb_svc.get_receipt_detail(posted.receipt_code, actor_role=blocked_role)



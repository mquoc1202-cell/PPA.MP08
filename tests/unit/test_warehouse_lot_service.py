from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session, sessionmaker

from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import PermissionDeniedError
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction, WarehouseLotAuditLog
from src.schemas.warehouse import (
    WarehouseLotCreateRequest,
    WarehouseLotLineInput,
    WarehouseLotLineUpdateRequest,
    WarehouseLotUpdateRequest,
)
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _create_unlinked_whs_order(
    db_session: Session, cancellation_order_factory
) -> ServiceOrder:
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
    return order_row


def test_us1_create_lot_1_to_1_stock_zero_customer_lock_and_concurrency(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    order_row = _create_unlinked_whs_order(db_session, cancellation_order_factory)

    # 1. Happy path create 1-1 lot with stock == 0 and storage requirements
    created = svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=order_row.order_code,
            customer_id=order_row.customer_id,
            expected_inbound_time=_local_hcm(4),
            expected_outbound_time=_local_hcm(48),
            storage_requirements="Kho khô, tránh ẩm mốc, nhiệt độ phòng.",
            handling_notes="Kiểm đếm từng kiện trước khi nhập vùng chờ.",
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-E01",
                    item_description="Linh kiện điện tử đóng thùng",
                    counting_unit="Kiện",
                    planned_quantity=100,
                )
            ],
            idempotency_key="whs01-unit-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    assert created.status == WarehouseLotStatus.WAITING_RECEIPT.value
    assert created.order_code == order_row.order_code
    assert created.customer_id == order_row.customer_id
    assert created.storage_requirements == "Kho khô, tránh ẩm mốc, nhiệt độ phòng."
    assert created.handling_notes == "Kiểm đếm từng kiện trước khi nhập vùng chờ."
    assert created.is_prepared is True
    assert created.idempotent_replay is False
    assert len(created.lines) == 1
    assert created.lines[0].item_code == "SKU-E01"
    assert created.lines[0].planned_quantity == 100
    # Planned quantity must NEVER increase stock; stock before receipt == 0
    assert created.lines[0].current_stock_quantity == 0
    assert created.unit_totals[0].total_planned_quantity == 100
    assert created.unit_totals[0].total_current_stock == 0

    # 2. Duplicate create (same OR different key) never creates a 2nd lot
    replay = svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=order_row.order_code,
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-OTHER",
                    item_description="Thử gửi tạo lô thứ 2",
                    counting_unit="Kiện",
                    planned_quantity=50,
                )
            ],
            idempotency_key="whs01-unit-2",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert replay.idempotent_replay is True
    assert replay.lot_code == created.lot_code
    assert db_session.query(WarehouseLot).filter(WarehouseLot.id == created.id).count() == 1
    db_session.expire_all()
    assert (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == order_row.order_code)
        .one()
        .linked_warehouse_lot_id
        == created.id
    )

    # 3. SAL-06 auto-seeded shell lot (prepared_at=None) can be prepared once in-place without 2nd lot
    shell_detail = cancellation_order_factory("WAREHOUSE", with_booking=False)
    shell_order = (
        db_session.query(ServiceOrder)
        .filter(ServiceOrder.order_code == shell_detail.order_code)
        .one()
    )
    assert shell_order.linked_warehouse_lot_id is not None
    prepped = svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=shell_order.order_code,
            storage_requirements="Yêu cầu bảo quản cho lô khung SAL-06.",
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-SAL06",
                    item_description="Hàng hóa chuẩn hóa từ SAL-06",
                    counting_unit="Pallet",
                    planned_quantity=12,
                )
            ],
            idempotency_key="whs01-shell-prep",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert prepped.id == shell_order.linked_warehouse_lot_id
    assert prepped.is_prepared is True
    assert prepped.idempotent_replay is False
    assert prepped.lines[0].item_code == "SKU-SAL06"
    assert prepped.lines[0].current_stock_quantity == 0

    # 4. Concurrent double-create on an unlinked CONFIRMED order creates strictly 1 lot (NFR-05)
    race_order = _create_unlinked_whs_order(db_session, cancellation_order_factory)
    race_code = race_order.order_code
    whs_id, whs_name = whs.id, whs.username
    WorkerSession = sessionmaker(
        bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )

    def _create_worker(idx: int):
        local_db = WorkerSession()
        try:
            res = WarehouseService(local_db).create_or_prepare_lot(
                WarehouseLotCreateRequest(
                    order_code=race_code,
                    lines=[
                        WarehouseLotLineInput(
                            item_code=f"SKU-RACE-{idx}",
                            item_description="Hàng hóa kiểm tra race",
                            counting_unit="Kiện",
                            planned_quantity=25,
                        )
                    ],
                    idempotency_key=f"race-lot-{idx}",
                ),
                actor_user_id=whs_id,
                actor_username=whs_name,
                actor_role="WHS",
            )
            return (res.lot_code, res.idempotent_replay)
        finally:
            local_db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(_create_worker, [1, 2]))
    assert outcomes[0][0] == outcomes[1][0]
    assert sorted(r[1] for r in outcomes) == [False, True]

    # BR-17 audit trail present
    audits = (
        db_session.query(WarehouseLotAuditLog)
        .filter(WarehouseLotAuditLog.warehouse_lot_id == created.id)
        .all()
    )
    assert len(audits) >= 1
    assert audits[0].action == WarehouseAuditAction.LOT_CREATED.value


def test_us1_rejects_wrong_customer_non_warehouse_order_and_invalid_status(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)

    whs_order = _create_unlinked_whs_order(db_session, cancellation_order_factory)
    # Wrong customer_id -> rejected
    with pytest.raises(BusinessRuleViolationError, match="khách hàng"):
        svc.create_or_prepare_lot(
            WarehouseLotCreateRequest(
                order_code=whs_order.order_code,
                customer_id=whs_order.customer_id + 999,
                lines=[
                    WarehouseLotLineInput(
                        item_code="SKU-X1",
                        item_description="Hàng sai khách",
                        counting_unit="Kiện",
                        planned_quantity=10,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Non-WAREHOUSE order (RENTAL / FREIGHT) rejected
    rental_order = cancellation_order_factory("RENTAL", with_booking=False)
    with pytest.raises(BusinessRuleViolationError):
        svc.create_or_prepare_lot(
            WarehouseLotCreateRequest(
                order_code=rental_order.order_code,
                lines=[
                    WarehouseLotLineInput(
                        item_code="SKU-R1",
                        item_description="Đơn không phải kho",
                        counting_unit="Kiện",
                        planned_quantity=5,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Cancelled / Completed order rejected
    whs_order.status = ServiceOrderStatus.CANCELLED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.create_or_prepare_lot(
            WarehouseLotCreateRequest(
                order_code=whs_order.order_code,
                lines=[
                    WarehouseLotLineInput(
                        item_code="SKU-C1",
                        item_description="Đơn đã hủy",
                        counting_unit="Kiện",
                        planned_quantity=5,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Missing order -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        svc.create_or_prepare_lot(
            WarehouseLotCreateRequest(
                order_code="ORD-NOT-EXIST-999",
                lines=[
                    WarehouseLotLineInput(
                        item_code="SKU-404",
                        item_description="Không tồn tại",
                        counting_unit="Kiện",
                        planned_quantity=1,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_us2_manage_lines_storage_notes_unit_separation_and_transaction_lock(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    order_row = _create_unlinked_whs_order(db_session, cancellation_order_factory)

    lot = svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=order_row.order_code,
            expected_inbound_time=_local_hcm(3),
            expected_outbound_time=_local_hcm(48),
            storage_requirements="Yêu cầu ban đầu",
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-K01",
                    item_description="Kiện hàng tiêu chuẩn",
                    counting_unit="Kiện",
                    planned_quantity=20,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    # 1. Update storage_requirements & handling_notes; reject wrong customer_id / stale version
    with pytest.raises(BusinessRuleViolationError):
        svc.update_lot_details(
            lot.lot_code,
            WarehouseLotUpdateRequest(
                customer_id=order_row.customer_id + 55,
                version=lot.version,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    with pytest.raises(ConflictError):
        svc.update_lot_details(
            lot.lot_code,
            WarehouseLotUpdateRequest(storage_requirements="Sai version", version=999),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    lot_upd = svc.update_lot_details(
        lot.lot_code,
        WarehouseLotUpdateRequest(
            storage_requirements="Giữ khô ráo, cách sàn 15cm.",
            handling_notes="Liên hệ kho trưởng trước khi nâng pallet.",
            version=lot.version,
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert lot_upd.storage_requirements == "Giữ khô ráo, cách sàn 15cm."

    # 2. Pre-transaction: can edit line item_code, counting_unit, planned_quantity AND add Pallet line
    line1_id = lot_upd.lines[0].id
    edited = svc.update_lot_line(
        lot.lot_code,
        line1_id,
        WarehouseLotLineUpdateRequest(
            item_code="SKU-K01-REV",
            counting_unit="Thùng",
            planned_quantity=25,
            version=lot_upd.version,
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert edited.lines[0].item_code == "SKU-K01-REV"
    assert edited.lines[0].counting_unit == "Thùng"
    assert edited.lines[0].planned_quantity == 25
    assert edited.lines[0].current_stock_quantity == 0

    added = svc.add_lot_line(
        lot.lot_code,
        WarehouseLotLineInput(
            item_code="SKU-P01",
            item_description="Máy móc đóng pallet",
            counting_unit="Pallet",
            planned_quantity=5,
        ),
        version=edited.version,
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert len(added.lines) == 2
    assert added.lines[1].current_stock_quantity == 0
    # Unit totals must NEVER mix Thùng & Pallet into a combined sum
    units = {ut.counting_unit: ut for ut in added.unit_totals}
    assert set(units.keys()) == {"Thùng", "Pallet"}
    assert units["Thùng"].total_planned_quantity == 25
    assert units["Pallet"].total_planned_quantity == 5

    # Duplicate item_code rejected
    with pytest.raises(BusinessRuleViolationError, match="trùng"):
        svc.add_lot_line(
            lot.lot_code,
            WarehouseLotLineInput(
                item_code="SKU-P01",
                item_description="Trùng mã",
                counting_unit="Pallet",
                planned_quantity=1,
            ),
            version=added.version,
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 3. Simulate transaction started on line 1 (has_transactions=True) -> lock item_code & counting_unit
    l1_row = db_session.get(WarehouseLotLine, line1_id)
    l1_row.has_transactions = True
    db_session.commit()

    with pytest.raises(BusinessRuleViolationError):
        svc.update_lot_line(
            lot.lot_code,
            line1_id,
            WarehouseLotLineUpdateRequest(
                item_code="SKU-CHANGED",
                version=added.version,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
    with pytest.raises(BusinessRuleViolationError):
        svc.update_lot_line(
            lot.lot_code,
            line1_id,
            WarehouseLotLineUpdateRequest(
                counting_unit="Bao",
                version=added.version,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Adding NEW line is STILL allowed even after other lines have transactions
    added2 = svc.add_lot_line(
        lot.lot_code,
        WarehouseLotLineInput(
            item_code="SKU-NEW-03",
            item_description="Hàng phát sinh loại khác",
            counting_unit="Kiện",
            planned_quantity=8,
        ),
        version=added.version,
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert len(added2.lines) == 3
    assert added2.lines[2].current_stock_quantity == 0

    # 4. Terminal COMPLETED lot locks all modifications
    lot_row = db_session.get(WarehouseLot, lot.id)
    lot_row.status = WarehouseLotStatus.COMPLETED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        svc.add_lot_line(
            lot.lot_code,
            WarehouseLotLineInput(
                item_code="SKU-LOCK",
                item_description="Bị khóa",
                counting_unit="Kiện",
                planned_quantity=1,
            ),
            version=added2.version,
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_us3_list_pagination_filter_search_and_rbac_matrix(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    whs = seed_test_users["whs"]
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    svc = WarehouseService(db_session)

    # Create 2 warehouse lots + 1 pending unlinked warehouse order
    ord1 = _create_unlinked_whs_order(db_session, cancellation_order_factory)
    lot1 = svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=ord1.order_code,
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-LIST-1",
                    item_description="Lô tìm kiếm 01",
                    counting_unit="Kiện",
                    planned_quantity=10,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    ord2 = _create_unlinked_whs_order(db_session, cancellation_order_factory)

    pending, p_total = svc.list_pending_warehouse_orders(actor_role="WHS", page=1, page_size=10)
    assert p_total >= 2
    by_ord = {p.order_code: p for p in pending}
    assert by_ord[ord1.order_code].lot_prepared is True
    assert by_ord[ord2.order_code].lot_prepared is False

    lots, total = svc.list_warehouse_lots(
        actor_role="SAL", search=lot1.lot_code, status="WAITING_RECEIPT", page=1, page_size=10
    )
    assert total == 1
    assert lots[0].lot_code == lot1.lot_code

    # Read roles SAL/MGR receive read-only flags; DSP/FIN/ADM blocked
    for ro_role in ("SAL", "MGR"):
        det = svc.get_lot_detail(lot1.lot_code, actor_role=ro_role)
        assert det.can_edit_lot is False
        assert det.can_add_line is False
        with pytest.raises(PermissionDeniedError):
            svc.create_or_prepare_lot(
                WarehouseLotCreateRequest(
                    order_code=ord2.order_code,
                    lines=[
                        WarehouseLotLineInput(
                            item_code="SKU-DENY",
                            item_description="Trái quyền",
                            counting_unit="Kiện",
                            planned_quantity=5,
                        )
                    ],
                ),
                actor_user_id=sal.id,
                actor_username=sal.username,
                actor_role=ro_role,
            )

    for no_access_role in ("DSP", "FIN", "ADM"):
        with pytest.raises(PermissionDeniedError):
            svc.list_warehouse_lots(actor_role=no_access_role)
        with pytest.raises(PermissionDeniedError):
            svc.get_lot_detail(lot1.lot_code, actor_role=no_access_role)
        with pytest.raises(PermissionDeniedError):
            svc.update_lot_details(
                lot1.lot_code,
                WarehouseLotUpdateRequest(storage_requirements="No access", version=lot1.version),
                actor_user_id=mgr.id,
                actor_username=mgr.username,
                actor_role=no_access_role,
            )


# ---------------------------------------------------------------------------
# WHS-06 US1: Warehouse Lot Completion (Happy Path, BR-06, Idempotency, CAS)
# ---------------------------------------------------------------------------

def _setup_zero_stock_in_storage_lot(
    db_session: Session,
    seed_test_users,
    cancellation_order_factory,
    *,
    qty: int = 100,
    outbound_qty: int = 100,
):
    """Helper: Create WAREHOUSE order -> prepare lot -> GRN confirm -> optional GIN confirm."""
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

    whs = seed_test_users["whs"]
    order_row = _create_unlinked_whs_order(db_session, cancellation_order_factory)
    whs_svc = WarehouseService(db_session)
    lot = whs_svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=order_row.order_code,
            customer_id=order_row.customer_id,
            expected_inbound_time=_local_hcm(1),
            expected_outbound_time=_local_hcm(48),
            storage_requirements="Kho tiêu chuẩn WHS-06.",
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-WHS06-01",
                    item_description="Hàng lưu kho WHS-06",
                    counting_unit="Kiện",
                    planned_quantity=qty,
                )
            ],
            idempotency_key=f"whs06-prep-{order_row.order_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    line_id = lot.lines[0].id

    inb_svc = WarehouseInboundService(db_session)
    inb_draft = inb_svc.create_draft_receipt(
        lot.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.5),
            handover_person="Tài xế Nhập",
            cargo_condition="Nguyên vẹn",
            lines=[
                InboundReceiptLineInput(
                    warehouse_lot_line_id=line_id,
                    received_quantity=qty,
                )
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

    if outbound_qty > 0:
        out_svc = WarehouseOutboundService(db_session)
        out_draft = out_svc.create_draft_receipt(
            lot.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.2),
                recipient_name="Khách nhận hàng",
                destination_unit="Kho đích",
                lines=[
                    OutboundReceiptLineInput(
                        warehouse_lot_line_id=line_id,
                        issued_quantity=outbound_qty,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
        out_svc.confirm_receipt(
            out_draft.receipt_code,
            OutboundReceiptConfirmRequest(version=out_draft.version),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    db_session.expire_all()
    fresh_lot = whs_svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    fresh_order = db_session.get(ServiceOrder, order_row.id)
    return fresh_lot, fresh_order


def test_complete_lot_success(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.models.service_order import ServiceOrderAuditAction, ServiceOrderAuditLog
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, order = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    assert lot.status == WarehouseLotStatus.IN_STORAGE.value
    assert lot.lines[0].current_stock_quantity == 0

    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is True
    assert readiness.lines_with_stock == []
    assert readiness.open_draft_inbound_codes == []
    assert readiness.open_draft_outbound_codes == []
    assert readiness.pending_adjustment_codes == []
    assert readiness.pending_surcharge_codes == []

    completed = svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=lot.version,
            no_more_inbound_confirmed=True,
            completion_note="Đã xuất hết toàn bộ hàng, xác nhận đóng lô.",
            idempotency_key="whs06-close-ok-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    assert completed.status == WarehouseLotStatus.COMPLETED.value
    assert completed.completed_by_username == whs.username
    assert completed.completed_at_display is not None
    assert completed.completion_note == "Đã xuất hết toàn bộ hàng, xác nhận đóng lô."
    assert completed.can_close_lot is False
    assert completed.can_edit_lot is False
    assert completed.idempotent_replay is False

    db_session.expire_all()
    order_db = db_session.get(ServiceOrder, order.id)
    assert order_db.status == ServiceOrderStatus.COMPLETED.value

    lot_audits = (
        db_session.query(WarehouseLotAuditLog)
        .filter(
            WarehouseLotAuditLog.warehouse_lot_id == lot.id,
            WarehouseLotAuditLog.action == WarehouseAuditAction.LOT_COMPLETED.value,
        )
        .all()
    )
    assert len(lot_audits) == 1
    assert lot_audits[0].previous_status == WarehouseLotStatus.IN_STORAGE.value
    assert lot_audits[0].new_status == WarehouseLotStatus.COMPLETED.value

    order_audits = (
        db_session.query(ServiceOrderAuditLog)
        .filter(
            ServiceOrderAuditLog.service_order_id == order.id,
            ServiceOrderAuditLog.action == ServiceOrderAuditAction.WAREHOUSE_LOT_COMPLETED.value,
        )
        .all()
    )
    assert len(order_audits) == 1
    assert order_audits[0].previous_status == ServiceOrderStatus.IN_PROGRESS.value
    assert order_audits[0].new_status == ServiceOrderStatus.COMPLETED.value


def test_complete_lot_br06_payment_irrelevant(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, order = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    assert order.collected_amount_vnd == 0
    assert order.locked_amount_vnd > 0
    original_locked = order.locked_amount_vnd
    original_collected = order.collected_amount_vnd

    completed = svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=lot.version,
            no_more_inbound_confirmed=True,
            idempotency_key="whs06-br06-unpaid",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert completed.status == WarehouseLotStatus.COMPLETED.value

    db_session.expire_all()
    order_db = db_session.get(ServiceOrder, order.id)
    assert order_db.status == ServiceOrderStatus.COMPLETED.value
    assert order_db.locked_amount_vnd == original_locked
    assert order_db.collected_amount_vnd == original_collected


def test_complete_lot_idempotent_replay_same_key(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, _ = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )

    first = svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=lot.version,
            no_more_inbound_confirmed=True,
            completion_note="Chốt lần đầu",
            idempotency_key="whs06-idem-key-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert first.idempotent_replay is False

    replay = svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=lot.version,
            no_more_inbound_confirmed=True,
            completion_note="Gửi lặp",
            idempotency_key="whs06-idem-key-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert replay.idempotent_replay is True
    assert replay.status == WarehouseLotStatus.COMPLETED.value
    assert replay.completion_note == "Chốt lần đầu"
    assert (
        db_session.query(WarehouseLotAuditLog)
        .filter(
            WarehouseLotAuditLog.warehouse_lot_id == lot.id,
            WarehouseLotAuditLog.action == WarehouseAuditAction.LOT_COMPLETED.value,
        )
        .count()
        == 1
    )


def test_complete_lot_version_conflict(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, _ = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )

    with pytest.raises(ConflictError):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=lot.version + 99,
                no_more_inbound_confirmed=True,
                idempotency_key="whs06-stale-ver",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_complete_lot_requires_confirmation():
    from pydantic import ValidationError
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    with pytest.raises(ValidationError):
        WarehouseLotCompleteRequest(
            version=1,
            no_more_inbound_confirmed=False,
        )


# ---------------------------------------------------------------------------
# WHS-06 US2: Blocking Cases (Stock > 0, DRAFT GRN/GIN, PENDING ADJ/SUR, WAITING_RECEIPT, CANCELLED)
# ---------------------------------------------------------------------------

def test_complete_lot_blocked_stock_remaining(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, _ = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory, qty=100, outbound_qty=40
    )
    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is False
    assert len(readiness.lines_with_stock) == 1
    assert readiness.lines_with_stock[0].current_stock_quantity == 60

    with pytest.raises(BusinessRuleViolationError, match="tồn kho lớn hơn 0"):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=lot.version,
                no_more_inbound_confirmed=True,
                idempotency_key="whs06-blk-stock",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_complete_lot_blocked_draft_inbound(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest
    from src.schemas.warehouse_inbound import InboundReceiptDraftRequest, InboundReceiptLineInput
    from src.services.warehouse_inbound_service import WarehouseInboundService

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, _ = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    draft = WarehouseInboundService(db_session).create_draft_receipt(
        lot.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.1),
            handover_person="Tài xế Draft",
            cargo_condition="Nguyên vẹn",
            has_discrepancy=True,
            discrepancy_reason="Nhập bổ sung kiểm tra draft blocker.",
            lines=[
                InboundReceiptLineInput(
                    warehouse_lot_line_id=lot.lines[0].id,
                    received_quantity=10,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is False
    assert draft.receipt_code in readiness.open_draft_inbound_codes

    latest = svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError, match=draft.receipt_code):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=latest.version,
                no_more_inbound_confirmed=True,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_complete_lot_blocked_draft_outbound(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest
    from src.schemas.warehouse_outbound import OutboundReceiptDraftRequest, OutboundReceiptLineInput
    from src.services.warehouse_outbound_service import WarehouseOutboundService

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, _ = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    draft = WarehouseOutboundService(db_session).create_draft_receipt(
        lot.lot_code,
        OutboundReceiptDraftRequest(
            issued_at=_local_hcm(-0.1),
            recipient_name="Khách Draft",
            destination_unit="Kho Q9",
            lines=[
                OutboundReceiptLineInput(
                    warehouse_lot_line_id=lot.lines[0].id,
                    issued_quantity=1,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is False
    assert draft.receipt_code in readiness.open_draft_outbound_codes

    latest = svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError, match=draft.receipt_code):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=latest.version,
                no_more_inbound_confirmed=True,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_complete_lot_blocked_pending_adjustment(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.models.warehouse_adjustment import AdjustmentType
    from src.schemas.warehouse import WarehouseLotCompleteRequest
    from src.schemas.warehouse_adjustment import AdjustmentCreateRequest
    from src.services.warehouse_adjustment_service import WarehouseAdjustmentService
    from src.services.warehouse_outbound_service import WarehouseOutboundService

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    lot, _ = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    posted_out = lot.outbound_receipts[0]
    out_det = WarehouseOutboundService(db_session).get_receipt_detail(
        posted_out.receipt_code, actor_role="WHS"
    )
    adj = WarehouseAdjustmentService(db_session).create_adjustment_proposal(
        lot.lot_code,
        AdjustmentCreateRequest(
            adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
            source_receipt_code=posted_out.receipt_code,
            source_line_id=out_det.lines[0].id,
            adjustment_quantity=5,
            reason="Khách trả lại một phần hàng sau xuất kho.",
            requested_at=_local_hcm(-0.05),
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is False
    assert adj.adjustment_code in readiness.pending_adjustment_codes

    latest = svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError, match=adj.adjustment_code):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=latest.version,
                no_more_inbound_confirmed=True,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_complete_lot_blocked_pending_surcharge_and_allowed_when_resolved(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.models.order_surcharge import SurchargeStatus
    from src.schemas.warehouse import WarehouseLotCompleteRequest
    from src.services.surcharge_service import SurchargeService

    whs = seed_test_users["whs"]
    mgr = seed_test_users["mgr"]
    svc = WarehouseService(db_session)
    lot, order = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    sur = SurchargeService(db_session).create_surcharge(
        order.order_code,
        reason="Phí lưu bãi phát sinh cuối ngày",
        amount_vnd=250000,
        evidence_filename="proof.png",
        evidence_bytes=b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is False
    assert sur.surcharge_code in readiness.pending_surcharge_codes

    latest = svc.get_lot_detail(lot.lot_code, actor_role="WHS")
    with pytest.raises(BusinessRuleViolationError, match=sur.surcharge_code):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=latest.version,
                no_more_inbound_confirmed=True,
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Once MGR rejects/approves surcharge -> lot becomes eligible to complete
    SurchargeService(db_session).review_surcharge(
        sur.surcharge_code,
        decision=SurchargeStatus.REJECTED.value,
        review_notes="Không đủ căn cứ tính phí.",
        version=sur.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    readiness_after = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness_after.can_complete is True
    done = svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=latest.version,
            no_more_inbound_confirmed=True,
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert done.status == WarehouseLotStatus.COMPLETED.value


def test_complete_lot_blocked_waiting_receipt_and_cancelled(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.schemas.warehouse import WarehouseLotCompleteRequest

    whs = seed_test_users["whs"]
    svc = WarehouseService(db_session)
    ord1 = _create_unlinked_whs_order(db_session, cancellation_order_factory)
    lot = svc.create_or_prepare_lot(
        WarehouseLotCreateRequest(
            order_code=ord1.order_code,
            lines=[
                WarehouseLotLineInput(
                    item_code="SKU-WAIT-01",
                    item_description="Lô chưa nhập kho",
                    counting_unit="Kiện",
                    planned_quantity=20,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert lot.status == WarehouseLotStatus.WAITING_RECEIPT.value
    readiness = svc.get_completion_readiness(lot.lot_code, actor_role="WHS")
    assert readiness.can_complete is False

    with pytest.raises(BusinessRuleViolationError, match="WAITING_RECEIPT"):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(version=lot.version, no_more_inbound_confirmed=True),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # Also CANCELLED
    lot_db = db_session.get(WarehouseLot, lot.id)
    lot_db.status = WarehouseLotStatus.CANCELLED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError, match="CANCELLED"):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(version=lot.version, no_more_inbound_confirmed=True),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


# ---------------------------------------------------------------------------
# WHS-06 US3: Immutability After COMPLETED & Re-close Guard
# ---------------------------------------------------------------------------

def test_immutability_after_lot_completed(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from src.models.warehouse_adjustment import AdjustmentType
    from src.schemas.warehouse import WarehouseLotCompleteRequest
    from src.schemas.warehouse_adjustment import AdjustmentCreateRequest
    from src.schemas.warehouse_inbound import InboundReceiptDraftRequest, InboundReceiptLineInput
    from src.schemas.warehouse_outbound import OutboundReceiptDraftRequest, OutboundReceiptLineInput
    from src.services.surcharge_service import SurchargeService
    from src.services.warehouse_adjustment_service import WarehouseAdjustmentService
    from src.services.warehouse_inbound_service import WarehouseInboundService
    from src.services.warehouse_outbound_service import WarehouseOutboundService

    whs = seed_test_users["whs"]
    sal = seed_test_users["sal"]
    svc = WarehouseService(db_session)
    lot, order = _setup_zero_stock_in_storage_lot(
        db_session, seed_test_users, cancellation_order_factory
    )
    completed = svc.complete_lot(
        lot.lot_code,
        WarehouseLotCompleteRequest(
            version=lot.version,
            no_more_inbound_confirmed=True,
            idempotency_key="whs06-immut-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    # 1. Cannot add new line
    with pytest.raises(BusinessRuleViolationError):
        svc.add_lot_line(
            lot.lot_code,
            WarehouseLotLineInput(
                item_code="SKU-NEW",
                item_description="Thêm mới sau đóng",
                counting_unit="Kiện",
                planned_quantity=5,
            ),
            version=completed.version,
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 2. Cannot create inbound receipt
    with pytest.raises(BusinessRuleViolationError):
        WarehouseInboundService(db_session).create_draft_receipt(
            lot.lot_code,
            InboundReceiptDraftRequest(
                received_at=_local_hcm(-0.1),
                handover_person="Test",
                cargo_condition="Test",
                lines=[
                    InboundReceiptLineInput(
                        warehouse_lot_line_id=lot.lines[0].id,
                        received_quantity=10,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 3. Cannot create outbound receipt
    with pytest.raises(BusinessRuleViolationError):
        WarehouseOutboundService(db_session).create_draft_receipt(
            lot.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.1),
                recipient_name="Test",
                destination_unit="Test",
                lines=[
                    OutboundReceiptLineInput(
                        warehouse_lot_line_id=lot.lines[0].id,
                        issued_quantity=1,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 4. Cannot create adjustment
    posted_out = lot.outbound_receipts[0]
    out_det = WarehouseOutboundService(db_session).get_receipt_detail(
        posted_out.receipt_code, actor_role="WHS"
    )
    with pytest.raises(BusinessRuleViolationError):
        WarehouseAdjustmentService(db_session).create_adjustment_proposal(
            lot.lot_code,
            AdjustmentCreateRequest(
                adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
                source_receipt_code=posted_out.receipt_code,
                source_line_id=out_det.lines[0].id,
                adjustment_quantity=5,
                reason="Điều chỉnh sau khi đã đóng lô.",
                requested_at=_local_hcm(-0.05),
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 5. Cannot propose surcharge on completed order
    with pytest.raises(BusinessRuleViolationError):
        SurchargeService(db_session).create_surcharge(
            order.order_code,
            reason="Phụ phí sau đóng dịch vụ",
            amount_vnd=100000,
            evidence_filename="proof.png",
            evidence_bytes=b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )

    # 6. Re-completing with different idempotency_key and current version -> rejected
    with pytest.raises(BusinessRuleViolationError, match="COMPLETED"):
        svc.complete_lot(
            lot.lot_code,
            WarehouseLotCompleteRequest(
                version=completed.version,
                no_more_inbound_confirmed=True,
                idempotency_key="whs06-reclose-other",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

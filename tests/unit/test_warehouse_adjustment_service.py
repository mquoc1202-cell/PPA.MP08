from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import ValidationError
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_adjustment import (
    AdjustmentStatus,
    AdjustmentType,
    WarehouseAdjustmentReceipt,
)
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseAuditAction, WarehouseLotAuditLog
from src.schemas.warehouse import WarehouseLotCreateRequest, WarehouseLotLineInput
from src.schemas.warehouse_adjustment import (
    AdjustmentCreateRequest,
)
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
from src.services.warehouse_adjustment_service import WarehouseAdjustmentService
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_outbound_service import WarehouseOutboundService
from src.services.warehouse_service import WarehouseService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _local_hcm(hours_offset: float) -> datetime:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours_offset)).replace(
        tzinfo=None, second=0, microsecond=0
    )


def _setup_lot_neg13_baseline(
    db_session: Session,
    seed_test_users,
    cancellation_order_factory,
    *,
    inbound_qty: int = 100,
    outbound_qty: int = 80,
):
    """Prepare open IN_STORAGE lot & IN_PROGRESS order with POSTED GRN & GIN."""
    whs = seed_test_users["whs"]
    mgr = seed_test_users["mgr"]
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
                    item_code="SKU-ADJ-01",
                    item_description="Kiện hàng chuẩn điều chỉnh",
                    counting_unit="Kiện",
                    planned_quantity=inbound_qty,
                ),
            ],
            idempotency_key=f"adj-prep-{order_row.order_code}",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    lot_line_id = lot_detail.lines[0].id

    inb_svc = WarehouseInboundService(db_session)
    inb_draft = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.5),
            handover_person="Tài xế Nhập Gốc",
            cargo_condition="Nguyên đai kiện",
            lines=[
                InboundReceiptLineInput(
                    warehouse_lot_line_id=lot_line_id,
                    received_quantity=inbound_qty,
                )
            ],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    inb_posted = inb_svc.confirm_receipt(
        inb_draft.receipt_code,
        InboundReceiptConfirmRequest(version=inb_draft.version),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    out_posted = None
    if outbound_qty > 0:
        out_svc = WarehouseOutboundService(db_session)
        out_draft = out_svc.create_draft_receipt(
            lot_detail.lot_code,
            OutboundReceiptDraftRequest(
                issued_at=_local_hcm(-0.2),
                recipient_name="Kho Q7",
                destination_unit="Kho Q7",
                lines=[
                    OutboundReceiptLineInput(
                        warehouse_lot_line_id=lot_line_id,
                        issued_quantity=outbound_qty,
                    )
                ],
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
        out_posted = out_svc.confirm_receipt(
            out_draft.receipt_code,
            OutboundReceiptConfirmRequest(version=out_draft.version),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    return whs, mgr, order_row, lot_detail, inb_posted, out_posted


def test_us1_create_pending_adjustment_br12_evidence_and_guards(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    """T007: WHS lập đề nghị PENDING, giữ nguyên tồn và phiếu gốc, chặn BR-12/NEG-13/NFR-07/đơn đóng."""
    whs, _, order_row, lot_detail, inb_posted, out_posted = _setup_lot_neg13_baseline(
        db_session,
        seed_test_users,
        cancellation_order_factory,
        inbound_qty=100,
        outbound_qty=80,
    )
    adj_svc = WarehouseAdjustmentService(db_session)
    lot_line_id = lot_detail.lines[0].id
    inb_line_id = inb_posted.lines[0].id
    out_line_id = out_posted.lines[0].id

    # 1. Selectable sources list reflects remaining capacity & stock cap (stock=20)
    sources = adj_svc.list_adjustable_sources(lot_detail.lot_code, actor_role="WHS")
    inb_src = next(s for s in sources if s.adjustment_type == AdjustmentType.INBOUND_DECREASE.value)
    out_src = next(s for s in sources if s.adjustment_type == AdjustmentType.OUTBOUND_RETURN.value)
    assert inb_src.max_allowed_quantity == 20
    assert out_src.max_allowed_quantity == 80

    # 2. NEG-13 check at proposal time: Inbound 100, Outbound 80 (stock 20) -> decrease 30 BLOCKED
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.create_adjustment_proposal(
            lot_detail.lot_code,
            AdjustmentCreateRequest(
                adjustment_type=AdjustmentType.INBOUND_DECREASE.value,
                source_receipt_code=inb_posted.receipt_code,
                source_line_id=inb_line_id,
                adjustment_quantity=30,
                requested_at=_local_hcm(-0.05),
                reason="Đề nghị giảm vượt tồn",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 3. Exceed outbound source (85 > 80) -> BLOCKED
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.create_adjustment_proposal(
            lot_detail.lot_code,
            AdjustmentCreateRequest(
                adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
                source_receipt_code=out_posted.receipt_code,
                source_line_id=out_line_id,
                adjustment_quantity=85,
                requested_at=_local_hcm(-0.05),
                reason="Đề nghị hoàn nhập vượt xuất",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 4. Invalid evidence format (fake exe masquerading as pdf) -> NFR-07 BLOCKED
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.create_adjustment_proposal(
            lot_detail.lot_code,
            AdjustmentCreateRequest(
                adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
                source_receipt_code=out_posted.receipt_code,
                source_line_id=out_line_id,
                adjustment_quantity=5,
                requested_at=_local_hcm(-0.05),
                reason="Kiểm tra file giả mạo",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
            evidence_file=("bad.pdf", b"MZ-NOT-PDF"),
        )

    assert db_session.query(WarehouseAdjustmentReceipt).count() == 0

    # 5. Valid OUTBOUND_RETURN proposal (5 Kiện) with valid PDF evidence -> PENDING, stock stays 20!
    created = adj_svc.create_adjustment_proposal(
        lot_detail.lot_code,
        AdjustmentCreateRequest(
            adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
            source_receipt_code=out_posted.receipt_code,
            source_line_id=out_line_id,
            adjustment_quantity=5,
            requested_at=_local_hcm(-0.05),
            reason="Khách trả lại 5 kiện đếm nhầm xuất thừa",
            idempotency_key="prop-key-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
        evidence_file=("bien_ban_adj.pdf", b"%PDF-1.4\n%test adjustment evidence\n"),
    )
    assert created.adjustment_code.startswith("ADJ-")
    assert created.status == AdjustmentStatus.PENDING.value
    assert created.adjustment_quantity == 5
    assert created.has_evidence is True
    assert created.evidence_filename == "bien_ban_adj.pdf"

    # Idempotent replay on create returns existing PENDING record without creating 2nd
    replayed = adj_svc.create_adjustment_proposal(
        lot_detail.lot_code,
        AdjustmentCreateRequest(
            adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
            source_receipt_code=out_posted.receipt_code,
            source_line_id=out_line_id,
            adjustment_quantity=5,
            requested_at=_local_hcm(-0.05),
            reason="Khách trả lại 5 kiện đếm nhầm xuất thừa",
            idempotency_key="prop-key-1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert replayed.adjustment_code == created.adjustment_code
    assert db_session.query(WarehouseAdjustmentReceipt).count() == 1

    # Stock MUST remain 20 while PENDING; audit trail recorded
    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, lot_line_id).current_stock_quantity == 20
    audits = (
        db_session.query(WarehouseLotAuditLog)
        .filter(
            WarehouseLotAuditLog.warehouse_lot_id == lot_detail.id,
            WarehouseLotAuditLog.action == WarehouseAuditAction.ADJUSTMENT_REQUESTED.value,
        )
        .all()
    )
    assert len(audits) == 1

    # 6. DRAFT receipt cannot be selected as adjustment source
    inb_svc = WarehouseInboundService(db_session)
    draft_inb = inb_svc.create_draft_receipt(
        lot_detail.lot_code,
        InboundReceiptDraftRequest(
            received_at=_local_hcm(-0.02),
            handover_person="Nháp",
            cargo_condition="OK",
            has_discrepancy=True,
            discrepancy_reason="Nhập dư kiểm tra DRAFT",
            lines=[InboundReceiptLineInput(warehouse_lot_line_id=lot_line_id, received_quantity=3)],
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.create_adjustment_proposal(
            lot_detail.lot_code,
            AdjustmentCreateRequest(
                adjustment_type=AdjustmentType.INBOUND_DECREASE.value,
                source_receipt_code=draft_inb.receipt_code,
                source_line_id=draft_inb.lines[0].id,
                adjustment_quantity=1,
                requested_at=_local_hcm(-0.01),
                reason="Thử nguồn DRAFT",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

    # 7. Completed/Closed order/lot cannot create adjustment
    lot_row = db_session.get(WarehouseLot, lot_detail.id)
    lot_row.status = WarehouseLotStatus.COMPLETED.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.create_adjustment_proposal(
            lot_detail.lot_code,
            AdjustmentCreateRequest(
                adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
                source_receipt_code=out_posted.receipt_code,
                source_line_id=out_line_id,
                adjustment_quantity=1,
                requested_at=_local_hcm(-0.01),
                reason="Thử trên lô COMPLETED",
            ),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )


def test_us2_mgr_approve_reject_neg13_concurrency_and_idempotency(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    """T013: NEG-13 (100 in, 80 out -> +5 return -> stock 25), idempotency replay, concurrent race & reject."""
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import sessionmaker
    from src.schemas.warehouse_adjustment import (
        AdjustmentApproveRequest,
        AdjustmentRejectRequest,
    )

    whs, mgr, _, lot_detail, inb_posted, out_posted = _setup_lot_neg13_baseline(
        db_session,
        seed_test_users,
        cancellation_order_factory,
        inbound_qty=100,
        outbound_qty=80,
    )
    adj_svc = WarehouseAdjustmentService(db_session)
    lot_line_id = lot_detail.lines[0].id
    inb_line_id = inb_posted.lines[0].id
    out_line_id = out_posted.lines[0].id
    mgr_id, mgr_username = mgr.id, mgr.username

    # 1. WHS proposes OUTBOUND_RETURN 5 (NEG-13)
    ret5 = adj_svc.create_adjustment_proposal(
        lot_detail.lot_code,
        AdjustmentCreateRequest(
            adjustment_type=AdjustmentType.OUTBOUND_RETURN.value,
            source_receipt_code=out_posted.receipt_code,
            source_line_id=out_line_id,
            adjustment_quantity=5,
            requested_at=_local_hcm(-0.05),
            reason="NEG-13 hoàn nhập 5 kiện xuất thừa",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    assert db_session.get(WarehouseLotLine, lot_line_id).current_stock_quantity == 20

    # 2. MGR approves -> stock 20 -> 25, issued 80 -> 75
    approved = adj_svc.approve_adjustment(
        ret5.adjustment_code,
        AdjustmentApproveRequest(
            version=ret5.version,
            decision_note="Đã kiểm đếm thực tế tại kho",
            idempotency_key="mgr-app-neg13",
        ),
        actor_user_id=mgr_id,
        actor_username=mgr_username,
        actor_role="MGR",
    )
    assert approved.status == AdjustmentStatus.POSTED.value
    assert approved.current_lot_stock_quantity == 25
    assert approved.source_remaining_adjustable_quantity == 75
    assert approved.idempotent_replay is False

    # 3. Replay with SAME decision idempotency_key -> idempotent_replay=True, stock remains 25!
    replayed = adj_svc.approve_adjustment(
        ret5.adjustment_code,
        AdjustmentApproveRequest(
            version=ret5.version,
            decision_note="Đã kiểm đếm thực tế tại kho",
            idempotency_key="mgr-app-neg13",
        ),
        actor_user_id=mgr_id,
        actor_username=mgr_username,
        actor_role="MGR",
    )
    assert replayed.idempotent_replay is True
    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, lot_line_id).current_stock_quantity == 25

    # Re-approving already POSTED adjustment without matching idempotency key is rejected
    with pytest.raises(BusinessRuleViolationError):
        adj_svc.approve_adjustment(
            ret5.adjustment_code,
            AdjustmentApproveRequest(version=approved.version, decision_note="Duyệt lại"),
            actor_user_id=mgr_id,
            actor_username=mgr_username,
            actor_role="MGR",
        )

    # 4. Concurrent race: two PENDING INBOUND_DECREASE proposals of 15 each while stock=25
    p1 = adj_svc.create_adjustment_proposal(
        lot_detail.lot_code,
        AdjustmentCreateRequest(
            adjustment_type=AdjustmentType.INBOUND_DECREASE.value,
            source_receipt_code=inb_posted.receipt_code,
            source_line_id=inb_line_id,
            adjustment_quantity=15,
            requested_at=_local_hcm(-0.04),
            reason="Đề nghị giảm nhập cạnh tranh 1",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )
    p2 = adj_svc.create_adjustment_proposal(
        lot_detail.lot_code,
        AdjustmentCreateRequest(
            adjustment_type=AdjustmentType.INBOUND_DECREASE.value,
            source_receipt_code=inb_posted.receipt_code,
            source_line_id=inb_line_id,
            adjustment_quantity=15,
            requested_at=_local_hcm(-0.03),
            reason="Đề nghị giảm nhập cạnh tranh 2",
        ),
        actor_user_id=whs.id,
        actor_username=whs.username,
        actor_role="WHS",
    )

    engine = db_session.get_bind()
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    p1_code, p1_ver = p1.adjustment_code, p1.version
    p2_code, p2_ver = p2.adjustment_code, p2.version

    def _approve_worker(pair):
        code, ver, idx = pair
        s = SessionFactory()
        try:
            svc = WarehouseAdjustmentService(s)
            return (
                "OK",
                svc.approve_adjustment(
                    code,
                    AdjustmentApproveRequest(
                        version=ver, decision_note=f"Worker {idx}"
                    ),
                    actor_user_id=mgr_id,
                    actor_username=mgr_username,
                    actor_role="MGR",
                ),
            )
        except Exception as exc:
            return ("ERR", type(exc).__name__, str(exc))
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(_approve_worker, [(p1_code, p1_ver, 1), (p2_code, p2_ver, 2)]))

    ok_outcomes = [o for o in outcomes if o[0] == "OK"]
    err_outcomes = [o for o in outcomes if o[0] == "ERR"]
    assert len(ok_outcomes) == 1
    assert len(err_outcomes) == 1

    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, lot_line_id).current_stock_quantity == 10

    # Find remaining PENDING proposal and reject with mandatory note -> stock stays 10
    winner_code = ok_outcomes[0][1].adjustment_code
    loser_code = p2_code if winner_code == p1_code else p1_code
    loser_obj = adj_svc.get_adjustment_detail(loser_code, actor_role="MGR")
    assert loser_obj.status == AdjustmentStatus.PENDING.value

    rejected = adj_svc.reject_adjustment(
        loser_code,
        AdjustmentRejectRequest(
            version=loser_obj.version,
            decision_note="Từ chối vì tồn kho không đủ sau khi duyệt đề nghị trước",
        ),
        actor_user_id=mgr_id,
        actor_username=mgr_username,
        actor_role="MGR",
    )
    assert rejected.status == AdjustmentStatus.REJECTED.value
    db_session.expire_all()
    assert db_session.get(WarehouseLotLine, lot_line_id).current_stock_quantity == 10

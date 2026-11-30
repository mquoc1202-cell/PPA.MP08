from sqlalchemy.orm import Session

from src.models.booking import BookingStatus, ResourceBooking
from src.models.order_cancellation import (
    OrderCancellationRequestStatus,
    ServiceOrderCancellationRequest,
)
from src.models.rental_record import RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderStatus
from src.models.trip import TripStatus
from src.models.warehouse_lot import WarehouseLotStatus
from src.services.order_cancellation_service import OrderCancellationService
from src.services.service_order_service import ServiceOrderService


def test_sal_proposes_and_mgr_cancels_all_service_types_atomically(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    svc = OrderCancellationService(db_session)

    # 1. FREIGHT order with Trip ASSIGNED + Truck & Driver bookings -> CANCELLED
    freight_detail = cancellation_order_factory("FREIGHT", with_booking=True)
    prop = svc.propose_cancellation(
        freight_detail.order_code,
        reason="Khách hàng hoãn kế hoạch xuất hàng sang tháng sau",
        impact_summary="Chưa bốc hàng, đang giữ 1 xe tải và 1 tài xế",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert prop.status == OrderCancellationRequestStatus.PENDING_REVIEW.value
    assert prop.cancellation_code.startswith("CAN-")

    cancelled = svc.cancel_order(
        freight_detail.order_code,
        reason="Quản lý duyệt hủy trước vận hành theo đề xuất của khách",
        version=freight_detail.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert cancelled.status == ServiceOrderStatus.CANCELLED.value
    assert cancelled.operational_status == "CANCELLED"
    assert cancelled.cancelled_by_username == mgr.username
    assert cancelled.cancelled_at_display is not None
    assert "Quản lý duyệt hủy" in (cancelled.cancellation_reason or "")
    # BR-13: financial receivable zeroed
    assert cancelled.financial.total_receivable_vnd == 0
    assert cancelled.financial.remaining_amount_vnd == 0
    assert cancelled.financial.payment_status == "NOT_APPLICABLE"
    # BR-16: locked commercial snapshot and quote lines preserved
    assert cancelled.locked_amount_vnd == 10_000_000
    assert len(cancelled.lines) == 1

    order_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == freight_detail.order_code).one()
    assert order_row.trip.status == TripStatus.CANCELLED.value
    bookings = (
        db_session.query(ResourceBooking)
        .filter(ResourceBooking.reference_code == order_row.trip.reference_code)
        .all()
    )
    assert len(bookings) == 2
    assert all(b.status == BookingStatus.CANCELLED.value for b in bookings)

    req_rows = (
        db_session.query(ServiceOrderCancellationRequest)
        .filter(ServiceOrderCancellationRequest.service_order_id == order_row.id)
        .all()
    )
    assert len(req_rows) == 1
    assert req_rows[0].status == OrderCancellationRequestStatus.EXECUTED.value
    audit_actions = [a.action for a in cancelled.audit_logs]
    assert ServiceOrderAuditAction.CANCELLATION_REQUESTED.value in audit_actions
    assert ServiceOrderAuditAction.CANCELLED.value in audit_actions

    # 2. RENTAL order with RentalRecord RESERVED + Truck booking -> CANCELLED & booking released
    rental_detail = cancellation_order_factory("RENTAL", with_booking=True)
    cancelled_rental = svc.cancel_order(
        rental_detail.order_code,
        reason="Khách hủy hợp đồng thuê xe trước thời điểm giao xe",
        version=rental_detail.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert cancelled_rental.status == ServiceOrderStatus.CANCELLED.value
    assert cancelled_rental.financial.total_receivable_vnd == 0
    rental_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == rental_detail.order_code).one()
    assert rental_row.rental_record.status == RentalStatus.CANCELLED.value
    r_bookings = (
        db_session.query(ResourceBooking)
        .filter(ResourceBooking.reference_code == rental_row.rental_record.rental_code)
        .all()
    )
    assert len(r_bookings) == 1
    assert r_bookings[0].status == BookingStatus.CANCELLED.value

    # 3. WAREHOUSE order with WarehouseLot WAITING_RECEIPT -> CANCELLED
    whs_detail = cancellation_order_factory("WAREHOUSE", with_booking=False)
    cancelled_whs = svc.cancel_order(
        whs_detail.order_code,
        reason="Khách đổi kế hoạch lưu kho trước khi nhập lô hàng",
        version=whs_detail.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert cancelled_whs.status == ServiceOrderStatus.CANCELLED.value
    assert cancelled_whs.financial.total_receivable_vnd == 0
    whs_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == whs_detail.order_code).one()
    assert whs_row.warehouse_lot.status == WarehouseLotStatus.CANCELLED.value
    reloaded = ServiceOrderService(db_session).get_order_detail(whs_detail.order_code, actor_role="MGR")
    assert reloaded.status == ServiceOrderStatus.CANCELLED.value


def test_br15_pre_execution_blockers_surcharges_mandatory_reason_and_mgr_rejection(
    db_session: Session, seed_test_users, cancellation_order_factory, tmp_path, monkeypatch
):
    import pytest
    from src.core.exceptions import BusinessRuleViolationError
    from src.models.order_surcharge import SurchargeStatus
    from src.services.customer_service import ConcurrencyConflictError
    from src.services.surcharge_service import SurchargeService

    monkeypatch.setenv("SURCHARGE_EVIDENCE_UPLOAD_DIR", str(tmp_path))
    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    svc = OrderCancellationService(db_session)

    # 1. Operational execution already started (FREIGHT PICKED_UP, RENTAL HANDED_OVER, WAREHOUSE IN_STORAGE) -> BR-15 blocked
    f_detail = cancellation_order_factory("FREIGHT", with_booking=True)
    f_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == f_detail.order_code).one()
    f_row.trip.status = TripStatus.PICKED_UP.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError, match="BR-15"):
        svc.cancel_order(f_detail.order_code, reason="Hủy sau khi đã nhận hàng", version=f_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    r_detail = cancellation_order_factory("RENTAL", with_booking=True)
    r_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == r_detail.order_code).one()
    r_row.rental_record.status = RentalStatus.HANDED_OVER.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError, match="BR-15"):
        svc.cancel_order(r_detail.order_code, reason="Hủy sau khi đã bàn giao xe", version=r_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    w_detail = cancellation_order_factory("WAREHOUSE", with_booking=False)
    w_row = db_session.query(ServiceOrder).filter(ServiceOrder.order_code == w_detail.order_code).one()
    w_row.warehouse_lot.status = WarehouseLotStatus.IN_STORAGE.value
    db_session.commit()
    with pytest.raises(BusinessRuleViolationError, match="BR-15"):
        svc.cancel_order(w_detail.order_code, reason="Hủy sau khi đã nhập kho", version=w_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    # 2. collected_amount_vnd > 0 -> BR-15 blocked
    paid_detail = cancellation_order_factory("WAREHOUSE", with_booking=False, collected_amount_vnd=500_000)
    with pytest.raises(BusinessRuleViolationError, match="BR-15"):
        svc.cancel_order(paid_detail.order_code, reason="Hủy đơn đã thu tiền", version=paid_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    # 3. SAL-08 surcharges: PENDING blocks, APPROVED blocks, REJECTED allows cancellation!
    sur_detail = cancellation_order_factory("FREIGHT", with_booking=True)
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    sur_svc = SurchargeService(db_session)
    sur_item = sur_svc.create_surcharge(
        sur_detail.order_code,
        reason="Phụ phí chờ bãi trước xuất phát",
        amount_vnd=300_000,
        notes=None,
        evidence_filename="ev.png",
        evidence_bytes=png_bytes,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    with pytest.raises(BusinessRuleViolationError, match="SAL-08"):
        svc.cancel_order(sur_detail.order_code, reason="Hủy khi phụ phí PENDING", version=sur_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    # Reject surcharge -> now eligible to cancel!
    sur_svc.review_surcharge(
        sur_item.surcharge_code,
        decision=SurchargeStatus.REJECTED.value,
        review_notes="Không phát sinh thực tế",
        version=sur_item.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    cancelled_after_rejected_sur = svc.cancel_order(
        sur_detail.order_code,
        reason="Hủy đơn khi phụ phí đã bị MGR từ chối",
        version=sur_detail.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert cancelled_after_rejected_sur.status == ServiceOrderStatus.CANCELLED.value

    # APPROVED surcharge -> blocked
    sur_app_detail = cancellation_order_factory("WAREHOUSE", with_booking=False)
    sur2 = sur_svc.create_surcharge(
        sur_app_detail.order_code,
        reason="Phụ phí kiểm đếm trước nhập",
        amount_vnd=200_000,
        notes=None,
        evidence_filename="ev2.png",
        evidence_bytes=png_bytes,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    sur_svc.review_surcharge(
        sur2.surcharge_code,
        decision=SurchargeStatus.APPROVED.value,
        review_notes="Chấp nhận phụ phí",
        version=sur2.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    with pytest.raises(BusinessRuleViolationError, match="SAL-08"):
        svc.cancel_order(sur_app_detail.order_code, reason="Hủy dù có phụ phí APPROVED", version=sur_app_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    # 4. Mandatory reason (NFR-12) & MGR reject proposal + optimistic lock conflict
    rej_detail = cancellation_order_factory("FREIGHT", with_booking=False)
    with pytest.raises(BusinessRuleViolationError, match="NFR-12"):
        svc.cancel_order(rej_detail.order_code, reason="   ", version=rej_detail.version, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")

    prop = svc.propose_cancellation(
        rej_detail.order_code,
        reason="Khách tạm hoãn lấy hàng",
        impact_summary=None,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    rejected = svc.reject_cancellation_request(
        prop.cancellation_code,
        review_notes="Khách đã xác nhận giữ nguyên lịch giao cũ",
        version=prop.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert rejected.status == OrderCancellationRequestStatus.REJECTED.value
    with pytest.raises(ConcurrencyConflictError):
        svc.reject_cancellation_request(
            prop.cancellation_code,
            review_notes="Thao tác trùng lặp phiên bản cũ",
            version=prop.version,
            actor_user_id=mgr.id,
            actor_username=mgr.username,
            actor_role="MGR",
        )
    # Order remains CONFIRMED, stale cancel version raises ConcurrencyConflictError
    with pytest.raises(ConcurrencyConflictError):
        svc.cancel_order(rej_detail.order_code, reason="Hủy với version cũ", version=999, actor_user_id=mgr.id, actor_username=mgr.username, actor_role="MGR")


def test_br05_source_request_preserved_and_nfr01_rbac_strict(
    db_session: Session, seed_test_users, cancellation_order_factory
):
    from datetime import date, timedelta
    from decimal import Decimal
    import pytest
    from src.core.exceptions import BusinessRuleViolationError
    from src.core.security import PermissionDeniedError
    from src.models.service_request import ServiceRequest, ServiceRequestStatus
    from src.schemas.quote import QuoteLineInput
    from src.services.quote_service import QuoteService

    sal = seed_test_users["sal"]
    mgr = seed_test_users["mgr"]
    svc = OrderCancellationService(db_session)

    detail = cancellation_order_factory("RENTAL", with_booking=True)
    # 1. NFR-01 RBAC: non-SAL cannot propose, non-MGR cannot cancel or reject
    for role in ("MGR", "DSP", "WHS", "FIN", "ADM"):
        with pytest.raises(PermissionDeniedError):
            svc.propose_cancellation(
                detail.order_code,
                reason="Vai trò không hợp lệ gửi đề xuất",
                actor_user_id=1,
                actor_username=role.lower(),
                actor_role=role,
            )

    prop = svc.propose_cancellation(
        detail.order_code,
        reason="Đề xuất hợp lệ từ SAL",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    for role in ("SAL", "DSP", "WHS", "FIN", "ADM"):
        with pytest.raises(PermissionDeniedError):
            svc.reject_cancellation_request(
                prop.cancellation_code,
                review_notes="Không phải MGR từ chối",
                version=prop.version,
                actor_user_id=1,
                actor_username=role.lower(),
                actor_role=role,
            )
        with pytest.raises(PermissionDeniedError):
            svc.cancel_order(
                detail.order_code,
                reason="Không phải MGR hủy đơn",
                version=detail.version,
                actor_user_id=1,
                actor_username=role.lower(),
                actor_role=role,
            )

    # 2. MGR cancels; source ServiceRequest stays CONFIRMED and BR-05 blocks re-quoting/re-ordering
    cancelled = svc.cancel_order(
        detail.order_code,
        reason="Quản lý hủy đơn thuê xe đúng quy trình",
        version=detail.version,
        actor_user_id=mgr.id,
        actor_username=mgr.username,
        actor_role="MGR",
    )
    assert cancelled.status == ServiceOrderStatus.CANCELLED.value
    req_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == detail.request_code).one()
    assert req_row.status == ServiceRequestStatus.CONFIRMED.value
    assert req_row.order_code == detail.order_code

    with pytest.raises(BusinessRuleViolationError):
        QuoteService(db_session).create_draft_quote(
            request_code=detail.request_code,
            scope_summary="Cố báo giá lại trên yêu cầu đã hủy đơn",
            expected_schedule_summary="05/12/2026",
            valid_until=date.today() + timedelta(days=5),
            conditions="Không VAT",
            internal_notes=None,
            lines=[QuoteLineInput(description="Cước", unit="Lượt", quantity=Decimal("1"), unit_price_vnd=5000000)],
            actor_user_id=sal.id,
            actor_username=sal.username,
        )

    # Re-confirming locked quote does not create a second order (returns idempotent replay or rejects)
    reconfirm = ServiceOrderService(db_session).confirm_quote_and_create_order(
        detail.locked_quote_code,
        payment_due_date=date.today() + timedelta(days=10),
        quote_version=detail.locked_quote_version,
        feedback_content="Thử xác nhận lại",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert reconfirm.idempotent_replay is True
    assert reconfirm.order_code == detail.order_code
    assert db_session.query(ServiceOrder).filter(ServiceOrder.service_request_id == req_row.id).count() == 1



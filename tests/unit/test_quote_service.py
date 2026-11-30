from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pymupdf
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.customer import CustomerStatus
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _prepare_clarifying_request(db: Session, sal_user_id: int) -> tuple[str, int, ServiceRequestService]:
    seed_public_contents(db)
    seed_demo_customers(db)
    pub = ServiceRequestService(db)
    intake = ServiceRequestIntakeService(db)
    cust_svc = CustomerService(db)
    active_cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")

    created = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": active_cust[0].name,
            "contact_name": "Anh Tuấn",
            "phone": "0912345678",
            "customer_id": active_cust[0].id,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "KCN Amata, Đồng Nai",
            "cargo_description": "Máy móc đóng gói",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    clar = intake.transition_status(
        created.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=created.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    return clar.request_code, active_cust[0].id, pub


def test_quote_decimal_rounding_br03_draft_guards_and_version_lock(db_session: Session, seed_test_users):
    req_code, cust_id, _ = _prepare_clarifying_request(db_session, seed_test_users["sal"].id)
    intake = ServiceRequestIntakeService(db_session)
    qsvc = QuoteService(db_session)

    # Cannot create quote from NEW request
    new_req = intake.create_internal_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Khách Mới Chưa Rõ",
            "contact_name": "Chị Lan",
            "phone": "0912000111",
            "customer_id": cust_id,
            "desired_vehicle_type": "Xe 5 tấn",
            "expected_start_time": _future_iso(24),
            "expected_end_time": _future_iso(48),
            "rental_purpose": "Chở hàng sự kiện",
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    with pytest.raises(BusinessRuleViolationError, match="NEW"):
        qsvc.create_draft_quote(
            request_code=new_req.request_code,
            scope_summary="Thuê xe 5 tấn",
            expected_schedule_summary="Ngày mai",
            valid_until=date.today() + timedelta(days=5),
            conditions="Thanh toán trước 50%",
            internal_notes=None,
            lines=[QuoteLineInput(description="Phí thuê", unit="Ngày", quantity=Decimal("1"), unit_price_vnd=1000000)],
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Reject all-zero total per BR-03
    with pytest.raises(BusinessRuleViolationError, match="BR-03"):
        qsvc.create_draft_quote(
            request_code=req_code,
            scope_summary="Vận tải tuyến HCM - Đồng Nai",
            expected_schedule_summary="Dự kiến 2 ngày",
            valid_until=date.today() + timedelta(days=5),
            conditions="Giá chưa gồm VAT",
            internal_notes=None,
            lines=[QuoteLineInput(description="Khảo sát miễn phí", unit="Lần", quantity=Decimal("1"), unit_price_vnd=0)],
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Decimal 1.5 * 1,250,001 = 1,875,001.5 -> ROUND_HALF_UP -> 1,875,002 + free 0-price accessory line
    draft = qsvc.create_draft_quote(
        request_code=req_code,
        scope_summary="Vận chuyển thiết bị tuyến Quận 7 -> Amata",
        expected_schedule_summary="01/12/2026 - 02/12/2026",
        valid_until=date.today() + timedelta(days=5),
        conditions="Chưa bao gồm VAT; thanh toán trong 15 ngày.",
        internal_notes="Ghi chú chiết khấu nội bộ 3%",
        lines=[
            QuoteLineInput(
                description="Cước vận chuyển theo tấn",
                unit="Tấn",
                quantity=Decimal("1.5"),
                unit_price_vnd=1250001,
                notes="Xe 5 tấn thùng kín",
            ),
            QuoteLineInput(
                description="Hỗ trợ dây chằng miễn phí",
                unit="Bộ",
                quantity=Decimal("2"),
                unit_price_vnd=0,
            ),
        ],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert draft.status == "DRAFT"
    assert draft.version_number == 1
    assert draft.service_type == "FREIGHT"
    assert draft.lines[0].line_amount_vnd == 1875002
    assert draft.lines[1].line_amount_vnd == 0
    assert draft.total_amount_vnd == 1875002

    # Optimistic concurrency lock on DRAFT update
    with pytest.raises(ConcurrencyConflictError):
        qsvc.update_draft_quote(
            draft.quote_code,
            version=draft.version + 9,
            scope_summary=draft.scope_summary,
            expected_schedule_summary=draft.expected_schedule_summary,
            valid_until=date.today() + timedelta(days=5),
            conditions=draft.conditions,
            internal_notes=None,
            lines=[QuoteLineInput(description="Cước sửa", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=2000000)],
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Update DRAFT succeeds
    updated = qsvc.update_draft_quote(
        draft.quote_code,
        version=draft.version,
        scope_summary="Vận chuyển thiết bị trọn gói Quận 7 -> Amata",
        expected_schedule_summary=draft.expected_schedule_summary,
        valid_until=date.today() - timedelta(days=1),  # Set expired to test issuance block next
        conditions=draft.conditions,
        internal_notes="Ghi chú nội bộ mật",
        lines=[
            QuoteLineInput(description="Cước trọn gói", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=2500000),
        ],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert updated.total_amount_vnd == 2500000
    assert len(updated.lines) == 1


def test_quote_issue_superseding_expiration_and_pdf_tpl_sal_001(db_session: Session, seed_test_users):
    req_code, cust_id, _ = _prepare_clarifying_request(db_session, seed_test_users["sal"].id)
    qsvc = QuoteService(db_session)
    cust_svc = CustomerService(db_session)
    intake = ServiceRequestIntakeService(db_session)

    # Create draft v1 with expired date
    v1 = qsvc.create_draft_quote(
        request_code=req_code,
        scope_summary="Giao nhận nội địa v1",
        expected_schedule_summary="01/12/2026",
        valid_until=date.today() - timedelta(days=2),
        conditions="Điều kiện chuẩn",
        internal_notes="Lợi nhuận mục tiêu 18%",
        lines=[QuoteLineInput(description="Cước vận tải", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=3000000)],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    # Reject issuing expired draft
    with pytest.raises(BusinessRuleViolationError, match="hết hiệu lực"):
        qsvc.issue_quote(
            v1.quote_code,
            version=v1.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Extend valid_until to today (valid through 23:59:59 Asia/Ho_Chi_Minh per BR-04)
    today_hcm = datetime.now(HCM_TZ).date()
    v1 = qsvc.update_draft_quote(
        v1.quote_code,
        version=v1.version,
        scope_summary="Giao nhận nội địa v1 (hợp lệ)",
        expected_schedule_summary="01/12/2026",
        valid_until=today_hcm,
        conditions="Thanh toán chuyển khoản VND",
        internal_notes="Nội bộ 18%",
        lines=[QuoteLineInput(description="Cước vận tải HCM - Đồng Nai", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=3100000)],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )

    # Deactivate customer -> block issuance, then reactivate -> allow issuance
    cust_svc.change_status(cust_id, CustomerStatus.INACTIVE.value, "Kiểm tra chặn", actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")
    with pytest.raises(BusinessRuleViolationError, match="INACTIVE"):
        qsvc.issue_quote(v1.quote_code, version=v1.version, actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")

    cust_svc.change_status(cust_id, CustomerStatus.ACTIVE.value, "Mở lại", actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")

    issued_v1 = qsvc.issue_quote(
        v1.quote_code,
        version=v1.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert issued_v1.status == "SENT"
    assert issued_v1.effective_status == "SENT"
    assert intake.get_request_detail(req_code).status == ServiceRequestStatus.QUOTING.value

    # Cannot edit SENT quote
    with pytest.raises(BusinessRuleViolationError, match="DRAFT"):
        qsvc.update_draft_quote(
            issued_v1.quote_code,
            version=issued_v1.version,
            scope_summary="Sửa trộm",
            expected_schedule_summary="Mai",
            valid_until=today_hcm + timedelta(days=3),
            conditions="Sửa",
            internal_notes=None,
            lines=[QuoteLineInput(description="X", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=100)],
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Issuing v2 supersedes v1 per BR-04
    v2 = qsvc.create_draft_quote(
        request_code=req_code,
        scope_summary="Phương án tối ưu v2",
        expected_schedule_summary="02/12/2026",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Điều kiện mới v2",
        internal_notes="Mật khẩu nội bộ v2",
        lines=[QuoteLineInput(description="Cước trọn gói v2", unit="Chuyến", quantity=Decimal("2"), unit_price_vnd=1750000)],
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert v2.version_number == 2
    issued_v2 = qsvc.issue_quote(v2.quote_code, version=v2.version, actor_user_id=seed_test_users["sal"].id, actor_username="sal_test")
    assert issued_v2.status == "SENT"
    assert qsvc.get_quote_detail(issued_v1.quote_code).status == "SUPERSEDED"

    # Simulate valid_until passing yesterday on SENT quote -> EXPIRED on read (SRS 4.1)
    from src.models.quote import Quote

    q_row = db_session.query(Quote).filter(Quote.quote_code == issued_v2.quote_code).first()
    q_row.valid_until = today_hcm - timedelta(days=1)
    db_session.commit()
    db_session.expire_all()
    expired_view = qsvc.get_quote_detail(issued_v2.quote_code)
    assert expired_view.status == "SENT"
    assert expired_view.effective_status == "EXPIRED"
    assert expired_view.is_expired is True

    # PDF generation (TPL-SAL-001) contains quote details & hides internal_notes
    pdf_bytes, filename = qsvc.render_quote_pdf_bytes(issued_v2.quote_code)
    assert filename == f"BaoGia_{issued_v2.quote_code}_v2.pdf"
    assert pdf_bytes.startswith(b"%PDF")
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    extracted = "\n".join(page.get_text() for page in doc)
    doc.close()
    assert issued_v2.quote_code in extracted
    assert "v2" in extracted
    assert "3.500.000 VND" in extracted
    assert "Mật khẩu nội bộ v2" not in extracted

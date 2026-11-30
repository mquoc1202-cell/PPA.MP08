from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.seed import seed_public_contents
from src.models.public_content import PublicContent, PublicPageType, PublishStatus
from src.models.service_request import ServiceRequest
from src.schemas.cms_content import CmsContentCreateRequest, CmsContentUpdateRequest
from src.services.cms_content_service import CmsContentService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def test_cms_lifecycle_audit_log_xss_and_preserve_service_requests(db_session: Session, seed_test_users):
    """US1, US3, US4: Create/edit/publish/hide, NFR-12 XSS stripping, BR-17 audit trail, BR-16 ServiceRequest intact."""
    seed_public_contents(db_session)
    adm = seed_test_users["adm"]
    cms = CmsContentService(db_session)

    # Create a FREIGHT ServiceRequest before hiding FREIGHT service page
    req_receipt = ServiceRequestService(db_session).submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Bảo Toàn Yêu Cầu",
            "contact_name": "Anh Bảo",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": "cms_unit_preserve_01",
            "pickup_location": "HCM",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng mẫu",
            "estimated_weight_kg": 400,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="10.0.5.1",
    )

    # Create a new DRAFT page with unsafe script/onerror HTML (NFR-12)
    created = cms.create_content(
        CmsContentCreateRequest(
            slug="khuyen-mai-tet-2026",
            page_type="CUSTOM",
            title="Chính sách hỗ trợ mùa cao điểm",
            summary="Thông tin tham khảo cho khách hàng",
            body_html="<p><strong>Ưu tiên điều phối</strong><script>alert(1)</script><img src=x onerror=\"evil()\"></p>",
            reference_price_note="Từ 1.200.000 VND (tham khảo)",
            status="DRAFT",
            sort_order=25,
        ),
        actor_user_id=adm.id,
        actor_username=adm.username,
    )
    assert created.status == PublishStatus.DRAFT.value
    assert "<script>" not in created.body_html
    assert "onerror" not in created.body_html
    assert "<strong>Ưu tiên điều phối</strong>" in created.body_html
    assert len(created.audit_logs) == 1
    assert created.audit_logs[0].action == "CREATED"
    assert created.audit_logs[0].actor_username == adm.username

    # Duplicate slug rejected
    with pytest.raises(BusinessRuleViolationError):
        cms.create_content(
            CmsContentCreateRequest(
                slug="khuyen-mai-tet-2026",
                page_type="CUSTOM",
                title="Trùng slug",
                body_html="<p>Test</p>",
                status="DRAFT",
            ),
            actor_user_id=adm.id,
            actor_username=adm.username,
        )

    # Preview DRAFT page works for ADM with sanitized HTML
    preview = cms.get_preview(created.id)
    assert preview.is_published is False
    assert "CHẾ ĐỘ XEM TRƯỚC NỘI BỘ" in preview.preview_notice
    assert "<script>" not in preview.public_view.body_html

    # Transition DRAFT -> PUBLISHED -> HIDDEN records BR-17 audit trail
    published = cms.change_status(
        created.id, PublishStatus.PUBLISHED.value, actor_user_id=adm.id, actor_username=adm.username, reason="Duyệt xuất bản"
    )
    assert published.status == PublishStatus.PUBLISHED.value
    hidden = cms.change_status(
        created.id, PublishStatus.HIDDEN.value, actor_user_id=adm.id, actor_username=adm.username, reason="Hết thời gian chương trình"
    )
    assert [a.action for a in hidden.audit_logs] == ["HIDDEN", "PUBLISHED", "CREATED"]
    assert hidden.audit_logs[0].previous_status == "PUBLISHED"
    assert hidden.audit_logs[0].new_status == "HIDDEN"
    assert "(Asia/Ho_Chi_Minh)" in hidden.audit_logs[0].created_at_display

    # Hide one of the 3 services (FREIGHT) -> allowed when 2 remain, and ServiceRequest stays untouched (BR-16)
    freight_page = db_session.query(PublicContent).filter(
        PublicContent.page_type == PublicPageType.SERVICE.value,
        PublicContent.service_code == "FREIGHT",
    ).one()
    cms.change_status(freight_page.id, PublishStatus.HIDDEN.value, actor_user_id=adm.id, actor_username=adm.username)
    assert db_session.query(ServiceRequest).filter(ServiceRequest.request_code == req_receipt.request_code).one().status == "NEW"


def test_last_service_and_last_contact_guardrails(db_session: Session, seed_test_users):
    """US2 / FR-006 / FR-007: Cannot hide all 3 SERVICE pages or empty/hide the last CONTACT channel."""
    seed_public_contents(db_session)
    adm = seed_test_users["adm"]
    cms = CmsContentService(db_session)

    services = (
        db_session.query(PublicContent)
        .filter(
            PublicContent.page_type == PublicPageType.SERVICE.value,
            PublicContent.status == PublishStatus.PUBLISHED.value,
        )
        .order_by(PublicContent.id.asc())
        .all()
    )
    assert len(services) == 3

    # Hide first 2 services cleanly
    cms.change_status(services[0].id, PublishStatus.HIDDEN.value, actor_user_id=adm.id, actor_username=adm.username)
    cms.change_status(services[1].id, PublishStatus.DRAFT.value, actor_user_id=adm.id, actor_username=adm.username)

    # Attempting to hide the 3rd (last remaining PUBLISHED) service must fail
    with pytest.raises(BusinessRuleViolationError):
        cms.change_status(services[2].id, PublishStatus.HIDDEN.value, actor_user_id=adm.id, actor_username=adm.username)
    db_session.refresh(services[2])
    assert services[2].status == PublishStatus.PUBLISHED.value

    # Cannot hide the only PUBLISHED CONTACT page
    contact_page = db_session.query(PublicContent).filter(
        PublicContent.page_type == PublicPageType.CONTACT.value,
        PublicContent.status == PublishStatus.PUBLISHED.value,
    ).one()
    with pytest.raises(BusinessRuleViolationError):
        cms.change_status(contact_page.id, PublishStatus.HIDDEN.value, actor_user_id=adm.id, actor_username=adm.username)

    # Cannot update CONTACT page clearing BOTH hotline and email
    with pytest.raises(BusinessRuleViolationError):
        cms.update_content(
            contact_page.id,
            CmsContentUpdateRequest(
                slug=contact_page.slug,
                page_type="CONTACT",
                title=contact_page.title,
                body_html=contact_page.body_html,
                status="PUBLISHED",
                contact_hotline="",
                contact_email="",
            ),
            actor_user_id=adm.id,
            actor_username=adm.username,
        )

    # Keeping at least one valid contact channel (email only, hotline cleared) succeeds
    updated_contact = cms.update_content(
        contact_page.id,
        CmsContentUpdateRequest(
            slug=contact_page.slug,
            page_type="CONTACT",
            title=contact_page.title,
            body_html=contact_page.body_html,
            status="PUBLISHED",
            contact_hotline="",
            contact_email="support@freight-logistics.vn",
        ),
        actor_user_id=adm.id,
        actor_username=adm.username,
    )
    assert updated_contact.metadata["email"] == "support@freight-logistics.vn"

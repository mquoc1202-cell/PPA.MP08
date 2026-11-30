import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import EntityNotFoundError
from src.core.seed import seed_public_contents
from src.models.public_content import PublicContent, PublicPageType, PublishStatus
from src.services.public_content_service import PublicContentService, PRICE_DISCLAIMER_TEXT


def test_sanitize_html_strips_xss_vectors():
    """NFR-12: Dangerous tags, event handlers, and javascript: URIs must be removed."""
    dirty = (
        '<p onclick="alert(1)">Thông tin <strong>hợp lệ</strong></p>'
        '<script>alert("xss")</script>'
        '<iframe src="https://evil.example"></iframe>'
        '<img src=x onerror="steal()">'
        '<a href="javascript:alert(2)" onclick="evil()">Click</a>'
        '<a href="https://example.com" target="_blank">Safe</a>'
    )
    clean = PublicContentService.sanitize_html(dirty)

    assert "<script" not in clean.lower()
    assert "alert(" not in clean
    assert "<iframe" not in clean.lower()
    assert "<img" not in clean.lower()
    assert "onclick" not in clean.lower()
    assert "onerror" not in clean.lower()
    assert "javascript:" not in clean.lower()
    assert "<p>Thông tin <strong>hợp lệ</strong></p>" in clean
    assert '<a href="https://example.com" target="_blank" rel="noopener noreferrer">Safe</a>' in clean


def test_publish_gate_blocks_draft_and_hidden(db_session: Session):
    """FR-003: DRAFT and HIDDEN entries must never be returned by public service methods."""
    seed_public_contents(db_session)
    service = PublicContentService(db_session)

    published = service.get_published_page_by_slug("about")
    assert published.slug == "about"

    with pytest.raises(EntityNotFoundError):
        service.get_published_page_by_slug("khuyen-mai-nhap")

    with pytest.raises(EntityNotFoundError):
        service.get_published_page_by_slug("dich-vu-cu-an")


def test_public_dto_omits_internal_audit_fields_and_adds_disclaimer(db_session: Session):
    """BR-18 & FR-004: updated_by must not appear in PublicContentView; price disclaimer auto-attaches."""
    seed_public_contents(db_session)
    service = PublicContentService(db_session)

    freight = service.get_published_service_by_slug("van-tai-noi-dia")
    dumped = freight.model_dump()

    assert "updated_by" not in dumped
    assert "status" not in dumped
    assert freight.reference_price_note is not None
    assert freight.price_disclaimer == PRICE_DISCLAIMER_TEXT


def test_service_request_entry_preselection(db_session: Session):
    """FR-006: Valid service codes map to pre-selected service label; unknown codes fall back cleanly."""
    seed_public_contents(db_session)
    service = PublicContentService(db_session)

    entry_freight = service.get_service_request_entry("freight")
    assert entry_freight.selected_service == "FREIGHT"
    assert "Vận Tải" in (entry_freight.service_label or "")

    entry_invalid = service.get_service_request_entry("UNKNOWN_SVC")
    assert entry_invalid.selected_service is None
    assert entry_invalid.service_label is None


def test_hidden_service_not_returned_in_service_list(db_session: Session):
    """FR-003: Unpublished SERVICE entries must be excluded from list_published_services()."""
    seed_public_contents(db_session)
    draft_service = PublicContent(
        slug="van-tai-nhap",
        page_type=PublicPageType.SERVICE.value,
        service_code=None,
        title="Dịch vụ nháp",
        summary="Chưa công bố",
        body_html="<p>Nháp</p>",
        status=PublishStatus.DRAFT.value,
        sort_order=99,
        updated_by="admin_test",
    )
    db_session.add(draft_service)
    db_session.flush()

    service = PublicContentService(db_session)
    slugs = [item.slug for item in service.list_published_services()]
    assert "van-tai-nhap" not in slugs
    assert {"van-tai-noi-dia", "thue-xe-tu-lai", "kho-luu-ngan-han"}.issubset(set(slugs))

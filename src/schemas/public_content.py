from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PublicContentView(BaseModel):
    """
    Read-only public view DTO (BR-18 compliant).
    Maps PublicContent.slug, page_type, service_code, title, summary, body_html,
    reference_price_note, and parsed metadata_json while omitting internal fields
    such as PublicContent.updated_by.
    """

    slug: str
    page_type: str
    service_code: Optional[str] = None
    title: str
    summary: Optional[str] = None
    body_html: str
    reference_price_note: Optional[str] = None
    price_disclaimer: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PublicHomeContext(BaseModel):
    """Aggregated public view data for the landing page (/)."""

    hero: Optional[PublicContentView] = None
    about_summary: Optional[PublicContentView] = None
    services: List[PublicContentView] = Field(default_factory=list)
    process_preview: Optional[PublicContentView] = None
    contact: Optional[PublicContentView] = None


class ServiceRequestEntryView(BaseModel):
    """View model for pre-PUB-02 service request navigation (/requests/new)."""

    selected_service: Optional[str] = None
    service_label: Optional[str] = None
    service_summary: Optional[str] = None
    contact: Optional[PublicContentView] = None

from typing import List, Optional, Tuple
from sqlalchemy import or_
from sqlalchemy.orm import Session
from src.models.public_content import PublicContent, PublicPageType, PublishStatus
from src.repositories.base import BaseRepository


class PublicContentRepository(BaseRepository[PublicContent]):
    """Data access layer for public website contents enforcing PUBLISHED-only public queries."""

    def __init__(self, db: Session):
        super().__init__(PublicContent, db)

    def get_published_by_slug(self, slug: str) -> Optional[PublicContent]:
        """Return a single PUBLISHED content item by slug, or None if missing/draft/hidden."""
        return (
            self.db.query(PublicContent)
            .filter(
                PublicContent.slug == slug,
                PublicContent.status == PublishStatus.PUBLISHED.value,
            )
            .first()
        )

    def get_published_first_by_type(self, page_type: PublicPageType) -> Optional[PublicContent]:
        """Return the primary PUBLISHED content item for a given page_type ordered by sort_order."""
        return (
            self.db.query(PublicContent)
            .filter(
                PublicContent.page_type == page_type.value,
                PublicContent.status == PublishStatus.PUBLISHED.value,
            )
            .order_by(PublicContent.sort_order.asc(), PublicContent.id.asc())
            .first()
        )

    def list_published_by_type(self, page_type: PublicPageType) -> List[PublicContent]:
        """Return all PUBLISHED items for a given page_type ordered by sort_order."""
        return (
            self.db.query(PublicContent)
            .filter(
                PublicContent.page_type == page_type.value,
                PublicContent.status == PublishStatus.PUBLISHED.value,
            )
            .order_by(PublicContent.sort_order.asc(), PublicContent.id.asc())
            .all()
        )

    def get_published_service_by_code(self, service_code: str) -> Optional[PublicContent]:
        """Return PUBLISHED service entry matching service_code."""
        return (
            self.db.query(PublicContent)
            .filter(
                PublicContent.page_type == PublicPageType.SERVICE.value,
                PublicContent.service_code == service_code,
                PublicContent.status == PublishStatus.PUBLISHED.value,
            )
            .order_by(PublicContent.sort_order.asc(), PublicContent.id.asc())
            .first()
        )

    def get_by_id(self, content_id: int) -> Optional[PublicContent]:
        """Return PublicContent row by ID regardless of publication status (ADM CMS)."""
        return self.db.query(PublicContent).filter(PublicContent.id == content_id).first()

    def get_by_slug_any_status(self, slug: str) -> Optional[PublicContent]:
        """Return PublicContent row matching slug across DRAFT/PUBLISHED/HIDDEN."""
        return self.db.query(PublicContent).filter(PublicContent.slug == slug).first()

    def list_for_cms(
        self,
        *,
        page_type: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[PublicContent], int]:
        """Paginated filterable list for ADM CMS (NFR-06)."""
        query = self.db.query(PublicContent)
        if page_type:
            query = query.filter(PublicContent.page_type == page_type)
        if status:
            query = query.filter(PublicContent.status == status)
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    PublicContent.title.ilike(term),
                    PublicContent.slug.ilike(term),
                )
            )
        total = query.count()
        items = (
            query.order_by(PublicContent.sort_order.asc(), PublicContent.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def count_published_by_type_excluding(self, page_type: str, exclude_id: Optional[int] = None) -> int:
        """Count remaining PUBLISHED rows of a given page_type excluding exclude_id."""
        query = self.db.query(PublicContent).filter(
            PublicContent.page_type == page_type,
            PublicContent.status == PublishStatus.PUBLISHED.value,
        )
        if exclude_id is not None:
            query = query.filter(PublicContent.id != exclude_id)
        return query.count()

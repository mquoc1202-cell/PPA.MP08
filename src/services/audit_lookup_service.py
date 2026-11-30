import html
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.repositories.audit_lookup_repo import AuditLookupRepository, RawAuditRow
from src.schemas.audit_lookup import UnifiedAuditEntry
from src.schemas.auth import UserSession

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_SENSITIVE_PATTERN = re.compile(
    r"(password_hash|password|secret_key|lookup_token|token_hash)\s*[:=]\s*\S+",
    re.IGNORECASE,
)


def sanitize_audit_text(value: Optional[str]) -> Optional[str]:
    """Escape HTML/script payloads and mask accidental secret/token patterns (NFR-08)."""
    if value is None:
        return None
    masked = _SENSITIVE_PATTERN.sub(r"\1=***", value)
    # Strip <script ...>...</script> tags and escape remaining HTML brackets
    no_script = re.sub(r"<\s*/?\s*script[^>]*>", "", masked, flags=re.IGNORECASE)
    return html.escape(no_script, quote=True)


class AuditLookupService:
    """Service providing read-only, sanitized, timezone-aware audit lookup (ADM-04)."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = AuditLookupRepository(db)

    def _resolve_source_url(self, row: RawAuditRow, current_user: UserSession) -> Optional[str]:
        et = row.entity_type
        if et in ("REQUEST", "QUOTE", "ORDER"):
            if not current_user.has_any_role(["SAL", "MGR"]):
                return None
            if et == "REQUEST":
                return f"/sales/requests/{row.entity_code}"
            if et == "QUOTE":
                return f"/sales/quotes/{row.entity_code}"
            return f"/sales/orders/{row.entity_code}"
        if et == "TRIP":
            if current_user.has_any_role(["DSP", "SAL", "MGR"]) and row.entity_id:
                return f"/trips/{row.entity_id}"
            return None
        if et == "RENTAL":
            if current_user.has_any_role(["DSP", "SAL", "MGR"]):
                return f"/rentals/{row.entity_code}"
            return None
        if et == "WAREHOUSE_LOT":
            if current_user.has_any_role(["WHS", "SAL", "MGR"]):
                return f"/warehouse-lots/{row.entity_code}"
            return None
        if et == "PAYMENT":
            if current_user.has_any_role(["FIN", "SAL", "MGR"]):
                return f"/finance/receivables/{row.entity_code}"
            return None
        if et == "ACCOUNT":
            if current_user.has_any_role(["ADM"]) and row.entity_id:
                return f"/admin/users/{row.entity_id}"
            return None
        if et == "CATALOG":
            if current_user.has_any_role(["ADM"]):
                return "/admin/catalogs"
            return None
        if et == "CMS":
            if current_user.has_any_role(["ADM"]) and row.entity_id:
                return f"/admin/public-contents/{row.entity_id}/edit"
            return None
        return None

    def _to_vn_str(self, dt_utc_naive: datetime) -> str:
        aware_utc = dt_utc_naive.replace(tzinfo=timezone.utc)
        return aware_utc.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")

    def search_audit_logs(
        self,
        *,
        current_user: UserSession,
        entity_type: Optional[str] = None,
        entity_code: Optional[str] = None,
        actor: Optional[str] = None,
        action: Optional[str] = None,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[UnifiedAuditEntry], int]:
        if from_date and to_date and from_date > to_date:
            raise BusinessRuleViolationError("Ngày bắt đầu (from_date) không được lớn hơn ngày kết thúc (to_date).")

        from_utc: Optional[datetime] = None
        to_utc: Optional[datetime] = None
        if from_date:
            local_start = datetime.combine(from_date, time.min, tzinfo=VN_TZ)
            from_utc = local_start.astimezone(timezone.utc).replace(tzinfo=None)
        if to_date:
            local_end = datetime.combine(to_date, time.max, tzinfo=VN_TZ)
            to_utc = local_end.astimezone(timezone.utc).replace(tzinfo=None)

        et_filter = entity_type.strip().upper() if entity_type and entity_type.strip() else None
        ec_filter = entity_code.strip().lower() if entity_code and entity_code.strip() else None
        actor_filter = actor.strip().lower() if actor and actor.strip() else None
        action_filter = action.strip().lower() if action and action.strip() else None

        raw_rows = self.repo.fetch_all_entries()
        filtered: List[RawAuditRow] = []
        for r in raw_rows:
            if et_filter and r.entity_type != et_filter:
                continue
            if ec_filter and ec_filter not in (r.entity_code or "").lower():
                continue
            if actor_filter and actor_filter not in (r.actor_username or "").lower():
                continue
            if action_filter and action_filter not in (r.action or "").lower():
                continue
            if from_utc and r.created_at_utc < from_utc:
                continue
            if to_utc and r.created_at_utc > to_utc:
                continue
            filtered.append(r)

        filtered.sort(key=lambda x: x.created_at_utc, reverse=True)
        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        page_rows = filtered[start : start + page_size]

        entries = [
            UnifiedAuditEntry(
                audit_category="BUSINESS_AUDIT",
                source_table=r.source_table,
                entity_type=r.entity_type,
                entity_code=sanitize_audit_text(r.entity_code) or "",
                action=sanitize_audit_text(r.action) or "",
                actor_username=sanitize_audit_text(r.actor_username),
                before_value=sanitize_audit_text(r.before_value),
                after_value=sanitize_audit_text(r.after_value),
                reason=sanitize_audit_text(r.reason),
                source_url=self._resolve_source_url(r, current_user),
                created_at_utc=r.created_at_utc,
                created_at_vn=self._to_vn_str(r.created_at_utc),
            )
            for r in page_rows
        ]
        return entries, total

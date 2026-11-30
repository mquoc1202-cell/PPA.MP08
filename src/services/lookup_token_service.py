import hashlib
import hmac
import secrets
from datetime import timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.models.lookup_token import LookupTokenAction, LookupTokenStatus
from src.models.service_request import ServiceRequest
from src.repositories.lookup_token_repo import LookupTokenRepository
from src.repositories.service_request_repo import ServiceRequestRepository
from src.schemas.lookup_token import (
    SalRequestTokenSummary,
    SalTokenAuditItem,
    SalTokenReissueResponse,
)

logger = get_logger("lookup_token_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class LookupTokenService:
    """
    Manages >= 128-bit cryptographic lookup tokens (192-bit entropy via secrets.token_urlsafe(24)),
    one-way SHA-256 hashing, and SAL-only revocation/re-issuance (NFR-03, NFR-08, BR-17).
    NEVER logs raw tokens or token hashes.
    """

    def __init__(self, db: Session):
        self.token_repo = LookupTokenRepository(db)
        self.request_repo = ServiceRequestRepository(db)

    @staticmethod
    def generate_raw_token() -> str:
        """Generate a 192-bit (24-byte) cryptographically random URL-safe token (>= 128 bit)."""
        return secrets.token_urlsafe(24)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        """Compute one-way SHA-256 hex digest (64 chars) of the raw lookup token."""
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def verify_token(cls, raw_token: str, stored_hash: str) -> bool:
        """Constant-time verification of a candidate token against a stored SHA-256 hash."""
        if not raw_token or not stored_hash:
            return False
        candidate_hash = cls.hash_token(raw_token.strip())
        return hmac.compare_digest(candidate_hash, stored_hash)

    @staticmethod
    def _format_hcm(dt) -> Optional[str]:
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M:%S (Asia/Ho_Chi_Minh)")

    @staticmethod
    def _validate_reason(reason: Optional[str]) -> str:
        cleaned = (reason or "").strip()
        if len(cleaned) < 3:
            raise BusinessRuleViolationError("Vui lòng nhập lý do xác minh thủ công tối thiểu 3 ký tự.")
        if len(cleaned) > 500:
            raise BusinessRuleViolationError("Lý do không được vượt quá 500 ký tự.")
        return cleaned

    def _get_request_or_404(self, request_code: str) -> ServiceRequest:
        code = (request_code or "").strip().upper()
        req = self.request_repo.get_by_request_code(code)
        if req is None:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu với mã '{request_code}'.")
        return req

    def issue_initial_token(
        self,
        service_request_id: int,
        *,
        actor_user_id: Optional[int] = None,
        actor_username: str = "PUBLIC_WEBSITE",
        reason: str = "Cấp tự động khi tiếp nhận yêu cầu từ website công khai",
    ) -> str:
        """
        Issue the initial 192-bit lookup token upon successful ServiceRequest creation.
        Returns plaintext token once; stores ONLY SHA-256 hash + ISSUED audit row.
        """
        raw_token = self.generate_raw_token()
        token_hash = self.hash_token(raw_token)
        self.token_repo.issue_token_atomic(
            service_request_id=service_request_id,
            token_hash=token_hash,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            action=LookupTokenAction.ISSUED,
            reason=reason,
        )
        logger.info("Issued initial lookup token hash for service_request_id=%s", service_request_id)
        return raw_token

    def get_sal_token_status(self, request_code: str) -> SalRequestTokenSummary:
        """Build SAL token status and audit history view (no raw token or hash exposed)."""
        req = self._get_request_or_404(request_code)
        latest = self.token_repo.get_latest_by_request_id(req.id)
        active = self.token_repo.get_active_by_request_id(req.id)
        logs = self.token_repo.list_audit_logs_by_request_id(req.id)

        if active is not None:
            status_label = LookupTokenStatus.ACTIVE.value
        elif latest is not None:
            status_label = latest.status
        else:
            status_label = "NONE"

        audit_items = [
            SalTokenAuditItem(
                action=row.action,
                actor_username=row.actor_username,
                verification_method=row.verification_method,
                reason=row.reason,
                created_at_display=self._format_hcm(row.created_at) or "",
            )
            for row in logs
        ]

        return SalRequestTokenSummary(
            request_code=req.request_code,
            service_type=req.service_type,
            request_status=req.status,
            customer_name=req.customer_name,
            active_token_status=status_label,
            last_issued_at_display=self._format_hcm(latest.issued_at) if latest else None,
            last_revoked_at_display=self._format_hcm(latest.revoked_at) if latest else None,
            audit_logs=audit_items,
        )

    def reissue_token_by_sal(
        self,
        request_code: str,
        actor_user_id: int,
        actor_username: str,
        reason: str,
        verification_method: Optional[str] = None,
    ) -> SalTokenReissueResponse:
        """Revoke any existing ACTIVE token and issue a fresh 192-bit token for SAL."""
        req = self._get_request_or_404(request_code)
        clean_reason = self._validate_reason(reason)
        clean_method = verification_method.strip()[:200] if verification_method and verification_method.strip() else None

        raw_token = self.generate_raw_token()
        token_hash = self.hash_token(raw_token)
        self.token_repo.issue_token_atomic(
            service_request_id=req.id,
            token_hash=token_hash,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            action=LookupTokenAction.REISSUED,
            reason=clean_reason,
            verification_method=clean_method,
        )
        logger.info(
            "SAL '%s' reissued lookup token for request %s",
            actor_username,
            req.request_code,
        )
        summary = self.get_sal_token_status(req.request_code)
        return SalTokenReissueResponse(
            request_code=req.request_code,
            lookup_token=raw_token,
            summary=summary,
        )

    def revoke_token_by_sal(
        self,
        request_code: str,
        actor_user_id: int,
        actor_username: str,
        reason: str,
    ) -> SalRequestTokenSummary:
        """Revoke currently ACTIVE token for a ServiceRequest after manual verification."""
        req = self._get_request_or_404(request_code)
        clean_reason = self._validate_reason(reason)

        revoked_count = self.token_repo.revoke_active_tokens_atomic(
            service_request_id=req.id,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_reason,
        )
        if revoked_count == 0:
            raise BusinessRuleViolationError("Yêu cầu này hiện không có token ACTIVE để thu hồi.")

        logger.info(
            "SAL '%s' revoked %d lookup token(s) for request %s",
            actor_username,
            revoked_count,
            req.request_code,
        )
        return self.get_sal_token_status(req.request_code)

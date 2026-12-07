import json
import logging
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIFeedbackStatus, AIInteractionLog
from src.models.duplicate_check_candidate import (
    DuplicateCheckCandidate,
    DuplicateDecisionStatus,
)
from src.models.request_normalization import NormalizationReviewStatus
from src.models.service_request import ServiceRequest
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_sri02 import (
    DuplicateCandidateItem,
    DuplicateCheckResponse,
    DuplicateMetricsResponse,
)
from src.services.ai_gateway import AIGateway

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "sri02-v1.0"
SCORE_THRESHOLD = 0.35
MAX_CANDIDATES = 5
LOOKBACK_DAYS = 30

_TOKEN_RE = re.compile(r"[0-9a-zA-Z]+")

_GEMINI_SRI02_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "notes_by_code": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "request_code": {"type": "string"},
                    "semantic_reason": {"type": "string"},
                },
                "required": ["request_code", "semantic_reason"],
            },
        }
    },
    "required": ["notes_by_code"],
}


class SRI02DuplicateService:
    """
    SRI-02: Duplicate & Related ServiceRequest Detection (01_AI_Requirements.pdf).
    - Reuses AI Foundation (AIGateway, AIRepository, AIInteractionLog)
    - Returns at most 5 candidates with clear match reasons
    - Strictly never auto-merges ServiceRequests or Customers (Stage 1 BR-16)
    - Records SAL decisions (CONFIRMED_DUPLICATE, LINKED_FOLLOWUP, NOT_DUPLICATE) as feedback
    """

    def __init__(self, db: Session, *, gateway: Optional[AIGateway] = None):
        self.db = db
        self.repo = AIRepository(db)
        self.gateway = gateway or AIGateway()

    @staticmethod
    def _format_hcm(dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M")

    def _effective_text(self, req: ServiceRequest) -> str:
        """Prefer accepted/edited SRI-01 normalized text when available, else raw request fields."""
        norm = self.repo.get_latest_normalization_for_request(req.id)
        if norm and norm.review_status in (
            NormalizationReviewStatus.ACCEPTED.value,
            NormalizationReviewStatus.EDITED.value,
        ):
            base = norm.final_text or norm.normalized_text
        else:
            base = req.notes or ""
        try:
            details = json.loads(req.service_details_json or "{}")
            extra = " ".join(
                str(details.get(k) or "")
                for k in (
                    "pickup_location",
                    "dropoff_location",
                    "cargo_description",
                    "desired_vehicle_type",
                    "rental_purpose",
                )
            )
        except Exception:
            extra = ""
        return f"{base} {extra}".strip()

    @staticmethod
    def _fold_vietnamese_accents(text: str) -> str:
        """Normalize accented and unaccented Vietnamese text to ASCII base letters for matching."""
        nfd = unicodedata.normalize("NFD", text or "")
        stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
        return stripped.replace("đ", "d").replace("Đ", "D")

    @classmethod
    def _tokenize(cls, text: str) -> Set[str]:
        folded = cls._fold_vietnamese_accents(text)
        return {t.lower() for t in _TOKEN_RE.findall(folded) if len(t) >= 2}

    def _score_pair(
        self, src: ServiceRequest, src_tokens: Set[str], cand: ServiceRequest
    ) -> Tuple[float, List[str]]:
        score = 0.0
        reasons: List[str] = []

        contact_score = 0.0
        if src.phone_normalized and src.phone_normalized == cand.phone_normalized:
            contact_score += 0.35
            reasons.append("Trùng số điện thoại liên hệ")
        if (
            src.email
            and cand.email
            and src.email.strip().lower() == cand.email.strip().lower()
        ):
            contact_score += 0.15
            reasons.append("Trùng email liên hệ")
        score += min(0.40, contact_score)

        if src.service_type == cand.service_type:
            score += 0.15
            reasons.append(f"Cùng loại dịch vụ {src.service_type}")

        if src.created_at and cand.created_at:
            delta_sec = abs((src.created_at - cand.created_at).total_seconds())
            if delta_sec <= 48 * 3600:
                score += 0.15
                reasons.append("Gửi trong vòng 48 giờ gần nhau")
            elif delta_sec <= 7 * 86400:
                score += 0.08
                reasons.append("Gửi trong vòng 7 ngày gần nhau")

        cand_tokens = self._tokenize(self._effective_text(cand))
        if src_tokens and cand_tokens:
            inter = len(src_tokens & cand_tokens)
            union = len(src_tokens | cand_tokens)
            jaccard = inter / union if union > 0 else 0.0
            if jaccard >= 0.2:
                score += round(min(0.30, jaccard * 0.45), 4)
                reasons.append("Địa điểm hoặc nội dung hàng hóa tương đồng")

        return round(min(1.0, score), 4), reasons

    def _to_candidate_item(
        self, row: DuplicateCheckCandidate, cand_req: ServiceRequest
    ) -> DuplicateCandidateItem:
        reasons = json.loads(row.match_reasons_json or "[]")
        return DuplicateCandidateItem(
            id=row.id,
            candidate_request_code=cand_req.request_code,
            candidate_status=cand_req.status,
            candidate_service_type=cand_req.service_type,
            candidate_customer_name=cand_req.customer_name,
            candidate_phone=cand_req.phone_raw,
            similarity_score=round(float(row.similarity_score), 4),
            match_reasons=[str(r) for r in reasons],
            decision_status=row.decision_status,
            decision_note=row.decision_note,
            decided_by_username=row.decided_by_username,
            decided_at_display=self._format_hcm(row.decided_at),
            version=row.version,
        )

    def get_latest_candidates(self, request_code: str) -> List[DuplicateCandidateItem]:
        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            return []
        rows = self.repo.list_latest_duplicates_for_request(req.id)
        items: List[DuplicateCandidateItem] = []
        for r in rows:
            cand = (
                self.db.query(ServiceRequest)
                .filter(ServiceRequest.id == r.candidate_request_id)
                .first()
            )
            if cand:
                items.append(self._to_candidate_item(r, cand))
        return items

    def get_latest_check_meta(self, request_code: str) -> Optional[Dict[str, Any]]:
        """Return latest SRI-02 execution metadata for UI status badges."""
        log_row = self.repo.get_latest_interaction_for_entity(
            use_case_code="SRI-02", entity_code=request_code
        )
        if not log_row:
            return None
        return {
            "interaction_code": log_row.interaction_code,
            "model_name": log_row.model_name,
            "pipeline_version": log_row.pipeline_version,
            "used_fallback": bool(log_row.used_fallback),
            "status": log_row.status,
            "latency_ms": int(log_row.latency_ms or 0),
            "created_at_display": self._format_hcm(log_row.created_at) or "",
        }

    def check_duplicates(
        self,
        request_code: str,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> DuplicateCheckResponse:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được kiểm tra trùng SRI-02.")

        src = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not src:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")

        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=LOOKBACK_DAYS)
        pool = (
            self.db.query(ServiceRequest)
            .filter(
                ServiceRequest.id != src.id,
                ServiceRequest.created_at >= cutoff,
            )
            .order_by(ServiceRequest.created_at.desc())
            .limit(200)
            .all()
        )

        src_text = self._effective_text(src)
        src_tokens = self._tokenize(src_text)
        scored: List[Tuple[ServiceRequest, float, List[str]]] = []
        for cand in pool:
            sc, reasons = self._score_pair(src, src_tokens, cand)
            if sc >= SCORE_THRESHOLD and reasons:
                scored.append((cand, sc, reasons))

        scored.sort(key=lambda x: (-x[1], -x[0].id))
        top_k = scored[:MAX_CANDIDATES]

        # Run through AI Foundation Gateway (supports SRI02_ENABLED kill switch & optional Gemini explanation)
        src_summary = self.gateway.minimize_pii_for_log(src_text, max_len=160)
        summary_lines = [f"Yêu cầu nguồn {src.request_code} ({src.service_type}): {src_summary}"] if top_k else []
        for c, sc, rs in top_k:
            cand_summary = self.gateway.minimize_pii_for_log(self._effective_text(c), max_len=160)
            summary_lines.append(
                f"{c.request_code}: {c.service_type} | score={sc} | {'; '.join(rs)} | nội dung={cand_summary}"
            )
        gw_res = self.gateway.run_structured(
            use_case_code="SRI-02",
            system_instruction=(
                "Bạn là trợ lý SRI-02 phân tích lý do trùng/liên quan giữa các yêu cầu dịch vụ vận tải tiếng Việt. "
                "Dựa vào dữ liệu được cung cấp (có thể có dấu hoặc không dấu), chỉ giải thích ngắn gọn bằng tiếng Việt "
                "lý do khớp về tuyến đường, hàng hóa hoặc thông tin liên hệ cho từng mã ứng viên, tuyệt đối không tự gộp hồ sơ."
            ),
            user_data="\n".join(summary_lines) if summary_lines else "Không có ứng viên nghi trùng.",
            response_schema=_GEMINI_SRI02_SCHEMA,
            fallback_fn=lambda: {"notes_by_code": []},
        )

        extra_notes: Dict[str, str] = {}
        for entry in gw_res.output_data.get("notes_by_code") or []:
            if isinstance(entry, dict) and entry.get("request_code") and entry.get("semantic_reason"):
                extra_notes[str(entry["request_code"])] = str(entry["semantic_reason"]).strip()

        log_row = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="SRI-02",
            entity_type="SERVICE_REQUEST",
            entity_code=src.request_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(
                f"{src.request_code} ({src.service_type}) - {len(top_k)} candidates"
            ),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_row)

        cand_rows: List[DuplicateCheckCandidate] = []
        cand_map: Dict[int, ServiceRequest] = {}
        if gw_res.status != "DISABLED":
            for cand_req, sc, reasons in top_k:
                merged_reasons = list(reasons)
                if cand_req.request_code in extra_notes:
                    merged_reasons.append(extra_notes[cand_req.request_code])
                row = DuplicateCheckCandidate(
                    source_request_id=src.id,
                    candidate_request_id=cand_req.id,
                    ai_interaction_id=log_row.id,
                    similarity_score=sc,
                    match_reasons_json=json.dumps(merged_reasons, ensure_ascii=False),
                    decision_status=DuplicateDecisionStatus.PENDING.value,
                    version=1,
                )
                cand_rows.append(row)
                cand_map[cand_req.id] = cand_req
            self.repo.create_duplicate_candidates(cand_rows)

        self.db.commit()
        items = [self._to_candidate_item(r, cand_map[r.candidate_request_id]) for r in cand_rows]

        logger.info(
            "SRI-02 checked %s -> %d candidates (status=%s, interaction=%s) by %s",
            src.request_code,
            len(items),
            gw_res.status,
            log_row.interaction_code,
            actor_username,
        )
        return DuplicateCheckResponse(
            request_code=src.request_code,
            interaction_code=log_row.interaction_code,
            model_name=log_row.model_name,
            used_fallback=log_row.used_fallback,
            status=log_row.status,
            latency_ms=log_row.latency_ms,
            candidates=items,
        )

    def record_decision(
        self,
        candidate_id: int,
        *,
        decision: str,
        decision_note: Optional[str],
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> DuplicateCandidateItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được xử lý cảnh báo SRI-02.")

        existing = self.repo.get_duplicate_candidate_by_id(candidate_id)
        if not existing:
            raise EntityNotFoundError(f"Không tìm thấy cảnh báo trùng #{candidate_id}.")
        if existing.decision_status != DuplicateDecisionStatus.PENDING.value:
            raise BusinessRuleViolationError("Cảnh báo trùng này đã được xử lý trước đó.")

        if decision not in (
            DuplicateDecisionStatus.CONFIRMED_DUPLICATE.value,
            DuplicateDecisionStatus.LINKED_FOLLOWUP.value,
            DuplicateDecisionStatus.NOT_DUPLICATE.value,
        ):
            raise BusinessRuleViolationError("Quyết định xử lý trùng không hợp lệ.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        updated = self.repo.update_duplicate_decision_with_lock(
            candidate_id=candidate_id,
            expected_version=version,
            decision_status=decision,
            decision_note=(decision_note or "").strip() or None,
            decided_by_user_id=actor_user_id,
            decided_by_username=actor_username,
            decided_at=now_utc,
        )
        if updated is None:
            raise ConflictError("Cảnh báo trùng vừa được cập nhật bởi thao tác khác, vui lòng tải lại.")

        if updated.ai_interaction_id:
            log_row = self.repo.get_interaction_by_id(updated.ai_interaction_id)
            if log_row:
                log_row.feedback_status = (
                    AIFeedbackStatus.REJECTED.value
                    if decision == DuplicateDecisionStatus.NOT_DUPLICATE.value
                    else AIFeedbackStatus.ACCEPTED.value
                )
                log_row.feedback_note = (
                    f"{decision}: {(decision_note or '').strip()}"
                    if decision_note
                    else decision
                )[:500]
                log_row.reviewed_at = now_utc

        cand_req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.id == updated.candidate_request_id)
            .one()
        )
        self.db.commit()
        self.db.refresh(updated)
        return self._to_candidate_item(updated, cand_req)

    def get_metrics(self, *, actor_role: Optional[str]) -> DuplicateMetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ Quản lý (MGR) hoặc Quản trị (ADM) mới được xem thống kê SRI-02.")
        return DuplicateMetricsResponse(**self.repo.get_sri02_metrics())

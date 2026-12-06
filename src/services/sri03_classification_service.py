import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.models.request_classification import RequestClassificationResult
from src.models.request_normalization import NormalizationReviewStatus
from src.models.service_request import ServiceRequest
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_sri03 import ClassificationMetricsResponse, ClassificationResultItem
from src.services.ai_gateway import AIGateway

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "sri03-v1.0"

VALID_SERVICE_TYPES = {"FREIGHT", "RENTAL", "WAREHOUSE", "INSUFFICIENT_INFO"}
VALID_INTENTS = {"INQUIRY", "QUOTE_REQUEST", "CHANGE_REQUEST", "COMPLAINT", "INSUFFICIENT_INFO"}
VALID_PRIORITIES = {"LOW", "NORMAL", "HIGH", "URGENT"}

_SERVICE_KEYWORDS: Dict[str, List[Tuple[re.Pattern, float, str]]] = {
    "FREIGHT": [
        (re.compile(r"\b(?:vận\s*tải|chở\s*hàng|giao\s*hàng|vận\s*chuyển|chuyển\s*hàng|gửi\s*hàng)\b", re.I), 0.45, "Từ khóa vận tải/chuyển hàng"),
        (re.compile(r"\b(?:điểm\s*lấy|điểm\s*giao|từ\s+kho|đến\s+kho|giao\s+tới|cảng|kcn)\b", re.I), 0.25, "Có thông tin điểm lấy/giao"),
        (re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:kg|ký|tấn|tan)\b", re.I), 0.20, "Có khối lượng hàng hóa"),
    ],
    "RENTAL": [
        (re.compile(r"\b(?:thuê\s*xe|cho\s*thuê|tự\s*lái|có\s*tài|bàn\s*giao\s*xe|trả\s*xe)\b", re.I), 0.55, "Từ khóa thuê xe"),
        (re.compile(r"\b(?:xe\s*\d+(?:[.,]\d+)?\s*(?:tấn|t)|kilomet|km|ngày\s*thuê|giờ\s*thuê)\b", re.I), 0.25, "Có loại xe/thời gian thuê"),
    ],
    "WAREHOUSE": [
        (re.compile(r"\b(?:lưu\s*kho|nhập\s*kho|xuất\s*kho|tồn\s*kho|gửi\s*kho|lưu\s*bãi|thuê\s*kho)\b", re.I), 0.55, "Từ khóa kho vận"),
        (re.compile(r"\b(?:pallet|kiện|thùng|lô\s*hàng|bảo\s*quản)\b", re.I), 0.25, "Có đơn vị/quy cách lưu kho"),
    ],
}

_COMPLAINT_RE = re.compile(r"\b(?:khiếu\s*nại|sự\s*cố|trễ|chậm|hư\s*hỏng|mất\s*hàng|phản\s*ánh|sai\s*sót)\b", re.I)
_CHANGE_RE = re.compile(r"\b(?:đổi\s*lịch|thay\s*đổi|dời\s*ngày|điều\s*chỉnh|hủy\s*đơn|bổ\s*sung)\b", re.I)
_QUOTE_RE = re.compile(r"\b(?:báo\s*giá|giá\s*cước|chi\s*phí|bao\s*nhiêu\s*tiền|đặt\s*xe|cần\s*chuyển|cần\s*thuê|cần\s*lưu|muốn\s*gửi)\b", re.I)
_INQUIRY_RE = re.compile(r"\b(?:hỏi|tư\s*vấn|thủ\s*tục|cho\s*biết|quy\s*trình|thông\s*tin)\b", re.I)
_URGENT_RE = re.compile(r"\b(?:gấp|khẩn|hỏa\s*tốc|ngay\s*hôm\s*nay|ngay\s*lập\s*tức|càng\s*sớm\s*càng\s*tốt)\b", re.I)

_GEMINI_SRI03_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "predicted_service_type": {"type": "string"},
        "predicted_intent": {"type": "string"},
        "confidence_score": {"type": "number"},
        "signals": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["predicted_service_type", "predicted_intent", "confidence_score", "signals"],
}


class SRI03ClassificationService:
    """
    SRI-03: Service Type, Intent, and Transparent Priority Classification.
    - Reuses AI Foundation (AIGateway, AIRepository, AIInteractionLog)
    - Priority is strictly rule-based and never infers customer value from sensitive data
    - Enforces A1 SAL review before applying service/queue changes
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

    def _effective_text(self, req: ServiceRequest, override_text: Optional[str]) -> str:
        if override_text is not None and override_text.strip():
            return override_text.strip()
        norm = self.repo.get_latest_normalization_for_request(req.id)
        parts: List[str] = []
        if norm and norm.review_status in (
            NormalizationReviewStatus.ACCEPTED.value,
            NormalizationReviewStatus.EDITED.value,
        ):
            parts.append(norm.final_text or norm.normalized_text)
        elif req.notes and req.notes.strip():
            parts.append(req.notes.strip())
        try:
            details = json.loads(req.service_details_json or "{}")
            for k in (
                "cargo_description",
                "pickup_location",
                "dropoff_location",
                "desired_vehicle_type",
                "rental_purpose",
            ):
                val = details.get(k)
                if isinstance(val, str) and val.strip():
                    parts.append(val.strip())
        except Exception:
            pass
        return " | ".join(parts).strip()

    @staticmethod
    def deterministic_classify(text: str) -> Tuple[str, str, float, List[str]]:
        """Deterministic Vietnamese classifier for service_type and intent."""
        clean = (text or "").strip()
        scores: Dict[str, float] = {"FREIGHT": 0.0, "RENTAL": 0.0, "WAREHOUSE": 0.0}
        signals: List[str] = []

        for svc_type, rules in _SERVICE_KEYWORDS.items():
            for pat, weight, label in rules:
                if pat.search(clean):
                    scores[svc_type] += weight
                    if label not in signals:
                        signals.append(label)

        ranked = sorted(scores.items(), key=lambda x: -x[1])
        top_svc, top_score = ranked[0]
        second_score = ranked[1][1]

        if top_score < 0.25 or (top_score - second_score < 0.10 and second_score > 0):
            pred_svc = "INSUFFICIENT_INFO"
            svc_conf = round(max(0.2, min(0.45, top_score)), 4)
            signals.append("Chưa đủ tín hiệu rõ ràng để phân biệt dịch vụ (INSUFFICIENT_INFO)")
        else:
            pred_svc = top_svc
            svc_conf = round(min(0.98, 0.55 + top_score * 0.45), 4)

        # Intent classification
        if _COMPLAINT_RE.search(clean):
            pred_intent = "COMPLAINT"
            signals.append("Phát hiện dấu hiệu khiếu nại/sự cố")
        elif _CHANGE_RE.search(clean):
            pred_intent = "CHANGE_REQUEST"
            signals.append("Phát hiện yêu cầu thay đổi/điều chỉnh")
        elif _QUOTE_RE.search(clean) or pred_svc != "INSUFFICIENT_INFO":
            pred_intent = "QUOTE_REQUEST"
            signals.append("Có nhu cầu sử dụng dịch vụ / báo giá")
        elif _INQUIRY_RE.search(clean):
            pred_intent = "INQUIRY"
            signals.append("Nhu cầu hỏi thông tin / tư vấn")
        else:
            pred_intent = "INSUFFICIENT_INFO"
            signals.append("Chưa rõ ý định cụ thể")

        return pred_svc, pred_intent, svc_conf, signals

    @staticmethod
    def compute_transparent_priority(
        text: str, intent: str, req: Optional[ServiceRequest] = None
    ) -> Tuple[str, List[str]]:
        """
        Transparent rule-based priority (never infers customer value from sensitive data).
        """
        reasons: List[str] = []
        if intent == "COMPLAINT" or _COMPLAINT_RE.search(text or ""):
            reasons.append("Ưu tiên URGENT: liên quan đến khiếu nại hoặc sự cố vận hành")
            return "URGENT", reasons

        if _URGENT_RE.search(text or ""):
            reasons.append("Ưu tiên URGENT: có từ khóa yêu cầu giao/xử lý gấp")
            return "URGENT", reasons

        if req is not None:
            try:
                details = json.loads(req.service_details_json or "{}")
                t_str = (
                    details.get("expected_pickup_time")
                    or details.get("expected_start_time")
                    or details.get("expected_inbound_time")
                )
                if isinstance(t_str, str) and t_str.strip():
                    dt = datetime.fromisoformat(t_str.strip().replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=HCM_TZ)
                    hours_left = (dt.astimezone(timezone.utc) - datetime.now(timezone.utc)).total_seconds() / 3600.0
                    if hours_left <= 12:
                        reasons.append("Ưu tiên URGENT: mốc thời gian dự kiến còn <= 12 giờ")
                        return "URGENT", reasons
                    if hours_left <= 24:
                        reasons.append("Ưu tiên HIGH: mốc thời gian dự kiến còn <= 24 giờ")
                        return "HIGH", reasons
            except Exception:
                pass

        if intent == "CHANGE_REQUEST":
            reasons.append("Ưu tiên HIGH: yêu cầu thay đổi cần xử lý sớm")
            return "HIGH", reasons

        if intent == "INQUIRY":
            reasons.append("Ưu tiên LOW: hỏi thông tin chung chưa có mốc gấp")
            return "LOW", reasons

        reasons.append("Ưu tiên NORMAL: yêu cầu báo giá/dịch vụ tiêu chuẩn")
        return "NORMAL", reasons

    def _to_item(
        self,
        row: RequestClassificationResult,
        *,
        request_code: str,
        log_row: Optional[AIInteractionLog],
    ) -> ClassificationResultItem:
        return ClassificationResultItem(
            id=row.id,
            request_code=request_code,
            interaction_code=log_row.interaction_code if log_row else None,
            predicted_service_type=row.predicted_service_type,
            predicted_intent=row.predicted_intent,
            predicted_priority=row.predicted_priority,
            confidence_score=round(float(row.confidence_score), 4),
            signals=[str(s) for s in json.loads(row.signals_json or "[]")],
            review_status=row.review_status,
            final_service_type=row.final_service_type,
            final_intent=row.final_intent,
            final_priority=row.final_priority,
            review_note=row.review_note,
            reviewed_by_username=row.reviewed_by_username,
            reviewed_at_display=self._format_hcm(row.reviewed_at),
            model_name=log_row.model_name if log_row else "rule-fallback",
            pipeline_version=log_row.pipeline_version if log_row else PIPELINE_VERSION,
            used_fallback=bool(log_row.used_fallback) if log_row else True,
            latency_ms=int(log_row.latency_ms) if log_row else 0,
            version=row.version,
            created_at_display=self._format_hcm(row.created_at) or "",
        )

    def get_latest_for_request(self, request_code: str) -> Optional[ClassificationResultItem]:
        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            return None
        row = self.repo.get_latest_classification_for_request(req.id)
        if not row:
            return None
        log_row = (
            self.repo.get_interaction_by_id(row.ai_interaction_id)
            if row.ai_interaction_id
            else None
        )
        return self._to_item(row, request_code=req.request_code, log_row=log_row)

    def classify_request(
        self,
        request_code: str,
        *,
        source_text: Optional[str] = None,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> ClassificationResultItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được chạy phân loại SRI-03.")

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")

        text = self._effective_text(req, source_text)
        if not text:
            raise BusinessRuleViolationError("Không có nội dung để phân loại SRI-03.")

        det_svc, det_intent, det_conf, det_signals = self.deterministic_classify(text)

        gw_res = self.gateway.run_structured(
            use_case_code="SRI-03",
            system_instruction=(
                "Bạn là trợ lý phân loại yêu cầu dịch vụ vận tải (SRI-03). "
                "Chọn predicted_service_type trong [FREIGHT, RENTAL, WAREHOUSE, INSUFFICIENT_INFO] "
                "và predicted_intent trong [INQUIRY, QUOTE_REQUEST, CHANGE_REQUEST, COMPLAINT, INSUFFICIENT_INFO]."
            ),
            user_data=text,
            response_schema=_GEMINI_SRI03_SCHEMA,
            fallback_fn=lambda: {
                "predicted_service_type": det_svc,
                "predicted_intent": det_intent,
                "confidence_score": det_conf,
                "signals": det_signals,
            },
        )

        out = gw_res.output_data
        pred_svc = str(out.get("predicted_service_type") or det_svc).upper()
        pred_intent = str(out.get("predicted_intent") or det_intent).upper()
        if pred_svc not in VALID_SERVICE_TYPES:
            pred_svc = det_svc
        if pred_intent not in VALID_INTENTS:
            pred_intent = det_intent
        try:
            conf = max(0.0, min(1.0, float(out.get("confidence_score", det_conf))))
        except (TypeError, ValueError):
            conf = det_conf

        pred_prio, prio_reasons = self.compute_transparent_priority(text, pred_intent, req)
        merged_signals = list(det_signals)
        for s in (out.get("signals") or []) + prio_reasons:
            ss = str(s).strip()
            if ss and ss not in merged_signals:
                merged_signals.append(ss)

        log_row = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="SRI-03",
            entity_type="SERVICE_REQUEST",
            entity_code=req.request_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(text),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_row)

        cls_row = RequestClassificationResult(
            service_request_id=req.id,
            ai_interaction_id=log_row.id,
            predicted_service_type=pred_svc,
            predicted_intent=pred_intent,
            predicted_priority=pred_prio,
            confidence_score=conf,
            signals_json=json.dumps(merged_signals, ensure_ascii=False),
            review_status="PENDING_REVIEW",
            version=1,
        )
        self.repo.create_classification_result(cls_row)
        self.db.commit()
        self.db.refresh(cls_row)
        self.db.refresh(log_row)

        logger.info(
            "SRI-03 classified %s -> (%s, %s, %s) by %s",
            req.request_code,
            pred_svc,
            pred_intent,
            pred_prio,
            actor_username,
        )
        return self._to_item(cls_row, request_code=req.request_code, log_row=log_row)

    def review_classification(
        self,
        classification_id: int,
        *,
        decision: str,
        final_service_type: Optional[str],
        final_intent: Optional[str],
        final_priority: Optional[str],
        review_note: Optional[str],
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> ClassificationResultItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được xác nhận phân loại SRI-03.")

        existing = self.repo.get_classification_by_id(classification_id)
        if not existing:
            raise EntityNotFoundError(f"Không tìm thấy kết quả phân loại #{classification_id}.")
        if existing.review_status != "PENDING_REVIEW":
            raise BusinessRuleViolationError("Kết quả phân loại này đã được rà soát trước đó.")

        if decision == "ACCEPTED":
            f_svc = existing.predicted_service_type
            f_int = existing.predicted_intent
            f_pri = existing.predicted_priority
        elif decision == "EDITED":
            if not (final_service_type and final_intent and final_priority):
                raise BusinessRuleViolationError("Vui lòng chọn đủ nhãn dịch vụ, ý định và ưu tiên khi Sửa nhãn.")
            f_svc, f_int, f_pri = final_service_type, final_intent, final_priority
        elif decision == "REJECTED":
            f_svc = f_int = f_pri = None
        else:
            raise BusinessRuleViolationError("Quyết định rà soát không hợp lệ.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        updated = self.repo.update_classification_review_with_lock(
            classification_id=classification_id,
            expected_version=version,
            review_status=decision,
            final_service_type=f_svc,
            final_intent=f_int,
            final_priority=f_pri,
            review_note=(review_note or "").strip() or None,
            reviewed_by_user_id=actor_user_id,
            reviewed_by_username=actor_username,
            reviewed_at=now_utc,
        )
        if updated is None:
            raise ConflictError("Kết quả phân loại vừa được cập nhật bởi thao tác khác, vui lòng tải lại.")

        log_row = (
            self.repo.get_interaction_by_id(updated.ai_interaction_id)
            if updated.ai_interaction_id
            else None
        )
        if log_row:
            log_row.feedback_status = decision
            log_row.feedback_note = (review_note or "").strip() or None
            log_row.reviewed_at = now_utc

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.id == updated.service_request_id)
            .one()
        )
        self.db.commit()
        self.db.refresh(updated)
        return self._to_item(updated, request_code=req.request_code, log_row=log_row)

    def get_metrics(self, *, actor_role: Optional[str]) -> ClassificationMetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ Quản lý (MGR) hoặc Quản trị (ADM) mới được xem thống kê SRI-03.")
        return ClassificationMetricsResponse(**self.repo.get_sri03_metrics())

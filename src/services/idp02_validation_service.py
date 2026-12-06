import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.models.idp_document import IdpValidationResult
from src.models.service_order import ServiceOrder
from src.models.trip import Trip
from src.models.warehouse_lot import WarehouseLot
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_idp02 import (
    Idp02MetricsResponse,
    IdpValidateInput,
    IdpValidationFindingItem,
    IdpValidationResponse,
)
from src.services.ai_gateway import AIGateway
from src.services.oka01_knowledge_service import ALL_OKA_ROLES

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "idp02-v1.0"

# Process Owner Tolerance Configuration (never decided by LLM)
AMOUNT_TOLERANCE_PCT = 0.01
AMOUNT_TOLERANCE_MIN_VND = 10_000
QTY_TOLERANCE = 0.0

REQUIRED_FIELDS_BY_DOC_TYPE: Dict[str, List[str]] = {
    "QUOTE_APPROVAL": ["reference_code", "document_date", "amount_vnd"],
    "POD_DELIVERY": ["reference_code", "document_date"],
    "RENTAL_HANDOVER": ["reference_code", "document_date"],
    "WAREHOUSE_DOC": ["reference_code", "document_date", "quantity"],
    "PAYMENT_RECEIPT": ["reference_code", "document_date", "amount_vnd"],
    "INCIDENT_REPORT": ["reference_code", "document_date"],
}


class IDP02ValidationService:
    """
    IDP-02: Document Completeness & Consistency Validation (01_AI_Requirements.pdf).
    - Checks required fields per ACTIVE document type
    - Compares extracted values against ServiceOrder / Trip / WarehouseLot
    - Applies deterministic Process Owner tolerance (never LLM-decided)
    - Classifies findings into BLOCKING / WARNING / INFO with rule_code & both values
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

    @staticmethod
    def _parse_num(val: Optional[str]) -> Optional[float]:
        if val is None or not str(val).strip():
            return None
        cleaned = re.sub(r"[^\d.]", "", str(val).replace(",", "."))
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None

    def validate_job(
        self,
        *,
        job_id: int,
        payload: IdpValidateInput,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
    ) -> IdpValidationResponse:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền chạy đối chiếu IDP-02.")
        if not settings.IDP02_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI IDP-02 hiện đang tạm tắt (IDP02_ENABLED=false).")

        job = self.repo.get_idp_job_by_id(job_id)
        if not job:
            raise EntityNotFoundError(f"Không tìm thấy chứng từ IDP-01 #{job_id}.")

        raw_json = job.reviewed_fields_json if job.reviewed_fields_json is not None else job.extracted_fields_json
        fields_list = json.loads(raw_json or "[]")
        fmap: Dict[str, Optional[str]] = {
            str(f.get("field_name")): (str(f.get("value")).strip() if f.get("value") is not None and str(f.get("value")).strip() else None)
            for f in fields_list
        }

        findings: List[IdpValidationFindingItem] = []

        # 1. Required fields per doc_type
        for req_f in REQUIRED_FIELDS_BY_DOC_TYPE.get(job.doc_type, ["reference_code"]):
            if not fmap.get(req_f):
                findings.append(
                    IdpValidationFindingItem(
                        rule_code="IDP02-REQ-MISSING",
                        severity="BLOCKING",
                        field_name=req_f,
                        extracted_value=None,
                        system_value=f"Bắt buộc cho {job.doc_type}",
                        message=f"Thiếu trường bắt buộc '{req_f}' theo template ACTIVE ({job.doc_type}).",
                    )
                )

        # 2. Target entity lookup & two-sided comparison
        target_code = payload.target_entity_code.strip().upper()
        sys_amount: Optional[float] = None
        sys_qty: Optional[float] = None
        sys_plate: Optional[str] = None
        sys_party: Optional[str] = None
        entity_found = False

        if payload.target_entity_type == "ORDER":
            order = self.db.query(ServiceOrder).filter(ServiceOrder.order_code == target_code).first()
            if order:
                entity_found = True
                sys_amount = float(order.locked_amount_vnd or 0)
        elif payload.target_entity_type == "TRIP":
            trip = self.db.query(Trip).filter(Trip.reference_code == target_code).first()
            if trip:
                entity_found = True
                sys_qty = float(trip.cargo_weight_kg or 0)
                sys_plate = trip.truck.plate_number if trip.truck else None
                sys_party = trip.sender_name
        elif payload.target_entity_type == "WAREHOUSE_LOT":
            lot = self.db.query(WarehouseLot).filter(WarehouseLot.lot_code == target_code).first()
            if lot:
                entity_found = True
                sys_qty = float(sum(int(line.planned_quantity or 0) for line in (lot.lines or []))) if lot.lines else None
                sys_party = lot.customer.name if lot.customer else None

        if not entity_found:
            findings.append(
                IdpValidationFindingItem(
                    rule_code="IDP02-REF-NOT-FOUND",
                    severity="BLOCKING",
                    field_name="target_entity_code",
                    extracted_value=fmap.get("reference_code"),
                    system_value=f"Không tồn tại {payload.target_entity_type}:{target_code}",
                    message=f"Không tìm thấy hồ sơ đối chiếu {payload.target_entity_type} mã {target_code}.",
                )
            )
        else:
            ext_code = fmap.get("reference_code")
            if ext_code and ext_code.upper() != target_code:
                findings.append(
                    IdpValidationFindingItem(
                        rule_code="IDP02-CODE-MISMATCH",
                        severity="BLOCKING",
                        field_name="reference_code",
                        extracted_value=ext_code,
                        system_value=target_code,
                        message=f"Mã hồ sơ trên chứng từ ({ext_code}) không khớp với hồ sơ hệ thống ({target_code}).",
                    )
                )

            # Amount check with deterministic Process Owner tolerance
            ext_amt = self._parse_num(fmap.get("amount_vnd"))
            if sys_amount is not None and ext_amt is not None:
                tol = max(float(AMOUNT_TOLERANCE_MIN_VND), sys_amount * AMOUNT_TOLERANCE_PCT)
                diff = abs(ext_amt - sys_amount)
                if diff > tol:
                    findings.append(
                        IdpValidationFindingItem(
                            rule_code="IDP02-AMT-EXCEED",
                            severity="BLOCKING",
                            field_name="amount_vnd",
                            extracted_value=f"{int(ext_amt):,}",
                            system_value=f"{int(sys_amount):,}",
                            message=f"Chênh lệch tổng tiền ({int(diff):,} VNĐ) vượt ngưỡng tolerance ({int(tol):,} VNĐ).",
                        )
                    )
                elif diff > 0:
                    findings.append(
                        IdpValidationFindingItem(
                            rule_code="IDP02-AMT-TOLERANCE",
                            severity="WARNING",
                            field_name="amount_vnd",
                            extracted_value=f"{int(ext_amt):,}",
                            system_value=f"{int(sys_amount):,}",
                            message=f"Tổng tiền lệch nhẹ ({int(diff):,} VNĐ) trong ngưỡng tolerance ({int(tol):,} VNĐ).",
                        )
                    )

            # Quantity check
            ext_qty = self._parse_num(fmap.get("quantity"))
            if sys_qty is not None and sys_qty > 0 and ext_qty is not None:
                if abs(ext_qty - sys_qty) > QTY_TOLERANCE:
                    findings.append(
                        IdpValidationFindingItem(
                            rule_code="IDP02-QTY-MISMATCH",
                            severity="BLOCKING",
                            field_name="quantity",
                            extracted_value=str(ext_qty),
                            system_value=str(sys_qty),
                            message=f"Số lượng/khối lượng chứng từ ({ext_qty}) không khớp hệ thống ({sys_qty}).",
                        )
                    )

            # Plate number check
            ext_plate = fmap.get("plate_number")
            if sys_plate and ext_plate and ext_plate.replace("-", "").replace(" ", "").upper() != sys_plate.replace("-", "").replace(" ", "").upper():
                findings.append(
                    IdpValidationFindingItem(
                        rule_code="IDP02-PLATE-MISMATCH",
                        severity="BLOCKING",
                        field_name="plate_number",
                        extracted_value=ext_plate,
                        system_value=sys_plate,
                        message=f"Biển số xe chứng từ ({ext_plate}) không khớp xe phân công ({sys_plate}).",
                    )
                )

            # Party name check (WARNING only)
            ext_party = fmap.get("sender_party") or fmap.get("receiver_party")
            if sys_party and ext_party and ext_party.lower() not in sys_party.lower() and sys_party.lower() not in ext_party.lower():
                findings.append(
                    IdpValidationFindingItem(
                        rule_code="IDP02-PARTY-DIFF",
                        severity="WARNING",
                        field_name="party_name",
                        extracted_value=ext_party,
                        system_value=sys_party,
                        message="Tên khách hàng/bên giao nhận có khác biệt cần kiểm tra lại.",
                    )
                )

        b_cnt = sum(1 for f in findings if f.severity == "BLOCKING")
        w_cnt = sum(1 for f in findings if f.severity == "WARNING")
        i_cnt = sum(1 for f in findings if f.severity == "INFO")
        overall = "BLOCKED" if b_cnt > 0 else ("WARNING" if w_cnt > 0 else "PASSED")

        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="IDP-02",
            entity_type=payload.target_entity_type,
            entity_code=target_code,
            model_name="rule-tolerance-validator",
            pipeline_version=PIPELINE_VERSION,
            used_fallback=True,
            status="FALLBACK",
            latency_ms=0,
            input_summary=self.gateway.minimize_pii_for_log(
                f"job={job.job_code} target={payload.target_entity_type}:{target_code} status={overall}"
            ),
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_obj)

        val_row = IdpValidationResult(
            job_id=job.id,
            ai_interaction_id=log_obj.id,
            target_entity_type=payload.target_entity_type,
            target_entity_code=target_code,
            overall_status=overall,
            blocking_count=b_cnt,
            warning_count=w_cnt,
            info_count=i_cnt,
            findings_json=json.dumps([f.model_dump() for f in findings], ensure_ascii=False),
            validated_by_user_id=actor_user_id,
            validated_by_username=actor_username,
        )
        self.repo.create_idp_validation_result(val_row)
        self.db.commit()
        return self._to_response(val_row)

    def get_latest_for_job(self, job_id: int) -> Optional[IdpValidationResponse]:
        row = self.repo.get_latest_idp_validation_for_job(job_id)
        return self._to_response(row) if row else None

    def get_metrics(self, *, actor_role: str) -> Idp02MetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ MGR hoặc ADM mới có quyền xem thống kê IDP-02.")
        return Idp02MetricsResponse(**self.repo.get_idp02_metrics())

    def _to_response(self, row: IdpValidationResult) -> IdpValidationResponse:
        return IdpValidationResponse(
            validation_id=row.id,
            job_id=row.job_id,
            target_entity_type=row.target_entity_type,
            target_entity_code=row.target_entity_code,
            overall_status=row.overall_status,
            blocking_count=row.blocking_count,
            warning_count=row.warning_count,
            info_count=row.info_count,
            findings=[
                IdpValidationFindingItem(**f)
                for f in json.loads(row.findings_json or "[]")
            ],
            validated_by_username=row.validated_by_username,
            created_at_display=self._format_hcm(row.created_at),
        )

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.models.knowledge_base import KnowledgeChunk, KnowledgeDocument
from src.models.template_guidance import TemplateGuidanceProfile
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_oka02 import (
    ActiveReplacementRef,
    TemplateDetailResponse,
    TemplateFieldItem,
    TemplateRecommendationItem,
    TemplateRecommendResponse,
)
from src.services.ai_gateway import AIGateway
from src.services.oka01_knowledge_service import (
    ALL_OKA_ROLES,
    OKA01KnowledgeService,
)

logger = logging.getLogger(__name__)

PIPELINE_VERSION = "oka02-v1.0"
MIN_TEMPLATE_SCORE = 0.22

_DEFAULT_TEMPLATE_PROFILES: List[Dict[str, Any]] = [
    {
        "doc_code": "TPL-ORD-CAN-001",
        "template_code": "TPL-ORD-CAN-001",
        "title": "Biểu mẫu hủy đơn dịch vụ trước thực hiện (BR-15)",
        "doc_type": "TEMPLATE",
        "version": "2.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "SALES",
        "allowed_roles": ALL_OKA_ROLES,
        "srs_refs": "BR-15, SAL-09",
        "situation_summary": "Khách hàng hoặc SAL đề nghị hủy đơn dịch vụ trước khi bàn giao/bắt đầu thực hiện chuyến, thuê xe hoặc nhập kho.",
        "guidance_steps": [
            "Kiểm tra trạng thái đơn trên hệ thống đảm bảo chưa bàn giao thực hiện (BR-15).",
            "Điền đầy đủ lý do hủy và xác nhận phương án xử lý tiền cọc (nếu có).",
            "Trình MGR phê duyệt nếu đơn đã phát hành báo giá chính thức.",
        ],
        "fields": [
            {"field_name": "order_code", "field_label": "Mã đơn dịch vụ", "category": "SYSTEM", "source_hint": "Lấy tự động từ hồ sơ đơn dịch vụ"},
            {"field_name": "order_status", "field_label": "Trạng thái đơn hiện tại", "category": "SYSTEM", "source_hint": "Lấy từ hệ thống (phải trước khi thực hiện)"},
            {"field_name": "cancellation_reason", "field_label": "Lý do hủy đơn", "category": "USER_INPUT", "source_hint": "SAL nhập theo xác nhận của khách hàng"},
            {"field_name": "mgr_approval", "field_label": "Phê duyệt hủy của Quản lý (MGR)", "category": "APPROVAL_REQUIRED", "source_hint": "MGR xác nhận phê duyệt trên hệ thống"},
        ],
    },
    {
        "doc_code": "TPL-SAL-002",
        "template_code": "TPL-SAL-002",
        "title": "Phiếu ghi nhận bổ sung làm rõ yêu cầu khách hàng (SAL-02)",
        "doc_type": "TEMPLATE",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "SALES",
        "allowed_roles": ["SAL", "MGR", "ADM"],
        "srs_refs": "SAL-02, BR-17",
        "situation_summary": "Khách hàng gửi yêu cầu thiếu thông tin, cần gọi điện/email làm rõ bổ sung trước khi lập báo giá.",
        "guidance_steps": [
            "Giữ nguyên dữ liệu gốc khách gửi trên website (BR-17).",
            "Ghi nhận nội dung làm rõ bổ sung qua kênh điện thoại/email.",
        ],
        "fields": [
            {"field_name": "request_code", "field_label": "Mã yêu cầu (REQ)", "category": "SYSTEM", "source_hint": "Lấy từ hồ sơ yêu cầu dịch vụ"},
            {"field_name": "contact_channel", "field_label": "Kênh liên hệ làm rõ", "category": "USER_INPUT", "source_hint": "SAL chọn PHONE / EMAIL / MEETING"},
            {"field_name": "clarification_summary", "field_label": "Nội dung làm rõ bổ sung", "category": "USER_INPUT", "source_hint": "SAL nhập thông tin khách xác nhận"},
            {"field_name": "sal_confirmation", "field_label": "Xác nhận đủ điều kiện báo giá", "category": "APPROVAL_REQUIRED", "source_hint": "SAL xác nhận chuyển trạng thái QUOTING"},
        ],
    },
    {
        "doc_code": "TPL-TRN-001",
        "template_code": "TPL-TRN-001",
        "title": "Biên bản ghi nhận sự cố & chậm trễ vận tải (TRN-05)",
        "doc_type": "TEMPLATE",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "FREIGHT",
        "allowed_roles": ["DSP", "SAL", "MGR", "ADM"],
        "srs_refs": "TRN-05",
        "situation_summary": "Chuyến vận tải gặp sự cố (hỏng xe, kẹt xe, chậm giờ, hư hỏng/mất hàng) cần lập biên bản xử lý.",
        "guidance_steps": [
            "Ghi nhận thời điểm xảy ra sự cố, mức độ ảnh hưởng và bằng chứng ảnh/PDF.",
            "Cập nhật thời gian khắc phục dự kiến cho khách hàng và quản lý.",
        ],
        "fields": [
            {"field_name": "trip_code", "field_label": "Mã chuyến vận tải", "category": "SYSTEM", "source_hint": "Lấy từ hồ sơ chuyến hàng"},
            {"field_name": "truck_plate_and_driver", "field_label": "Biển số xe & Tài xế", "category": "SYSTEM", "source_hint": "Lấy từ phân công chuyến"},
            {"field_name": "issue_description", "field_label": "Mô tả chi tiết sự cố & bằng chứng", "category": "USER_INPUT", "source_hint": "DSP nhập mô tả và đính kèm ảnh/tài liệu"},
            {"field_name": "surcharge_or_escalation_approval", "field_label": "Phê duyệt phương án xử lý / phụ phí", "category": "APPROVAL_REQUIRED", "source_hint": "MGR/SAL phê duyệt nếu phát sinh chi phí hoặc bồi thường"},
        ],
    },
    {
        "doc_code": "TPL-RNT-001",
        "template_code": "TPL-RNT-001",
        "title": "Biên bản bàn giao & hoàn trả xe thuê (RNT-03/04)",
        "doc_type": "TEMPLATE",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "RENTAL",
        "allowed_roles": ["SAL", "DSP", "MGR", "ADM"],
        "srs_refs": "RNT-03, RNT-04",
        "situation_summary": "Bàn giao xe cho khách thuê hoặc tiếp nhận xe hoàn trả, ghi nhận số kilomet và tình trạng phương tiện.",
        "guidance_steps": [
            "Kiểm tra lịch giữ xe đã được xác nhận trên hệ thống.",
            "Chụp ảnh tình trạng xe và ghi chỉ số công-tơ-mét thực tế.",
        ],
        "fields": [
            {"field_name": "rental_code", "field_label": "Mã hợp đồng / phiếu thuê xe", "category": "SYSTEM", "source_hint": "Lấy từ hồ sơ thuê xe"},
            {"field_name": "odometer_reading", "field_label": "Số kilomet bàn giao/trả xe", "category": "USER_INPUT", "source_hint": "DSP nhập chỉ số thực tế và tình trạng xe"},
            {"field_name": "handover_signoff", "field_label": "Xác nhận bàn giao/hoàn tất kỳ thuê", "category": "APPROVAL_REQUIRED", "source_hint": "DSP/MGR xác nhận ngoại lệ hư hỏng (nếu có)"},
        ],
    },
    {
        "doc_code": "TPL-WHS-ADJ-001",
        "template_code": "TPL-WHS-ADJ-001",
        "title": "Phiếu điều chỉnh tồn kho & chứng từ kho (WHS-05)",
        "doc_type": "TEMPLATE",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "WAREHOUSE",
        "allowed_roles": ["WHS", "MGR", "ADM"],
        "srs_refs": "WHS-05",
        "situation_summary": "Kiểm kê kho phát hiện sai lệch số lượng/tồn kho hoặc cần điều chỉnh chứng từ nhập xuất kho.",
        "guidance_steps": [
            "Đối chiếu tồn kho hệ thống, đảm bảo điều chỉnh không làm tồn kho âm.",
            "Đính kèm biên bản kiểm kê thực tế trước khi gửi duyệt.",
        ],
        "fields": [
            {"field_name": "lot_code", "field_label": "Mã lô kho (Warehouse Lot)", "category": "SYSTEM", "source_hint": "Lấy từ hệ thống quản lý kho"},
            {"field_name": "current_stock_qty", "field_label": "Số lượng tồn hiện tại trên sổ", "category": "SYSTEM", "source_hint": "Lấy từ hệ thống tồn kho"},
            {"field_name": "adjustment_qty_and_reason", "field_label": "Số lượng điều chỉnh & lý do sai lệch", "category": "USER_INPUT", "source_hint": "WHS nhập số chênh lệch và nguyên nhân"},
            {"field_name": "mgr_inventory_approval", "field_label": "Phê duyệt điều chỉnh tồn kho", "category": "APPROVAL_REQUIRED", "source_hint": "MGR kiểm tra và phê duyệt phiếu điều chỉnh"},
        ],
    },
    {
        "doc_code": "TPL-FIN-REV-001",
        "template_code": "TPL-FIN-REV-001",
        "title": "Phiếu đảo khoản thu thanh toán (Payment Reversal - FIN-03)",
        "doc_type": "TEMPLATE",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "FINANCE",
        "allowed_roles": ["FIN", "MGR", "ADM"],
        "srs_refs": "FIN-03",
        "situation_summary": "Ghi nhận thu nhầm số tiền, sai khách hàng hoặc cần đảo bút toán khoản thu đã POSTED.",
        "guidance_steps": [
            "Tuyệt đối không xóa cứng giao dịch đã POSTED.",
            "Lập phiếu đảo khoản thu tham chiếu tới mã giao dịch gốc và đính kèm chứng từ.",
        ],
        "fields": [
            {"field_name": "original_payment_code", "field_label": "Mã chứng từ thu gốc", "category": "SYSTEM", "source_hint": "Lấy từ sổ cái thu tiền"},
            {"field_name": "posted_amount_vnd", "field_label": "Số tiền đã ghi sổ", "category": "SYSTEM", "source_hint": "Lấy từ giao dịch gốc"},
            {"field_name": "reversal_reason", "field_label": "Lý do đảo khoản thu", "category": "USER_INPUT", "source_hint": "FIN nhập nguyên nhân sai lệch"},
            {"field_name": "fin_mgr_approval", "field_label": "Phê duyệt đảo bút toán tài chính", "category": "APPROVAL_REQUIRED", "source_hint": "MGR/Kế toán trưởng phê duyệt trước khi hạch toán"},
        ],
    },
    {
        "doc_code": "TPL-ADM-USR-001",
        "template_code": "TPL-ADM-USR-001",
        "title": "Phiếu yêu cầu cấp/điều chỉnh phân quyền tài khoản (ADM-02)",
        "doc_type": "TEMPLATE",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "ADMIN",
        "allowed_roles": ["MGR", "ADM"],
        "srs_refs": "ADM-02",
        "situation_summary": "Cấp tài khoản mới, đổi vai trò hoặc khóa quyền truy cập của nhân viên.",
        "guidance_steps": [
            "Xác định đúng vai trò nghiệp vụ (SAL/DSP/WHS/FIN/MGR).",
            "Ghi nhận vào nhật ký kiểm toán tài khoản.",
        ],
        "fields": [
            {"field_name": "target_username", "field_label": "Tên tài khoản hiện có", "category": "SYSTEM", "source_hint": "Lấy từ danh sách người dùng (nếu cập nhật)"},
            {"field_name": "requested_roles", "field_label": "Vai trò đề xuất & lý do", "category": "USER_INPUT", "source_hint": "MGR/ADM nhập vai trò cần cấp hoặc thu hồi"},
            {"field_name": "adm_security_approval", "field_label": "Phê duyệt của Quản trị viên (ADM)", "category": "APPROVAL_REQUIRED", "source_hint": "ADM xác nhận thực thi cấp/thu hồi quyền"},
        ],
    },
]


class OKA02TemplateService:
    """
    OKA-02: Situation-Based Template & Guidance Finder (01_AI_Requirements.pdf).
    - Top-3 retrieval restricted to ACTIVE and role-authorized documents
    - Categorizes fields into SYSTEM, USER_INPUT, APPROVAL_REQUIRED
    - Never fabricates missing field values (value always stays None)
    - Warns clearly when opening a SUPERSEDED document and links to ACTIVE replacement
    """

    def __init__(self, db: Session, *, gateway: Optional[AIGateway] = None):
        self.db = db
        self.repo = AIRepository(db)
        self.gateway = gateway or AIGateway()

    def ensure_default_templates_seeded(self) -> None:
        if self.repo.count_template_profiles() > 0:
            return
        for item in _DEFAULT_TEMPLATE_PROFILES:
            doc = KnowledgeDocument(
                doc_code=item["doc_code"],
                title=item["title"],
                doc_type=item["doc_type"],
                version=item["version"],
                status=item["status"],
                effective_date=item["effective_date"],
                subsystem=item["subsystem"],
                classification="INTERNAL",
                allowed_roles_json=json.dumps(item["allowed_roles"], ensure_ascii=False),
                srs_refs=item["srs_refs"],
            )
            chunk = KnowledgeChunk(
                chunk_index=0,
                section_path="Hướng dẫn sử dụng biểu mẫu",
                content=item["situation_summary"] + "\n" + "\n".join(item["guidance_steps"]),
                normalized_content=OKA01KnowledgeService.normalize_vi(
                    f"{item['doc_code']} {item['title']} {item['situation_summary']} "
                    + " ".join(item["guidance_steps"])
                ),
                keywords=" ".join(
                    dict.fromkeys(OKA01KnowledgeService.tokenize_vi(item["title"]))
                )[:500],
            )
            self.repo.create_knowledge_document_with_chunks(doc, [chunk])
            prof = TemplateGuidanceProfile(
                document_id=doc.id,
                template_code=item["template_code"],
                situation_summary=item["situation_summary"],
                guidance_steps_json=json.dumps(item["guidance_steps"], ensure_ascii=False),
                fields_json=json.dumps(item["fields"], ensure_ascii=False),
            )
            self.repo.create_template_profile(prof)
        self.db.commit()

    @staticmethod
    def _split_fields(
        fields_raw: List[Dict[str, Any]]
    ) -> Tuple[List[TemplateFieldItem], List[TemplateFieldItem], List[TemplateFieldItem]]:
        sys_f: List[TemplateFieldItem] = []
        usr_f: List[TemplateFieldItem] = []
        app_f: List[TemplateFieldItem] = []
        for f in fields_raw:
            item = TemplateFieldItem(
                field_name=str(f["field_name"]),
                field_label=str(f["field_label"]),
                category=f["category"],
                source_hint=str(f.get("source_hint") or ""),
                required=bool(f.get("required", True)),
                value=None,  # NEVER fabricate missing data
            )
            if item.category == "SYSTEM":
                sys_f.append(item)
            elif item.category == "USER_INPUT":
                usr_f.append(item)
            else:
                app_f.append(item)
        return sys_f, usr_f, app_f

    def recommend_templates(
        self,
        *,
        situation: str,
        user_id: Optional[int],
        username: str,
        user_role: str,
        top_k: int = 3,
    ) -> TemplateRecommendResponse:
        if user_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền tra cứu biểu mẫu OKA-02.")
        if not settings.OKA02_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI OKA-02 hiện đang tạm tắt (OKA02_ENABLED=false).")

        self.ensure_default_templates_seeded()
        q_clean = (situation or "").strip()
        if len(q_clean) < 3:
            raise BusinessRuleViolationError("Vui lòng mô tả tình huống tối thiểu 3 ký tự.")

        q_tokens = OKA01KnowledgeService.tokenize_vi(q_clean)
        q_norm = OKA01KnowledgeService.normalize_vi(q_clean)
        q_lower = re.sub(r"[^\w\s/_-]", " ", q_clean.lower())
        q_accent_words = [
            w for w in re.split(r"[\s/_-]+", q_lower)
            if len(w) >= 2 and OKA01KnowledgeService.normalize_vi(w) not in {"quy", "dinh", "chinh", "sach", "bieu", "mau", "huong", "dan"}
        ]
        has_diacritics = q_lower != q_norm

        candidates = self.repo.list_active_template_profiles_for_role(user_role)
        scored: List[Tuple[TemplateGuidanceProfile, KnowledgeDocument, float]] = []

        for prof, doc in candidates:
            if not q_tokens:
                continue
            steps_txt = " ".join(json.loads(prof.guidance_steps_json or "[]"))
            raw_hay = f"{doc.doc_code} {prof.template_code} {doc.title} {prof.situation_summary} {steps_txt}".lower()
            norm_hay = OKA01KnowledgeService.normalize_vi(raw_hay)
            hay_words = set(re.split(r"[\s/_-]+", norm_hay))
            matched = sum(1 for t in q_tokens if t in hay_words)
            min_match = 2 if len(q_tokens) >= 2 else 1
            if matched < min_match and doc.doc_code.lower() not in q_norm:
                continue

            if has_diacritics and q_accent_words:
                raw_words = set(re.split(r"[\s/_-]+", re.sub(r"[^\w\s/_-]", " ", raw_hay)))
                accent_matched = sum(1 for w in q_accent_words if w in raw_words)
                if accent_matched < min_match and doc.doc_code.lower() not in q_norm:
                    continue
                recall = accent_matched / len(q_accent_words)
            else:
                recall = matched / len(q_tokens)

            code_bonus = 0.30 if doc.doc_code.lower() in q_norm else 0.0
            score = round(min(1.0, recall * 0.75 + code_bonus), 4)
            if score >= MIN_TEMPLATE_SCORE:
                scored.append((prof, doc, score))

        scored.sort(key=lambda x: -x[2])
        top_items = scored[:top_k]

        recs: List[TemplateRecommendationItem] = []
        for prof, doc, score in top_items:
            sys_f, usr_f, app_f = self._split_fields(json.loads(prof.fields_json or "[]"))
            recs.append(
                TemplateRecommendationItem(
                    doc_id=doc.id,
                    doc_code=doc.doc_code,
                    template_code=prof.template_code,
                    title=doc.title,
                    doc_type=doc.doc_type,
                    version=doc.version,
                    status=doc.status,
                    subsystem=doc.subsystem,
                    situation_summary=prof.situation_summary,
                    guidance_steps=json.loads(prof.guidance_steps_json or "[]"),
                    system_fields=sys_f,
                    user_input_fields=usr_f,
                    approval_required_fields=app_f,
                    score=score,
                )
            )

        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="OKA-02",
            entity_type="TEMPLATE_GUIDANCE",
            entity_code=f"TPL-{user_role}",
            model_name="rule-retriever",
            pipeline_version=PIPELINE_VERSION,
            used_fallback=True,
            status="FALLBACK",
            latency_ms=0,
            input_summary=self.gateway.minimize_pii_for_log(q_clean),
            actor_user_id=user_id,
            actor_username=username,
        )
        self.repo.create_interaction_log(log_obj)
        self.db.commit()

        msg = None if recs else "Chưa tìm thấy biểu mẫu phù hợp trong tài liệu ACTIVE bạn có quyền đọc."
        return TemplateRecommendResponse(
            situation=q_clean,
            recommendations=recs,
            message=msg,
            provider_source="FALLBACK",
        )

    def get_template_detail(
        self, *, doc_id: int, user_role: str
    ) -> TemplateDetailResponse:
        self.ensure_default_templates_seeded()
        row = self.repo.get_template_profile_by_document_id(doc_id)
        if not row:
            raise EntityNotFoundError(f"Không tìm thấy biểu mẫu #{doc_id}.")
        prof, doc = row
        allowed = [str(r).upper() for r in json.loads(doc.allowed_roles_json or "[]")]
        if (user_role or "").upper() not in allowed:
            raise PermissionDeniedError("Bạn không có quyền xem biểu mẫu này.")

        sys_f, usr_f, app_f = self._split_fields(json.loads(prof.fields_json or "[]"))
        is_sup = doc.status == "SUPERSEDED"
        sup_warn: Optional[str] = None
        replacement_ref: Optional[ActiveReplacementRef] = None
        if is_sup:
            rep = self.repo.find_active_replacement_document(doc.doc_code)
            if rep and rep.id != doc.id:
                replacement_ref = ActiveReplacementRef(
                    doc_id=rep.id,
                    doc_code=rep.doc_code,
                    version=rep.version,
                    title=rep.title,
                )
                sup_warn = (
                    f"Cảnh báo: Tài liệu {doc.doc_code} phiên bản {doc.version} đã hết hiệu lực (SUPERSEDED). "
                    f"Vui lòng chuyển sang phiên bản ACTIVE {rep.version}."
                )
            else:
                sup_warn = (
                    f"Cảnh báo: Tài liệu {doc.doc_code} phiên bản {doc.version} đã hết hiệu lực (SUPERSEDED) "
                    "và hiện chưa có bản ACTIVE thay thế."
                )

        return TemplateDetailResponse(
            doc_id=doc.id,
            doc_code=doc.doc_code,
            template_code=prof.template_code,
            title=doc.title,
            doc_type=doc.doc_type,
            version=doc.version,
            status=doc.status,
            effective_date=doc.effective_date,
            subsystem=doc.subsystem,
            situation_summary=prof.situation_summary,
            guidance_steps=json.loads(prof.guidance_steps_json or "[]"),
            system_fields=sys_f,
            user_input_fields=usr_f,
            approval_required_fields=app_f,
            is_superseded=is_sup,
            superseded_warning=sup_warn,
            active_replacement=replacement_ref,
        )

import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.models.knowledge_base import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeQaTurn,
)
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_oka01 import (
    KnowledgeAskResponse,
    KnowledgeChunkDetailResponse,
    KnowledgeCitationItem,
    KnowledgeDocumentCreateInput,
    KnowledgeDocumentResponse,
    KnowledgeMetricsResponse,
)
from src.services.ai_gateway import AIGateway

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "oka01-v1.0"
MIN_RETRIEVAL_SCORE = 0.28
ALL_OKA_ROLES = ["SAL", "DSP", "WHS", "FIN", "MGR", "ADM"]

_VI_STOPWORDS = {
    "la", "gi", "cua", "va", "cho", "khi", "nao", "nhu", "the", "can", "duoc",
    "khong", "co", "hay", "ve", "de", "theo", "trong", "nay", "do", "neu",
    "thi", "se", "da", "dang", "bi", "voi", "tai", "tu", "den", "mot", "cac",
    "nhung", "ai", "bao", "nhieu", "sao", "phai", "lam", "dung", "xem", "hoi",
    "quy", "dinh", "chinh", "sach", "trinh", "huong", "dan", "chi", "tiet",
    "nhan", "vien", "cong", "ty", "he", "thong", "bieu", "mau", "thu", "tuc",
    "giup", "truoc", "sau", "moi", "nhat", "nao", "the", "nhe", "muc",
}

_TPL_CODE_RE = re.compile(r"\bTPL-[A-Z0-9-]+\b")

_GEMINI_OKA01_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "policy_rule": {"type": "string"},
        "sop_steps": {"type": "string"},
        "templates": {"type": "array", "items": {"type": "string"}},
        "cited_chunk_ids": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["policy_rule", "sop_steps", "templates", "cited_chunk_ids"],
}

_DEFAULT_SEED_CORPUS: List[Dict[str, Any]] = [
    {
        "doc_code": "POL-ORD-001",
        "title": "Chính sách hủy đơn trước thực hiện & điều chỉnh báo giá",
        "doc_type": "POLICY",
        "version": "2.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "SALES",
        "allowed_roles": ALL_OKA_ROLES,
        "srs_refs": "BR-15, SAL-05",
        "content_markdown": (
            "# 1. Điều kiện hủy đơn trước thực hiện\n"
            "Đơn dịch vụ chỉ được phép hủy trước khi bàn giao hoặc bắt đầu thực hiện chuyến/thuê xe/nhập kho (BR-15).\n"
            "Nhân viên kinh doanh (SAL) phải ghi nhận lý do hủy rõ ràng và trình quản lý (MGR) phê duyệt nếu đã phát hành báo giá.\n"
            "Biểu mẫu áp dụng: TPL-ORD-CAN-001.\n"
            "# 2. Điều chỉnh và phiên bản báo giá\n"
            "Mọi thay đổi giá cước sau khi gửi khách hàng phải tạo phiên bản báo giá mới, không ghi đè phiên bản cũ.\n"
            "Biểu mẫu áp dụng: TPL-SAL-QTE-001."
        ),
    },
    {
        "doc_code": "SOP-ORD-002",
        "title": "Quy trình tiếp nhận yêu cầu, báo giá và hủy đơn (Sales)",
        "doc_type": "SOP",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "SALES",
        "allowed_roles": ["SAL", "MGR", "ADM"],
        "srs_refs": "SAL-01..05",
        "content_markdown": (
            "# 1. Tiếp nhận và làm rõ yêu cầu\n"
            "SAL kiểm tra thông tin khách hàng, đối chiếu trùng lặp và xác nhận đủ trường bắt buộc trước khi lập báo giá.\n"
            "Dùng biểu mẫu TPL-SAL-002 để ghi nhận bổ sung làm rõ qua điện thoại hoặc email.\n"
            "# 2. Thao tác hủy đơn trên hệ thống\n"
            "Mở chi tiết đơn dịch vụ, chọn Hủy trước thực hiện, nhập lý do và đính kèm TPL-ORD-CAN-001."
        ),
    },
    {
        "doc_code": "POL-TRN-001",
        "title": "Chính sách điều phối xe, tải trọng và xử lý sự cố vận tải",
        "doc_type": "POLICY",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "FREIGHT",
        "allowed_roles": ["DSP", "SAL", "MGR", "ADM"],
        "srs_refs": "BR-06, BR-07, TRN-02, TRN-05",
        "content_markdown": (
            "# 1. Quy tắc tải trọng và chống trùng lịch\n"
            "Không được phân công xe vượt quá tải trọng cho phép (BR-06) hoặc gán trùng lịch xe/tài xế trong cùng khung giờ (BR-07).\n"
            "# 2. Xử lý sự cố và bằng chứng giao nhận\n"
            "Khi hoàn tất giao hàng bắt buộc phải có bằng chứng POD (PDF/JPG/PNG) trước khi chuyển COMPLETED.\n"
            "Khi phát sinh sự cố chậm trễ hoặc hư hỏng hàng, DSP lập biên bản theo mẫu TPL-TRN-001."
        ),
    },
    {
        "doc_code": "SOP-TRN-002",
        "title": "SOP điều phối chuyến hàng và báo cáo sự cố",
        "doc_type": "SOP",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "FREIGHT",
        "allowed_roles": ["DSP", "MGR", "ADM"],
        "srs_refs": "TRN-02..05",
        "content_markdown": (
            "# 1. Các bước gán xe và tài xế\n"
            "DSP kiểm tra tải trọng xe, lịch trống của tài xế, sau đó xác nhận phân công chuyến.\n"
            "# 2. Quy trình ghi nhận sự cố vận tải\n"
            "DSP ghi nhận mô tả sự cố, mức độ ảnh hưởng, đính kèm ảnh/chứng từ và dùng mẫu TPL-TRN-001."
        ),
    },
    {
        "doc_code": "POL-RNT-001",
        "title": "Chính sách thuê xe, bàn giao và hoàn trả phương tiện",
        "doc_type": "POLICY",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "RENTAL",
        "allowed_roles": ["SAL", "DSP", "MGR", "ADM"],
        "srs_refs": "RNT-01..05",
        "content_markdown": (
            "# 1. Đặt giữ xe và bàn giao xe thuê\n"
            "Xe thuê phải được giữ lịch trước và kiểm tra tình trạng kỹ thuật, số kilomet ban đầu khi bàn giao.\n"
            "Biểu mẫu bàn giao nhận xe: TPL-RNT-001."
        ),
    },
    {
        "doc_code": "POL-WHS-001",
        "title": "Chính sách quản lý tồn kho và điều chỉnh phiếu kho",
        "doc_type": "POLICY",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "WAREHOUSE",
        "allowed_roles": ["WHS", "MGR", "ADM"],
        "srs_refs": "WHS-01..06",
        "content_markdown": (
            "# 1. Nguyên tắc tồn kho dương và điều chỉnh tồn\n"
            "Mọi giao dịch xuất kho không được làm tồn kho âm. Việc điều chỉnh tăng/giảm tồn phải có chứng từ kiểm kê và lý do hợp lệ.\n"
            "Biểu mẫu điều chỉnh phiếu kho: TPL-WHS-ADJ-001."
        ),
    },
    {
        "doc_code": "SOP-WHS-002",
        "title": "SOP nhập kho, xuất kho và điều chỉnh chứng từ kho",
        "doc_type": "SOP",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "WAREHOUSE",
        "allowed_roles": ["WHS", "MGR", "ADM"],
        "srs_refs": "WHS-02..05",
        "content_markdown": (
            "# 1. Quy trình nhập và xuất kho\n"
            "Thủ kho (WHS) đối chiếu số lượng, đơn vị đếm trên phiếu nhập TPL-WHS-IN-001 hoặc phiếu xuất TPL-WHS-OUT-001 trước khi ghi sổ POSTED.\n"
            "# 2. Điều chỉnh chứng từ kho\n"
            "Khi có sai lệch kiểm kê, lập phiếu điều chỉnh TPL-WHS-ADJ-001 để MGR kiểm tra."
        ),
    },
    {
        "doc_code": "POL-FIN-001",
        "title": "Chính sách ghi nhận công nợ, thu tiền và đảo khoản thu",
        "doc_type": "POLICY",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "FINANCE",
        "allowed_roles": ["FIN", "MGR", "ADM"],
        "srs_refs": "FIN-01..04",
        "content_markdown": (
            "# 1. Ghi nhận khoản thu và đảo khoản thu\n"
            "Kế toán (FIN) chỉ ghi nhận thu tiền khi có chứng từ đối chiếu hợp lệ. Không xóa cứng giao dịch đã POSTED.\n"
            "Trường hợp thu nhầm hoặc sai số tiền bắt buộc thực hiện nghiệp vụ đảo khoản thu (reversal) kèm lý do và mẫu TPL-FIN-REV-001."
        ),
    },
    {
        "doc_code": "POL-ADM-001",
        "title": "Chính sách phân quyền tài khoản và nhật ký kiểm toán",
        "doc_type": "POLICY",
        "version": "1.0",
        "status": "ACTIVE",
        "effective_date": "2026-01-01",
        "subsystem": "ADMIN",
        "allowed_roles": ["MGR", "ADM"],
        "srs_refs": "ADM-01..04",
        "content_markdown": (
            "# 1. Quản trị tài khoản và phân quyền\n"
            "Chỉ quản trị viên (ADM) được cấp/thu hồi vai trò người dùng. Mọi thay đổi vai trò và xuất báo cáo CSV đều được ghi nhận vào nhật ký kiểm toán.\n"
            "Biểu mẫu yêu cầu cấp quyền: TPL-ADM-USR-001."
        ),
    },
]


class OKA01KnowledgeService:
    """
    OKA-01: Role-based Knowledge Assistant with Citations (01_AI_Requirements.pdf).
    - Automation level A0 (advisory only; user owns business decisions)
    - Strict role-based pre-filtering before ranking/generation (0% unauthorized leak)
    - Structured output: Policy/Rule first -> SOP steps -> Template codes + Citations
    - Active-priority conflict detection & explicit 'chưa đủ căn cứ' fallback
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
    def normalize_vi(text: str) -> str:
        s = (text or "").replace("đ", "d").replace("Đ", "D")
        s = unicodedata.normalize("NFKD", s)
        s = "".join(ch for ch in s if not unicodedata.combining(ch))
        s = re.sub(r"[^a-zA-Z0-9\s/_-]", " ", s).lower()
        return re.sub(r"\s+", " ", s).strip()

    @classmethod
    def tokenize_vi(cls, text: str) -> List[str]:
        norm = cls.normalize_vi(text)
        tokens = [t for t in re.split(r"[\s/_-]+", norm) if len(t) >= 2 and t not in _VI_STOPWORDS]
        return tokens

    @classmethod
    def parse_markdown_chunks(cls, content_markdown: str) -> List[Tuple[str, str]]:
        """
        Split markdown into heading-scoped chunks so each chunk keeps its section_path.
        """
        lines = (content_markdown or "").splitlines()
        h1 = h2 = h3 = ""
        current_lines: List[str] = []
        chunks: List[Tuple[str, str]] = []

        def _flush():
            body = "\n".join(current_lines).strip()
            if body:
                parts = [p for p in (h1, h2, h3) if p]
                sec_path = " > ".join(parts) if parts else "Tổng quan"
                chunks.append((sec_path, body))

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("### "):
                _flush()
                current_lines = []
                h3 = stripped[4:].strip()
            elif stripped.startswith("## "):
                _flush()
                current_lines = []
                h2 = stripped[3:].strip()
                h3 = ""
            elif stripped.startswith("# "):
                _flush()
                current_lines = []
                h1 = stripped[2:].strip()
                h2 = h3 = ""
            else:
                current_lines.append(line)
        _flush()
        return chunks

    def ingest_document(
        self,
        payload: KnowledgeDocumentCreateInput,
        *,
        actor_role: str,
    ) -> KnowledgeDocumentResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ MGR hoặc ADM mới có quyền nạp tài liệu tri thức.")

        doc = KnowledgeDocument(
            doc_code=payload.doc_code.strip().upper(),
            title=payload.title.strip(),
            doc_type=payload.doc_type,
            version=payload.version.strip(),
            status=payload.status,
            effective_date=payload.effective_date,
            subsystem=payload.subsystem,
            classification=payload.classification,
            allowed_roles_json=json.dumps(
                [r.strip().upper() for r in payload.allowed_roles], ensure_ascii=False
            ),
            srs_refs=payload.srs_refs,
        )
        parsed = self.parse_markdown_chunks(payload.content_markdown)
        chunk_objs: List[KnowledgeChunk] = []
        for idx, (sec_path, body) in enumerate(parsed):
            norm = self.normalize_vi(f"{doc.doc_code} {doc.title} {sec_path} {body}")
            kws = " ".join(dict.fromkeys(self.tokenize_vi(f"{doc.title} {sec_path}")))[:500]
            chunk_objs.append(
                KnowledgeChunk(
                    chunk_index=idx,
                    section_path=sec_path[:250],
                    content=body,
                    normalized_content=norm,
                    keywords=kws,
                )
            )
        self.repo.create_knowledge_document_with_chunks(doc, chunk_objs)
        self.db.commit()
        return KnowledgeDocumentResponse(
            id=doc.id,
            doc_code=doc.doc_code,
            title=doc.title,
            doc_type=doc.doc_type,
            version=doc.version,
            status=doc.status,
            effective_date=doc.effective_date,
            subsystem=doc.subsystem,
            allowed_roles=json.loads(doc.allowed_roles_json),
            chunk_count=len(chunk_objs),
        )

    def ensure_default_corpus_seeded(self) -> None:
        if self.repo.count_knowledge_documents() > 0:
            return
        for item in _DEFAULT_SEED_CORPUS:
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
            parsed = self.parse_markdown_chunks(item["content_markdown"])
            chunk_objs = [
                KnowledgeChunk(
                    chunk_index=idx,
                    section_path=sec_path[:250],
                    content=body,
                    normalized_content=self.normalize_vi(
                        f"{doc.doc_code} {doc.title} {sec_path} {body}"
                    ),
                    keywords=" ".join(
                        dict.fromkeys(self.tokenize_vi(f"{doc.title} {sec_path}"))
                    )[:500],
                )
                for idx, (sec_path, body) in enumerate(parsed)
            ]
            self.repo.create_knowledge_document_with_chunks(doc, chunk_objs)
        self.db.commit()

    def retrieve_chunks(
        self, *, question: str, user_role: str, top_k: int = 5
    ) -> Tuple[List[Tuple[KnowledgeChunk, KnowledgeDocument, float]], Optional[str]]:
        """
        Pre-filter by user_role, rank ACTIVE chunks, and detect conflicting SUPERSEDED docs.
        """
        q_tokens = self.tokenize_vi(question)
        q_norm = self.normalize_vi(question)
        if not q_tokens:
            return [], None

        q_lower = re.sub(r"[^\w\s/_-]", " ", (question or "").lower())
        q_accent_words = [
            w for w in re.split(r"[\s/_-]+", q_lower)
            if len(w) >= 2 and self.normalize_vi(w) not in _VI_STOPWORDS
        ]
        has_diacritics = q_lower != q_norm

        q_bigrams = {f"{q_tokens[i]} {q_tokens[i+1]}" for i in range(len(q_tokens) - 1)}
        accessible = self.repo.list_accessible_chunks_for_role(user_role)

        active_scored: List[Tuple[KnowledgeChunk, KnowledgeDocument, float]] = []
        superseded_hits: List[Tuple[KnowledgeChunk, KnowledgeDocument, float]] = []

        for chunk, doc in accessible:
            haystack = chunk.normalized_content or ""
            hay_words = set(re.split(r"[\s/_-]+", haystack))
            matched = sum(1 for tok in q_tokens if tok in hay_words)
            min_match = 2 if len(q_tokens) >= 2 else 1
            if matched < min_match:
                continue

            if has_diacritics and q_accent_words:
                raw_hay = re.sub(
                    r"[^\w\s/_-]",
                    " ",
                    f"{doc.doc_code} {doc.title} {chunk.section_path} {chunk.content}".lower(),
                )
                raw_words = set(re.split(r"[\s/_-]+", raw_hay))
                accent_matched = sum(1 for w in q_accent_words if w in raw_words)
                if accent_matched < min_match and doc.doc_code.lower() not in q_norm:
                    continue
                token_recall = accent_matched / len(q_accent_words)
            else:
                token_recall = matched / len(q_tokens)

            bigram_hits = sum(1 for bg in q_bigrams if bg in haystack)
            bigram_bonus = (0.15 * bigram_hits / max(1, len(q_bigrams))) if q_bigrams else 0.0
            code_bonus = 0.25 if doc.doc_code.lower() in q_norm else 0.0
            title_words = set(re.split(r"[\s/_-]+", self.normalize_vi(doc.title)))
            title_hits = sum(1 for tok in q_tokens if tok in title_words)
            title_bonus = 0.15 * (title_hits / len(q_tokens))
            score = round(min(1.0, token_recall * 0.7 + bigram_bonus + code_bonus + title_bonus), 4)

            if doc.status == "ACTIVE":
                active_scored.append((chunk, doc, score))
            else:
                superseded_hits.append((chunk, doc, score))

        active_scored.sort(key=lambda x: (-x[2], -len(x[0].content)))
        superseded_hits.sort(key=lambda x: -x[2])

        top_active = [item for item in active_scored if item[2] >= MIN_RETRIEVAL_SCORE][:top_k]

        conflict_notice: Optional[str] = None
        if top_active and superseded_hits and superseded_hits[0][2] >= MIN_RETRIEVAL_SCORE:
            top_sup_doc = superseded_hits[0][1]
            top_act_doc = top_active[0][1]
            if top_sup_doc.doc_code == top_act_doc.doc_code or top_sup_doc.subsystem == top_act_doc.subsystem:
                conflict_notice = (
                    f"Phát hiện tài liệu đã hết hiệu lực {top_sup_doc.doc_code} (v{top_sup_doc.version}, SUPERSEDED) "
                    f"liên quan cùng chủ đề; hệ thống ưu tiên áp dụng bản ACTIVE {top_act_doc.doc_code} (v{top_act_doc.version}) "
                    "và ghi nhận để Process Owner rà soát."
                )
        elif not top_active and superseded_hits and superseded_hits[0][2] >= MIN_RETRIEVAL_SCORE:
            top_sup_doc = superseded_hits[0][1]
            conflict_notice = (
                f"Chỉ tìm thấy tài liệu đã hết hiệu lực {top_sup_doc.doc_code} (v{top_sup_doc.version}, SUPERSEDED) "
                "và chưa có bản ACTIVE thay thế. Không áp dụng làm quy định hiện hành."
            )

        return top_active, conflict_notice

    def ask_question(
        self,
        *,
        question: str,
        user_id: Optional[int],
        username: str,
        user_role: str,
        top_k: int = 5,
    ) -> KnowledgeAskResponse:
        if user_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền truy cập Trợ lý tri thức OKA-01.")
        if not settings.OKA01_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI OKA-01 hiện đang tạm tắt (OKA01_ENABLED=false).")

        self.ensure_default_corpus_seeded()
        q_clean = (question or "").strip()
        if len(q_clean) < 3:
            raise BusinessRuleViolationError("Vui lòng nhập câu hỏi tối thiểu 3 ký tự.")

        top_chunks, conflict_notice = self.retrieve_chunks(
            question=q_clean, user_role=user_role, top_k=top_k
        )

        # Insufficient evidence guard -> never hallucinate new rules
        if not top_chunks:
            missing_info = [
                "Mã tài liệu, phân hệ nghiệp vụ (Sales / Vận tải / Thuê xe / Kho / Tài chính / Quản trị) hoặc từ khóa quy trình cụ thể.",
                "Nếu đây là quy định mới chưa có trong Business_Documents, vui lòng liên hệ Process Owner/ADM để bổ sung tài liệu ACTIVE.",
            ]
            answer_payload = {
                "policy_rule": "Chưa đủ căn cứ từ các tài liệu ACTIVE bạn có quyền đọc để kết luận quy định này.",
                "sop_steps": None,
                "templates": [],
                "missing_info": missing_info,
                "conflict_notice": conflict_notice,
            }
            log_obj = AIInteractionLog(
                interaction_code=self.repo.generate_interaction_code(),
                use_case_code="OKA-01",
                entity_type="KNOWLEDGE_QA",
                entity_code=f"QA-{user_role}",
                model_name="rule-guard",
                pipeline_version=PIPELINE_VERSION,
                used_fallback=True,
                status="FALLBACK",
                latency_ms=0,
                input_summary=self.gateway.minimize_pii_for_log(q_clean),
                error_code="INSUFFICIENT_EVIDENCE",
                actor_user_id=user_id,
                actor_username=username,
            )
            self.repo.create_interaction_log(log_obj)
            turn = KnowledgeQaTurn(
                ai_interaction_id=log_obj.id,
                user_id=user_id,
                username=username,
                user_role=user_role,
                question=q_clean,
                insufficient_evidence=True,
                answer_json=json.dumps(answer_payload, ensure_ascii=False),
                citations_json="[]",
            )
            self.repo.create_knowledge_qa_turn(turn)
            self.db.commit()
            return self._to_ask_response(turn, answer_payload, [], provider_source="FALLBACK")

        citations = [
            KnowledgeCitationItem(
                chunk_id=ch.id,
                doc_code=doc.doc_code,
                title=doc.title,
                doc_type=doc.doc_type,
                version=doc.version,
                status=doc.status,
                section_path=ch.section_path,
                excerpt=(ch.content[:220] + "...") if len(ch.content) > 220 else ch.content,
                score=score,
            )
            for ch, doc, score in top_chunks
        ]

        # Deterministic structured extraction from retrieved ACTIVE chunks
        policy_lines = [
            f"[{doc.doc_code} v{doc.version} - {ch.section_path}] {ch.content}"
            for ch, doc, _ in top_chunks
            if doc.doc_type in ("POLICY", "FAQ", "PROFILE")
        ]
        sop_lines = [
            f"[{doc.doc_code} v{doc.version} - {ch.section_path}] {ch.content}"
            for ch, doc, _ in top_chunks
            if doc.doc_type == "SOP"
        ]
        if not policy_lines:
            first_ch, first_doc, _ = top_chunks[0]
            policy_lines = [
                f"[{first_doc.doc_code} v{first_doc.version} - {first_ch.section_path}] {first_ch.content}"
            ]
        tpl_codes: List[str] = []
        for ch, doc, _ in top_chunks:
            if doc.doc_type == "TEMPLATE" and doc.doc_code not in tpl_codes:
                tpl_codes.append(doc.doc_code)
            for m in _TPL_CODE_RE.findall(ch.content):
                if m not in tpl_codes:
                    tpl_codes.append(m)

        def _fallback() -> Dict[str, Any]:
            return {
                "policy_rule": " ".join(policy_lines[:2]),
                "sop_steps": " ".join(sop_lines[:2]) if sop_lines else "Thực hiện theo hướng dẫn tại tài liệu trích dẫn.",
                "templates": tpl_codes,
                "cited_chunk_ids": [c.chunk_id for c in citations],
            }

        context_for_llm = json.dumps(
            [
                {
                    "chunk_id": ch.id,
                    "doc_code": doc.doc_code,
                    "doc_type": doc.doc_type,
                    "version": doc.version,
                    "section_path": ch.section_path,
                    "content": ch.content,
                }
                for ch, doc, _ in top_chunks
            ],
            ensure_ascii=False,
        )
        gw_res = self.gateway.run_structured(
            use_case_code="OKA-01",
            system_instruction=(
                "Bạn là Trợ lý tri thức nghiệp vụ mức A0. Chỉ trả lời dựa trên các đoạn tài liệu ACTIVE được cung cấp. "
                "Trình bày ngắn gọn: policy_rule trước, sop_steps sau, templates cần dùng. "
                "Không bịa quy định mới. Bắt buộc liệt kê cited_chunk_ids hợp lệ."
            ),
            user_data=f"Câu hỏi: {q_clean}\nNguồn được phép đọc:\n{context_for_llm}",
            response_schema=_GEMINI_OKA01_SCHEMA,
            fallback_fn=_fallback,
        )

        out = gw_res.output_data or _fallback()
        valid_ids = {c.chunk_id for c in citations}
        cited_ids = [cid for cid in (out.get("cited_chunk_ids") or []) if cid in valid_ids]
        final_citations = [c for c in citations if c.chunk_id in cited_ids] or citations

        answer_payload = {
            "policy_rule": str(out.get("policy_rule") or _fallback()["policy_rule"]),
            "sop_steps": str(out.get("sop_steps") or _fallback()["sop_steps"]),
            "templates": list(out.get("templates") or tpl_codes),
            "missing_info": [],
            "conflict_notice": conflict_notice,
        }

        # Do NOT store full internal document bodies in AIInteractionLog
        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="OKA-01",
            entity_type="KNOWLEDGE_QA",
            entity_code=f"QA-{user_role}",
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(q_clean),
            error_code=gw_res.error_code,
            actor_user_id=user_id,
            actor_username=username,
        )
        self.repo.create_interaction_log(log_obj)

        turn = KnowledgeQaTurn(
            ai_interaction_id=log_obj.id,
            user_id=user_id,
            username=username,
            user_role=user_role,
            question=q_clean,
            insufficient_evidence=False,
            answer_json=json.dumps(answer_payload, ensure_ascii=False),
            citations_json=json.dumps([c.model_dump() for c in final_citations], ensure_ascii=False),
        )
        self.repo.create_knowledge_qa_turn(turn)
        self.db.commit()

        provider_src = "FALLBACK" if gw_res.used_fallback else "GEMINI"
        return self._to_ask_response(turn, answer_payload, final_citations, provider_source=provider_src)

    def _to_ask_response(
        self,
        turn: KnowledgeQaTurn,
        answer_payload: Dict[str, Any],
        citations: List[KnowledgeCitationItem],
        provider_source: str = "FALLBACK",
    ) -> KnowledgeAskResponse:
        return KnowledgeAskResponse(
            turn_id=turn.id,
            question=turn.question,
            insufficient_evidence=turn.insufficient_evidence,
            policy_rule=answer_payload.get("policy_rule"),
            sop_steps=answer_payload.get("sop_steps"),
            templates=answer_payload.get("templates") or [],
            missing_info=answer_payload.get("missing_info") or [],
            conflict_notice=answer_payload.get("conflict_notice"),
            citations=citations,
            feedback_status=turn.feedback_status,
            feedback_note=turn.feedback_note,
            provider_source=provider_source,
            created_at_display=self._format_hcm(turn.created_at),
        )

    def get_chunk_detail(self, *, chunk_id: int, user_role: str) -> KnowledgeChunkDetailResponse:
        row = self.repo.get_knowledge_chunk_with_doc(chunk_id)
        if not row:
            raise EntityNotFoundError(f"Không tìm thấy đoạn nguồn #{chunk_id}.")
        chunk, doc = row
        allowed = [str(r).upper() for r in json.loads(doc.allowed_roles_json or "[]")]
        if (user_role or "").upper() not in allowed:
            raise PermissionDeniedError("Bạn không có quyền đọc tài liệu nguồn này.")
        return KnowledgeChunkDetailResponse(
            chunk_id=chunk.id,
            doc_code=doc.doc_code,
            title=doc.title,
            doc_type=doc.doc_type,
            version=doc.version,
            status=doc.status,
            effective_date=doc.effective_date,
            subsystem=doc.subsystem,
            section_path=chunk.section_path,
            content=chunk.content,
            srs_refs=doc.srs_refs,
        )

    def list_recent_turns_for_user(self, user_id: Optional[int]) -> List[KnowledgeAskResponse]:
        turns = self.repo.list_recent_qa_turns_for_user(user_id, limit=8)
        out: List[KnowledgeAskResponse] = []
        for t in turns:
            ans = json.loads(t.answer_json or "{}")
            cits = [KnowledgeCitationItem(**c) for c in json.loads(t.citations_json or "[]")]
            out.append(self._to_ask_response(t, ans, cits))
        return out

    def submit_feedback(
        self,
        *,
        turn_id: int,
        feedback_status: str,
        feedback_note: Optional[str],
        actor_user_id: Optional[int],
        actor_role: str,
    ) -> KnowledgeAskResponse:
        turn = self.repo.get_knowledge_qa_turn_by_id(turn_id)
        if not turn:
            raise EntityNotFoundError(f"Không tìm thấy lượt hỏi đáp #{turn_id}.")
        if turn.user_id != actor_user_id and actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Bạn không có quyền gửi phản hồi cho lượt hỏi đáp này.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        updated = self.repo.update_knowledge_qa_feedback(
            turn_id=turn_id,
            feedback_status=feedback_status,
            feedback_note=feedback_note,
            feedback_at=now_utc,
        )
        if updated and updated.ai_interaction_id:
            mapped = {
                "CORRECT": "ACCEPTED",
                "INCORRECT": "REJECTED",
                "INCOMPLETE": "EDITED",
            }.get(feedback_status, "ACCEPTED")
            log = self.repo.get_interaction_by_id(updated.ai_interaction_id)
            if log:
                log.feedback_status = mapped
                log.feedback_note = feedback_note
                log.reviewed_at = now_utc
        self.db.commit()
        ans = json.loads(updated.answer_json or "{}")
        cits = [KnowledgeCitationItem(**c) for c in json.loads(updated.citations_json or "[]")]
        return self._to_ask_response(updated, ans, cits)

    def get_metrics(self, *, actor_role: str) -> KnowledgeMetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ MGR hoặc ADM mới có quyền xem thống kê chất lượng OKA-01.")
        return KnowledgeMetricsResponse(**self.repo.get_oka01_metrics())

import logging
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.models.knowledge_base import KnowledgeDocument
from src.models.service_order import ServiceOrder
from src.models.trip import Trip
from src.models.warehouse_lot import WarehouseLot
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_oka04 import (
    ChecklistStepItem,
    ContextNextStepRequest,
    ContextNextStepResponse,
)
from src.services.ai_gateway import AIGateway
from src.services.oka01_knowledge_service import (
    ALL_OKA_ROLES,
    OKA01KnowledgeService,
)

logger = logging.getLogger(__name__)

PIPELINE_VERSION = "oka04-v1.0"


class OKA04ContextService:
    """
    OKA-04: Record-Context Assistant (01_AI_Requirements.pdf).
    - Automation level A0 (strictly read-only; never mutates ORDER/TRIP/WAREHOUSE_LOT/RECEIVABLE)
    - Detects stale context when DB status/version changed since screen opened
    - Separates hard SRS rules from operational SOP guidance (from ACTIVE docs)
    - Filters actionable links strictly by user role
    """

    def __init__(self, db: Session, *, gateway: Optional[AIGateway] = None):
        self.db = db
        self.repo = AIRepository(db)
        self.gateway = gateway or AIGateway()

    def _active_citations_for_subsystem(self, subsystem: str) -> List[str]:
        OKA01KnowledgeService(self.db).ensure_default_corpus_seeded()
        docs = (
            self.db.query(KnowledgeDocument)
            .filter(
                KnowledgeDocument.status == "ACTIVE",
                KnowledgeDocument.subsystem == subsystem,
            )
            .all()
        )
        return [f"{d.doc_code} (v{d.version})" for d in docs]

    @staticmethod
    def _filter_step(
        *,
        step_title: str,
        target_status: Optional[str],
        is_allowed_by_srs: bool,
        required_roles: List[str],
        action_url: Optional[str],
        user_role: str,
    ) -> ChecklistStepItem:
        can_exec = is_allowed_by_srs and (user_role in required_roles)
        return ChecklistStepItem(
            step_title=step_title,
            target_status=target_status,
            is_allowed_by_srs=is_allowed_by_srs,
            can_execute=can_exec,
            action_url=action_url if can_exec else None,
            required_roles=required_roles,
        )

    def _evaluate_trip(
        self, code: str, user_role: str
    ) -> Tuple[str, Optional[int], List[str], List[str], List[ChecklistStepItem], List[str]]:
        trip = self.db.query(Trip).filter(Trip.reference_code == code).first()
        if not trip and code.isdigit():
            trip = self.db.query(Trip).filter(Trip.id == int(code)).first()
        if not trip:
            raise EntityNotFoundError(f"Không tìm thấy chuyến vận tải {code}.")

        st = trip.status
        has_pod = len(trip.evidence or []) > 0
        open_issues = [i for i in (trip.issues or []) if getattr(i, "status", "") != "RESOLVED"]

        hard_rules: List[str] = [
            "Máy trạng thái SRS bắt buộc: UNASSIGNED -> ASSIGNED -> PICKED_UP -> IN_TRANSIT -> DELIVERED -> COMPLETED (không nhảy cóc).",
            "BR-06 / BR-07: Xe phân công không vượt tải trọng và không trùng lịch xe/tài xế.",
        ]
        guidance: List[str] = []
        steps: List[ChecklistStepItem] = []

        if st == "UNASSIGNED":
            guidance.append("Kiểm tra tải trọng hàng và lịch trống của xe/tài xế trước khi gán chuyến (SOP-TRN-002).")
            steps.append(
                self._filter_step(
                    step_title="Phân công xe và tài xế cho chuyến",
                    target_status="ASSIGNED",
                    is_allowed_by_srs=True,
                    required_roles=["DSP"],
                    action_url=f"/trips/{trip.id}/dispatch",
                    user_role=user_role,
                )
            )
        elif st == "ASSIGNED":
            guidance.append("Xác nhận tài xế nhận hàng thực tế và ghi nhận thời điểm lấy hàng.")
            steps.append(
                self._filter_step(
                    step_title="Ghi nhận đã lấy hàng (PICKED_UP)",
                    target_status="PICKED_UP",
                    is_allowed_by_srs=True,
                    required_roles=["DSP"],
                    action_url=f"/trips/{trip.id}",
                    user_role=user_role,
                )
            )
        elif st == "PICKED_UP":
            guidance.append("Cập nhật xuất phát vận chuyển sang trạng thái IN_TRANSIT.")
            steps.append(
                self._filter_step(
                    step_title="Chuyển trạng thái đang vận chuyển (IN_TRANSIT)",
                    target_status="IN_TRANSIT",
                    is_allowed_by_srs=True,
                    required_roles=["DSP"],
                    action_url=f"/trips/{trip.id}",
                    user_role=user_role,
                )
            )
        elif st == "IN_TRANSIT":
            hard_rules.append("Bắt buộc có bằng chứng giao nhận POD (PDF/JPG/PNG) và thời gian giao thực tế để hoàn tất.")
            guidance.append("Nếu có sự cố trên đường, lập biên bản theo mẫu TPL-TRN-001.")
            steps.append(
                self._filter_step(
                    step_title="Ghi nhận đã giao hàng (DELIVERED) & tải lên POD",
                    target_status="DELIVERED",
                    is_allowed_by_srs=True,
                    required_roles=["DSP"],
                    action_url=f"/trips/{trip.id}",
                    user_role=user_role,
                )
            )
        elif st == "DELIVERED":
            if not has_pod:
                hard_rules.append("CHẶN COMPLETED: Chuyến chưa có bằng chứng POD (PDF/JPG/PNG); không được đóng COMPLETED.")
                steps.append(
                    self._filter_step(
                        step_title="Tải lên bằng chứng POD trước khi hoàn tất",
                        target_status="COMPLETED",
                        is_allowed_by_srs=False,
                        required_roles=["DSP"],
                        action_url=f"/trips/{trip.id}",
                        user_role=user_role,
                    )
                )
            else:
                guidance.append("Đã có POD hợp lệ; kiểm tra đối soát sự cố trước khi đóng COMPLETED.")
                steps.append(
                    self._filter_step(
                        step_title="Hoàn tất chuyến vận tải (COMPLETED)",
                        target_status="COMPLETED",
                        is_allowed_by_srs=True,
                        required_roles=["DSP"],
                        action_url=f"/trips/{trip.id}",
                        user_role=user_role,
                    )
                )
        else:
            guidance.append(f"Chuyến đang ở trạng thái cuối ({st}); chỉ hỗ trợ tra cứu lịch sử.")

        if open_issues:
            guidance.append(f"Lưu ý: Chuyến đang có {len(open_issues)} sự cố chưa đóng; cần rà soát theo TPL-TRN-001.")

        cits = self._active_citations_for_subsystem("FREIGHT")
        return st, None, hard_rules, guidance, steps, cits

    def _evaluate_order(
        self, code: str, user_role: str
    ) -> Tuple[str, Optional[int], List[str], List[str], List[ChecklistStepItem], List[str]]:
        order = self.db.query(ServiceOrder).filter(ServiceOrder.order_code == code).first()
        if not order:
            raise EntityNotFoundError(f"Không tìm thấy đơn dịch vụ {code}.")

        st = order.status
        hard_rules: List[str] = [
            "BR-15: Chỉ được phép hủy đơn trước khi bàn giao/bắt đầu thực hiện (trạng thái CONFIRMED).",
        ]
        guidance: List[str] = []
        steps: List[ChecklistStepItem] = []

        if st == "CONFIRMED":
            guidance.append("Đơn đã xác nhận; có thể bàn giao sang điều phối/kho hoặc hủy trước thực hiện bằng TPL-ORD-CAN-001.")
            steps.append(
                self._filter_step(
                    step_title="Theo dõi / chuyển thực hiện đơn (IN_PROGRESS)",
                    target_status="IN_PROGRESS",
                    is_allowed_by_srs=True,
                    required_roles=["SAL", "DSP", "MGR"],
                    action_url=f"/sales/orders/{order.order_code}",
                    user_role=user_role,
                )
            )
            steps.append(
                self._filter_step(
                    step_title="Hủy đơn trước thực hiện (BR-15)",
                    target_status="CANCELLED",
                    is_allowed_by_srs=True,
                    required_roles=["SAL", "MGR"],
                    action_url=f"/sales/orders/{order.order_code}",
                    user_role=user_role,
                )
            )
        elif st == "IN_PROGRESS":
            hard_rules.append("CHẶN HỦY ĐƠN (BR-15): Đơn đang thực hiện (IN_PROGRESS), không được hủy theo luồng chuẩn.")
            guidance.append("Theo dõi tiến độ thực hiện chuyến/thuê xe/lô kho cho tới khi hoàn tất.")
            steps.append(
                self._filter_step(
                    step_title="Hoàn tất đơn khi dịch vụ gốc đã kết thúc",
                    target_status="COMPLETED",
                    is_allowed_by_srs=True,
                    required_roles=["SAL", "MGR"],
                    action_url=f"/sales/orders/{order.order_code}",
                    user_role=user_role,
                )
            )
        else:
            guidance.append(f"Đơn đang ở trạng thái cuối ({st}); chỉ tra cứu lịch sử.")

        cits = self._active_citations_for_subsystem("SALES")
        return st, order.version, hard_rules, guidance, steps, cits

    def _evaluate_warehouse_lot(
        self, code: str, user_role: str
    ) -> Tuple[str, Optional[int], List[str], List[str], List[ChecklistStepItem], List[str]]:
        lot = self.db.query(WarehouseLot).filter(WarehouseLot.lot_code == code).first()
        if not lot:
            raise EntityNotFoundError(f"Không tìm thấy lô kho {code}.")

        st = lot.status
        hard_rules: List[str] = [
            "WHS-Rule: Tuyệt đối không cho phép xuất kho hoặc điều chỉnh làm tồn kho âm.",
        ]
        guidance: List[str] = []
        steps: List[ChecklistStepItem] = []

        if st == "WAITING_RECEIPT":
            guidance.append("Đối chiếu số lượng và đơn vị đếm theo phiếu nhập TPL-WHS-IN-001 trước khi ghi sổ POSTED.")
            steps.append(
                self._filter_step(
                    step_title="Ghi nhận phiếu nhập kho chuyển sang IN_STORAGE",
                    target_status="IN_STORAGE",
                    is_allowed_by_srs=True,
                    required_roles=["WHS"],
                    action_url=f"/warehouse-lots/{lot.lot_code}",
                    user_role=user_role,
                )
            )
        elif st == "IN_STORAGE":
            guidance.append("Có thể lập phiếu xuất TPL-WHS-OUT-001, điều chỉnh TPL-WHS-ADJ-001 (nếu lệch kiểm kê), hoặc hoàn tất lô.")
            steps.append(
                self._filter_step(
                    step_title="Hoàn tất lô kho (COMPLETED) sau khi xuất hết tồn",
                    target_status="COMPLETED",
                    is_allowed_by_srs=True,
                    required_roles=["WHS", "MGR"],
                    action_url=f"/warehouse-lots/{lot.lot_code}",
                    user_role=user_role,
                )
            )
        else:
            guidance.append(f"Lô kho đang ở trạng thái cuối ({st}); chỉ tra cứu chứng từ.")

        cits = self._active_citations_for_subsystem("WAREHOUSE")
        return st, lot.version, hard_rules, guidance, steps, cits

    def _evaluate_receivable(
        self, code: str, user_role: str
    ) -> Tuple[str, Optional[int], List[str], List[str], List[ChecklistStepItem], List[str]]:
        order = self.db.query(ServiceOrder).filter(ServiceOrder.order_code == code).first()
        if not order:
            raise EntityNotFoundError(f"Không tìm thấy khoản phải thu cho đơn {code}.")

        remaining = max(0, int(order.locked_amount_vnd or 0) - int(order.collected_amount_vnd or 0))
        eff_status = "CANCELLED" if order.status == "CANCELLED" else ("PAID" if remaining == 0 else "OPEN")
        hard_rules: List[str] = [
            "FIN-Rule: Không xóa cứng giao dịch thu tiền đã POSTED; sai lệch phải lập phiếu đảo khoản thu (TPL-FIN-REV-001).",
        ]
        guidance: List[str] = []
        steps: List[ChecklistStepItem] = []

        if eff_status == "OPEN":
            guidance.append(f"Số tiền còn phải thu: {remaining:,} VNĐ. Cần chứng từ đối chiếu hợp lệ khi ghi nhận thu tiền.")
            steps.append(
                self._filter_step(
                    step_title="Ghi nhận thu tiền khoản phải thu",
                    target_status="PAID",
                    is_allowed_by_srs=True,
                    required_roles=["FIN"],
                    action_url="/finance/receivables",
                    user_role=user_role,
                )
            )
        elif eff_status == "PAID":
            guidance.append("Khoản phải thu đã tất toán đủ; nếu phát hiện thu nhầm, lập phiếu đảo khoản thu (FIN-03).")
        else:
            hard_rules.append("Đơn đã hủy (CANCELLED); không ghi nhận thu tiền mới.")

        cits = self._active_citations_for_subsystem("FINANCE")
        return eff_status, order.version, hard_rules, guidance, steps, cits

    def get_next_steps(
        self,
        *,
        payload: ContextNextStepRequest,
        user_id: Optional[int],
        username: str,
        user_role: str,
    ) -> ContextNextStepResponse:
        if user_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền sử dụng trợ lý ngữ cảnh OKA-04.")
        if not settings.OKA04_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI OKA-04 hiện đang tạm tắt (OKA04_ENABLED=false).")

        code = payload.entity_code.strip().upper()
        if payload.entity_type == "TRIP":
            cur_st, cur_ver, hard_rules, guidance, steps, cits = self._evaluate_trip(code, user_role)
        elif payload.entity_type == "ORDER":
            cur_st, cur_ver, hard_rules, guidance, steps, cits = self._evaluate_order(code, user_role)
        elif payload.entity_type == "WAREHOUSE_LOT":
            cur_st, cur_ver, hard_rules, guidance, steps, cits = self._evaluate_warehouse_lot(code, user_role)
        else:
            cur_st, cur_ver, hard_rules, guidance, steps, cits = self._evaluate_receivable(code, user_role)

        # Stale context detection
        is_stale = False
        if payload.expected_status and payload.expected_status.strip().upper() != cur_st:
            is_stale = True
        if payload.expected_version is not None and cur_ver is not None and payload.expected_version != cur_ver:
            is_stale = True

        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="OKA-04",
            entity_type=payload.entity_type,
            entity_code=code,
            model_name="rule-state-machine",
            pipeline_version=PIPELINE_VERSION,
            used_fallback=True,
            status="FALLBACK",
            latency_ms=0,
            input_summary=self.gateway.minimize_pii_for_log(
                f"{payload.entity_type}:{code} status={cur_st} stale={is_stale}"
            ),
            actor_user_id=user_id,
            actor_username=username,
        )
        self.repo.create_interaction_log(log_obj)
        self.db.commit()

        if is_stale:
            return ContextNextStepResponse(
                entity_type=payload.entity_type,
                entity_code=code,
                current_status=cur_st,
                current_version=cur_ver,
                stale_context=True,
                reload_message=(
                    f"Dữ liệu hồ sơ {code} đã thay đổi sau lúc mở màn hình (trạng thái hiện tại: {cur_st}). "
                    "Vui lòng tải lại trang thay vì thao tác trên ngữ cảnh cũ."
                ),
                hard_rules=hard_rules,
                operational_guidance=[],
                checklist=[],
                citations=cits,
                provider_source="FALLBACK",
            )

        return ContextNextStepResponse(
            entity_type=payload.entity_type,
            entity_code=code,
            current_status=cur_st,
            current_version=cur_ver,
            stale_context=False,
            reload_message=None,
            hard_rules=hard_rules,
            operational_guidance=guidance,
            checklist=steps,
            citations=cits,
            provider_source="FALLBACK",
        )

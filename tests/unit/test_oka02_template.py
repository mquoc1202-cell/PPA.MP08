import json

import pytest
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError, PermissionDeniedError
from src.models.knowledge_base import KnowledgeDocument
from src.models.template_guidance import TemplateGuidanceProfile
from src.repositories.ai_repo import AIRepository
from src.services.oka02_template_service import OKA02TemplateService


def test_oka02_21_situations_top3_accuracy_and_no_fabrication(
    db_session: Session, seed_test_users
):
    """
    Acceptance criteria (01_AI_Requirements.pdf):
    - Top-3 retrieval contains right template/SOP in >= 95% cases
    - Fields grouped into SYSTEM / USER_INPUT / APPROVAL_REQUIRED
    - Missing field values are NEVER fabricated (value is None)
    - SUPERSEDED versions are NEVER recommended as active
    """
    mgr = seed_test_users["mgr"]
    svc = OKA02TemplateService(db_session)
    svc.ensure_default_templates_seeded()

    cases = [
        ("Khách hàng đề nghị hủy đơn dịch vụ trước khi giao hàng", "TPL-ORD-CAN-001"),
        ("Cần hủy đơn trước khi bắt đầu thực hiện chuyến", "TPL-ORD-CAN-001"),
        ("Hủy đơn dịch vụ theo BR-15 và lý do hủy", "TPL-ORD-CAN-001"),
        ("Khách gửi yêu cầu thiếu thông tin cần gọi điện làm rõ bổ sung", "TPL-SAL-002"),
        ("Ghi nhận làm rõ qua email trước khi lập báo giá", "TPL-SAL-002"),
        ("Bổ sung thông tin yêu cầu khách hàng SAL-02", "TPL-SAL-002"),
        ("Xe vận tải gặp sự cố hỏng xe giữa đường cần lập biên bản", "TPL-TRN-001"),
        ("Chuyến hàng bị chậm giờ kẹt xe phát sinh sự cố", "TPL-TRN-001"),
        ("Ghi nhận sự cố hư hỏng hàng hóa vận tải TRN-05", "TPL-TRN-001"),
        ("Bàn giao xe thuê cho khách và ghi nhận số kilomet", "TPL-RNT-001"),
        ("Tiếp nhận hoàn trả xe thuê kiểm tra tình trạng phương tiện", "TPL-RNT-001"),
        ("Lập biên bản bàn giao nhận xe thuê RNT-03", "TPL-RNT-001"),
        ("Kiểm kê kho phát hiện sai lệch số lượng tồn kho cần điều chỉnh", "TPL-WHS-ADJ-001"),
        ("Điều chỉnh chứng từ nhập xuất kho khi lệch kiểm kê", "TPL-WHS-ADJ-001"),
        ("Lập phiếu điều chỉnh tồn kho WHS-05", "TPL-WHS-ADJ-001"),
        ("Kế toán ghi nhận thu nhầm số tiền cần đảo khoản thu", "TPL-FIN-REV-001"),
        ("Cần đảo bút toán khoản thu đã POSTED sai khách hàng", "TPL-FIN-REV-001"),
        ("Lập phiếu đảo khoản thu thanh toán FIN-03", "TPL-FIN-REV-001"),
        ("Cấp tài khoản mới và phân quyền vai trò nhân viên", "TPL-ADM-USR-001"),
        ("Khóa quyền truy cập hoặc đổi vai trò người dùng ADM-02", "TPL-ADM-USR-001"),
        ("Yêu cầu cấp phân quyền tài khoản nhân viên mới", "TPL-ADM-USR-001"),
    ]

    hits = 0
    for sit, expected_tpl in cases:
        res = svc.recommend_templates(
            situation=sit,
            user_id=mgr.id,
            username=mgr.username,
            user_role="MGR",
            top_k=3,
        )
        assert len(res.recommendations) <= 3
        if any(r.template_code == expected_tpl for r in res.recommendations):
            hits += 1
        for r in res.recommendations:
            assert r.status == "ACTIVE"
            assert len(r.system_fields) >= 1
            assert len(r.user_input_fields) >= 1
            assert len(r.approval_required_fields) >= 1
            for f in r.system_fields + r.user_input_fields + r.approval_required_fields:
                assert f.value is None  # Never fabricate missing data

    assert (hits / len(cases)) >= 0.95


def test_oka02_superseded_warning_and_role_isolation(
    db_session: Session, seed_test_users, monkeypatch
):
    mgr = seed_test_users["mgr"]
    dsp = seed_test_users["dsp"]
    svc = OKA02TemplateService(db_session)
    svc.ensure_default_templates_seeded()

    # Add a SUPERSEDED v1.0 of TPL-ORD-CAN-001
    repo = AIRepository(db_session)
    old_doc = KnowledgeDocument(
        doc_code="TPL-ORD-CAN-001",
        title="Biểu mẫu hủy đơn dịch vụ (Bản cũ 1.0)",
        doc_type="TEMPLATE",
        version="1.0",
        status="SUPERSEDED",
        subsystem="SALES",
        allowed_roles_json=json.dumps(["SAL", "DSP", "MGR", "ADM"]),
    )
    db_session.add(old_doc)
    db_session.flush()
    old_prof = TemplateGuidanceProfile(
        document_id=old_doc.id,
        template_code="TPL-ORD-CAN-001",
        situation_summary="Hủy đơn dịch vụ bản cũ",
        guidance_steps_json=json.dumps(["Bước cũ"]),
        fields_json=json.dumps([
            {"field_name": "order_code", "field_label": "Mã đơn", "category": "SYSTEM", "source_hint": "HT"},
            {"field_name": "reason", "field_label": "Lý do", "category": "USER_INPUT", "source_hint": "SAL"},
            {"field_name": "app", "field_label": "Duyệt", "category": "APPROVAL_REQUIRED", "source_hint": "MGR"},
        ]),
    )
    repo.create_template_profile(old_prof)
    db_session.commit()

    # Recommend must NEVER return SUPERSEDED version 1.0
    rec = svc.recommend_templates(
        situation="Hủy đơn dịch vụ trước thực hiện",
        user_id=mgr.id,
        username=mgr.username,
        user_role="MGR",
    )
    # Recommend must NEVER return SUPERSEDED version 1.0 of TPL-ORD-CAN-001
    assert len(rec.recommendations) >= 1
    assert all(r.status == "ACTIVE" for r in rec.recommendations)
    assert not any(r.template_code == "TPL-ORD-CAN-001" and r.version == "1.0" for r in rec.recommendations)

    # Opening old_doc directly returns superseded_warning + active_replacement (v2.0)
    det = svc.get_template_detail(doc_id=old_doc.id, user_role="MGR")
    assert det.is_superseded is True
    assert det.superseded_warning is not None and "SUPERSEDED" in det.superseded_warning
    assert det.active_replacement is not None and det.active_replacement.version == "2.0"

    # DSP cannot open FIN template
    fin_rec = svc.recommend_templates(
        situation="Đảo khoản thu thanh toán",
        user_id=mgr.id,
        username=mgr.username,
        user_role="MGR",
    )
    fin_doc_id = next(r.doc_id for r in fin_rec.recommendations if r.template_code == "TPL-FIN-REV-001")
    with pytest.raises(PermissionDeniedError):
        svc.get_template_detail(doc_id=fin_doc_id, user_role=dsp.role)

    # Kill switch
    monkeypatch.setattr(settings, "OKA02_ENABLED", False)
    with pytest.raises(BusinessRuleViolationError):
        svc.recommend_templates(
            situation="Hủy đơn",
            user_id=mgr.id,
            username=mgr.username,
            user_role="MGR",
        )

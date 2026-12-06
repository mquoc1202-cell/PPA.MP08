from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    PermissionDeniedError,
)
from src.services.ai_gateway import AIGateway
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri03_classification_service import SRI03ClassificationService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _mk_freight_req(db: Session, sal_user, *, notes: str):
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    return ServiceRequestIntakeService(db).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty Test SRI03",
            "contact_name": "Anh Hùng",
            "phone": "0909333444",
            "pickup_location": "Kho A",
            "dropoff_location": "Kho B",
            "cargo_description": "Hàng hóa",
            "estimated_weight_kg": 1000,
            "expected_pickup_time": future_pickup,
            "notes": notes,
        },
        actor_user_id=sal_user.id,
        actor_username=sal_user.username,
    )


def test_sri03_macro_f1_above_threshold_with_confusion_matrix():
    eval_samples = [
        ("Cần vận tải 1.5 tấn hàng từ Kho Tân Bình đến Cảng Cát Lái, xin báo giá", "FREIGHT"),
        ("Chở hàng 800 kg giao tới KCN Sóng Thần", "FREIGHT"),
        ("Gửi hàng từ kho Q7 đến kho Long An, khối lượng 2 tấn", "FREIGHT"),
        ("Cần chuyển hàng điện máy 500 kg từ cảng về kho", "FREIGHT"),
        ("Vận chuyển hàng tiêu dùng 1200 kg tới KCN VSIP", "FREIGHT"),
        ("Cần thuê xe 3.5 tấn tự lái 3 ngày, bàn giao xe tại quận 7", "RENTAL"),
        ("Cho thuê xe có tài chạy 5 ngày thuê, tính theo kilomet", "RENTAL"),
        ("Muốn thuê xe tải 2 tấn trong 2 ngày để chở đồ nội bộ", "RENTAL"),
        ("Cần thuê xe có tài bàn giao xe sáng thứ 2, trả xe thứ 6", "RENTAL"),
        ("Xin báo giá thuê xe 5 tấn theo ngày thuê", "RENTAL"),
        ("Cần lưu kho 50 pallet hàng thực phẩm, nhập kho tuần sau", "WAREHOUSE"),
        ("Gửi kho 100 kiện hàng bảo quản và xuất kho theo đợt", "WAREHOUSE"),
        ("Cần thuê kho lưu bãi lô hàng 30 thùng trong 1 tháng", "WAREHOUSE"),
        ("Hỏi thủ tục nhập kho và kiểm đếm tồn kho theo pallet", "WAREHOUSE"),
        ("Báo giá lưu kho bảo quản lô hàng 20 kiện", "WAREHOUSE"),
    ]
    labels = ["FREIGHT", "RENTAL", "WAREHOUSE"]
    cm = {t: {p: 0 for p in labels + ["OTHER"]} for t in labels}
    for text, true_lbl in eval_samples:
        pred_svc, _, _, _ = SRI03ClassificationService.deterministic_classify(text)
        col = pred_svc if pred_svc in labels else "OTHER"
        cm[true_lbl][col] += 1

    f1s = []
    for lbl in labels:
        tp = cm[lbl][lbl]
        fp = sum(cm[t][lbl] for t in labels if t != lbl)
        fn = sum(cm[lbl][p] for p in labels + ["OTHER"] if p != lbl)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
    macro_f1 = sum(f1s) / len(f1s)
    assert macro_f1 >= 0.85, f"Macro F1={macro_f1:.3f}, cm={cm}"


def test_sri03_insufficient_info_and_transparent_priority():
    svc, intent, _, _ = SRI03ClassificationService.deterministic_classify("Alo kiểm tra giúp")
    assert svc == "INSUFFICIENT_INFO"

    p_urgent, _ = SRI03ClassificationService.compute_transparent_priority(
        "Cần chuyển hàng gấp ngay hôm nay", "QUOTE_REQUEST"
    )
    assert p_urgent == "URGENT"

    p_comp, _ = SRI03ClassificationService.compute_transparent_priority(
        "Khiếu nại hàng giao trễ", "COMPLAINT"
    )
    assert p_comp == "URGENT"


def test_sri03_review_a1_and_false_alarm_metrics(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    req = _mk_freight_req(db_session, sal, notes="Cần vận tải 1 tấn gấp")
    svc = SRI03ClassificationService(db_session, gateway=AIGateway(provider=None))

    with pytest.raises(PermissionDeniedError):
        svc.classify_request(req.request_code, actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

    cls_res = svc.classify_request(
        req.request_code,
        source_text="Cần vận tải 1 tấn hàng từ kho A đến kho B gấp ngay hôm nay",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert cls_res.predicted_service_type == "FREIGHT"
    assert cls_res.predicted_priority == "URGENT"

    with pytest.raises(ConflictError):
        svc.review_classification(
            cls_res.id, decision="ACCEPTED", final_service_type=None, final_intent=None, final_priority=None,
            review_note=None, version=cls_res.version + 10,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    # SAL downgrades URGENT -> NORMAL -> counted as false alarm in metrics
    edited = svc.review_classification(
        cls_res.id,
        decision="EDITED",
        final_service_type="FREIGHT",
        final_intent="QUOTE_REQUEST",
        final_priority="NORMAL",
        review_note="Khách không cần gấp như ghi chú",
        version=cls_res.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert edited.review_status == "EDITED"

    with pytest.raises(BusinessRuleViolationError):
        svc.review_classification(
            cls_res.id, decision="ACCEPTED", final_service_type=None, final_intent=None, final_priority=None,
            review_note=None, version=edited.version,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    metrics = svc.get_metrics(actor_role="MGR")
    assert metrics.total_classifications == 1
    assert metrics.urgent_high_false_alarm_count == 1
    assert metrics.false_alarm_rate == 1.0

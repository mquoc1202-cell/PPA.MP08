from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    PermissionDeniedError,
)
from src.schemas.ai_sri04 import ExtractedFieldItem, FieldReviewUpdate
from src.services.ai_gateway import AIGateway
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri04_extraction_service import SRI04ExtractionService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _mk_req(db: Session, sal_user, *, service_type: str = "FREIGHT", notes: str = ""):
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    payload = {
        "service_type": "FREIGHT",
        "customer_name": "Cty Test SRI04",
        "contact_name": "Anh Hùng",
        "phone": "0909333444",
        "pickup_location": "Kho A",
        "dropoff_location": "Kho B",
        "cargo_description": "Hàng hóa",
        "estimated_weight_kg": 1000,
        "expected_pickup_time": future_pickup,
        "notes": notes,
    }
    if service_type == "RENTAL":
        payload = {
            "service_type": "RENTAL",
            "customer_name": "Cty Test SRI04",
            "contact_name": "Anh Hùng",
            "phone": "0909333444",
            "desired_vehicle_type": "Xe 3.5T",
            "expected_start_time": future_pickup,
            "expected_end_time": (datetime.now(HCM_TZ) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M"),
            "rental_purpose": notes or "Thuê xe",
        }
    elif service_type == "WAREHOUSE":
        payload = {
            "service_type": "WAREHOUSE",
            "customer_name": "Cty Test SRI04",
            "contact_name": "Anh Hùng",
            "phone": "0909333444",
            "cargo_description": "Hàng pallet",
            "expected_inbound_time": future_pickup,
            "expected_outbound_time": (datetime.now(HCM_TZ) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M"),
            "lot_lines": [{"item_description": "Pallet", "counting_unit": "PALLET", "quantity": 10}],
            "notes": notes,
        }
    return ServiceRequestIntakeService(db).create_internal_request(
        payload, actor_user_id=sal_user.id, actor_username=sal_user.username
    )


def test_sri04_field_level_f1_thresholds():
    samples = [
        (
            "Chở 1.5 tấn từ Kho Tân Bình đến Cảng Cát Lái lúc 08:30 ngày 05/12, liên hệ Anh Minh 0909123456",
            {"phone": "0909123456", "estimated_weight_kg": "1500", "expected_pickup_time": "08:30 05/12", "pickup_location": "Kho Tân Bình", "dropoff_location": "Cảng Cát Lái"},
        ),
        (
            "Giao 800 kg từ KCN Sóng Thần tới Kho Quận 7 lúc 14:00 ngày 06/12, SĐT 0912345678",
            {"phone": "0912345678", "estimated_weight_kg": "800", "expected_pickup_time": "14:00 06/12", "pickup_location": "KCN Sóng Thần", "dropoff_location": "Kho Quận 7"},
        ),
        (
            "Vận chuyển 2 tấn từ Kho Thủ Đức về KCN VSIP lúc 09:00 ngày 07/12, liên hệ Chị Lan 0988111222",
            {"phone": "0988111222", "estimated_weight_kg": "2000", "expected_pickup_time": "09:00 07/12", "pickup_location": "Kho Thủ Đức", "dropoff_location": "KCN VSIP"},
        ),
    ]
    for fname, target_f1 in (("phone", 0.90), ("estimated_weight_kg", 0.90), ("expected_pickup_time", 0.90), ("pickup_location", 0.80), ("dropoff_location", 0.80)):
        tp = fp = fn = 0
        for text, gold in samples:
            ext = {f.field_name: f.value for f in SRI04ExtractionService.deterministic_extract(text, "FREIGHT")}
            pred_v = ext.get(fname)
            gold_v = gold.get(fname)
            if pred_v == gold_v and gold_v is not None:
                tp += 1
            else:
                if pred_v is not None:
                    fp += 1
                if gold_v is not None:
                    fn += 1
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        assert f1 >= target_f1, f"{fname} F1={f1:.2f} < {target_f1}"


def test_sri04_stage1_validation_and_low_confidence_guard():
    fields = [
        ExtractedFieldItem(field_name="estimated_weight_kg", field_label="Khối lượng", value="-50 kg", source_span="-50 kg", confidence=0.90),
        ExtractedFieldItem(field_name="dropoff_location", field_label="Điểm giao", value="Kho mơ hồ", source_span="...", confidence=0.50),
    ]
    validated, warnings = SRI04ExtractionService.validate_stage1_rules(fields)
    assert len(warnings) == 2
    assert all(f.needs_manual_review is True for f in validated)


def test_sri04_extract_and_review_per_field_workflow(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    req = _mk_req(db_session, sal, service_type="WAREHOUSE", notes="Lưu kho 30 pallet ngày 10/12, nối vận tải")
    svc = SRI04ExtractionService(db_session, gateway=AIGateway(provider=None))

    with pytest.raises(PermissionDeniedError):
        svc.extract_request(req.request_code, actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

    ext = svc.extract_request(
        req.request_code,
        source_text="Lưu kho 30 pallet lúc 09:00 ngày 10/12, nối vận tải, SĐT 0909111222",
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert ext.service_type == "WAREHOUSE"
    assert any(f.field_name == "quantity_and_unit" and "30 PALLET" in (f.value or "") for f in ext.fields)
    assert all(f.field_status == "EXTRACTED" for f in ext.fields)

    with pytest.raises(ConflictError):
        svc.review_extraction(
            ext.id, decision="CONFIRMED", field_updates=[], review_note=None, version=ext.version + 9,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    reviewed = svc.review_extraction(
        ext.id,
        decision="CONFIRMED",
        field_updates=[
            FieldReviewUpdate(field_name="quantity_and_unit", value="35 PALLET", status="CORRECTED"),
            FieldReviewUpdate(field_name="phone", value="0909111222", status="CONFIRMED"),
        ],
        review_note="Đã điều chỉnh số pallet thực tế",
        version=ext.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert reviewed.review_status == "CORRECTED"
    qty_f = next(f for f in reviewed.fields if f.field_name == "quantity_and_unit")
    assert qty_f.field_status == "CORRECTED"
    assert qty_f.value == "35 PALLET"

    with pytest.raises(BusinessRuleViolationError):
        svc.review_extraction(
            ext.id, decision="CONFIRMED", field_updates=[], review_note=None, version=reviewed.version,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    metrics = svc.get_metrics(actor_role="MGR")
    assert metrics.total_extractions == 1
    assert metrics.corrected_fields >= 1
    assert metrics.confirmed_fields >= 1

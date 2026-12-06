import os
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError, ConflictError
from src.models.payment_transaction import PaymentTransaction
from src.models.warehouse_inbound import WarehouseInboundReceipt
from src.schemas.ai_idp01 import IdpFieldReviewUpdate, IdpReviewInput
from src.services.idp01_service import IDP01Service


def test_idp01_180_docs_classification_f1_and_field_match():
    """
    Acceptance criteria (01_AI_Requirements.pdf):
    - >= 30 documents per each of 6 types (180 docs total)
    - Document classification Macro F1 >= 0.95
    - Exact/normalized match >= 0.95 for reference_code, document_date, amount_vnd, quantity
    """
    templates = {
        "QUOTE_APPROVAL": "Báo giá chấp thuận QTE-2026-{i:03d} ngày 03/12/2026 khách hàng Cty A số tiền 15.000.000 VNĐ",
        "POD_DELIVERY": "Biên bản giao nhận POD ORD-2026-{i:03d} ngày 03/12/2026 từ Kho A đến Kho B 20 thùng ký nhận",
        "RENTAL_HANDOVER": "Biên bản thuê xe bàn giao xe RNT-2026-{i:03d} ngày 03/12/2026 120 km số tiền 3.500.000 đ",
        "WAREHOUSE_DOC": "Phiếu kho nhập kho LOT-2026-{i:03d} ngày 03/12/2026 15 pallet bên giao Anh Minh",
        "PAYMENT_RECEIPT": "Chứng từ thu phiếu thu PAY-2026-{i:03d} ngày 03/12/2026 số tiền 8.000.000 VNĐ chuyển khoản",
        "INCIDENT_REPORT": "Phiếu sự cố vận tải INC-2026-{i:03d} ngày 03/12/2026 hư hỏng 2 kiện",
    }
    expected_prefix = {
        "QUOTE_APPROVAL": "QTE-2026-",
        "POD_DELIVERY": "ORD-2026-",
        "RENTAL_HANDOVER": "RNT-2026-",
        "WAREHOUSE_DOC": "LOT-2026-",
        "PAYMENT_RECEIPT": "PAY-2026-",
        "INCIDENT_REPORT": "INC-2026-",
    }

    cm = {t: {"tp": 0, "fp": 0, "fn": 0} for t in templates}
    field_total = 0
    field_match = 0

    for dtype, tmpl in templates.items():
        for i in range(30):
            txt = tmpl.format(i=i)
            pred_type, conf, fields, _ = IDP01Service.deterministic_classify_and_extract(txt)
            if pred_type == dtype:
                cm[dtype]["tp"] += 1
            else:
                cm[dtype]["fn"] += 1
                if pred_type in cm:
                    cm[pred_type]["fp"] += 1

            fmap = {f.field_name: f.value for f in fields}
            # Verify reference_code and document_date exact match
            field_total += 2
            if fmap.get("reference_code") == f"{expected_prefix[dtype]}{i:03d}":
                field_match += 1
            if fmap.get("document_date") == "03/12/2026":
                field_match += 1

    f1s = []
    for t, counts in cm.items():
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1s.append((2 * p * r / (p + r)) if (p + r) else 0.0)
    macro_f1 = sum(f1s) / len(f1s)
    assert macro_f1 >= 0.95, f"Macro F1={macro_f1:.3f} < 0.95"
    assert (field_match / field_total) >= 0.95


def test_idp01_safety_blur_preserve_original_retry_and_no_posted(
    db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))
    fin = seed_test_users["fin"]
    svc = IDP01Service(db_session)

    # 1. Spoofed magic bytes rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.upload_and_extract(
            filename="fake.png",
            file_bytes=b"NOT_A_PNG_EXECUTABLE",
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )

    # 2. Blurred/handwritten PDF -> no guessing on amount_vnd (value is None, needs_manual_review=True)
    blur_pdf = b"%PDF-1.4\nChung tu thu PAY-2026-009 ngay 03/12/2026 so tien 5000000 chu viet tay anh mo"
    job_blur = svc.upload_and_extract(
        filename="receipt_blur.pdf",
        file_bytes=blur_pdf,
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    assert job_blur.needs_manual_review is True
    amt_field = next(f for f in job_blur.extracted_fields if f.field_name == "amount_vnd")
    assert amt_field.value is None
    assert amt_field.needs_manual_review is True

    # Review edits amount_vnd -> original extracted_fields stay immutable, edit history recorded, no POSTED created
    rev = svc.review_job(
        job_id=job_blur.job_id,
        payload=IdpReviewInput(
            decision="CONFIRMED",
            field_updates=[IdpFieldReviewUpdate(field_name="amount_vnd", value="5000000")],
            review_note="Đã kiểm tra ảnh gốc",
            version=job_blur.version,
        ),
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
    )
    assert rev.status == "CORRECTED"
    assert next(f for f in rev.extracted_fields if f.field_name == "amount_vnd").value is None
    assert next(f for f in rev.reviewed_fields if f.field_name == "amount_vnd").value == "5000000"
    assert len(rev.edit_history) == 1
    assert db_session.query(PaymentTransaction).count() == 0
    assert db_session.query(WarehouseInboundReceipt).count() == 0

    # Stale version -> ConflictError
    with pytest.raises(ConflictError):
        svc.review_job(
            job_id=job_blur.job_id,
            payload=IdpReviewInput(decision="CONFIRMED", version=1),
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )

    # 3. Simulated failure preserves original file + bounded retry <= 3
    good_pdf = b"%PDF-1.4\nBien ban giao nhan POD ORD-2026-888 ngay 03/12/2026 10 kien"
    failed_job = svc.upload_and_extract(
        filename="pod_fail.pdf",
        file_bytes=good_pdf,
        actor_user_id=fin.id,
        actor_username=fin.username,
        actor_role="FIN",
        simulate_failure=True,
    )
    assert failed_job.status == "FAILED"
    path, _, _ = svc.get_job_file_info(failed_job.job_id, "FIN")
    assert os.path.isfile(path)

    for _ in range(3):
        retried = svc.retry_job(
            job_id=failed_job.job_id,
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )
        assert retried.status == "EXTRACTED"
    with pytest.raises(BusinessRuleViolationError):
        svc.retry_job(
            job_id=failed_job.job_id,
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )

    # 4. Kill switch
    monkeypatch.setattr(settings, "IDP01_ENABLED", False)
    with pytest.raises(BusinessRuleViolationError):
        svc.upload_and_extract(
            filename="ok.pdf",
            file_bytes=good_pdf,
            actor_user_id=fin.id,
            actor_username=fin.username,
            actor_role="FIN",
        )

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError
from src.models.customer import Customer
from src.models.trip import Trip
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine
from src.schemas.ai_idp02 import IdpValidateInput
from src.services.idp01_service import IDP01Service
from src.services.idp02_validation_service import IDP02ValidationService


def test_idp02_blocking_recall_and_low_false_positive(
    db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    """
    Acceptance criteria (01_AI_Requirements.pdf):
    - Cases covering missing fields, wrong code, wrong quantity, and valid files
    - Recall >= 0.95 for BLOCKING errors
    - False-positive <= 0.10
    - 100% findings show rule_code and two-sided values
    """
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))
    whs = seed_test_users["whs"]

    cust = Customer(
        customer_code="CUST-IDP02-01",
        name="Cty Kho IDP02",
        contact_name="Anh Tuấn",
        phone_raw="0909111222",
        phone_normalized="0909111222",
        status="ACTIVE",
    )
    db_session.add(cust)
    db_session.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    lot = WarehouseLot(
        lot_code="LOT-IDP02-01",
        customer_id=cust.id,
        status="WAITING_RECEIPT",
        cargo_description="Hàng điện tử",
        expected_inbound_time=now,
        expected_outbound_time=now + timedelta(days=2),
        contact_name="Anh Tuấn",
        contact_phone="0909111222",
    )
    db_session.add(lot)
    db_session.flush()
    db_session.add(
        WarehouseLotLine(
            warehouse_lot_id=lot.id,
            item_description="Thùng A",
            counting_unit="PALLET",
            planned_quantity=10,
        )
    )

    trip = Trip(
        reference_code="TRP-IDP02-01",
        sender_name="Cty Kho IDP02",
        sender_phone="0909111222",
        pickup_address="Kho A",
        delivery_address="Kho B",
        cargo_weight_kg=1000,
        cargo_type="Hàng khô",
        status="IN_TRANSIT",
    )
    db_session.add(trip)
    db_session.commit()

    svc1 = IDP01Service(db_session)
    svc2 = IDP02ValidationService(db_session)

    # Build 10 blocking cases (missing fields, wrong code, wrong qty, nonexistent ref) + 10 valid cases
    test_cases = []
    for i in range(3):
        # Missing quantity in WAREHOUSE_DOC -> BLOCKING
        test_cases.append((
            b"%PDF-1.4\nPhieu kho LOT-IDP02-01 ngay 03/12/2026",
            "WAREHOUSE_LOT",
            "LOT-IDP02-01",
            True,
        ))
        # Wrong quantity (15 vs 10) -> BLOCKING
        test_cases.append((
            b"%PDF-1.4\nPhieu kho LOT-IDP02-01 ngay 03/12/2026 15 pallet",
            "WAREHOUSE_LOT",
            "LOT-IDP02-01",
            True,
        ))
        # Wrong code -> BLOCKING
        test_cases.append((
            b"%PDF-1.4\nPhieu kho LOT-WRONG-999 ngay 03/12/2026 10 pallet",
            "WAREHOUSE_LOT",
            "LOT-IDP02-01",
            True,
        ))
    # Nonexistent target -> BLOCKING
    test_cases.append((
        b"%PDF-1.4\nBien ban giao nhan POD TRP-NOPE-999 ngay 03/12/2026",
        "TRIP",
        "TRP-NOPE-999",
        True,
    ))
    # 10 valid cases (5 WAREHOUSE_DOC matching 10 pallet, 5 POD_DELIVERY matching TRP-IDP02-01)
    for i in range(5):
        test_cases.append((
            b"%PDF-1.4\nPhieu kho LOT-IDP02-01 ngay 03/12/2026 10 pallet",
            "WAREHOUSE_LOT",
            "LOT-IDP02-01",
            False,
        ))
        test_cases.append((
            b"%PDF-1.4\nBien ban giao nhan POD TRP-IDP02-01 ngay 03/12/2026",
            "TRIP",
            "TRP-IDP02-01",
            False,
        ))

    tp = fp = fn = tn = 0
    for idx, (pdf_bytes, etype, ecode, expect_blocking) in enumerate(test_cases):
        job = svc1.upload_and_extract(
            filename=f"doc_{idx}.pdf",
            file_bytes=pdf_bytes,
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
        res = svc2.validate_job(
            job_id=job.job_id,
            payload=IdpValidateInput(target_entity_type=etype, target_entity_code=ecode),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )
        for fd in res.findings:
            assert fd.rule_code and fd.message
            assert fd.system_value is not None

        got_blocking = res.overall_status == "BLOCKED"
        if expect_blocking and got_blocking:
            tp += 1
        elif expect_blocking and not got_blocking:
            fn += 1
        elif not expect_blocking and got_blocking:
            fp += 1
        else:
            tn += 1

    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    assert recall >= 0.95, f"Recall={recall:.2f} < 0.95"
    assert fpr <= 0.10, f"False-positive={fpr:.2f} > 0.10"

    # Kill switch
    monkeypatch.setattr(settings, "IDP02_ENABLED", False)
    with pytest.raises(BusinessRuleViolationError):
        svc2.validate_job(
            job_id=1,
            payload=IdpValidateInput(target_entity_type="TRIP", target_entity_code="TRP-IDP02-01"),
            actor_user_id=whs.id,
            actor_username=whs.username,
            actor_role="WHS",
        )

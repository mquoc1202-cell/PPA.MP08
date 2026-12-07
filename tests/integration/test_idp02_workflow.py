from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings
from src.models.customer import Customer
from src.models.idp_document import IdpDocumentJob
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine


def test_idp02_ssr_workflow_validate_two_sided_table(
    client: TestClient, db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))

    cust = Customer(
        customer_code="CUST-SSR-IDP02",
        name="Cty SSR IDP02",
        contact_name="Chị Lan",
        phone_raw="0909333444",
        phone_normalized="0909333444",
        status="ACTIVE",
    )
    db_session.add(cust)
    db_session.flush()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    lot = WarehouseLot(
        lot_code="LOT-SSR-IDP02",
        customer_id=cust.id,
        status="WAITING_RECEIPT",
        cargo_description="Hàng tiêu dùng",
        expected_inbound_time=now,
        expected_outbound_time=now + timedelta(days=1),
        contact_name="Chị Lan",
        contact_phone="0909333444",
    )
    db_session.add(lot)
    db_session.flush()
    db_session.add(
        WarehouseLotLine(
            warehouse_lot_id=lot.id,
            item_description="Pallet",
            counting_unit="PALLET",
            planned_quantity=10,
        )
    )
    db_session.commit()

    client.post(
        "/login",
        data={"username": "whs_test", "password": "password123"},
        follow_redirects=False,
    )

    # Upload document with 15 pallet (mismatch vs 10 pallet -> BLOCKED)
    pdf_bytes = b"%PDF-1.4\nPhieu kho LOT-SSR-IDP02 ngay 03/12/2026 15 pallet"
    up_resp = client.post(
        "/idp/upload",
        files={"file": ("lot_mismatch.pdf", pdf_bytes, "application/pdf")},
        follow_redirects=True,
    )
    assert up_resp.status_code == 200

    job = db_session.query(IdpDocumentJob).order_by(IdpDocumentJob.id.desc()).first()
    assert job is not None

    val_resp = client.post(
        f"/idp/jobs/{job.id}/validate",
        data={
            "target_entity_type": "WAREHOUSE_LOT",
            "target_entity_code": "LOT-SSR-IDP02",
        },
        follow_redirects=True,
    )
    assert val_resp.status_code == 200
    assert "BLOCKED" in val_resp.text
    assert "IDP02-QTY-MISMATCH" in val_resp.text

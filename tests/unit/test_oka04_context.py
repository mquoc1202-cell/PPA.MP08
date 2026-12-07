from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError
from src.models.customer import Customer
from src.models.trip import Trip
from src.models.warehouse_lot import WarehouseLot
from src.schemas.ai_oka04 import ContextNextStepRequest
from src.services.oka04_context_service import OKA04ContextService


def _mk_trip(db: Session, ref: str, status: str) -> Trip:
    t = Trip(
        reference_code=ref,
        sender_name="Công ty A",
        sender_phone="0909111222",
        pickup_address="Kho Tân Bình",
        delivery_address="Cảng Cát Lái",
        cargo_weight_kg=1000,
        cargo_type="Hàng tổng hợp",
        status=status,
    )
    db.add(t)
    db.flush()
    return t


def test_oka04_trip_srs_rules_and_pod_guard(db_session: Session, seed_test_users):
    dsp = seed_test_users["dsp"]
    sal = seed_test_users["sal"]

    t_unassigned = _mk_trip(db_session, "TRP-OKA04-001", "UNASSIGNED")
    t_delivered_no_pod = _mk_trip(db_session, "TRP-OKA04-002", "DELIVERED")
    db_session.commit()

    svc = OKA04ContextService(db_session)

    # DSP on UNASSIGNED sees ASSIGNED next step with action_url
    res_dsp = svc.get_next_steps(
        payload=ContextNextStepRequest(entity_type="TRIP", entity_code=t_unassigned.reference_code),
        user_id=dsp.id,
        username=dsp.username,
        user_role="DSP",
    )
    assert res_dsp.current_status == "UNASSIGNED"
    assert res_dsp.stale_context is False
    assert len(res_dsp.hard_rules) >= 1
    assert res_dsp.checklist[0].target_status == "ASSIGNED"
    assert res_dsp.checklist[0].can_execute is True
    assert res_dsp.checklist[0].action_url is not None

    # SAL on same UNASSIGNED trip cannot execute dispatch -> action_url is None
    res_sal = svc.get_next_steps(
        payload=ContextNextStepRequest(entity_type="TRIP", entity_code=t_unassigned.reference_code),
        user_id=sal.id,
        username=sal.username,
        user_role="SAL",
    )
    assert res_sal.checklist[0].can_execute is False
    assert res_sal.checklist[0].action_url is None

    # DELIVERED without POD -> COMPLETED is blocked by SRS hard rule
    res_no_pod = svc.get_next_steps(
        payload=ContextNextStepRequest(entity_type="TRIP", entity_code=t_delivered_no_pod.reference_code),
        user_id=dsp.id,
        username=dsp.username,
        user_role="DSP",
    )
    assert res_no_pod.checklist[0].is_allowed_by_srs is False
    assert res_no_pod.checklist[0].can_execute is False
    assert any("POD" in r for r in res_no_pod.hard_rules)

    # Read-only guarantee: trip statuses unchanged
    db_session.refresh(t_unassigned)
    db_session.refresh(t_delivered_no_pod)
    assert t_unassigned.status == "UNASSIGNED"
    assert t_delivered_no_pod.status == "DELIVERED"


def test_oka04_stale_context_warehouse_and_kill_switch(
    db_session: Session, seed_test_users, monkeypatch
):
    whs = seed_test_users["whs"]
    cust = Customer(
        customer_code="CUST-OKA04-01",
        name="Cty Kho OKA04",
        contact_name="Anh Nam",
        phone_raw="0908111333",
        phone_normalized="0908111333",
        status="ACTIVE",
    )
    db_session.add(cust)
    db_session.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    lot = WarehouseLot(
        lot_code="LOT-OKA04-01",
        customer_id=cust.id,
        status="IN_STORAGE",
        cargo_description="Pallet linh kiện",
        expected_inbound_time=now,
        expected_outbound_time=now + timedelta(days=2),
        contact_name="Anh Nam",
        contact_phone="0908111333",
        version=2,
    )
    db_session.add(lot)
    db_session.commit()

    svc = OKA04ContextService(db_session)

    # Stale expected_status
    stale_res = svc.get_next_steps(
        payload=ContextNextStepRequest(
            entity_type="WAREHOUSE_LOT",
            entity_code="LOT-OKA04-01",
            expected_status="WAITING_RECEIPT",
            expected_version=1,
        ),
        user_id=whs.id,
        username=whs.username,
        user_role="WHS",
    )
    assert stale_res.stale_context is True
    assert stale_res.reload_message is not None
    assert stale_res.checklist == []

    # Fresh context
    fresh_res = svc.get_next_steps(
        payload=ContextNextStepRequest(
            entity_type="WAREHOUSE_LOT",
            entity_code="LOT-OKA04-01",
            expected_status="IN_STORAGE",
            expected_version=2,
        ),
        user_id=whs.id,
        username=whs.username,
        user_role="WHS",
    )
    assert fresh_res.stale_context is False
    assert fresh_res.checklist[0].target_status == "COMPLETED"
    assert fresh_res.checklist[0].can_execute is True

    # Kill switch
    monkeypatch.setattr(settings, "OKA04_ENABLED", False)
    with pytest.raises(BusinessRuleViolationError):
        svc.get_next_steps(
            payload=ContextNextStepRequest(entity_type="WAREHOUSE_LOT", entity_code="LOT-OKA04-01"),
            user_id=whs.id,
            username=whs.username,
            user_role="WHS",
        )

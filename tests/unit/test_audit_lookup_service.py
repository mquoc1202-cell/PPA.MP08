from datetime import date, datetime
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.models.account_audit_log import AccountAuditAction, AccountAuditLog
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEvent, TripEventType
from src.schemas.auth import UserSession
from src.services.audit_lookup_service import AuditLookupService


def test_audit_lookup_aggregation_sanitization_timezone_and_source_links(db_session: Session, seed_test_users):
    mgr = seed_test_users["mgr"]
    adm = seed_test_users["adm"]
    dsp = seed_test_users["dsp"]

    # Seed Trip + TripEvent + AccountAuditLog with XSS & sensitive pattern
    trip = Trip(
        reference_code="TRIP-AUD-01",
        sender_name="Sender",
        sender_phone="0901112233",
        pickup_address="A",
        delivery_address="B",
        cargo_weight_kg=500,
        cargo_type="Hang hoa",
        status=TripStatus.ASSIGNED.value,
    )
    db_session.add(trip)
    db_session.flush()
    db_session.add(
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.PICKUP_CONFIRMED.value,
            from_status=TripStatus.ASSIGNED.value,
            to_status=TripStatus.PICKED_UP.value,
            actual_time=datetime(2026, 11, 29, 10, 0, 0),
            recorded_at=datetime(2026, 11, 29, 10, 0, 0),
            recorded_by_user_id=dsp.id,
            notes="Gán xe <script>alert(1)</script> password=secret123",
        )
    )
    db_session.add(
        AccountAuditLog(
            target_user_id=dsp.id,
            actor_user_id=adm.id,
            action=AccountAuditAction.ROLES_UPDATED.value,
            before_value='{"roles":["DSP"]}',
            after_value='{"roles":["DSP","SAL"]}',
            reason="Cập nhật quyền",
            created_at=datetime(2026, 11, 29, 16, 50, 0),  # 23:50 VN time
        )
    )
    db_session.commit()

    svc = AuditLookupService(db_session)
    mgr_session = UserSession(id=mgr.id, username=mgr.username, full_name=mgr.full_name, role="MGR", roles=["MGR"])
    adm_session = UserSession(id=adm.id, username=adm.username, full_name=adm.full_name, role="ADM", roles=["ADM"])

    entries, total = svc.search_audit_logs(
        current_user=mgr_session,
        from_date=date(2026, 11, 29),
        to_date=date(2026, 11, 29),
    )
    assert total >= 2
    trip_entry = next(e for e in entries if e.entity_type == "TRIP" and e.entity_code == "TRIP-AUD-01")
    assert trip_entry.audit_category == "BUSINESS_AUDIT"
    assert "<script>" not in (trip_entry.reason or "")
    assert "secret123" not in (trip_entry.reason or "")
    assert trip_entry.source_url == f"/trips/{trip.id}"

    # MGR cannot open ADM account detail, ADM can
    acc_mgr = next(e for e in entries if e.entity_type == "ACCOUNT")
    assert acc_mgr.source_url is None
    adm_entries, _ = svc.search_audit_logs(current_user=adm_session, entity_type="ACCOUNT")
    assert adm_entries[0].source_url == f"/admin/users/{dsp.id}"

    with pytest.raises(BusinessRuleViolationError):
        svc.search_audit_logs(
            current_user=mgr_session,
            from_date=date(2026, 11, 30),
            to_date=date(2026, 11, 29),
        )

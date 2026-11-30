import base64
from datetime import datetime, timedelta
import logging
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.models.lookup_token import (
    LookupTokenAction,
    LookupTokenAuditLog,
    LookupTokenStatus,
    RequestLookupToken,
)
from src.models.service_request import ServiceRequest
from src.services.lookup_token_service import LookupTokenService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _create_public_request(db_session: Session, submission_key: str = "tok_unit_sub_001") -> tuple[ServiceRequest, str]:
    service = ServiceRequestService(db_session)
    receipt = service.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Vận Tải Test Token",
            "contact_name": "Nguyễn Văn An",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": submission_key,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Biên Hòa, Đồng Nai",
            "cargo_description": "Thùng hàng mẫu",
            "estimated_weight_kg": 500,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="10.10.0.1",
    )
    row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == receipt.request_code).one()
    assert receipt.lookup_token is not None
    return row, receipt.lookup_token


def test_token_entropy_hash_only_storage_and_nfr08_log_safety(db_session: Session, caplog):
    """NFR-03 & NFR-08: Token >= 128 bits, only SHA-256 hash stored, zero plaintext/hash in logs."""
    caplog.set_level(logging.DEBUG)
    svc = LookupTokenService(db_session)

    raw_token = svc.generate_raw_token()
    # Add URL-safe base64 padding if needed before decoding
    padded = raw_token + "=" * (-len(raw_token) % 4)
    decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
    assert len(decoded) >= 16, "Lookup token must provide at least 128 bits (16 bytes) of CSPRNG entropy"
    assert len(decoded) == 24

    token_hash = svc.hash_token(raw_token)
    assert len(token_hash) == 64
    assert token_hash != raw_token
    assert svc.verify_token(raw_token, token_hash) is True
    assert svc.verify_token(raw_token + "x", token_hash) is False
    assert svc.verify_token("", token_hash) is False

    req_row, issued_raw = _create_public_request(db_session, "tok_unit_sub_entropy")
    stored_tokens = db_session.query(RequestLookupToken).filter(
        RequestLookupToken.service_request_id == req_row.id
    ).all()
    assert len(stored_tokens) == 1
    assert stored_tokens[0].status == LookupTokenStatus.ACTIVE.value
    assert stored_tokens[0].token_hash != issued_raw
    assert len(stored_tokens[0].token_hash) == 64
    assert svc.verify_token(issued_raw, stored_tokens[0].token_hash) is True

    # Initial issuance must create an ISSUED audit record
    audits = db_session.query(LookupTokenAuditLog).filter(
        LookupTokenAuditLog.service_request_id == req_row.id
    ).all()
    assert len(audits) == 1
    assert audits[0].action == LookupTokenAction.ISSUED.value

    # NFR-08: No log line may contain raw token or hash
    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert issued_raw not in combined_logs
    assert stored_tokens[0].token_hash not in combined_logs


def test_sal_reissue_and_revoke_lifecycle_and_validation(db_session: Session, seed_test_users, caplog):
    """US3 / BR-17: SAL reissue revokes old token immediately, writes audit log, and guards invalid inputs."""
    caplog.set_level(logging.INFO)
    req_row, initial_token = _create_public_request(db_session, "tok_unit_sub_reissue")
    sal_user = seed_test_users["sal"]
    svc = LookupTokenService(db_session)

    # Reissue with short reason -> BusinessRuleViolationError
    with pytest.raises(BusinessRuleViolationError):
        svc.reissue_token_by_sal(
            request_code=req_row.request_code,
            actor_user_id=sal_user.id,
            actor_username=sal_user.username,
            reason="ab",
        )

    # Unknown request code -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        svc.reissue_token_by_sal(
            request_code="REQ-UNKNOWN-99999",
            actor_user_id=sal_user.id,
            actor_username=sal_user.username,
            reason="Khách xác minh qua hotline",
        )

    # Valid reissue by SAL
    reissued = svc.reissue_token_by_sal(
        request_code=req_row.request_code,
        actor_user_id=sal_user.id,
        actor_username=sal_user.username,
        reason="Khách hàng làm mất token, đã xác minh SĐT qua tổng đài",
    )
    assert reissued.lookup_token != initial_token
    assert reissued.summary.active_token_status == LookupTokenStatus.ACTIVE.value

    tokens = (
        db_session.query(RequestLookupToken)
        .filter(RequestLookupToken.service_request_id == req_row.id)
        .order_by(RequestLookupToken.id.asc())
        .all()
    )
    assert len(tokens) == 2
    assert tokens[0].status == LookupTokenStatus.REVOKED.value
    assert tokens[0].revoked_at is not None
    assert tokens[1].status == LookupTokenStatus.ACTIVE.value
    assert svc.verify_token(initial_token, tokens[1].token_hash) is False
    assert svc.verify_token(reissued.lookup_token, tokens[1].token_hash) is True

    # Revoke active token by SAL
    revoked_summary = svc.revoke_token_by_sal(
        request_code=req_row.request_code,
        actor_user_id=sal_user.id,
        actor_username=sal_user.username,
        reason="Khách yêu cầu khóa token cũ do nghi lộ thông tin",
    )
    assert revoked_summary.active_token_status == LookupTokenStatus.REVOKED.value
    assert [a.action for a in revoked_summary.audit_logs] == [
        LookupTokenAction.REVOKED.value,
        LookupTokenAction.REISSUED.value,
        LookupTokenAction.ISSUED.value,
    ]
    assert revoked_summary.audit_logs[0].actor_username == sal_user.username

    # Revoking again when no active token exists raises BusinessRuleViolationError
    with pytest.raises(BusinessRuleViolationError):
        svc.revoke_token_by_sal(
            request_code=req_row.request_code,
            actor_user_id=sal_user.id,
            actor_username=sal_user.username,
            reason="Thử thu hồi lần hai",
        )

    # NFR-08: neither initial nor reissued token appears in logs
    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert initial_token not in combined_logs
    assert reissued.lookup_token not in combined_logs

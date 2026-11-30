import concurrent.futures
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from src.core.database import Base
from src.core.security import hash_password
from src.models.user import User
from src.services.auth_service import (
    AuthService,
    InvalidCredentialsError,
    AccountLockedOutError,
)


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def test_login_username_normalization_across_lockout(db_session: Session, seed_test_users):
    """Case and whitespace variations share the exact same 5-attempt lockout state."""
    service = AuthService(db_session)
    base_time = _utcnow_naive()

    variants = ["dsp_test", " DSP_TEST ", "Dsp_Test", "  dsp_test", "DSP_test "]
    for idx, uname in enumerate(variants):
        with pytest.raises(InvalidCredentialsError):
            service.login_with_session(uname, "wrong_pwd", now_override=base_time + timedelta(seconds=idx))

    # 6th attempt even with right password and original casing must be blocked for 15 minutes
    with pytest.raises(AccountLockedOutError) as exc_info:
        service.login_with_session("dsp_test", "password123", now_override=base_time + timedelta(minutes=1))
    assert exc_info.value.retry_after_seconds > 0

    # After 15 minutes pass, valid login succeeds and resets counters
    result = service.login_with_session("  DSP_Test ", "password123", now_override=base_time + timedelta(minutes=16))
    assert result.user.username == "dsp_test"
    dsp = db_session.query(User).filter(User.username == "dsp_test").one()
    assert dsp.failed_login_count == 0
    assert dsp.locked_until is None
    assert dsp.failed_window_started_at is None


def test_login_window_resets_when_gap_exceeds_15_minutes(db_session: Session, seed_test_users):
    """4 failed attempts followed by >15m idle and a 5th failure must not trigger lockout; success resets count."""
    service = AuthService(db_session)
    t0 = _utcnow_naive()

    for i in range(4):
        with pytest.raises(InvalidCredentialsError):
            service.login_with_session("sal_test", "wrong", now_override=t0 + timedelta(seconds=i))

    # Window elapsed (>15 min)
    with pytest.raises(InvalidCredentialsError):
        service.login_with_session("sal_test", "wrong", now_override=t0 + timedelta(minutes=16))

    sal = db_session.query(User).filter(User.username == "sal_test").one()
    assert sal.failed_login_count == 1
    assert sal.locked_until is None

    # Valid login resets counter to 0
    result = service.login_with_session("sal_test", "password123", now_override=t0 + timedelta(minutes=16, seconds=10))
    assert result.user.username == "sal_test"
    db_session.refresh(sal)
    assert sal.failed_login_count == 0


def test_inactive_user_and_unknown_user_uniform_error(db_session: Session, seed_test_users):
    """Locked/inactive account and unknown account raise identical generic message without leaking existence."""
    service = AuthService(db_session)
    with pytest.raises(InvalidCredentialsError) as exc_unknown:
        service.login_with_session("nobody_here", "password123")
    with pytest.raises(InvalidCredentialsError) as exc_locked:
        service.login_with_session("inactive_test", "password123")
    with pytest.raises(InvalidCredentialsError) as exc_bad_pwd:
        service.login_with_session("mgr_test", "bad_pwd")

    assert str(exc_unknown.value) == str(exc_locked.value) == str(exc_bad_pwd.value)


def test_concurrent_5th_and_6th_failed_attempts_enforce_lockout():
    """Simultaneous 5th failure and 6th attempt serialize cleanly and enforce 15-minute lockout."""
    conc_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=conc_engine)
    ConcSession = sessionmaker(autocommit=False, autoflush=False, bind=conc_engine)

    with ConcSession() as s:
        s.add(
            User(
                username="conc_user",
                password_hash=hash_password("password123"),
                full_name="Concurrent User",
                role="DSP",
                is_active=True,
                failed_login_count=3,
                failed_window_started_at=_utcnow_naive(),
            )
        )
        s.commit()

    def _attempt(pwd: str):
        with ConcSession() as s:
            svc = AuthService(s)
            try:
                svc.login_with_session("conc_user", pwd)
                return "SUCCESS"
            except AccountLockedOutError:
                return "LOCKED_OUT"
            except InvalidCredentialsError:
                return "BAD_CREDS"

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(_attempt, "wrong_pwd_1"),
            pool.submit(_attempt, "wrong_pwd_2"),
        ]
        outcomes = [f.result() for f in futures]

    # Neither increment was lost: count reached 5 and locked_until was set
    assert outcomes == ["BAD_CREDS", "BAD_CREDS"]
    with ConcSession() as s:
        u = s.query(User).filter(User.username == "conc_user").one()
        assert u.failed_login_count == 5
        assert u.locked_until is not None
        with pytest.raises(AccountLockedOutError):
            AuthService(s).login_with_session("conc_user", "password123")

    Base.metadata.drop_all(bind=conc_engine)

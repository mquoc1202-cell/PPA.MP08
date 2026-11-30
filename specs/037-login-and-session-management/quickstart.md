# Quickstart & Validation Guide: ADM-01 — Đăng nhập và quản lý phiên

**Feature**: `037-login-and-session-management`  
**Date**: 2026-11-29

---

## Prerequisites

1. Activate Python 3.11+ virtual environment containing FastAPI, SQLAlchemy, Pydantic v2, `bcrypt`, `pytest`, and `httpx`.
2. Ensure no `.env` secret overrides force `SHOW_DEMO_CREDENTIALS=true` when verifying production login HTML safety (`FR-008`, `SC-005`).

---

## Validation Scenarios

### 1. Run Feature & Regression Test Suites
After implementation (`/speckit-implement`), execute targeted `ADM-01` tests first, then full regression:

```powershell
# Targeted ADM-01 unit, contract, and integration tests
pytest tests/unit/test_auth.py tests/unit/test_auth_adm01.py tests/contract/test_auth_api.py tests/integration/test_auth_session_security.py tests/integration/test_rbac.py -v

# Full repository regression verification
pytest -q
```

### 2. Core Acceptance Checks Mapped to `spec.md`
1. **Uniform Error & No Account Enumeration (`US1`, `SC-001`, `NFR-01`)**:
   - Wrong password for `dsp_test`, unknown username, and `inactive_test` (`is_active=False`) all return HTTP `400` with identical generic error text (`"Tên đăng nhập hoặc mật khẩu không chính xác."`).
2. **5-Attempt / 15-Minute Lockout + Normalization + Concurrency (`US1`, `SC-002`, `POL-ADM-001`)**:
   - Mix casing/whitespace (e.g., `" DSP_Test "`, `"dsp_test"`) across 5 failed attempts within 15 minutes -> the next attempt inside 15 minutes (even with correct `"password123"`) is blocked with HTTP `429`, `Retry-After`, and admin/retry guidance; after 15 minutes elapse, valid login succeeds and resets failure counter to `0`.
   - Two simultaneous requests hitting attempt #5 and #6 do not bypass lockout.
3. **30-Minute Sliding Idle Timeout & Logout Replay Rejection (`US2`, `SC-003`, `NFR-02`)**:
   - Request at minute 15 refreshes `last_activity_at` and succeeds; request after >30 minutes idle is rejected (`401` API / `303 /login?expired=true` Web) and revokes the server-side session.
   - Copying `freight_session` cookie before calling `/logout` (or `/api/v1/auth/logout`) and replaying that saved cookie afterward is rejected immediately (`401` / `303`).
4. **Immediate Lock, Role Revocation & Password Reset Enforcement (`US2`, `SC-004`, `NEG-22`)**:
   - While user has an active valid session:
     - Flipping `user.is_active = False` blocks the very next request immediately (`< 1` request delay).
     - Changing `user.role` (e.g., `DSP` -> `SAL`) immediately blocks the very next `DSP`-only route with `403`.
     - Incrementing `user.session_version` (e.g., password reset) invalidates the active session on the very next request.
5. **Production HTML Safety, Open-Redirect & Log Scrubbing (`US3`, `SC-005`, `NFR-08`, `NFR-12`)**:
   - `GET /login` under default `SHOW_DEMO_CREDENTIALS=False` contains neither `"password123"` nor quick-fill role credential JS calls; self-registration URLs return `404`.
   - Submitting `next_url="//evil.com"` or `"https://evil.com"` ignores external redirect and lands safely on internal `/dashboard` (or `/admin/public-contents` for `ADM`).
   - Application logs and `auth_audit_logs` records contain zero plaintext passwords, bcrypt hashes, or raw `session_token` strings.

---

## Expected Local Run Verification
```powershell
uvicorn src.main:app --reload
```
- Visit `http://127.0.0.1:8000/login` -> verify default password text & quick-fill role password buttons are absent by default.
- Visit `http://127.0.0.1:8000/docs` -> verify `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me` OpenAPI contracts render cleanly.

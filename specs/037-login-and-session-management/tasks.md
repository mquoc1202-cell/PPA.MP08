# Tasks: ADM-01 — Đăng nhập và quản lý phiên (Login & Session Management)

**Input**: Design documents from `/specs/037-login-and-session-management/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/data-model.md), [auth-session-api.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/contracts/auth-session-api.md), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/quickstart.md)

**Tests**: Required per project Constitution Principle IV (`pytest` unit, contract, and integration suites). Tasks are organized by User Story for independent implementation and verification.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User Story tag (`[US1]`, `[US2]`, `[US3]`) used strictly within User Story phases

---

## Phase 1: Setup (Shared Configuration & Infrastructure)

**Purpose**: Expose configurable session timeout, lockout thresholds, cookie security flags, and demo-credential visibility flags.

- [X] T001 Extend `Settings` with `SESSION_IDLE_TIMEOUT_MINUTES`, `AUTH_MAX_FAILED_ATTEMPTS`, `AUTH_LOCKOUT_WINDOW_MINUTES`, `AUTH_LOCKOUT_DURATION_MINUTES`, `SHOW_DEMO_CREDENTIALS` (default `False`), and `SESSION_COOKIE_SECURE` in `src/core/config.py`
- [X] T002 [P] Update `SessionMiddleware` cookie flag (`https_only=settings.SESSION_COOKIE_SECURE`) and add idempotent `PRAGMA table_info(users)` SQLite `ALTER TABLE` auto-migration for `users` security columns (`User.session_version`, `User.failed_login_count`, `User.failed_window_started_at`, `User.locked_until` per `data-model.md`) in `src/main.py`

---

## Phase 2: Foundational (Models, Schema Contracts & Repositories)

**Purpose**: Establish database entities, shared timestamp/hashing utilities, repositories, and response schemas required by all ADM-01 user stories.

**CRITICAL**: All User Story phases depend on Phase 2 completion.

- [X] T003 [P] Extend `User` model with `User.session_version`, `User.failed_login_count`, `User.failed_window_started_at`, and `User.locked_until` constrained fields per `data-model.md` in `src/models/user.py`
- [X] T004 [P] Create `UserAuthSession` SQLAlchemy model declaring `UserAuthSession.id`, `UserAuthSession.session_token_hash`, `UserAuthSession.user_id`, `UserAuthSession.user_session_version`, `UserAuthSession.client_ip`, `UserAuthSession.user_agent`, `UserAuthSession.created_at`, `UserAuthSession.last_activity_at`, `UserAuthSession.expires_at`, `UserAuthSession.revoked_at`, and `UserAuthSession.revocation_reason` per `data-model.md` in `src/models/auth_session.py`
- [X] T005 [P] Create `AuthEventType` enum and `AuthAuditLog` SQLAlchemy model declaring `AuthAuditLog.id`, `AuthAuditLog.username_input`, `AuthAuditLog.user_id`, `AuthAuditLog.event_type`, `AuthAuditLog.client_ip`, `AuthAuditLog.user_agent`, `AuthAuditLog.detail`, and `AuthAuditLog.created_at` per `data-model.md` in `src/models/auth_audit_log.py`
- [X] T006 Export `UserAuthSession`, `AuthAuditLog`, and `AuthEventType` cleanly in `src/models/__init__.py`
- [X] T007 [P] Add `AuthLoginResult`, `AuthLockoutError` payload schemas, and optional `retry_after_seconds` response metadata while preserving `LoginRequest`, `UserSession`, `AuthResponse`, and `UserProfileResponse` contracts per `contracts/auth-session-api.md` in `src/schemas/auth.py`
- [X] T008 [P] Extend `UserRepository` with case/whitespace-normalized `get_by_normalized_username()` (`User.username`), atomic failure-window counter & lockout persistence helpers (`User.failed_login_count`, `User.failed_window_started_at`, `User.locked_until`), and `bump_session_version()` (`User.session_version`) per `data-model.md` in `src/repositories/user_repo.py`
- [X] T009 [P] Implement `AuthSessionRepository` (`create_session`, `get_active_by_token_hash`, `touch_activity`, `revoke_session`, `revoke_all_for_user`) referencing `UserAuthSession` constrained fields in `data-model.md` in `src/repositories/auth_session_repo.py`
- [X] T010 [P] Implement `AuthAuditRepository` (`record_event`, `list_recent`) enforcing secret-free audit logging on `AuthAuditLog` per `data-model.md` in `src/repositories/auth_audit_repo.py`

**Checkpoint**: Database schema, auto-migration, schemas, and repository primitives are ready.

---

## Phase 3: User Story 1 - Đăng nhập cổng nội bộ an toàn, chống dò mật khẩu 5 lần/15 phút và phản hồi lỗi chung (Priority: P1) 🎯 MVP

**Goal**: Authenticate `ACTIVE` users accurately by role, return a single uniform error message across wrong password / unknown account / `LOCKED` account (`NFR-01`), and enforce atomic 5-failed-attempt / 15-minute lockout (`POL-ADM-001`) with automatic reset upon expiry or valid login.

**Independent Test**: Seed `ACTIVE` and `LOCKED` users (`dsp_test`, `inactive_test`) → confirm bad password, non-existent username, and `LOCKED` user all return HTTP `400` with identical generic message `"Tên đăng nhập hoặc mật khẩu không chính xác."`; submit 5 wrong attempts within 15 minutes (including mixed case/whitespace) → confirm attempt #6 inside 15 minutes (even with valid password) is blocked with HTTP `429` and retry/admin guidance, concurrent #5/#6 cannot bypass lock, and login succeeds after 15 minutes resetting `failed_login_count = 0`.

### Tests for User Story 1

> **NOTE: Write tests first to validate expected failure before implementation completes**

- [X] T011 [P] [US1] Create unit tests for normalized username lookup, 5-attempt/15-minute sliding window lockout & recovery reset, `LOCKED` uniform rejection, and concurrent 5th/6th failure serialization in `tests/unit/test_auth_adm01.py`
- [X] T012 [P] [US1] Create API contract tests for `POST /api/v1/auth/login` covering HTTP `200`, HTTP `400` generic failure anti-enumeration, and HTTP `429` `Retry-After` lockout per `contracts/auth-session-api.md` in `tests/contract/test_auth_api.py`

### Implementation for User Story 1

- [X] T013 [US1] Implement `InvalidCredentialsError`, `AccountLockedOutError`, naive-UTC helper, per-username thread-safe lock map, `authenticate()` backward-compatible wrapper, and `login_with_session()` enforcing 5-fail/15-minute lockout (`User.failed_login_count`, `User.failed_window_started_at`, `User.locked_until`, `User.is_active` per `data-model.md`) and `UserAuthSession` creation in `src/services/auth_service.py`
- [X] T014 [P] [US1] Wire `POST /api/v1/auth/login` to `AuthService.login_with_session()`, issue `session_token` + `current_user` cookie state, and return HTTP `400` generic error or HTTP `429` with `Retry-After` header per `contracts/auth-session-api.md` in `src/api/v1/auth.py`
- [X] T015 [P] [US1] Wire `POST /login` to `AuthService.login_with_session()`, preserve submitted `username` with status `400`/`429` on rejection, apply `apply_no_cache_headers`, and store `session_token` + `current_user` on `303` redirect in `src/web/auth.py`

**Checkpoint**: User Story 1 (authentication, anti-enumeration, brute-force lockout MVP) passes unit and login contract tests independently.

---

## Phase 4: User Story 2 - Hết hạn phiên sau 30 phút không hoạt động, đăng xuất vô hiệu phiên và khóa/thu hồi quyền tức thì (Priority: P2)

**Goal**: Enforce server-side 30-minute sliding idle session timeout, immediately invalidate server sessions on logout (blocking replayed cookies), apply `no-cache` headers on all internal/auth routes (`NFR-02`), and validate live `User.is_active`, `User.session_version`, and `User.role` on every request (`NEG-22`).

**Independent Test**: Authenticate user and copy `freight_session` cookie → verify independently: (a) activity at minute 15 extends session, whereas inactivity >30 min triggers `401` (API) / `303 /login?expired=true` (Web); (b) after `/logout` or `/api/v1/auth/logout`, replaying the copied pre-logout cookie fails immediately; (c) setting `User.is_active=False`, changing `User.role` (`DSP` → `SAL`), or bumping `User.session_version` blocks or denies `403` on the very next request without waiting for logout.

### Tests for User Story 2

- [X] T016 [P] [US2] Add server-side session idle expiry (15m extend vs >30m expire), logout revocation, and cookie replay rejection assertions in `tests/contract/test_auth_api.py`
- [X] T017 [P] [US2] Create integration tests for `NEG-22` immediate lock/role-change/password-reset enforcement, SSR `expired=true` redirect, logout bfcache prevention (`no-store`), and `403.html` live role display in `tests/integration/test_auth_session_security.py`

### Implementation for User Story 2

- [X] T018 [US2] Add `validate_and_touch_session()` and `logout_session()` managing `UserAuthSession.revoked_at`, `UserAuthSession.revocation_reason`, 30-minute `UserAuthSession.last_activity_at` / `UserAuthSession.expires_at`, live `User.is_active` / `User.session_version` / `User.role` synchronization per `data-model.md` in `src/services/auth_service.py`
- [X] T019 [US2] Upgrade `get_current_user_optional(request, db)`, `get_current_user(request, db = Depends(get_db))`, `require_role()`, and `setup_security_middleware()` (adding `/login`, `/rentals`, `/warehouse`, `/finance`, `/api/v1/` no-cache coverage) in `src/core/security.py`
- [X] T020 [P] [US2] Update `POST /api/v1/auth/logout` and `GET /api/v1/auth/me` to revoke server-side `UserAuthSession` on logout and return live DB-validated `UserSession` with no-cache headers in `src/api/v1/auth.py`
- [X] T021 [P] [US2] Update `GET /login` (`expired` notice banner, pass `db` to `get_current_user_optional`) and `GET /logout` (revoke server session via `AuthService.logout_session`) in `src/web/auth.py`
- [X] T022 [P] [US2] Pass `db: Session = Depends(get_db)` into `_base_context` / `get_current_user_optional(request, db)` so revoked/locked/expired sessions clear immediately on public views in `src/web/public.py`
- [X] T023 [US2] Update `PermissionDeniedError` and HTTP `401`/`403` handlers to compute live `current_user` via `get_current_user_optional` (never stale cookie dict) and redirect expired/unauth requests safely in `src/core/exceptions.py`

**Checkpoint**: User Stories 1 and 2 pass together—full server-side session lifecycle, replay protection, and immediate `NEG-22` revocation verified.

---

## Phase 5: User Story 3 - Cấm tự đăng ký tài khoản công khai, ẩn mật khẩu mặc định khi triển khai và ghi log an toàn (Priority: P3)

**Goal**: Guarantee zero public self-registration endpoints/links, hide default passwords and quick-fill credential JS buttons when `SHOW_DEMO_CREDENTIALS=False` (`FR-008`, `SC-005`), sanitize `next`/`next_url` against open redirects (`FR-009`), protect form rendering against XSS (`NFR-12`), and enforce secret-free auth audit logs (`NFR-08`).

**Independent Test**: Probe `/register`, `/signup`, `/api/v1/auth/register` → confirm `404`; load `GET /login` under default config → assert zero `"password123"` / `"Mặc định"` / `selectRole(` in HTML while expired-session alert works cleanly; submit `next_url="//evil.com"` or `"https://evil.com"` + XSS payload username `<script>alert(1)</script>` → confirm internal safe redirect and escaped output; inspect logs & `auth_audit_logs` → confirm zero plaintext passwords, bcrypt hashes, or raw session tokens (`SC-005`).

### Tests for User Story 3

- [X] T024 [P] [US3] Add contract tests verifying `/register`, `/signup`, `/api/v1/auth/register` return `404` and secret-free `auth_audit_logs` records (`NFR-08`) in `tests/contract/test_auth_api.py`
- [X] T025 [P] [US3] Add integration tests verifying default `SHOW_DEMO_CREDENTIALS=False` hides `"password123"`/`selectRole` on `GET /login` (while `True` renders conditionally), blocks open redirects (`//evil.com`, `https://evil.com`), prevents reflected XSS (`NFR-12`), and scrubs application logs (`caplog`) in `tests/integration/test_auth_session_security.py`

### Implementation for User Story 3

- [X] T026 [US3] Implement strict `sanitize_next_url(next_url, role)` using `urllib.parse.urlsplit` (rejecting external hosts, scheme-relative `//`, backslashes, and control chars) in `src/core/security.py` and wire into `src/web/auth.py` and `src/core/exceptions.py`
- [X] T027 [US3] Gate default password hint (`Mặc định: password123`) and demo role quick-fill cards/JS behind `{% if show_demo_credentials %}` and add `{% if expired %}` timeout alert banner while preserving Bootstrap 5 / `0px` radius / GSAP parity in `src/templates/auth/login.html` and pass `show_demo_credentials` + `expired` from `src/web/auth.py`
- [X] T028 [US3] Audit `AuthService` (`src/services/auth_service.py`) and `security.py` (`src/core/security.py`) log formatting and `AuthAuditLog` entries (`AuthAuditRepository`) to ensure passwords, bcrypt hashes, and raw `session_token` strings are never written (`NFR-08`)

**Checkpoint**: All 3 user stories (login + brute-force lockout, server-side session lifecycle + `NEG-22`, deployment credential hiding + open-redirect/XSS/log safety) are independently testable and complete.

---

## Phase 6: Polish & Cross-Cutting Verification

**Purpose**: Verify full backward compatibility, Swagger OpenAPI schema integrity, Design System parity, and Knowledge Graph freshness.

- [X] T029 Run targeted ADM-01 and RBAC test suites (`pytest tests/unit/test_auth.py tests/unit/test_auth_adm01.py tests/contract/test_auth_api.py tests/integration/test_auth_session_security.py tests/integration/test_rbac.py -v`) and verify zero skipped/failed assertions
- [X] T030 Run full repository regression suite (`pytest -q`) and verify zero regressions across all existing transport, sales, rental, warehouse, payment, and auth modules
- [X] T031 Verify OpenAPI `/docs` schema exposes `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me` cleanly, confirm zero `print()` / hardcoded secret regressions, and run `graphify update .`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: Independent — starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 (`T001` config keys, `T002` migration columns) — blocks US1, US2, US3.
- **Phase 3 (US1 - P1 MVP)**: Depends on Phase 2 (`T003`–`T010`).
- **Phase 4 (US2 - P2)**: Depends on Phase 2 + US1 (`T013` session issuance structure in `src/services/auth_service.py`).
- **Phase 5 (US3 - P3)**: Depends on Phase 4 (`T021` `GET /login` context, `T023` exception handler sync) so redirect sanitization and template flags align cleanly.
- **Phase 6 (Polish)**: Depends on US1, US2, and US3 completion.

### Parallel Opportunities
- **Phase 2**: `T003`, `T004`, `T005`, `T007`, `T008`, `T009`, `T010` touch separate model/schema/repository files and execute in parallel before `T006`/`T013`.
- **Phase 3 (US1)**: `T011` and `T012` run in parallel; `T014` (`src/api/v1/auth.py`) and `T015` (`src/web/auth.py`) run in parallel after `T013`.
- **Phase 4 (US2)**: `T016` and `T017` run in parallel; `T020`, `T021`, `T022` run in parallel after `T018` + `T019`.
- **Phase 5 (US3)**: `T024` and `T025` run in parallel; `T026`, `T027`, `T028` cover distinct concerns.

---

## Parallel Example: Foundational Phase (Phase 2)

```bash
# Run model, schema, and repository creation in parallel:
Task: T003 [P] Extend User model in src/models/user.py
Task: T004 [P] Create UserAuthSession model in src/models/auth_session.py
Task: T005 [P] Create AuthAuditLog model in src/models/auth_audit_log.py
Task: T007 [P] Update Pydantic auth schemas in src/schemas/auth.py
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)
1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Implement Phase 3 (US1): brute-force lockout, uniform anti-enumeration failures, and DB session issuance (`T011`–`T015`).
3. Validate US1 independently via `pytest tests/unit/test_auth.py tests/unit/test_auth_adm01.py tests/contract/test_auth_api.py`.

### Incremental Delivery
1. Deliver **US1 (MVP)**: Secure login + 5-fail/15-min lockout + uniform errors.
2. Deliver **US2**: 30-min idle expiry, server-side logout replay block, no-cache coverage, and immediate `NEG-22` lock/role/password revocation.
3. Deliver **US3**: Hide default credentials in production `/login`, open-redirect protection, XSS/no-signup checks, and clean secret-free audit logs.
4. Execute Phase 6 regression verification and `graphify update .`.

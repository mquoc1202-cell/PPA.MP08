# Implementation Plan: ADM-01 — Đăng nhập và quản lý phiên (Login & Session Management)

**Branch**: `037-login-and-session-management` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/037-login-and-session-management/spec.md)  
**Input**: Feature specification from `/specs/037-login-and-session-management/spec.md`

## Summary

Nâng cấp module xác thực và quản lý phiên **ADM-01** để đáp ứng đầy đủ chính sách an toàn truy cập nội bộ (`POL-ADM-001`, `BR-16`, `BR-17`, `NFR-01`, `NFR-02`, `NFR-08`, `NFR-12`, `NEG-21`–`NEG-24`):
1. Lưu trữ phiên làm việc ở phía máy chủ (`UserAuthSession`) liên kết với mã phiên ngẫu nhiên băm SHA-256 thay vì tin cậy hoàn toàn cookie không trạng thái.
2. Áp dụng hết hạn phiên trượt **30 phút không hoạt động**, thu hồi tức thì khi đăng xuất (từ chối tuyệt đối mọi cookie phiên cũ bị phát lại) và bổ sung header chống lưu bộ nhớ đệm cho toàn bộ route nội bộ (`warehouse`, `finance`, `rentals`, `sales`, `trips`, `admin`, `dashboard`, `login`, `logout`, `/api/v1/`).
3. Kiểm tra trực tiếp trạng thái `is_active`, `role` và `session_version` của tài khoản trong cơ sở dữ liệu ở **mỗi yêu cầu** (`get_current_user` / `get_current_user_optional` / `require_role`) để khóa tài khoản hoặc thu hồi/đổi vai trò có hiệu lực ngay lập tức (`NEG-22`).
4. Áp dụng chuẩn hóa tên đăng nhập, chống dò mật khẩu (**5 lần sai trong 15 phút → tạm khóa 15 phút** có khóa đồng thời an toàn đa luồng), thông báo lỗi chung chống dò tìm tài khoản, ẩn mật khẩu mặc định và nút điền sẵn trên màn hình đăng nhập ở bản triển khai chuẩn (`SHOW_DEMO_CREDENTIALS=False` mặc định), kiểm tra an toàn đường dẫn `next_url`, và ghi nhật ký kiểm toán xác thực sạch (`AuthAuditLog` + Python `logging` không lộ mật khẩu/mã phiên).

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x ORM, Pydantic v2, Jinja2 + Bootstrap 5 + GSAP 3.12 + Bootstrap Icons 1.11+, Starlette `SessionMiddleware`, `bcrypt`, Python `secrets`/`hashlib`  
**Storage**: SQLite (`freight_dev.db` dev / `sqlite:///:memory:` `StaticPool` in pytest), compatible with SQL Server 2022 / PostgreSQL  
**Testing**: `pytest` + `pytest-asyncio` + `httpx` (`TestClient`)  
**Target Platform**: Linux / Windows web server (Uvicorn + FastAPI)  
**Project Type**: Server-rendered & REST API monolith Web Application  
**Performance Goals**: `< 5ms` overhead per authenticated request via indexed PK/unique hash lookups on `user_auth_sessions` and `users`  
**Constraints**: HTTP-Only Session-Based Cookie Authentication (no JWT per `AGENTS.md`), zero plaintext passwords or raw tokens in logs (`NFR-08`), zero default credentials rendered on standard `/login` (`FR-008`), full backward compatibility with all existing tests authenticating via `/login` or `/api/v1/auth/login`  
**Scale/Scope**: Internal staff (`DSP`, `SAL`, `MGR`, `ADM`, `WHS`, `FIN`), covering core security middleware, `User` model extension, `UserAuthSession`, `AuthAuditLog`, `AuthService`, `/login`, `/logout`, `/api/v1/auth/*`, and `auth/login.html`

## Constitution Check

*GATE: Checked against `.specify/memory/constitution.md` (v1.2.1) both pre-design and post-design.*

| Principle | Compliance Strategy | Status |
|-----------|---------------------|--------|
| **I. Layered Architecture** | Routers (`src/web/auth.py`, `src/api/v1/auth.py`) and security dependencies delegate DB operations & business rules strictly to `AuthService`, `UserRepository`, `AuthSessionRepository`, and `AuthAuditRepository`. Zero SQL or business math in Jinja2 templates or routers. | PASS |
| **II. State & Audit Trail** | Server-side `UserAuthSession` explicitly tracks revocation timestamp & reason (`LOGOUT`, `IDLE_TIMEOUT`, `ACCOUNT_LOCKED`, `SESSION_VERSION_REVOKED`). `AuthAuditLog` records immutable auth audit events without mutating/deleting historical records. | PASS |
| **III. Concurrency & Locking** | Brute-force failed-attempt increments & threshold lockout acquire a per-username lock and execute atomic DB state updates + refresh before password validation, guaranteeing concurrent 5th & 6th requests cannot race past the lockout gate. | PASS |
| **IV. Automated TDD Verification** | Dedicated unit (`tests/unit/test_auth_adm01.py`), contract (`tests/contract/test_auth_api.py`), and integration (`tests/integration/test_auth_session_security.py`) tests covering lockout, idle timeout, post-logout replay rejection, `NEG-22` immediate role/lock revocation, redirect sanitization, XSS safety, and full regression (`pytest`). | PASS |
| **V. Security, Observability & Simplicity** | HTTP-Only session cookie + hashed server session ID, `SHOW_DEMO_CREDENTIALS=False` by default, standard `logging` scrubbing all secrets (`NFR-08`), no external Redis/microservice complexity. | PASS |
| **VI. Precision UI/UX (BMW DNA & GSAP)** | Preserves `src/templates/auth/login.html` exact luminous gradient geometry (`border-radius: 0`), Bootstrap Icons 1.11+, and GSAP `power2.out` choreography while hiding demo password hints/cards behind `show_demo_credentials` flag and preserving form inputs + inline error alert on HTTP 400/429. | PASS |

**Post-Design Gate Result**: ALL GATES PASS. No violations or complexity exceptions needed.

## Project Structure

### Documentation (this feature)

```text
specs/037-login-and-session-management/
├── spec.md                              # Business specification (completed)
├── checklists/
│   └── requirements.md                  # 16/16 quality checklist (completed)
├── plan.md                              # This file
├── research.md                          # Phase 0 architectural & compatibility research
├── data-model.md                        # Phase 1 schema & entity state specifications
├── quickstart.md                        # Phase 1 runnable validation & test scenarios
└── contracts/
    └── auth-session-api.md              # Phase 1 REST & SSR Auth/Session contracts
```

### Source Code (repository root)

```text
src/
├── core/
│   ├── config.py                        # Add SESSION_IDLE_TIMEOUT_MINUTES, AUTH_MAX_FAILED_ATTEMPTS, AUTH_LOCKOUT_*_MINUTES, SHOW_DEMO_CREDENTIALS, SESSION_COOKIE_SECURE
│   ├── exceptions.py                    # Sanitize fallback next URL, resolve live user context for 403/500 templates
│   └── security.py                      # Validate server-side UserAuthSession, 30-min idle expiry, live User is_active/role/session_version checks, expanded no-cache paths, sanitize_next_url
├── models/
│   ├── __init__.py                      # Export UserAuthSession, AuthAuditLog, AuthEventType
│   ├── user.py                          # Add session_version, failed_login_count, failed_window_started_at, locked_until
│   ├── auth_session.py                  # New UserAuthSession model (table: user_auth_sessions)
│   └── auth_audit_log.py                # New AuthAuditLog model (table: auth_audit_logs)
├── repositories/
│   ├── user_repo.py                     # Add get_by_normalized_username(), increment/reset lockout & session_version helpers
│   ├── auth_session_repo.py             # New AuthSessionRepository (create, get_active_by_hash, touch, revoke, revoke_all_for_user)
│   └── auth_audit_repo.py               # New AuthAuditRepository (record_event, list_recent)
├── schemas/
│   └── auth.py                          # Extend LoginRequest / AuthLoginResult / AuthErrorMeta (retry_after_seconds) while keeping public response contracts intact
├── services/
│   └── auth_service.py                  # Implement lockout policy, safe logging/audit, session issuance, logout/idle/immediate revocation, redirect validation
├── api/v1/
│   └── auth.py                          # Wire POST /login (400 / 429), POST /logout (server revoke + cookie clear), GET /me (live session), add no-cache headers
├── web/
│   ├── auth.py                          # Wire GET/POST /login (sanitize next_url, 400/429 handling, show_demo_credentials context), GET /logout (server revoke + cookie delete + no-cache)
│   └── public.py                        # Pass db into get_current_user_optional(request, db)
├── templates/auth/
│   └── login.html                       # Gate demo password hint & quick-fill cards behind {% if show_demo_credentials %}, display expired/revoked alerts cleanly
└── main.py                              # Auto-migrate new `users` columns in lifespan, wire SESSION_COOKIE_SECURE setting

tests/
├── unit/
│   ├── test_auth.py                     # Existing tests remain 100% passing
│   └── test_auth_adm01.py               # Unit tests: username normalization, 5-attempt/15-min lockout + expiry reset, concurrent 5th/6th attempts, safe logging, redirect sanitizer
├── contract/
│   └── test_auth_api.py                 # Contract tests: 400 generic failure, 429 Retry-After lockout, 401 idle timeout / post-logout replay / locked user, 403 immediate role downgrade, no-cache headers, zero public signup
└── integration/
    └── test_auth_session_security.py    # End-to-end SSR + API security workflows: NEG-22 lock/role/password-reset immediate revocation, idle sliding extension & timeout redirect, logout bfcache/replay prevention, SHOW_DEMO_CREDENTIALS default False HTML audit, XSS resistance
```

**Structure Decision**: Extends the existing monolithic FastAPI + SQLAlchemy + Jinja2 structure (`src/` + `tests/`), keeping `src/core/security.py`, `src/services/auth_service.py`, `src/web/auth.py`, and `src/api/v1/auth.py` as the single centralized auth boundary.

## Complexity Tracking

*No Constitution violations identified; table left intentionally empty.*

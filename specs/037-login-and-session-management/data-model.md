# Data Model: ADM-01 — Đăng nhập và quản lý phiên

**Feature**: `037-login-and-session-management`  
**Date**: 2026-11-29

---

## 1. Existing Entity Extensions

### `User` (`users` — `src/models/user.py`)

Retains all canonical fields (`id`, `username`, `password_hash`, `full_name`, `role`, `is_active`, `created_at`, `updated_at`) and `UserRole` (`DSP`, `SAL`, `MGR`, `ADM`, `WHS`, `FIN`), adding four security/session-control columns:

| Field | SQLAlchemy Type | Nullability & Default | Constraints / Purpose |
|---|---|---|---|
| `session_version` | `Integer` | `NOT NULL`, `default=1` | Monotonic epoch counter per account. Incremented upon account deactivation/locking, role changes, password reset, or central session revocation (`ADM-01` / `NEG-22` / future `ADM-02`). Any session whose `user_session_version != User.session_version` is rejected immediately on next request. |
| `failed_login_count` | `Integer` | `NOT NULL`, `default=0` | Consecutive failed password attempts inside the current 15-minute window (`POL-ADM-001`). Reset to `0` on valid login or after 15-minute window expiration. |
| `failed_window_started_at` | `DateTime` | `NULL` | UTC timestamp (stored naive UTC for SQLite compatibility) marking when the active 15-minute brute-force counting window began. |
| `locked_until` | `DateTime` | `NULL` | UTC timestamp until temporary 15-minute brute-force block expires. Checked prior to credential verification for `ACTIVE` accounts. |

**Validation & State Rules**:
- Lookup normalizes input via `username.strip().lower()` against `func.lower(User.username)` so casing/whitespace variations share the exact same counter/lockout state.
- `User.is_active == False` (`LOCKED`) NEVER exposes account status during login (identical generic rejection message to unknown username or bad password prior to threshold) and invalidates any existing `UserAuthSession` on next request (`NEG-22`).
- Existing `freight_dev.db` tables are auto-migrated idempotently inside `src/main.py` lifespan using `PRAGMA table_info(users)` + `ALTER TABLE users ADD COLUMN ...`.

---

## 2. New Entities

### `UserAuthSession` (`user_auth_sessions` — `src/models/auth_session.py`)

Represents a server-issued authenticated browser/API session (`NFR-02`, `NEG-22`). The signed HTTP-Only cookie carries the plaintext opaque random `session_token` (`secrets.token_urlsafe(32)`), while the database persists **only** its SHA-256 hex digest.

| Field | SQLAlchemy Type | Nullability & Default | Constraints / Purpose |
|---|---|---|---|
| `id` | `Integer` | `PK, autoincrement` | Surrogate primary key |
| `session_token_hash` | `String(64)` | `NOT NULL, UNIQUE, INDEX` | SHA-256 hex digest of raw `session_token` (`uq_user_auth_sessions_token_hash`) |
| `user_id` | `Integer` | `NOT NULL, FK -> users.id (ON DELETE CASCADE), INDEX` | Account owning this session |
| `user_session_version` | `Integer` | `NOT NULL` | Snapshot of `User.session_version` when issued; triggers immediate invalidation if mismatched |
| `client_ip` | `String(64)` | `NULL` | Origin client IP captured safely at login |
| `user_agent` | `String(255)` | `NULL` | Truncated user-agent string |
| `created_at` | `DateTime` | `NOT NULL` | UTC issuance timestamp |
| `last_activity_at` | `DateTime` | `NOT NULL, INDEX` | UTC timestamp of most recent validated request (updated on active use) |
| `expires_at` | `DateTime` | `NOT NULL, INDEX` | Sliding idle deadline (`last_activity_at + 30 minutes`) |
| `revoked_at` | `DateTime` | `NULL, INDEX` | Non-null once logged out, timed out, or forcibly invalidated |
| `revocation_reason` | `String(50)` | `NULL` | Enum value: `LOGOUT`, `IDLE_TIMEOUT`, `ACCOUNT_LOCKED`, `SESSION_VERSION_REVOKED` |

### `AuthAuditLog` (`auth_audit_logs` — `src/models/auth_audit_log.py`)

Immutable authentication event trail (`NFR-08`). Never stores plaintext passwords, bcrypt hashes, or raw `session_token` values.

| Field | SQLAlchemy Type | Nullability & Default | Constraints / Purpose |
|---|---|---|---|
| `id` | `Integer` | `PK, autoincrement` | Surrogate primary key |
| `username_input` | `String(100)` | `NOT NULL, INDEX` | Normalized/sanitized attempted username (truncated to 100 chars) |
| `user_id` | `Integer` | `NULL, FK -> users.id (ON DELETE SET NULL), INDEX` | Resolved user ID if account exists (`NULL` for unknown usernames) |
| `event_type` | `String(40)` | `NOT NULL, INDEX` | `AuthEventType` enum value |
| `client_ip` | `String(64)` | `NULL` | Origin IP address |
| `user_agent` | `String(255)` | `NULL` | Truncated user agent |
| `detail` | `String(255)` | `NULL` | Safe, secret-free diagnostic note |
| `created_at` | `DateTime` | `NOT NULL, INDEX` | UTC event timestamp |

#### `AuthEventType` Enum Values
- `LOGIN_SUCCESS`
- `LOGIN_FAILED_BAD_CREDENTIALS`
- `LOGIN_FAILED_INACTIVE_ACCOUNT`
- `LOGIN_FAILED_UNKNOWN_USER`
- `LOGIN_BLOCKED_LOCKOUT`
- `LOGOUT`
- `SESSION_EXPIRED_IDLE`
- `SESSION_REVOKED_ACCOUNT_LOCKED`
- `SESSION_REVOKED_VERSION_MISMATCH`
- `SESSION_ROLE_SYNCED`

---

## 3. Session Lifecycle & State Transitions

```text
[POST /login or /api/v1/auth/login]
  ├── Unknown user or is_active=False -> Record AuthAuditLog, return generic 400 error (zero enumeration)
  ├── ACTIVE user & locked_until > now -> Record LOGIN_BLOCKED_LOCKOUT, return 429 (Wait 15m / Contact Admin)
  ├── ACTIVE user & wrong password:
  │     ├── Window (>15m) expired? Reset count=1, window_start=now
  │     ├── Increment failed_login_count; if count >= 5 -> locked_until = now + 15m
  │     └── Return generic 400 error
  └── ACTIVE user & valid password:
        └── Reset failed_login_count=0, failed_window_started_at=None, locked_until=None
        └── Issue UserAuthSession (active, expires_at = now + 30m, user_session_version = user.session_version)
        └── Set HTTP-Only Starlette session cookie (`session_token`, `current_user`)

[Authenticated Request -> get_current_user / get_current_user_optional]
  ├── Missing/unknown/revoked session_token -> Clear cookie -> Reject (401 API / 303 /login Web)
  ├── now > last_activity_at + 30 minutes -> Set revoked_at=now, reason=IDLE_TIMEOUT -> Clear cookie -> Reject
  ├── Live User.is_active == False -> Set revoked_at=now, reason=ACCOUNT_LOCKED -> Clear cookie -> Reject
  ├── Live User.session_version != session.user_session_version -> Set revoked_at=now, reason=SESSION_VERSION_REVOKED -> Clear cookie -> Reject
  └── Valid -> Update last_activity_at=now, expires_at=now+30m -> Return live UserSession(role=user.role)
               └── require_role(...) evaluates live User.role -> 403 immediately if role revoked/changed (`NEG-22`)

[Logout -> GET /logout or POST /api/v1/auth/logout]
  └── Set revoked_at=now, reason=LOGOUT on UserAuthSession -> Clear & delete session cookie + no-cache headers
```

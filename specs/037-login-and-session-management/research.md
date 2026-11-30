# Phase 0 Research: ADM-01 — Đăng nhập và quản lý phiên

**Feature**: `037-login-and-session-management`  
**Date**: 2026-11-29  
**Sources**: `docs/07_Administration_and_Reporting.pdf` (`ADM-01`, `POL-ADM-001`), `docs/00_Overall_SRS.pdf` (`BR-16`, `BR-17`, `NFR-01`, `NFR-02`, `NFR-08`, `NFR-12`), `docs/08_Acceptance_and_Traceability.pdf` (`NEG-21`–`NEG-24`), and current codebase audit.

---

## Research Findings & Technical Decisions

### 1. Server-Side Session Storage vs. Stateless Cookie Sessions
- **Decision**: Pair Starlette's signed HTTP-Only `SessionMiddleware` cookie (holding an opaque random `session_token` plus cached display summary) with a server-side SQLAlchemy table `user_auth_sessions` storing `sha256(session_token)`, `user_id`, `user_session_version`, `last_activity_at`, `expires_at`, and `revoked_at`.
- **Rationale**:
  - Current `src/core/security.py` stores `current_user` directly inside the cookie without server-side tracking, which means: (a) a saved cookie copied prior to `/logout` remains accepted indefinitely after logout (`NFR-02` violation), (b) 30-minute idle timeout is not enforced (only outer cookie `max_age=86400`), and (c) locking a user or changing a role in DB has zero effect until the user manually logs out (`NEG-22` violation).
  - Storing only the SHA-256 hash of `secrets.token_urlsafe(32)` in `user_auth_sessions` ensures raw session secrets never sit in the DB or logs (`NFR-08`), enables immediate revocation on logout, enforces sliding 30-minute idle expiry on every request, and detects stolen/replayed pre-logout cookies (`revoked_at IS NOT NULL`).
- **Alternatives Considered**:
  - *JWT / stateless token blocklist*: Rejected by `AGENTS.md` (mandatory session-based cookie auth, no JWT unless agreed) and adds unnecessary complexity for non-stateless ERP workflows.
  - *Storing session state purely in memory (`dict`)*: Rejected because server restarts wipe state and multi-worker / test isolation with `db_session` rollbacks requires DB-backed state.

### 2. Immediate Account Lock & Role-Change Enforcement (`NEG-22`)
- **Decision**:
  1. Add `session_version` (`Integer, default=1`) to `users` so administrative actions (`LOCKED`, password reset, bulk revoke) can atomically invalidate every active session for that account.
  2. On **every** call to `get_current_user` (used via FastAPI `Depends` across all protected web & API routes) and `get_current_user_optional`, resolve `session_token` from `request.session`, load both `UserAuthSession` and the live `User` row from DB, and check in sequence:
     - Session row exists and `revoked_at is None`
     - `now - session.last_activity_at <= SESSION_IDLE_TIMEOUT_MINUTES (30)`
     - `user.is_active is True`
     - `user.session_version == session.user_session_version`
  3. Construct the returned `UserSession` using the **live `user.role`, `user.username`, `user.full_name`** from DB (syncing `request.session["current_user"]` if changed), and extend `last_activity_at` / `expires_at` by 30 minutes.
  4. Update `src/core/exceptions.py` (`403.html` handlers) so templates never fall back to stale `request.session.get("current_user")` when live user resolution differs.
- **Rationale**: Even if a role change happens via repository/service update without bumping `session_version`, `require_role([...])` immediately evaluates the live DB role on the very next request (`< 1` request delay) and returns `403` when the user no longer holds the old role (`NEG-22`). If `user.is_active` is set to `False` or `session_version` changes, the session is revoked immediately (`401` for API / `303 /login` for Web).
- **Alternatives Considered**: Relying solely on `session_version` bump without syncing live `user.role`—rejected because role updates that want in-place downgrade (to show `403` rather than silent logout) benefit from reading the live role on every request.

### 3. 5-Attempt / 15-Minute Brute-Force Lockout & Concurrency Control (`POL-ADM-001`)
- **Decision**:
  - Track brute-force state on `users`: `failed_login_count`, `failed_window_started_at`, `locked_until`.
  - Normalize username input via `username.strip().lower()` paired with case-insensitive DB lookup (`func.lower(User.username) == normalized_username`) so case/whitespace variations cannot bypass the 5-attempt limit.
  - Serialize attempts per normalized username with a thread-safe `threading.Lock` map (plus fresh DB state read/commit inside the critical section) so simultaneous requests at attempt #5 and #6 cannot both pass before lockout takes effect.
  - Window mechanics:
    - If `locked_until is not None and locked_until > now` on an `ACTIVE` account: **immediately reject before checking password** (`429 Too Many Requests` on API / HTML error on `/login` with `Retry-After` guidance to wait 15 minutes or contact administrator) and record `LOGIN_BLOCKED_LOCKOUT`.
    - If previous `locked_until <= now` or `failed_window_started_at` is older than 15 minutes: reset counter window before evaluating the current attempt.
    - On wrong password for an `ACTIVE` user: increment `failed_login_count`; if it reaches `5`, set `locked_until = now + 15 minutes`. Return the **same generic error** (`"Tên đăng nhập hoặc mật khẩu không chính xác."`) for attempts `1..5` on wrong password, non-existent username, or `LOCKED` (`is_active=False`) account (`NFR-01` zero enumeration); subsequent attempt (`locked_until > now`) returns temporary lockout message (`429`) regardless of whether password is right or wrong.
    - On valid login (when not temporarily locked and `is_active=True`): reset `failed_login_count = 0`, `failed_window_started_at = None`, `locked_until = None`, issue server-side `UserAuthSession`, and record `LOGIN_SUCCESS`.
- **Rationale**: Matches `ADM-01` & `POL-ADM-001` literally, prevents account enumeration (`LOCKED` / unknown accounts always return identical generic failure without revealing existence), and preserves full compatibility with existing `tests/unit/test_auth.py` and `tests/integration/test_rbac.py`.
- **Alternatives Considered**: Separate IP+username cache in Redis—rejected by Constitution Principle V (Simplicity; SQLite/SQLAlchemy already provides persistence without external broker dependencies).

### 4. Standard Deployment Secret/Demo Hiding (`FR-008`, `SC-005`) & Redirect/XSS Hardening (`FR-009`, `FR-010`)
- **Decision**:
  - Add `SHOW_DEMO_CREDENTIALS: bool = os.getenv("SHOW_DEMO_CREDENTIALS", "false").lower() in ("1", "true", "yes")` to `Settings` in `src/core/config.py`, **defaulting to `False`**.
  - Update `src/templates/auth/login.html` to wrap `"Mặc định: password123"` and the quick-role autofill cards/JS behind `{% if show_demo_credentials %}...{% endif %}`. When `False`, zero default passwords or credential-autofill scripts appear in HTML.
  - Replace naive `next_url.startswith("/")` check in `src/web/auth.py` and `src/core/exceptions.py` with a strict `sanitize_next_url(next_url, role)` validator using `urllib.parse.urlsplit` that rejects scheme/netloc, `//...`, backslashes, and control characters (`\r`, `\n`), falling back to role-appropriate internal routes (`/admin/public-contents` for `ADM`, `/dashboard` for all other internal roles).
  - Expand `setup_security_middleware` in `src/core/security.py` to apply `Cache-Control: no-cache, no-store, must-revalidate, private`, `Pragma: no-cache`, and `Expires: 0` on **all** internal/auth/API routes (`/login`, `/logout`, `/dashboard`, `/admin/`, `/trips`, `/schedule`, `/sales`, `/rentals`, `/warehouse`, `/finance`, `/api/v1/`).
  - Keep `SESSION_COOKIE_SECURE` env-configurable (`https_only=settings.SESSION_COOKIE_SECURE`, default `False` for local HTTP & `TestClient`).
- **Rationale**: Eliminates open-redirect vectors, `password123` exposure on production `/login`, and incomplete no-cache coverage across newer modules (`warehouse`, `finance`, `rentals`) while breaking zero existing tests (verified no test depends on `roleCard*` or `"Mặc định"` HTML strings).

### 5. SQLite Datetime Compatibility
- **Decision**: Store naive UTC `datetime` (`datetime.now(timezone.utc).replace(tzinfo=None)`) via a shared `utcnow_naive()` helper and normalize any aware timestamps passed in tests before subtraction/comparison.
- **Rationale**: SQLite drops timezone offsets upon SELECT; normalizing avoids `TypeError: can't compare offset-naive and offset-aware datetimes`.

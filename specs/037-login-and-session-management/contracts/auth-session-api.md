# Interface Contracts: ADM-01 — Authentication & Session Management

**Feature**: `037-login-and-session-management`  
**Date**: 2026-11-29  
**Standards**: `AGENTS.md` (ApiResponse JSON envelope, Session-based HTTP-Only cookie auth, SSR Form + HTTP 303 redirect, `frontend/DESIGN.md`)

---

## 1. REST API Endpoints (`/api/v1/auth/*`)

### 1.1 `POST /api/v1/auth/login`
Authenticates an `ACTIVE` internal user, enforces the 5-attempt/15-minute lockout policy, resets counters on success, and issues a server-side `UserAuthSession` bound to the HTTP-Only session cookie.

- **Request Body (`LoginRequest`)**:
  ```json
  {
    "username": "dsp_test",
    "password": "********"
  }
  ```
- **Responses**:
  - `200 OK` (Authenticated):
    ```json
    {
      "success": true,
      "data": {
        "id": 1,
        "username": "dsp_test",
        "full_name": "DSP Test",
        "role": "DSP"
      },
      "error": null,
      "meta": {
        "message": "Đăng nhập thành công."
      }
    }
    ```
    *Headers*: `Set-Cookie: freight_session=...; HttpOnly; SameSite=lax` + strict `Cache-Control: no-cache, no-store, must-revalidate, private`.
  - `400 Bad Request` (Bad password attempts 1–5, unknown user, or `LOCKED`/`is_active=False` user — identical generic response):
    ```json
    {
      "success": false,
      "data": null,
      "error": "Tên đăng nhập hoặc mật khẩu không chính xác.",
      "meta": {}
    }
    ```
  - `429 Too Many Requests` (Active account currently in 15-minute lockout after 5 failures within 15 minutes; returned even if submitted password is valid):
    *Headers*: `Retry-After: <remaining_seconds>`
    ```json
    {
      "success": false,
      "data": null,
      "error": "Tài khoản đã bị tạm khóa 15 phút do đăng nhập sai nhiều lần. Vui lòng thử lại sau hoặc liên hệ quản trị viên.",
      "meta": {
        "retry_after_seconds": 900
      }
    }
    ```

### 1.2 `POST /api/v1/auth/logout`
Revokes the active `UserAuthSession` in DB (`revoked_at`, `revocation_reason="LOGOUT"`), clears the Starlette cookie session, deletes the cookie, and sends strict `Cache-Control: no-store`. Subsequent calls reusing the old pre-logout cookie MUST be rejected with `401 Unauthorized`.

- **Response (`200 OK`)**:
  ```json
  {
    "success": true,
    "data": {
      "message": "Đăng xuất thành công."
    },
    "error": null,
    "meta": {}
  }
  ```

### 1.3 `GET /api/v1/auth/me`
Validates server-side session existence, 30-minute idle timeout, live `User.is_active`, and live `User.session_version`; updates `last_activity_at` sliding window; returns live `User.role` and user identity.

- **Responses**:
  - `200 OK`: `UserProfileResponse` (`data` contains live `id`, `username`, `full_name`, `role`).
  - `401 Unauthorized`: Unauthenticated, expired (>30 min idle), revoked (post-logout replay), locked (`is_active=False`), or `session_version` mismatch.

---

## 2. Server-Side Rendered (SSR) Web Routes

### 2.1 `GET /login`
Renders `src/templates/auth/login.html` with strict no-cache headers.
- **Query Params**: `next: Optional[str]`, `logged_out: Optional[bool]`, `expired: Optional[bool]`
- **Context Contract**:
  - `next_url`: sanitized internal path (`sanitize_next_url(next)`)
  - `logged_out`: boolean alert flag
  - `expired`: boolean alert flag (shows timeout notice after >30 min inactivity)
  - `error_message`: `None` or failure/lockout alert
  - `username`: preserved username input (escaped by Jinja2 autoescaping against XSS)
  - `current_user`: live validated `UserSession` or `None`
  - `show_demo_credentials`: boolean controlled by `settings.SHOW_DEMO_CREDENTIALS` (default `False` — hides default password hint & quick-fill JS password cards in production/standard deployment)

### 2.2 `POST /login`
Processes form submission (`username`, `password`, optional `next_url`).
- **Responses**:
  - `303 See Other` (Valid active user & not temporarily locked): Creates `UserAuthSession`, establishes cookie, redirects strictly to sanitized internal target (`/admin/public-contents` default for `ADM`, `/dashboard` default for others, or validated internal `next_url`).
  - `400 Bad Request` (Invalid credentials / unknown user / `LOCKED` user before lockout): Re-renders `auth/login.html` with generic error message and preserved `username`.
  - `429 Too Many Requests` (Active 15-minute lockout): Re-renders `auth/login.html` with lockout guidance (`Retry-After` header included) and preserved `username`.

### 2.3 `GET /logout`
Revokes server-side `UserAuthSession`, clears & deletes `freight_session` cookie, applies strict no-cache headers, and returns `303 See Other` -> `/login?logged_out=true`.

### 2.4 No Public Registration Policy (`FR-007`)
- Routes `/register`, `/signup`, `/api/v1/auth/register`, and `/api/v1/auth/signup` MUST remain absent (`404` if probed), and no self-registration CTA appears on public or login templates.

---

## 3. Protected Route & RBAC Enforcement Dependency Contract

Every protected endpoint using `Depends(get_current_user)` or `Depends(require_role([...]))` obeys:

| Condition on Live DB Check | API Response | SSR Web Response |
|---|---|---|
| No cookie / missing or unknown `session_token` | `401 Unauthorized` | `303 See Other` -> `/login?next=<path>` |
| Post-logout replayed cookie (`revoked_at IS NOT NULL`) | `401 Unauthorized` | `303 See Other` -> `/login?next=<path>` |
| Idle > 30 minutes (`last_activity_at + 30m < now`) | `401 Unauthorized` | `303 See Other` -> `/login?expired=true&next=<path>` |
| Account deactivated/locked (`User.is_active == False`) | `401 Unauthorized` | `303 See Other` -> `/login` |
| `User.session_version != UserAuthSession.user_session_version` | `401 Unauthorized` | `303 See Other` -> `/login` |
| Live `User.role` not in `allowed_roles` (`NEG-22` immediate) | `403 Forbidden` | `403 Forbidden` (`error/403.html`, live `current_user`) |

*Security Headers*: All authenticated/internal/auth routes (`/login`, `/logout`, `/dashboard`, `/admin/`, `/trips`, `/schedule`, `/sales`, `/rentals`, `/warehouse`, `/finance`, `/api/v1/`) emit `Cache-Control: no-cache, no-store, must-revalidate, private`, `Pragma: no-cache`, and `Expires: 0`.

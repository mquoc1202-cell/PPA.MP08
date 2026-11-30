# Data Model: Quản lý tài khoản và phân quyền (ADM-02)

## 1. Entities

### 1.1 `User` (mở rộng bảng `users`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | Có sẵn |
| `username` | String(50) | NOT NULL, UNIQUE, INDEX, `length >= 3` | Chuẩn hóa trim + lowercase |
| `password_hash` | String(255) | NOT NULL | bcrypt hash |
| `full_name` | String(100) | NOT NULL | Tên hiển thị (1–100 ký tự) |
| `role` | String(20) | NOT NULL, CHECK IN 6 roles | Vai trò chính (tương thích ngược) |
| `is_active` | Boolean | NOT NULL, DEFAULT True | `True` = `ACTIVE`, `False` = `LOCKED` |
| `must_change_password` | Boolean | NOT NULL, DEFAULT False | **Mới**: Bắt buộc đổi MK lần đầu / sau reset |
| `session_version` | Integer | NOT NULL, DEFAULT 1 | Tăng khi khóa/reset/đổi quyền |
| `failed_login_count` | Integer | NOT NULL, DEFAULT 0 | Có sẵn (ADM-01) |
| `failed_window_started_at` | DateTime | NULL | Có sẵn (ADM-01) |
| `locked_until` | DateTime | NULL | Có sẵn (ADM-01) |
| `created_at` | DateTime | NOT NULL | UTC naive |
| `updated_at` | DateTime | NOT NULL | UTC naive |

### 1.2 `UserRoleAssignment` (bảng mới `user_role_assignments`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | |
| `user_id` | Integer | FK -> `users.id`, NOT NULL, INDEX | |
| `role` | String(20) | NOT NULL, CHECK IN (`DSP`, `SAL`, `MGR`, `ADM`, `WHS`, `FIN`) | Unique `(user_id, role)` |
| `assigned_by_user_id` | Integer | FK -> `users.id`, NULL | Người gán |
| `assigned_at` | DateTime | NOT NULL | UTC naive |

### 1.3 `AccountAuditLog` (bảng mới `account_audit_logs`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | |
| `target_user_id` | Integer | FK -> `users.id`, NOT NULL, INDEX | Tài khoản bị tác động |
| `actor_user_id` | Integer | FK -> `users.id`, NULL, INDEX | Quản trị viên / người thực hiện |
| `action` | String(40) | NOT NULL | `ACCOUNT_CREATED`, `ACCOUNT_LOCKED`, `ACCOUNT_UNLOCKED`, `PASSWORD_RESET`, `PASSWORD_CHANGED`, `ROLES_UPDATED` |
| `before_value` | String(500) | NULL | JSON/text trạng thái hoặc vai trò trước (không chứa mật khẩu) |
| `after_value` | String(500) | NULL | JSON/text trạng thái hoặc vai trò sau (không chứa mật khẩu) |
| `reason` | String(500) | NULL | Lý do thực hiện |
| `created_at` | DateTime | NOT NULL, INDEX | UTC naive |

## 2. State Transitions & Business Rules
- **Account Status**:
  - `ACTIVE` (`is_active=True`) ↔ `LOCKED` (`is_active=False`).
  - Chuyển sang `LOCKED` → tăng `session_version`, thu hồi toàn bộ `UserAuthSession` đang hoạt động.
  - Chuyển sang `ACTIVE` (Mở khóa) → đặt `is_active=True`, xóa `failed_login_count=0`, `failed_window_started_at=None`, `locked_until=None`.
- **Password Lifecycle**:
  - Tạo mới / Đặt lại mật khẩu → `must_change_password = True`, tăng `session_version`, thu hồi toàn bộ phiên cũ.
  - Đổi mật khẩu lần đầu / tự đổi → xác thực mật khẩu hiện tại, mật khẩu mới >= 8 ký tự, khác mật khẩu cũ, đặt `must_change_password = False`.
- **Last Active ADM Guard**:
  - Không được khóa tài khoản hoặc gỡ vai trò `ADM` nếu không còn ít nhất 1 tài khoản `ADM` khác đang `is_active=True`.

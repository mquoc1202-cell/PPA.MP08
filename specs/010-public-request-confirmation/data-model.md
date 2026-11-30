# Data Model: 010-public-request-confirmation (PUB-03)

**Feature**: Website Công Khai — Nhận Mã, Token Tra Cứu và Hướng Dẫn Sau Khi Gửi (`PUB-03`)  
**Date**: 2026-11-27

## 1. Database Entity: `RequestLookupToken` (`request_lookup_tokens`)

Lưu bản băm mật mã một chiều của token tra cứu gắn với một `ServiceRequest`. Tuyệt đối không lưu token bản rõ (`NFR-03`).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | `Integer` | PK, Auto-increment | Định danh nội bộ bản ghi token |
| `service_request_id` | `Integer` | FK → `service_requests.id` (ON DELETE CASCADE), NOT NULL, INDEX | Liên kết tới yêu cầu dịch vụ được cấp token |
| `token_hash` | `String(64)` | NOT NULL, UNIQUE, INDEX | Giá trị băm SHA-256 hex (64 ký tự) của token ngẫu nhiên >= 128 bit (`NFR-03`) |
| `status` | `String(20)` | NOT NULL, DEFAULT `'ACTIVE'`, CHECK IN (`ACTIVE`, `REVOKED`) | Trạng thái hiệu lực của token |
| `issued_at` | `DateTime` | NOT NULL, UTC | Thời điểm cấp token |
| `revoked_at` | `DateTime` | NULLABLE, UTC | Thời điểm thu hồi token (khi bị thu hồi hoặc cấp lại) |
| `issued_by_user_id` | `Integer` | FK → `users.id` (ON DELETE SET NULL), NULLABLE | ID nhân viên `SAL` cấp lại (NULL nếu tự động cấp khi khách gửi từ `WEBSITE`) |

---

## 2. Database Entity: `LookupTokenAuditLog` (`lookup_token_audit_logs`)

Nhật ký kiểm toán bất biến cho mọi sự kiện cấp mới, thu hồi và cấp lại token tra cứu (`BR-17`). Tuyệt đối không lưu token bản rõ hoặc bản băm (`NFR-08`).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `id` | `Integer` | PK, Auto-increment | Định danh bản ghi kiểm toán |
| `service_request_id` | `Integer` | FK → `service_requests.id` (ON DELETE CASCADE), NOT NULL, INDEX | Yêu cầu dịch vụ liên quan |
| `action` | `String(20)` | NOT NULL, CHECK IN (`ISSUED`, `REVOKED`, `REISSUED`) | Hành động quản lý token |
| `actor_user_id` | `Integer` | FK → `users.id` (ON DELETE SET NULL), NULLABLE | ID tài khoản `SAL` thực hiện (NULL nếu là cấp tự động khi gửi website) |
| `actor_username` | `String(50)` | NOT NULL | Tên tài khoản thực hiện (`'PUBLIC_WEBSITE'` hoặc `User.username`) |
| `reason` | `String(500)` | NULLABLE | Lý do xác minh thủ công (bắt buộc 3–500 ký tự khi `action` là `REVOKED` hoặc `REISSUED`) |
| `created_at` | `DateTime` | NOT NULL, UTC, INDEX | Thời điểm ghi nhận sự kiện |

---

## 3. State Transitions (`LookupTokenStatus`)

- `ACTIVE` → `REVOKED`: Khi nhân viên `SAL` thu hồi hoặc cấp lại token mới cho cùng `ServiceRequest`. Token đã `REVOKED` không bao giờ được khôi phục lại.
- Khi cấp lại (`REISSUED`): mọi token `ACTIVE` trước đó chuyển sang `REVOKED` (`revoked_at = now_utc`), đồng thời tạo bản ghi token mới ở trạng thái `ACTIVE` trong cùng transaction nguyên tử.

---

## 4. Updated / New Schemas

### `PublicServiceRequestReceipt` (cập nhật trong `src/schemas/service_request.py`)
Bổ sung cho màn hình xác nhận `PUB-03`:
- `lookup_token: Optional[str] = None` *(chỉ hiển thị một lần ngay sau khi gửi thành công từ session/201 response; không lưu DB)*
- `lookup_token_notice: str` *(hướng dẫn khách lưu giữ riêng token để tra cứu và liên hệ SAL nếu làm mất)*

### `SalTokenActionRequest` (`src/schemas/lookup_token.py`)
- `reason: str` (bắt buộc, 3–500 ký tự sau trim: lý do xác minh thủ công khi thu hồi/cấp lại)

### `SalTokenAuditItem` & `SalRequestTokenSummary` (`src/schemas/lookup_token.py`)
- `request_code: str`
- `service_type: str`
- `request_status: str`
- `customer_name: str`
- `active_token_status: str` (`ACTIVE` | `REVOKED` | `NONE`)
- `last_issued_at_display: Optional[str]`
- `last_revoked_at_display: Optional[str]`
- `audit_logs: List[SalTokenAuditItem]` (`action`, `actor_username`, `reason`, `created_at_display`)

### `SalTokenReissueResponse` (`src/schemas/lookup_token.py`)
- `request_code: str`
- `lookup_token: str` *(token mới 192-bit, trả về một lần cho SAL chuyển giao cho khách)*
- `summary: SalRequestTokenSummary`

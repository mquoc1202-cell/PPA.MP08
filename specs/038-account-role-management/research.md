# Research: Quản lý tài khoản và phân quyền (ADM-02)

## 1. Tích hợp với ADM-01 (`037-login-and-session-management`)
- **Decision**: Kế thừa trực tiếp bảng `users`, `user_auth_sessions`, `auth_audit_logs` và `AuthService` từ ADM-01. Mở rộng `User` với cột `must_change_password` (Boolean, default `False`) và bổ sung bảng `user_role_assignments` + `account_audit_logs`.
- **Rationale**: `ADM-01` đã triển khai sẵn `session_version`, `AuthSessionRepository.revoke_all_for_user()`, kiểm tra `is_active` và `role` trực tiếp từ DB trên mỗi request (`_validate_session_with_db`). Việc tái sử dụng cơ chế này giúp khóa tài khoản, đặt lại mật khẩu và thay đổi vai trò có hiệu lực ngay lập tức mà không tạo cơ chế phiên song song.
- **Alternatives considered**: Dùng JWT stateless (bị loại vì vi phạm `AGENTS.md` và không thu hồi phiên tức thì nếu không có blacklist).

## 2. Hỗ trợ đa vai trò (Kiêm nhiệm) & Tương thích ngược
- **Decision**: Tạo bảng `user_role_assignments` (`user_id`, `role`) làm nguồn dữ liệu chuẩn cho danh sách vai trò của tài khoản, đồng thời giữ `User.role` là vai trò chính đầu tiên để tương thích ngược 100% với các module và bộ test hiện có. Mở rộng `UserSession` thêm `roles: List[str]` và phương thức `has_any_role(allowed_roles)`.
- **Rationale**: Tài liệu `00_Overall_SRS.pdf` quy định một tài khoản có thể giữ nhiều vai trò và quyền hiệu lực là tổng hợp các vai trò đó. Giữ `User.role` và bổ sung `UserSession.roles` giúp không phá vỡ 334 test hiện có đang đọc `current_user.role`.
- **Alternatives considered**: Thay thế hoàn toàn `User.role` bằng cột JSON/CSV (bị loại vì mất `CheckConstraint` và khó truy vấn SQL chuẩn hóa).

## 3. Bảo vệ tài khoản ADM hoạt động cuối cùng & Chống xóa cứng
- **Decision**: Trong transaction cập nhật vai trò hoặc khóa tài khoản, thực hiện kiểm tra số lượng tài khoản `ACTIVE` đang giữ vai trò `ADM` (trừ chính user đang bị thao tác nếu thao tác làm mất `ADM` hoặc chuyển sang `LOCKED`). Nếu số lượng còn lại `< 1`, từ chối với HTTP `409 Conflict` / `BusinessRuleViolationError`. Tuyệt đối không cung cấp endpoint xóa cứng `DELETE` tài khoản.
- **Rationale**: Đáp ứng tiêu chí chấp nhận ADM-02 và `BR-16`.
- **Alternatives considered**: Chỉ kiểm tra ở tầng UI (bị loại vì không an toàn khi gọi API trực tiếp).

## 4. Bắt buộc đổi mật khẩu lần đầu (`must_change_password`)
- **Decision**: Khi `ADM` tạo tài khoản mới hoặc đặt lại mật khẩu, đặt `must_change_password = True`. Khi đăng nhập thành công, phiên được tạo bình thường nhưng `get_current_user` / router guard chuyển hướng (web) hoặc trả `403` (API) với thông báo yêu cầu đổi mật khẩu tại `/change-password` / `POST /api/v1/auth/change-password` trước khi truy cập các route nghiệp vụ.
- **Rationale**: Đảm bảo nhân viên không thể bỏ qua bước đổi mật khẩu ban đầu bằng cách gõ URL trực tiếp.
- **Alternatives considered**: Chỉ hiển thị banner nhắc nhở trên dashboard (bị loại vì không cưỡng chế được).

## 5. Xử lý xung đột đồng thời (Optimistic Locking)
- **Decision**: Sử dụng `updated_at` hoặc `version` kiểm tra trước khi cập nhật vai trò/trạng thái để trả về thông báo xung đột `409 Conflict` nếu hồ sơ tài khoản đã bị quản trị viên khác thay đổi trước đó.
- **Rationale**: Tuân thủ quy ước kiểm tra trong `00_Overall_SRS.pdf` ("người lưu sau nhận thông báo tải lại hoặc giải quyết xung đột; không âm thầm ghi đè").

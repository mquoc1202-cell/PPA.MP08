# Quickstart Validation: Quản lý tài khoản và phân quyền (ADM-02)

1. Đăng nhập bằng tài khoản `adm_user` (`ADM`) tại `/login`.
2. Trên thanh điều hướng chọn **Quản Lý Tài Khoản** (`/admin/users`).
3. Tạo tài khoản mới `staff_01` với vai trò `SAL`, trạng thái `ACTIVE`, mật khẩu ban đầu `Pass1234!`.
4. Đăng xuất và đăng nhập bằng `staff_01` → hệ thống tự động chuyển hướng sang `/change-password`, yêu cầu đổi mật khẩu mới trước khi vào `/dashboard`.
5. Đăng nhập lại bằng `adm_user`, vào chi tiết `staff_01`:
   - Gán thêm vai trò `FIN` → kiểm tra ở phiên đang mở của `staff_01`, quyền `FIN` có hiệu lực ngay lập tức trên request tiếp theo.
   - Đặt lại mật khẩu hoặc khóa `staff_01` → phiên đang mở của `staff_01` bị vô hiệu hóa ngay lập tức.
6. Thử khóa hoặc gỡ quyền `ADM` của tài khoản `ADM` hoạt động cuối cùng → hệ thống chặn và trả lỗi rõ ràng.
7. Chạy kiểm thử tự động: `pytest tests/unit/test_admin_user_service.py tests/contract/test_admin_users_api.py tests/integration/test_admin_users_workflow.py -v`.

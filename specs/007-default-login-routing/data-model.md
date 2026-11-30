# Data Model & State Transitions: 007-default-login-routing

**Feature**: `007-default-login-routing`  
**Date**: 2026-11-26  
**Status**: Completed  

---

## 1. Thực thể Phiên làm việc (User Session State)

Thực thể đại diện cho trạng thái định danh người dùng trong cookie phiên được giải mã:

| Trường | Kiểu dữ liệu | Ràng buộc | Mô tả |
|--------|--------------|-----------|-------|
| `id` | `Integer` | Bắt buộc, > 0 | ID định danh người dùng trong bảng `users` |
| `username` | `String` | Bắt buộc, duy nhất | Tên đăng nhập (ví dụ: `dsp_user`, `sal_user`) |
| `full_name` | `String` | Tùy chọn | Tên hiển thị đầy đủ của nhân sự |
| `role` | `String` | `DSP` \| `SAL` \| `MGR` | Quyền hạn nghiệp vụ |

---

## 2. Máy Trạng thái Điều hướng Điểm vào (Root Navigation State Machine)

```mermaid
stateDiagram-v2
    [*] --> RequestRoot: GET /
    RequestRoot --> CheckSession: Kiểm tra session cookie
    
    CheckSession --> Unauthenticated: Cookie rỗng hoặc không hợp lệ
    CheckSession --> Authenticated: Cookie hợp lệ chứa UserSession
    
    Unauthenticated --> RedirectLogin: 303 See Other (/login)
    RedirectLogin --> ShowLoginPage: Hiển thị form đăng nhập sạch
    
    Authenticated --> RedirectDashboard: 303 See Other (/dashboard)
    RedirectDashboard --> ShowDashboard: Hiển thị Bảng điều khiển & Navbar định danh
    
    ShowDashboard --> UserLogout: Bấm nút Đăng xuất (/logout)
    UserLogout --> InvalidateSession: Xóa cookie session & 303 to /login?logged_out=true
    InvalidateSession --> ShowLoginPage
```

---

## 3. Bảng Phân giải Đường dẫn theo Trạng thái (Routing Resolution Matrix)

| Đường dẫn yêu cầu | Trạng thái phiên | Mã HTTP trả về | Đích chuyển hướng / Giao diện hiển thị |
|-------------------|------------------|----------------|-----------------------------------------|
| `GET /` | Chưa đăng nhập (`None`) | `303 See Other` | `Location: /login` |
| `GET /` | Đã đăng nhập (`UserSession`) | `303 See Other` | `Location: /dashboard` |
| `GET /login` | Chưa đăng nhập (`None`) | `200 OK` | Render `auth/login.html` (Form sạch) |
| `GET /login` | Đã đăng nhập (`UserSession`) | `200 OK` | Render `auth/login.html` (Có banner tài khoản hiện tại + nút Tiếp tục / Đăng xuất) |
| `GET /logout` | Bất kỳ | `303 See Other` | `Location: /login?logged_out=true` (Xóa cookie `freight_session`) |
| `GET /dashboard` | Chưa đăng nhập (`None`) | `303 See Other` | `Location: /login?next=/dashboard` |
| `GET /dashboard` | Đã đăng nhập (`UserSession`) | `200 OK` | Render `dashboard/index.html` (Cache-Control: no-store) |

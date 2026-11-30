# Implementation Plan: Quản lý tài khoản và phân quyền (ADM-02)

**Branch**: `038-account-role-management` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/038-account-role-management/spec.md)
**Input**: Feature specification from `/specs/038-account-role-management/spec.md`

## Summary

Xây dựng phân hệ Quản lý tài khoản và phân quyền (`ADM-02`) cho vai trò `ADM`, tích hợp trực tiếp trên nền tảng xác thực phiên `ADM-01` (`037-login-and-session-management`):
- Quản trị danh sách tài khoản (`/admin/users`), tạo tài khoản với đa vai trò (`UserRoleAssignment`), trạng thái `ACTIVE`/`LOCKED` và bắt buộc đổi mật khẩu lần đầu (`must_change_password`).
- Khóa/mở khóa, đặt lại mật khẩu (vô hiệu hóa toàn bộ phiên đang tồn tại ngay lập tức), gán/thu hồi vai trò (hiệu lực ngay trên request tiếp theo).
- Bảo vệ tài khoản `ADM` hoạt động cuối cùng, cấm xóa cứng tài khoản (`BR-16`), tách bạch quyền `ADM` với nghiệp vụ, và lưu nhật ký kiểm toán `AccountAuditLog` (`BR-17`).
- Kiểm thử toàn diện ma trận `NFR-01` (`ADM`-only, `SAL`, `WHS`, `FIN`, `GST`).

## Technical Context

**Language/Version**: Python 3.11+  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+, bcrypt  
**Storage**: SQLite (`freight.db` / in-memory SQLite cho pytest)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Web SSR + REST API (`/api/v1/admin/users`, `/api/v1/auth/change-password`)  
**Project Type**: Layered monolithic web application  
**Performance Goals**: Phản hồi tra cứu/ghi dưới 2s/3s theo `NFR-04`  
**Constraints**: Tuân thủ `AGENTS.md`, `.specify/memory/constitution.md` (0px border-radius, BMW Design DNA, không `print()`, không SQL trong Router/Service, ACID transaction cho cập nhật quyền/trạng thái)  
**Scale/Scope**: 6 vai trò nội bộ cố định (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`) + `GST` công khai

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture & Separation of Concerns**: PASS — Router (`src/web/admin_users.py`, `src/api/v1/admin_users.py`) chỉ validate Pydantic và gọi `AdminUserService`; toàn bộ truy vấn DB qua `UserRepository`, `AccountAuditRepository`, `AuthSessionRepository`.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Không hard delete tài khoản (`BR-16`), mọi thay đổi tạo/khóa/mở/reset/đổi mật khẩu/đổi vai trò đều ghi `AccountAuditLog` (`BR-17`).
- **III. Strict Concurrency & ACID**: PASS — Bảo vệ cập nhật vai trò/khóa tài khoản trong DB transaction cùng kiểm tra optimistic locking (`updated_at` / `version`) và khóa kiểm tra `ADM` cuối cùng.
- **IV. Test-Driven Verification**: PASS — Bắt buộc có unit, contract và integration tests bao phủ `ADM-02` và ma trận `NFR-01`.
- **V. Security, Observability & Simplicity**: PASS — Không log mật khẩu/hash/token, dùng `logging` chuẩn, không `print()`.
- **VI. Unified Precision UI/UX Design System**: PASS — Kế thừa `base.html`, `theme.css`, 0px border-radius, Bootstrap Icons 1.11+, bảo toàn form input khi lỗi validation (HTTP 400).

## Project Structure

### Documentation (this feature)

```text
specs/038-account-role-management/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── admin-users-api.yaml
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/
├── models/
│   ├── user.py                     # Thêm must_change_password, relationship roles
│   ├── user_role_assignment.py     # Bảng user_role_assignments (đa vai trò)
│   └── account_audit_log.py        # Bảng account_audit_logs (BR-17)
├── schemas/
│   ├── auth.py                     # Mở rộng UserSession.roles + must_change_password + ChangePasswordRequest
│   └── admin_user.py               # Pydantic schemas cho tạo/lọc/đổi vai trò/khóa/reset
├── repositories/
│   ├── user_repo.py                # Mở rộng query đa vai trò, đếm ADM active, lọc
│   └── account_audit_repo.py       # Ghi và đọc AccountAuditLog
├── services/
│   ├── auth_service.py             # Đồng bộ roles + must_change_password vào UserSession & đổi mật khẩu
│   └── admin_user_service.py       # Nghiệp vụ ADM-02 + guard ADM cuối cùng + audit + thu hồi phiên
├── core/
│   ├── security.py                 # require_role hỗ trợ đa vai trò + chặn route nếu must_change_password
│   └── database.py                 # Đảm bảo migration cột must_change_password cho SQLite hiện có
├── api/v1/
│   ├── auth.py                     # POST /api/v1/auth/change-password
│   ├── admin_users.py              # REST API /api/v1/admin/users/*
│   └── api_router.py               # Đăng ký admin_users router
├── web/
│   ├── auth.py                     # GET/POST /change-password
│   └── admin_users.py              # SSR /admin/users/*
├── templates/
│   ├── base.html                   # Menu Quản Lý Tài Khoản cho ADM + hỗ trợ current_user.has_any_role
│   ├── auth/change_password.html   # Giao diện đổi mật khẩu lần đầu / tự đổi
│   └── admin/users/
│       ├── list.html               # Danh sách + lọc tài khoản
│       ├── create.html             # Form tạo tài khoản + chọn đa vai trò
│       └── detail.html             # Chi tiết tài khoản, đổi vai trò, khóa/mở, reset MK, audit log
└── main.py                         # Đăng ký web router admin_users & exception handler nếu cần

tests/
├── unit/test_admin_user_service.py
├── contract/test_admin_users_api.py
└── integration/test_admin_users_workflow.py
```

## Complexity Tracking

Không có vi phạm Hiến pháp cần ngoại lệ.

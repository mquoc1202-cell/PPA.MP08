---

description: "Task list for implementing ADM-02 Account and Role-Based Access Management"
---

# Tasks: Quản lý tài khoản và phân quyền (ADM-02)

**Input**: Design documents from `/specs/038-account-role-management/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/admin-users-api.yaml`, `quickstart.md`

**Tests**: Bắt buộc theo Nguyên tắc IV trong `.specify/memory/constitution.md` (TDD cho nghiệp vụ quản trị, bảo vệ ADM cuối cùng, hiệu lực tức thì và ma trận NFR-01).

**Organization**: Các tác vụ được tổ chức theo từng User Story (US1–US4) để triển khai và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc)
- **[Story]**: Thuộc User Story nào (`US1`, `US2`, `US3`, `US4`)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Chuẩn bị cấu trúc model/schema/migration nền tảng cho ADM-02.

- [x] T001 Mở rộng model `User` với cột `User.must_change_password` (Boolean, NOT NULL, DEFAULT False) và đồng bộ SQLite auto-migration trong `src/models/user.py` và `src/core/database.py` (cite `data-model.md`: `User.must_change_password`, `User.is_active`, `User.session_version`)
- [x] T002 [P] Tạo model `UserRoleAssignment` (`user_role_assignments`) với ràng buộc `UserRoleAssignment.role` IN `('DSP','SAL','MGR','ADM','WHS','FIN')` và unique `(user_id, role)` trong `src/models/user_role_assignment.py` (cite `data-model.md`: `UserRoleAssignment.user_id`, `UserRoleAssignment.role`)
- [x] T003 [P] Tạo model `AccountAuditLog` (`account_audit_logs`) với `AccountAuditLog.action`, `before_value`, `after_value`, `reason` trong `src/models/account_audit_log.py` (cite `data-model.md`: `AccountAuditLog.action`, `AccountAuditLog.target_user_id`, `AccountAuditLog.actor_user_id`)
- [x] T004 Đăng ký các model mới trong `src/models/__init__.py` để `Base.metadata.create_all` khởi tạo tự động

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Hạ tầng đa vai trò, repository, audit và enforcement bắt buộc đổi mật khẩu lần đầu cho toàn hệ thống.

**⚠️ CRITICAL**: Toàn bộ User Stories đều phụ thuộc phase này.

- [x] T005 Mở rộng `UserSession` (`roles: List[str]`, `must_change_password: bool`, helper `has_any_role()`) và thêm `ChangePasswordRequest` trong `src/schemas/auth.py`
- [x] T006 [P] Tạo Pydantic schemas cho ADM-02 (`AdminUserCreateRequest`, `AdminUserRolesUpdateRequest`, `AdminUserLockRequest`, `AdminUserResetPasswordRequest`, `AdminUserItem`, `AdminUserDetailResponse`) với ràng buộc độ dài/validation trong `src/schemas/admin_user.py` (cite `data-model.md`: `User.username`, `User.full_name`, `User.role`)
- [x] T007 [P] Mở rộng `UserRepository` (lấy danh sách vai trò hiệu lực, đồng bộ `UserRoleAssignment`, đếm số tài khoản `ADM` đang `ACTIVE`, lọc theo `search`/`role`/`status`) trong `src/repositories/user_repo.py`
- [x] T008 [P] Tạo `AccountAuditRepository` ghi và truy vấn `AccountAuditLog` theo `target_user_id` trong `src/repositories/account_audit_repo.py`
- [x] T009 Cập nhật `AuthService` (`validate_and_touch_session`, `login_with_session`, `change_password`) để nạp đa vai trò vào `UserSession`, xử lý `must_change_password`, và xóa cờ khóa tạm khi mở khóa trong `src/services/auth_service.py`
- [x] T010 Cập nhật `require_role`, `get_current_user`, và thêm guard bắt buộc đổi mật khẩu lần đầu (`must_change_password` redirect `/change-password` hoặc `403` JSON) trong `src/core/security.py` và `src/main.py`
- [x] T011 Cập nhật `src/templates/base.html` để hỗ trợ `current_user.has_any_role(...)` cho tài khoản kiêm nhiệm và thêm mục menu `Quản Lý Tài Khoản` (`/admin/users`) cho vai trò `ADM`

**Checkpoint**: Nền tảng đa vai trò, audit và session guard sẵn sàng.

---

## Phase 3: User Story 1 - Tạo tài khoản nội bộ và bắt buộc đổi mật khẩu lần đầu (Priority: P1) 🎯 MVP

**Goal**: `ADM` tạo được tài khoản mới với tên đăng nhập duy nhất, đa vai trò, trạng thái `ACTIVE`/`LOCKED`, mật khẩu ban đầu; nhân viên mới đăng nhập phải đổi mật khẩu trước khi vào hệ thống.

**Independent Test**: Tạo tài khoản mới dưới quyền `ADM`, đăng nhập bằng mật khẩu ban đầu, xác nhận bị chuyển hướng sang `/change-password` và sau khi đổi mật khẩu thì vào được `/dashboard`.

### Tests for User Story 1

- [x] T012 [P] [US1] Viết unit test tạo tài khoản, chuẩn hóa username, trùng username, gán đa vai trò, đổi mật khẩu lần đầu trong `tests/unit/test_admin_user_service.py`
- [x] T013 [P] [US1] Viết contract test `POST /api/v1/admin/users` và `POST /api/v1/auth/change-password` trong `tests/contract/test_admin_users_api.py`

### Implementation for User Story 1

- [x] T014 [US1] Triển khai `create_user` (kiểm tra trùng username, băm bcrypt, tạo `UserRoleAssignment`, đặt `must_change_password=True`, ghi `AccountAuditLog`) trong `src/services/admin_user_service.py`
- [x] T015 [US1] Triển khai `POST /api/v1/admin/users` và `POST /api/v1/auth/change-password` trong `src/api/v1/admin_users.py`, `src/api/v1/auth.py` và đăng ký vào `src/api/v1/api_router.py`
- [x] T016 [US1] Triển khai SSR `GET/POST /admin/users/create` và `GET/POST /change-password` trong `src/web/admin_users.py`, `src/web/auth.py` và `src/main.py`
- [x] T017 [P] [US1] Tạo template `src/templates/admin/users/create.html` và `src/templates/auth/change_password.html` tuân thủ 0px border-radius và bảo toàn giá trị form khi lỗi 400

**Checkpoint**: US1 hoạt động độc lập (tạo tài khoản → đăng nhập → bắt buộc đổi mật khẩu).

---

## Phase 4: User Story 2 - Khóa/mở tài khoản, đặt lại mật khẩu và gán/thu hồi vai trò (Priority: P1)

**Goal**: `ADM` khóa/mở tài khoản, đặt lại mật khẩu (vô hiệu hóa mọi phiên đang tồn tại tức thì), gán/thu hồi vai trò (hiệu lực ngay trên request kế tiếp), không cho phép hard delete.

**Independent Test**: Nhân viên đang có phiên hợp lệ → `ADM` khóa hoặc đặt lại mật khẩu hoặc đổi vai trò → kiểm tra phiên cũ bị từ chối ngay (nếu khóa/reset) hoặc quyền mới có hiệu lực ngay (nếu đổi vai trò).

### Tests for User Story 2

- [x] T018 [P] [US2] Bổ sung unit test cho `lock_user`, `unlock_user`, `reset_password`, `update_roles`, optimistic conflict (`409`) và thu hồi phiên trong `tests/unit/test_admin_user_service.py`
- [x] T019 [P] [US2] Bổ sung contract test `PUT /api/v1/admin/users/{id}/roles`, `POST .../lock`, `POST .../unlock`, `POST .../reset-password` trong `tests/contract/test_admin_users_api.py`

### Implementation for User Story 2

- [x] T020 [US2] Triển khai `lock_user`, `unlock_user`, `reset_password`, `update_roles` trong `src/services/admin_user_service.py` (tăng `session_version`, gọi `AuthSessionRepository.revoke_all_for_user`, kiểm tra `updated_at` conflict, ghi `AccountAuditLog`)
- [x] T021 [US2] Triển khai các endpoint API `PUT /api/v1/admin/users/{id}/roles`, `POST .../lock`, `POST .../unlock`, `POST .../reset-password` trong `src/api/v1/admin_users.py`
- [x] T022 [US2] Triển khai SSR `GET /admin/users/{id}`, `POST /admin/users/{id}/roles`, `POST /admin/users/{id}/lock`, `POST /admin/users/{id}/unlock`, `POST /admin/users/{id}/reset-password` trong `src/web/admin_users.py`
- [x] T023 [P] [US2] Tạo template `src/templates/admin/users/detail.html` (hiển thị chi tiết, form đa vai trò, modal xác nhận khóa/mở & reset mật khẩu, bảng lịch sử `AccountAuditLog`)

**Checkpoint**: US2 hoạt động đầy đủ với hiệu lực phiên tức thì và audit BR-17.

---

## Phase 5: User Story 3 - Bảo vệ tài khoản ADM cuối cùng và tách bạch quyền nghiệp vụ (Priority: P1)

**Goal**: Ngăn khóa hoặc gỡ quyền `ADM` của quản trị viên hoạt động cuối cùng; đảm bảo `ADM`-only không thực hiện được nghiệp vụ kinh doanh/kho/thu tiền; kiểm thử đầy đủ ma trận NFR-01.

**Independent Test**: Thử khóa/gỡ vai trò `ADM` duy nhất đang `ACTIVE` (bị chặn `409`); chạy bộ kiểm thử ma trận NFR-01 cho `ADM`-only, `SAL`, `WHS`, `FIN`, `GST`.

### Tests for User Story 3

- [x] T024 [P] [US3] Viết unit test bảo vệ tài khoản `ADM` hoạt động cuối cùng trong `tests/unit/test_admin_user_service.py`
- [x] T025 [P] [US3] Viết integration test ma trận phân quyền `NFR-01` (`ADM`-only bị chặn thu tiền/xuất kho/sửa đơn; `SAL` không POSTED phiếu kho; `WHS` không ghi thu; `FIN` không phân xe; `GST` bị chặn API nội bộ) trong `tests/integration/test_admin_users_workflow.py`

### Implementation for User Story 3

- [x] T026 [US3] Triển khai guard `_ensure_not_last_active_adm` trong transaction của `lock_user` và `update_roles` tại `src/services/admin_user_service.py`
- [x] T027 [US3] Kiểm tra và đảm bảo các API/SSR nghiệp vụ (thu tiền, xuất kho, phân xe, sửa đơn) từ chối tài khoản chỉ mang vai trò `ADM` và chỉ mở khi gán thêm vai trò tương ứng (hỗ trợ đa vai trò qua `has_any_role`)

**Checkpoint**: US3 đảm bảo an toàn quản trị và ma trận NFR-01.

---

## Phase 6: User Story 4 - Tra cứu danh sách tài khoản, lọc và phân quyền trang quản trị (Priority: P2)

**Goal**: `ADM` tra cứu/lọc danh sách tài khoản theo từ khóa, vai trò, trạng thái; mọi vai trò khác không có `ADM` đều bị `403`.

**Independent Test**: Đăng nhập `ADM` vào `/admin/users`, lọc theo vai trò/trạng thái, xác nhận không lộ mật khẩu/hash; đăng nhập `SAL`/`DSP`/`WHS`/`FIN`/`MGR` vào `/admin/users` nhận `403`.

### Tests for User Story 4

- [x] T028 [P] [US4] Bổ sung integration test SSR danh sách/lọc tài khoản, ẩn nút với non-ADM và kiểm tra `403` cho non-ADM tại `tests/integration/test_admin_users_workflow.py`

### Implementation for User Story 4

- [x] T029 [US4] Triển khai `list_users` & `get_user_detail` trong `src/services/admin_user_service.py`, `GET /api/v1/admin/users` & `GET /api/v1/admin/users/{id}` trong `src/api/v1/admin_users.py`, và `GET /admin/users` trong `src/web/admin_users.py`
- [x] T030 [P] [US4] Tạo template `src/templates/admin/users/list.html` với bộ lọc, badge trạng thái (`ACTIVE`/`LOCKED`), badge đa vai trò và Empty State chuẩn

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm tra hồi quy toàn hệ thống, cập nhật graphify và xác nhận theo quickstart.

- [x] T031 Chạy toàn bộ bộ test `pytest -q` và xác nhận 100% pass (bao gồm 334 test cũ + toàn bộ test ADM-02 mới)
- [x] T032 Kiểm tra không còn `print()`, không lộ secret/password hash trong logs/response, cập nhật `graphify update .` và đối chiếu `specs/038-account-role-management/quickstart.md`

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** → **Phase 3 (US1)** → **Phase 4 (US2)** → **Phase 5 (US3)** → **Phase 6 (US4)** → **Phase 7 (Polish)**.
- US1, US2, US3 đều là P1 và dùng chung `AdminUserService`, nên triển khai tuần tự trên service trong khi các test `[P]` và template `[P]` có thể viết song song.

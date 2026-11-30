# Tasks: 007-default-login-routing

**Input**: Design documents from `/specs/007-default-login-routing/`  
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Exact file paths included in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline inspection and test harness preparation

- [X] T001 Inspect routing definitions in `src/web/dashboard.py` and verify test suite baseline with `pytest tests/integration/test_rbac.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core routing helpers and cache headers infrastructure required by all user stories

- [X] T002 Implement `no_cache_response` utility header injector in `src/core/security.py` citing `data-model.md` `UserSession.username` and `UserSession.role`
- [X] T003 [P] Configure security response headers middleware in `src/main.py` ensuring `Cache-Control: no-cache, no-store` for authenticated SSR routes

**Checkpoint**: Core header and security helpers ready - user story implementation can proceed.

---

## Phase 3: User Story 1 - Chuyển hướng bảo mật tại cổng vào hệ thống (Priority: P1) 🎯 MVP

**Goal**: Đảm bảo khách vãng lai hoặc người dùng chưa có phiên khi truy cập `http://127.0.0.1:8000/` được chuyển hướng ngay lập tức (HTTP 303) về trang `/login` mà không để lộ màn hình điều phối.

**Independent Test**: Mở cửa sổ ẩn danh (hoặc dùng `httpx` không cookie), gửi yêu cầu `GET /`, xác nhận nhận mã phản hồi HTTP 303 với `Location: /login`.

### Tests for User Story 1 ⚠️

- [X] T004 [P] [US1] Write contract and integration tests for unauthenticated root redirection (`GET /` -> HTTP 303 `/login`) in `tests/integration/test_rbac.py`

### Implementation for User Story 1

- [X] T005 [US1] Decouple `@router.get("/")` from `dashboard_view` and implement dedicated `root_entry_view` in `src/web/dashboard.py` to redirect unauthenticated requests to `/login`
- [X] T006 [US1] Refine `AuthenticationRequiredError` handling in `src/core/exceptions.py` to prevent redundant `?next=/` query parameters for root URL accesses

**Checkpoint**: User Story 1 hoàn tất - Cổng vào hệ thống đã được bảo vệ độc lập và tự động chuyển về trang đăng nhập.

---

## Phase 4: User Story 2 - Minh bạch hóa trạng thái phiên làm việc và tùy chọn thoát (Priority: P2)

**Goal**: Khi người dùng đã đăng nhập truy cập lại `http://127.0.0.1:8000/`, hệ thống chuyển tiếp mượt mà vào `/dashboard`, hiển thị rõ định danh tài khoản và nút Đăng xuất; đồng thời trên trang `/login` hiển thị banner phiên đang hoạt động để người dùng có thể đổi tài khoản dễ dàng.

**Independent Test**: Đăng nhập tài khoản `dsp_user`, truy cập lại `/` xác nhận chuyển vào `/dashboard` với navbar định danh; truy cập `/login` xác nhận hiển thị thông tin tài khoản đang đăng nhập kèm tùy chọn tiếp tục hoặc đăng xuất.

### Tests for User Story 2 ⚠️

- [X] T007 [P] [US2] Write unit and integration tests for authenticated root access (`GET /` -> HTTP 303 `/dashboard`) and active session banner on `/login` in `tests/unit/test_auth.py`

### Implementation for User Story 2

- [X] T008 [US2] Update `login_page` in `src/web/auth.py` to pass active `current_user` to context instead of silent redirect loop, citing `data-model.md` `UserSession.username` and `UserSession.role`
- [X] T009 [P] [US2] Update `src/templates/auth/login.html` with BMW Design DNA active session status banner, quick continue button, and account switch action
- [X] T010 [P] [US2] Verify and style identity pill (`username`, `role`) and prominent Logout button in `src/templates/base.html` adhering to BMW Design DNA (0px border-radius, hairline borders)

**Checkpoint**: User Story 2 hoàn tất - Trạng thái phiên làm việc hoàn toàn minh bạch, hỗ trợ chuyển đổi tài khoản trực quan.

---

## Phase 5: User Story 3 - Kiểm soát thời hạn phiên làm việc và hành vi bộ nhớ đệm (Priority: P3)

**Goal**: Ngăn ngừa rò rỉ dữ liệu điều phối khi người dùng bấm nút "Back" trên trình duyệt sau khi đăng xuất bằng các chỉ thị `Cache-Control`.

**Independent Test**: Đăng nhập, vào `/dashboard`, bấm Đăng xuất, sau đó kiểm tra response headers của `/dashboard` và `/logout` chứa `no-store, no-cache`.

### Tests for User Story 3 ⚠️

- [X] T011 [P] [US3] Write tests verifying `Cache-Control: no-cache, no-store, must-revalidate` on protected views in `tests/integration/test_rbac.py`

### Implementation for User Story 3

- [X] T012 [US3] Enforce `Cache-Control: no-cache, no-store, must-revalidate` headers on `/dashboard` in `src/web/dashboard.py` and on `/logout` in `src/web/auth.py`
- [X] T013 [US3] Ensure thorough cookie invalidation with `max-age=0` and expired date header upon logout in `src/web/auth.py`

**Checkpoint**: User Story 3 hoàn tất - Dữ liệu phiên được dọn dẹp triệt để và an toàn trước Back-Forward cache.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Hoàn thiện toàn diện, kiểm thử hồi quy và tài liệu

- [X] T014 [P] Run entire automated test suite `pytest tests/ -v` and ensure 100% test pass rate
- [X] T015 Execute manual verification scenarios following `specs/007-default-login-routing/quickstart.md`
- [X] T016 [P] Update API contract documentation in `specs/007-default-login-routing/contracts/root-routing-contract.yaml`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Không phụ thuộc - thực hiện ngay
- **Foundational (Phase 2)**: Phụ thuộc Phase 1 - Chặn các User Story
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 - Có thể bàn giao MVP
- **User Story 2 (Phase 4)**: Phụ thuộc Phase 2 & Phase 3 (kế thừa `root_entry_view`)
- **User Story 3 (Phase 5)**: Phụ thuộc Phase 2 & Phase 4
- **Polish (Phase 6)**: Phụ thuộc toàn bộ User Stories

### User Story Dependencies

- **US1 (P1)**: Độc lập sau khi hoàn tất Foundational
- **US2 (P2)**: Mở rộng từ US1 bằng cách phân nhánh thêm cho trường hợp đã có session
- **US3 (P3)**: Bổ sung lớp bảo vệ cache cho các endpoint của US1 và US2

### Parallel Opportunities

- T003 có thể chạy song song với T002 trong Phase 2
- T004 (Tests) có thể viết song song trước khi triển khai T005, T006 trong US1
- T007 (Tests), T009 (Template login) và T010 (Template base) có thể thực hiện song song trong US2
- T011 (Tests) có thể thực hiện song song với T012 trong US3
- T014 và T016 có thể chạy song song trong Phase 6

---

## Parallel Example: User Story 2

```bash
# Thực hiện song song các task kiểm thử và giao diện của US2:
Task: "Write unit and integration tests for authenticated root access in tests/unit/test_auth.py"
Task: "Update src/templates/auth/login.html with BMW Design DNA active session status banner"
Task: "Verify and style identity pill and Logout button in src/templates/base.html"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)
1. Hoàn thành Phase 1 & Phase 2 (Thiết lập & Nền tảng)
2. Viết test T004 và triển khai T005, T006 cho User Story 1
3. **Dừng và kiểm chứng MVP**: Truy cập `http://127.0.0.1:8000/` không cookie -> Đảm bảo 100% redirect sang `/login`
4. Sẵn sàng demo MVP giải quyết dứt điểm thắc mắc ban đầu của người dùng!

### Incremental Delivery
1. MVP: Root URL luôn redirect sang `/login` khi chưa có session
2. Increment 2: Hiển thị banner phiên rõ ràng trên `/login` và chuyển tiếp thông minh vào `/dashboard` khi đã đăng nhập
3. Increment 3: Khóa chặt Back-Forward cache (`no-store`) sau khi đăng xuất

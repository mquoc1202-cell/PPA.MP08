---

description: "Task list for implementing 008-public-website-info (PUB-01 Public Website)"
---

# Tasks: 008-public-website-info (PUB-01)

**Input**: Design documents from `/specs/008-public-website-info/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/public-website-contract.yaml`, `quickstart.md`

**Tests**: Automated tests (`pytest`) are required by the project constitution (Principle IV) and explicitly mapped to each User Story below.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each increment can be implemented and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Every task includes exact repository file paths and cites `data-model.md` for constrained fields

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline check and directory structure preparation

- [X] T001 Verify baseline test suite passes (`pytest tests/ -v`) and inspect `src/main.py` and `src/models/__init__.py`
- [X] T002 [P] Create public website template directory `src/templates/public/`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core model, schema, repository, sanitizer service, seed data, and shared public layout required by all PUB-01 user stories

**⚠️ CRITICAL**: No user story phase can begin until this phase is complete

- [X] T003 Create `PublicContent` model and enums (`PublicPageType`, `PublishStatus`, `PublicServiceCode`) in `src/models/public_content.py` citing `data-model.md` (`PublicContent.id`, `PublicContent.slug`, `PublicContent.page_type`, `PublicContent.service_code`, `PublicContent.title`, `PublicContent.summary`, `PublicContent.body_html`, `PublicContent.reference_price_note`, `PublicContent.metadata_json`, `PublicContent.status`, `PublicContent.sort_order`, `PublicContent.updated_by`, `PublicContent.created_at`, `PublicContent.updated_at`)
- [X] T004 Export `PublicContent`, `PublicPageType`, `PublishStatus`, and `PublicServiceCode` in `src/models/__init__.py`
- [X] T005 [P] Create read-only public DTO schemas (`PublicContentView`, `PublicHomeContext`, `ServiceRequestEntryView`) in `src/schemas/public_content.py` citing `data-model.md` (`PublicContent.slug`, `PublicContent.page_type`, `PublicContent.service_code`, `PublicContent.title`, `PublicContent.summary`, `PublicContent.body_html`, `PublicContent.reference_price_note`, `PublicContent.metadata_json`) and omitting `PublicContent.updated_by` per `BR-18`
- [X] T006 Create `PublicContentRepository` extending `BaseRepository` in `src/repositories/public_content_repo.py` enforcing `PublicContent.status == 'PUBLISHED'` queries ordered by `PublicContent.sort_order`
- [X] T007 Implement `PublicContentService` with `sanitize_html()` allowlist (`NFR-12`), JSON metadata parsing, reference pricing disclaimer injection (`FR-004`), and `PUBLISHED`-only lookup in `src/services/public_content_service.py`
- [X] T008 Add idempotent `seed_public_contents()` inside `seed_initial_data()` in `src/core/seed.py` seeding `PUBLISHED` entries (`HOME`, `ABOUT`, 3 `SERVICE` records, `FLEET_REF`, `WAREHOUSE_REF`, `PROCESS`, `FAQ`, `CONTACT`) plus at least one `DRAFT` and one `HIDDEN` sample page
- [X] T009 [P] Create shared public layout `src/templates/public_base.html` using `/static/css/theme.css` (BMW Design DNA `0px` border-radius, Bootstrap Icons 1.11+, GSAP micro-interactions respecting `prefers-reduced-motion`, responsive `390 px` & `1366×768` per `NFR-06`, public navigation without internal ERP links)

**Checkpoint**: Foundation ready — PUB-01 user stories can now proceed

---

## Phase 3: User Story 1 - Khám phá thông tin công ty và ba nhóm dịch vụ công khai (Priority: P1) 🎯 MVP

**Goal**: Khách truy cập chưa đăng nhập (`GST`) xem được Trang chủ, Giới thiệu, danh sách & chi tiết 3 dịch vụ (Vận tải nội địa, Thuê xe không kèm tài xế, Kho lưu ngắn hạn), loại xe/tải trọng tham khảo, kho trung chuyển, quy trình, FAQ, liên hệ và nhãn giá tham khảo.

**Independent Test**: Gửi request `GET` chưa đăng nhập tới `/`, `/about`, `/services`, `/services/{slug}`, `/fleet`, `/warehouse`, `/process`, `/faq`, `/contact`; xác nhận HTTP `200`, đủ 3 dịch vụ, và hiển thị chú thích giá tham khảo (`FR-004`).

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST and verify they FAIL before implementing US1 routes**

- [X] T010 [P] [US1] Write integration tests for unauthenticated access to `/`, `/about`, `/services`, `/services/{slug}`, `/fleet`, `/warehouse`, `/process`, `/faq`, `/contact` and reference price disclaimer in `tests/integration/test_public_website.py`

### Implementation for User Story 1

- [X] T011 [P] [US1] Create `src/templates/public/home.html` and `src/templates/public/about.html` extending `src/templates/public_base.html`
- [X] T012 [P] [US1] Create `src/templates/public/services.html` and `src/templates/public/service_detail.html` displaying reference pricing disclaimer (`FR-004`)
- [X] T013 [P] [US1] Create `src/templates/public/fleet.html`, `src/templates/public/warehouse.html`, `src/templates/public/process.html`, `src/templates/public/faq.html`, and `src/templates/public/contact.html`
- [X] T014 [US1] Implement public web endpoints (`/`, `/about`, `/services`, `/services/{slug}`, `/fleet`, `/warehouse`, `/process`, `/faq`, `/contact`) in `src/web/public.py` per `contracts/public-website-contract.yaml`
- [X] T015 [US1] Register `web_public_router` from `src/web/public.py` in `src/main.py`

**Checkpoint**: User Story 1 (MVP) works end-to-end and can be demonstrated independently

---

## Phase 4: User Story 2 - Điều hướng sang hành động liên hệ và gửi yêu cầu theo đúng dịch vụ (Priority: P1)

**Goal**: Khách bấm điện thoại/email hoặc nút "Gửi yêu cầu dịch vụ" từ trang dịch vụ được điều hướng sang `/requests/new?service=...` với loại dịch vụ chọn sẵn và thấy thông tin liên hệ chính xác.

**Independent Test**: Mở `/services/{slug}` của từng dịch vụ, kiểm tra link `tel:`/`mailto:` và điều hướng tới `/requests/new?service=FREIGHT|RENTAL|WAREHOUSE` xác nhận hiển thị đúng loại dịch vụ đã chọn sẵn.

### Tests for User Story 2 ⚠️

- [X] T016 [P] [US2] Add integration tests for `/requests/new?service=FREIGHT|RENTAL|WAREHOUSE` service pre-selection and `tel:`/`mailto:` links in `tests/integration/test_public_website.py`

### Implementation for User Story 2

- [X] T017 [P] [US2] Create `src/templates/public/request_placeholder.html` displaying pre-selected service label, PUB-02 upcoming notice, and direct hotline/email contact options
- [X] T018 [US2] Implement `get_service_request_entry()` in `src/services/public_content_service.py` and `GET /requests/new` endpoint in `src/web/public.py`
- [X] T019 [US2] Connect "Gửi yêu cầu dịch vụ" CTAs in `src/templates/public/home.html`, `src/templates/public/services.html`, `src/templates/public/service_detail.html`, and `src/templates/public/contact.html` to `/requests/new?service=...`

**Checkpoint**: User Story 2 verified independently alongside US1

---

## Phase 5: User Story 3 - Kiểm soát hiển thị nội dung theo trạng thái xuất bản và bảo vệ dữ liệu nội bộ (Priority: P1)

**Goal**: Chặn hoàn toàn nội dung `DRAFT` và `HIDDEN` khi truy cập trực tiếp đường dẫn (`404`), làm sạch HTML chống XSS (`NFR-12`), và đảm bảo không lộ dữ liệu vận hành nội bộ (`BR-18`, `ORG-COM-001`).

**Independent Test**: Gửi request tới slug của bản ghi `DRAFT` và `HIDDEN` (`/pages/{slug}`, `/services/{slug}`) → nhận `404`; kiểm tra HTML render đã loại bỏ thẻ `<script>`/`onerror`; kiểm tra `/fleet` và `/warehouse` không chứa dữ liệu bảng nội bộ.

### Tests for User Story 3 ⚠️

- [X] T020 [P] [US3] Write unit tests for `sanitize_html()` XSS filtering (`NFR-12`), `DRAFT`/`HIDDEN` exclusion (`FR-003`), and `PublicContentView` field isolation (`BR-18`) in `tests/unit/test_public_content_service.py`
- [X] T021 [P] [US3] Add integration tests verifying `404` on direct access to `DRAFT`/`HIDDEN` slugs (`/pages/{slug}`, `/services/{slug}`), XSS sanitization, and absence of operational `Truck`/`Driver`/`ResourceBooking` leaks in `tests/integration/test_public_website.py`

### Implementation for User Story 3

- [X] T022 [P] [US3] Create `src/templates/public/page.html` rendering sanitized `body_html` cleanly
- [X] T023 [US3] Implement `GET /pages/{slug}` and enforce `404` (`EntityNotFoundError`) for any non-`PUBLISHED` slug in `src/web/public.py` and `src/services/public_content_service.py`

**Checkpoint**: Publish-state gate, XSS protection, and `BR-18` data isolation verified

---

## Phase 6: User Story 4 - Tách biệt rõ ràng cổng công khai và cổng đăng nhập nội bộ (Priority: P2)

**Goal**: Cập nhật định tuyến gốc `/` từ `007-default-login-routing` sang Trang chủ công khai kèm lối vào **"Đăng nhập nội bộ"** (`/login`), đồng thời giữ nguyên 100% bảo vệ xác thực cho `/dashboard`, `/admin/*`, `/trips*`, `/schedule*`, banner phiên đang hoạt động trên `/login` và `Cache-Control: no-store`.

**Independent Test**: Chạy `tests/integration/test_rbac.py` và `tests/unit/test_auth.py`: `GET /` trả `200` Trang chủ công khai, `GET /dashboard` (chưa đăng nhập) trả `303 /login`, đăng nhập xong `/login` vẫn hiện banner phiên hoạt động, và `/dashboard` + `/logout` giữ `Cache-Control: no-store`.

### Tests for User Story 4 ⚠️

- [X] T024 [P] [US4] Update root `/` assertions (`GET /` returns `200` Public Home; `/dashboard`, `/admin/*` remain `303 /login`; `no-store` & `/login` banner preserved) in `tests/integration/test_rbac.py` and `tests/unit/test_auth.py`

### Implementation for User Story 4

- [X] T025 [US4] Remove `@router.get("/")` (`root_entry_view`) from `src/web/dashboard.py` while keeping `dashboard_view` (`/dashboard`) protected by `get_current_user`
- [X] T026 [US4] Update `setup_security_middleware` in `src/core/security.py` to remove `"/"` from forced `no-store` paths while preserving `no-cache, no-store` on `/dashboard`, `/logout`, `/admin/`, `/trips`, and `/schedule`
- [X] T027 [US4] Ensure `src/templates/public_base.html` displays **"Đăng nhập nội bộ"** (`/login`) for guests and **"Vào Bảng điều khiển"** (`/dashboard`) when `current_user` is authenticated

**Checkpoint**: Public portal (`/`) and internal portal (`/login`, `/dashboard`) cleanly separated without regression

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Responsive verification (`NFR-06`), logging hygiene, full regression test run, quickstart verification, and Graphify sync

- [X] T028 [P] Audit responsive layout at `390 px` mobile and `1366×768` desktop (`NFR-06`) and `0px` border-radius parity (`Principle VI`) in `src/templates/public_base.html` and `src/templates/public/*.html`
- [X] T029 [P] Verify centralized `get_logger` usage and zero `print()` statements in `src/web/public.py`, `src/services/public_content_service.py`, and `src/repositories/public_content_repo.py`
- [X] T030 Run full test suite (`pytest tests/ -v`) and verify 100% pass rate across all existing and new tests
- [X] T031 Execute end-to-end validation scenarios documented in `specs/008-public-website-info/quickstart.md`
- [X] T032 Run `graphify update .` after implementation to keep `graphify-out/` knowledge graph synchronized

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Starts immediately (`T001`, `T002`)
- **Foundational (Phase 2)**: Depends on Setup (`T003` → `T004` → `T006` → `T007` → `T008`; `T005` and `T009` run in parallel) — BLOCKS all user stories
- **User Story 1 (Phase 3 - MVP)**: Depends on Foundational (`T010` before `T014`–`T015`; templates `T011`–`T013` in parallel)
- **User Story 2 (Phase 4)**: Depends on Foundational & US1 router/templates (`T016` → `T017`–`T019`)
- **User Story 3 (Phase 5)**: Depends on Foundational (`T020`–`T021` before `T022`–`T023`; can run alongside US2)
- **User Story 4 (Phase 6)**: Depends on US1 (`GET /` in `src/web/public.py` registered before removing `root_entry_view` from `src/web/dashboard.py`)
- **Polish (Phase 7)**: Depends on completion of US1–US4

### Parallel Opportunities

- **Foundational**: `T005` (`schemas/public_content.py`) and `T009` (`public_base.html`) can run in parallel with `T003`–`T004`
- **US1**: `T010` (tests), `T011`, `T012`, `T013` (templates) touch independent files and can run in parallel
- **US2**: `T016` (tests) and `T017` (`request_placeholder.html`) can run in parallel
- **US3**: `T020` (unit tests), `T021` (integration tests), and `T022` (`page.html`) can run in parallel
- **Polish**: `T028` and `T029` can run in parallel before `T030`–`T032`

---

## Parallel Example: User Story 1

```bash
# Run US1 tests and templates in parallel before wiring router:
Task: "T010 [P] [US1] Integration tests in tests/integration/test_public_website.py"
Task: "T011 [P] [US1] Templates home.html & about.html in src/templates/public/"
Task: "T012 [P] [US1] Templates services.html & service_detail.html in src/templates/public/"
Task: "T013 [P] [US1] Templates fleet.html, warehouse.html, process.html, faq.html, contact.html"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational)
2. Complete Phase 3 (User Story 1) + Phase 6 routing switch (`T024`–`T026` if testing `/` immediately)
3. **STOP and VALIDATE**: Verify all public pages (`/`, `/about`, `/services`, `/fleet`, `/warehouse`, `/process`, `/faq`, `/contact`) load cleanly without login

### Incremental Delivery

1. Setup + Foundational → Core `PublicContent` storage, sanitizer, and public layout ready
2. Add **US1** → Public catalog & company information live (MVP)
3. Add **US2** → Service pre-selection CTA to `/requests/new?service=...` & contact links wired
4. Add **US3** → `DRAFT`/`HIDDEN` direct-access blocking (`404`), XSS tests, and `BR-18` checks verified
5. Add **US4** → Root `/` cleanly switched from `007` redirect to PUB-01 home while keeping `/dashboard` & `no-store` protections intact
6. Polish → Responsive check (`390 px` & `1366×768`), full `pytest`, `quickstart.md`, and `graphify update .`

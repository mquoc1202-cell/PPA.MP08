---

description: "Task list for Public Website Content Management (PUB-05)"
---

# Tasks: Public Website Content Management (PUB-05)

**Input**: Design documents from `specs/012-public-content-management/`
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/data-model.md), [cms-public-content-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/contracts/cms-public-content-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/quickstart.md)

**Tests**: Automated unit, contract, and integration test tasks are explicitly included per Constitution Principle IV (`TDD`), `NFR-01`, `NFR-12`, `BR-16`, `BR-17`, and `PUB-05` acceptance criteria.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) in priority order so each slice can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact file paths and `data-model.md` `Entity.field` citations are provided for every implementation task.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify baseline tests and enable `no-store` cache headers for CMS `/api/v1/admin` routes.

- [X] T001 Verify PUB-01..PUB-04 regression baseline passes (`pytest tests/integration/test_public_website.py tests/integration/test_public_progress_lookup.py -q`)
- [X] T002 [P] Update `setup_security_middleware` in `src/core/security.py` to apply `apply_no_cache_headers` (`Cache-Control: no-store`) on `/api/v1/admin` CMS endpoints (alongside `/admin/`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Add `ADM` role support, SQLite migration, `PublicContentAuditLog` model, Pydantic CMS schemas, and repository queries required by all user stories.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T003 Extend `UserRole` and `User` in `src/models/user.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/data-model.md) (`UserRole.ADM`, `User.role`) and add safe SQLite `users` table migration in `src/main.py` (`lifespan`) so existing DBs allow `'ADM'`
- [X] T004 [P] Create `PublicContentAuditLog` and `ContentAuditAction` in `src/models/public_content_audit.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/data-model.md) (`PublicContentAuditLog.id`, `PublicContentAuditLog.public_content_id`, `PublicContentAuditLog.action`, `PublicContentAuditLog.previous_status`, `PublicContentAuditLog.new_status`, `PublicContentAuditLog.actor_user_id`, `PublicContentAuditLog.actor_username`, `PublicContentAuditLog.change_summary`, `PublicContentAuditLog.created_at`) and export in `src/models/__init__.py`
- [X] T005 [P] Create Pydantic v2 CMS input/output schemas in `src/schemas/cms_content.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/data-model.md) (`CmsContentCreateRequest.slug`, `CmsContentCreateRequest.page_type`, `CmsContentCreateRequest.service_code`, `CmsContentCreateRequest.title`, `CmsContentCreateRequest.summary`, `CmsContentCreateRequest.body_html`, `CmsContentCreateRequest.reference_price_note`, `CmsContentCreateRequest.metadata_json`, `CmsContentCreateRequest.status`, `CmsContentCreateRequest.sort_order`, `CmsContentUpdateRequest`, `CmsContentStatusRequest.status`, `CmsContentStatusRequest.reason`, `CmsContentAuditItem`, `CmsContentSummary`, `CmsContentDetail`, `CmsContentPreview`)
- [X] T006 [P] Extend `PublicContentRepository` in `src/repositories/public_content_repo.py` (`list_for_cms` with filters/pagination, `get_by_id`, `get_by_slug_any_status`, `count_published_by_type_excluding`, `save_content`) and create `PublicContentAuditRepository` in `src/repositories/public_content_audit_repo.py` (`append_log`, `list_by_content_id`)
- [X] T007 [P] Update `src/core/seed.py` (`seed_initial_data`) to seed `adm_user` and `adm` (`UserRole.ADM.value`) and update `tests/conftest.py` (`seed_test_users`) to seed `adm_test` (`UserRole.ADM.value`)
- [X] T008 Update `src/web/auth.py` (`login_submit`) so `ADM` users without an explicit `?next=` redirect to `/admin/public-contents` while `DSP`/`SAL`/`MGR` preserve `/dashboard` routing

**Checkpoint**: Foundation ready — `ADM` role, `PublicContentAuditLog`, CMS DTOs, and repository methods are ready.

---

## Phase 3: User Story 1 - Quản trị viên (`ADM`) tạo, chỉnh sửa và quản lý trạng thái xuất bản nội dung công khai (Priority: P1) 🎯 MVP

**Goal**: Enable `ADM` to list, filter, search, paginate, create, edit, publish (`PUBLISHED`), draft (`DRAFT`), and hide (`HIDDEN`) website pages while preserving all existing `ServiceRequest` records (`BR-16`).

**Independent Test**: Login as `adm_test`; create a `DRAFT` page, edit it, publish (`PUBLISHED`) -> visible to guests (`200`), then hide (`HIDDEN`) -> guest sees `404` while existing `ServiceRequest` records for that service stay completely intact.

### Implementation for User Story 1

- [X] T009 [US1] Implement `CmsContentService` core CRUD & lifecycle methods (`list_contents`, `get_content_detail`, `create_content`, `update_content`, `change_status`, slug uniqueness, structured contact metadata merge) in `src/services/cms_content_service.py`
- [X] T010 [P] [US1] Create `ADM` REST router in `src/api/v1/admin_public_contents.py` (`GET/POST /api/v1/admin/public-contents`, `GET/PUT /api/v1/admin/public-contents/{id}`, `PATCH /api/v1/admin/public-contents/{id}/status`) per [cms-public-content-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/contracts/cms-public-content-contract.yaml) and register in `src/api/v1/api_router.py`
- [X] T011 [P] [US1] Create `src/templates/admin/public_contents/list.html`, `src/templates/admin/public_contents/form.html`, and `src/templates/admin/public_contents/detail.html` inheriting `src/templates/base.html` (`0px` BMW Design DNA, filter/search/pagination `NFR-06`, status badges, `HIDDEN` confirm modal, empty state `bi-inbox`, form input preservation on `400`)
- [X] T012 [US1] Create SSR CMS router `src/web/admin_public_contents.py` (`GET /admin/public-contents`, `GET/POST /admin/public-contents/create`, `GET /admin/public-contents/{id}`, `POST /admin/public-contents/{id}/edit`, `POST /admin/public-contents/{id}/status`), mount in `src/main.py` and `tests/conftest.py`, and add `ADM`-only nav tab + badge styling in `src/templates/base.html`

### Tests for User Story 1

- [X] T013 [P] [US1] Add unit & integration tests in `tests/unit/test_cms_content_service.py` and `tests/integration/test_admin_cms_workflow.py` verifying create/edit/`DRAFT`/`PUBLISHED`/`HIDDEN` transitions, slug conflict rejection, immediate guest visibility changes, and zero impact on existing `ServiceRequest` records (`BR-16`)

**Checkpoint**: User Story 1 delivers complete CMS CRUD and publishing lifecycle without breaking existing `ServiceRequest` data.

---

## Phase 4: User Story 2 - Bảo vệ tính liên tục phục vụ website & Ngăn ẩn toàn bộ dịch vụ hoặc xóa liên hệ cuối cùng (Priority: P1)

**Goal**: Block any `ADM` action that would hide/unpublish the final remaining `PUBLISHED` `SERVICE` page (`FR-006`) or hide/clear all contact channels (`hotline` and `email`) on the final `PUBLISHED` `CONTACT` page (`FR-007`).

**Independent Test**: With only 1 `PUBLISHED` `SERVICE` (or 1 `PUBLISHED` `CONTACT`) remaining, attempt to set status `HIDDEN`/`DRAFT` or remove both hotline and email; verify HTTP `400` / `BusinessRuleViolationError` and confirm website stays `PUBLISHED`.

### Implementation for User Story 2

- [X] T014 [US2] Implement `_ensure_service_and_contact_availability` in `src/services/cms_content_service.py` enforcing: at least 1 `SERVICE` record must remain `PUBLISHED`, at least 1 `CONTACT` record must remain `PUBLISHED`, and any `PUBLISHED` `CONTACT` record must retain at least one valid active channel (`hotline` or `email`)
- [X] T015 [US2] Surface clear field/business error alerts in `src/web/admin_public_contents.py` and `src/api/v1/admin_public_contents.py` with HTTP `400` while preserving user-entered form inputs on SSR validation failure

### Tests for User Story 2

- [X] T016 [P] [US2] Add unit, contract, and integration tests in `tests/unit/test_cms_content_service.py`, `tests/contract/test_admin_cms_api.py`, and `tests/integration/test_admin_cms_workflow.py` covering last-service protection, last-contact protection, empty contact channel rejection, and normal hiding when `>= 2` services remain `PUBLISHED`

**Checkpoint**: Public website service & contact continuity guardrails verified end-to-end.

---

## Phase 5: User Story 3 - Làm sạch nội dung chống mã độc (`NFR-12`), Xem trước (Preview) & Kiểm soát quyền `ADM` (`NFR-01`) (Priority: P1)

**Goal**: Sanitize CMS HTML & plain text inputs against XSS (`NFR-12`), provide `ADM`-only `Preview` for `DRAFT`/`HIDDEN`/`PUBLISHED` pages, and strictly enforce `ADM`-only backend RBAC across web & API (`NFR-01`) while verifying `ADM` cannot mutate operational `DSP`/`SAL` routes.

**Independent Test**: Inject `<script>` / `onerror=` into CMS content -> stripped in DB and Preview; `ADM` previews `DRAFT` page while guests get `404`; `DSP`, `SAL`, `MGR`, and anonymous requests receive `403`/`401`/`303` on CMS API & web; `ADM` gets `403` on truck/trip/SAL token actions.

### Implementation for User Story 3

- [X] T017 [US3] Enforce allowlist XSS sanitization (`PublicContentService.sanitize_html`) and dangerous script rejection on plain-text/metadata fields inside `src/services/cms_content_service.py` and `src/schemas/cms_content.py` (`NFR-12`)
- [X] T018 [P] [US3] Create `src/templates/public/content_preview.html` inheriting `src/templates/public_base.html` showing sanitized `PublicContentView` (`TITLE`, `BODY_HTML`, `PRICE_DISCLAIMER_TEXT`, service/contact preview) with an internal `ADM` preview warning banner
- [X] T019 [US3] Implement `preview_content` (`GET /admin/public-contents/{id}/preview` in `src/web/admin_public_contents.py` and `GET /api/v1/admin/public-contents/{id}/preview` in `src/api/v1/admin_public_contents.py`) gated strictly by `require_role([UserRole.ADM.value])` (`NFR-01`)

### Tests for User Story 3

- [X] T020 [P] [US3] Add RBAC & XSS contract/integration tests in `tests/contract/test_admin_cms_api.py` and `tests/integration/test_admin_cms_workflow.py` verifying: `401`/`303` unauthenticated, `403` for `DSP`/`SAL`/`MGR` on all CMS endpoints & preview, `403` for `ADM` on `DSP`/`SAL` operational routes, `NFR-12` XSS stripping in saved content & preview, and `404` for guests accessing `DRAFT` directly

**Checkpoint**: Security isolation (`NFR-01`), XSS sanitization (`NFR-12`), and `ADM` preview mode verified.

---

## Phase 6: User Story 4 - Lịch sử cập nhật không thể giả mạo (`BR-17`) & Khởi tạo nội dung chuẩn (`GUIDE-PUB-001`, `FAQ-PUB-001`) (Priority: P2)

**Goal**: Record immutable `PublicContentAuditLog` entries on every CMS create/update/status transition (`BR-17`), display audit trail inside CMS `ADM` detail view in `Asia/Ho_Chi_Minh` without leaking `actor_username`/`updated_by` to public routes (`BR-18`), and ensure seed data matches `GUIDE-PUB-001` & `FAQ-PUB-001`.

**Independent Test**: Perform create (`DRAFT`) -> edit -> `PUBLISHED` -> `HIDDEN` transitions as `adm_test`; inspect `detail.html` and `GET /api/v1/admin/public-contents/{id}` to verify full audit history (`actor_username`, `action`, `previous_status -> new_status`, `Asia/Ho_Chi_Minh`) and assert guest pages/JSON expose zero internal audit fields (`BR-18`).

### Implementation for User Story 4

- [X] T021 [US4] Record atomic `PublicContentAuditLog` entries (`CREATED`, `UPDATED`, `PUBLISHED`, `HIDDEN`, `SET_DRAFT`) in `src/services/cms_content_service.py` with actor username, `Asia/Ho_Chi_Minh` formatted detail timestamps, previous/new status, and change summary (`BR-17`)
- [X] T022 [P] [US4] Render `BR-17` audit history timeline table inside `src/templates/admin/public_contents/detail.html` with standard Bootstrap 5 badges and `thead.table-light` empty state
- [X] T023 [P] [US4] Ensure `src/core/seed.py` (`seed_public_contents`) covers 3 `GUIDE-PUB-001` services, `FAQ-PUB-001` entries, active `CONTACT`, and `DRAFT`/`HIDDEN` test records cleanly

### Tests for User Story 4

- [X] T024 [P] [US4] Add unit & integration tests in `tests/unit/test_cms_content_service.py` and `tests/integration/test_admin_cms_workflow.py` verifying immutable `BR-17` audit log entries across transitions, CMS detail audit table rendering, `BR-18` absence of `updated_by`/`actor_username` in guest responses, and FAQ content edits not relaxing policy rules

**Checkpoint**: All 4 user stories, `BR-17` audit trail, and `BR-18` isolation complete.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Verify OpenAPI docs, zero `print()` calls, full regression tests, and knowledge graph sync.

- [X] T025 Check OpenAPI `/openapi.json` includes `/api/v1/admin/public-contents*` schemas and verify zero `print()` calls exist across all PUB-05 `src/` files
- [X] T026 Check `Cache-Control: no-store` headers on `/admin/public-contents` and `/api/v1/admin/public-contents` responses (`NFR-06`, security gate)
- [X] T027 Run full test suite (`pytest tests/ -q`) and validate all scenarios in [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/012-public-content-management/quickstart.md)
- [X] T028 Run `graphify update .` to synchronize `graphify-out/` knowledge graph after completing PUB-05

---

## Dependencies & Execution Order

- **Phase 1 (Setup)** → **Phase 2 (Foundational)** (BLOCKING) → **US1 (Phase 3 - MVP)** → **US2 (Phase 4)** & **US3 (Phase 5)** & **US4 (Phase 6)** → **Phase 7 (Polish)**.
- Tasks marked `[P]` operate on separate files and can run concurrently once Foundational (`T003`–`T008`) completes.

---

description: "Task list for Customer Profile Management (SAL-01)"
---

# Tasks: Customer Profile Management (SAL-01)

**Input**: Design documents from `specs/013-customer-profile-management/`
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/data-model.md), [customer-management-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/contracts/customer-management-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/quickstart.md)

**Tests**: Automated unit, contract, and integration test tasks are included per Constitution Principle IV (`TDD`), `BR-01`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-06`, and `NFR-12`.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) in priority order so each slice can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact file paths and canonical `data-model.md` `Entity.field` citations are specified for every implementation task.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm baseline tests pass and verify `/sales*` & `/api/v1/sales*` `no-store` cache middleware.

- [X] T001 Verify existing PUB-01..PUB-05 regression baseline passes (`pytest tests/integration/test_public_confirmation_token.py tests/integration/test_admin_cms_workflow.py -q`)
- [X] T002 [P] Verify `src/core/security.py` `setup_security_middleware` enforces `apply_no_cache_headers` (`Cache-Control: no-store`) on `/sales*` and `/api/v1/sales*` routes and add `ConcurrencyConflictError` helper if missing in `src/core/exceptions.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core database entities (`Customer`, `CustomerAuditLog`, `OrderCustomerSnapshot`), `ServiceRequest.customer_id` link, SQLite migration, Pydantic schemas, and Repository layer.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T003 Create `Customer`, `CustomerType`, and `CustomerStatus` in `src/models/customer.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/data-model.md) (`Customer.id`, `Customer.customer_code`, `Customer.customer_type`, `Customer.name`, `Customer.contact_name`, `Customer.phone_raw`, `Customer.phone_normalized`, `Customer.email`, `Customer.address`, `Customer.notes`, `Customer.status`, `Customer.version`, `Customer.created_by_user_id`, `Customer.updated_by_username`, `Customer.created_at`, `Customer.updated_at`)
- [X] T004 [P] Create `CustomerAuditLog` and `CustomerAuditAction` in `src/models/customer_audit.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/data-model.md) (`CustomerAuditLog.id`, `CustomerAuditLog.customer_id`, `CustomerAuditLog.action`, `CustomerAuditLog.previous_status`, `CustomerAuditLog.new_status`, `CustomerAuditLog.actor_user_id`, `CustomerAuditLog.actor_username`, `CustomerAuditLog.reason`, `CustomerAuditLog.change_summary`, `CustomerAuditLog.created_at`)
- [X] T005 [P] Create `OrderCustomerSnapshot` in `src/models/order_snapshot.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/data-model.md) (`OrderCustomerSnapshot.id`, `OrderCustomerSnapshot.customer_id`, `OrderCustomerSnapshot.service_request_id`, `OrderCustomerSnapshot.order_code`, `OrderCustomerSnapshot.service_type`, `OrderCustomerSnapshot.order_status`, `OrderCustomerSnapshot.snapshot_customer_code`, `OrderCustomerSnapshot.snapshot_customer_type`, `OrderCustomerSnapshot.snapshot_customer_name`, `OrderCustomerSnapshot.snapshot_contact_name`, `OrderCustomerSnapshot.snapshot_phone`, `OrderCustomerSnapshot.snapshot_email`, `OrderCustomerSnapshot.snapshot_address`, `OrderCustomerSnapshot.created_at`) and extend `ServiceRequest` in `src/models/service_request.py` citing `data-model.md` (`ServiceRequest.customer_id`)
- [X] T006 Export `Customer`, `CustomerType`, `CustomerStatus`, `CustomerAuditLog`, `CustomerAuditAction`, and `OrderCustomerSnapshot` in `src/models/__init__.py` and add safe SQLite `ALTER TABLE service_requests ADD COLUMN customer_id` migration in `src/main.py` (`lifespan`)
- [X] T007 [P] Create Pydantic v2 customer schemas in `src/schemas/customer.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/data-model.md) (`CustomerCreateRequest.customer_type`, `.name`, `.contact_name`, `.phone`, `.email`, `.address`, `.notes`, `.confirm_separate_creation`, `.separate_creation_reason`, `CustomerUpdateRequest.version`, `CustomerStatusRequest.status`, `CustomerStatusRequest.reason`, `DuplicateCustomerCandidate`, `CustomerRelatedRequestItem`, `CustomerRelatedOrderItem`, `CustomerAuditItem`, `CustomerSummary`, `CustomerDetail`)
- [X] T008 [P] Create `CustomerRepository` in `src/repositories/customer_repo.py` (`filter_paginated`, `find_potential_duplicates`, `get_detail_relations`, `update_with_version_lock`, `create_order_snapshot`) and `CustomerAuditRepository` in `src/repositories/customer_audit_repo.py` (`create_entry`, `list_by_customer_id`)

**Checkpoint**: Foundation ready — `Customer`, `CustomerAuditLog`, `OrderCustomerSnapshot`, schemas, and repositories are ready.

---

## Phase 3: User Story 1 - Nhân viên Kinh doanh (`SAL`) tạo, tìm kiếm và cập nhật hồ sơ khách hàng nhất quán (Priority: P1) 🎯 MVP

**Goal**: Enable `SAL` to create customers with auto-generated immutable `CUS-...` codes (`BR-01`), search/filter/paginate (`NFR-06`), edit with validation/input preservation and `NFR-12` XSS sanitization, and prevent silent overwrites using optimistic `version` locking.

**Independent Test**: As `sal_test`, create customer (`CUS-...`), filter/search by code/name/phone, attempt stale-version edit -> `409 CONCURRENCY_CONFLICT`, and verify valid `400` form preserves user inputs.

### Implementation for User Story 1

- [X] T009 [US1] Implement `CustomerService` core validation (`normalize_phone`, `NFR-12` script sanitization, immutable `CUS-...` generation per `BR-01`), paginated listing, create, and optimistic version update (`409 ConcurrencyConflictError`) in `src/services/customer_service.py`
- [X] T010 [P] [US1] Create `SAL` REST endpoints (`GET /api/v1/sales/customers`, `POST /api/v1/sales/customers`, `GET /api/v1/sales/customers/{customer_id}`, `PUT /api/v1/sales/customers/{customer_id}`) in `src/api/v1/sales_customers.py` per [customer-management-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/contracts/customer-management-contract.yaml) and register in `src/api/v1/api_router.py`
- [X] T011 [P] [US1] Create customer UI templates `src/templates/sales/customers/list.html`, `src/templates/sales/customers/form.html`, and `src/templates/sales/customers/detail.html` inheriting `src/templates/base.html` (`0px` BMW Design DNA, `thead.table-light`, empty state `bi-inbox`, form input preservation on `400`/`409`, version hidden input)
- [X] T012 [US1] Create SSR router `src/web/sales_customers.py` (`GET /sales/customers`, `GET/POST /sales/customers/create`, `GET /sales/customers/{customer_id}`, `POST /sales/customers/{customer_id}/edit`), mount in `src/main.py` and `tests/conftest.py`, and add `"Khách Hàng"` nav link for `SAL` & `MGR` in `src/templates/base.html`

### Tests for User Story 1

- [X] T013 [P] [US1] Add unit & contract tests in `tests/unit/test_customer_service.py` and `tests/contract/test_sales_customer_api.py` covering `CUS-...` generation (`BR-01`), phone normalization, `NFR-12` script rejection, search/filter/pagination, and optimistic `version` `409` conflict guard

**Checkpoint**: User Story 1 delivers core `SAL` customer creation, search/filter, and concurrent-edit safety.

---

## Phase 4: User Story 2 - Cảnh báo trùng điện thoại/email và Chặn tự động gộp khách hàng (Priority: P1)

**Goal**: Detect matching normalized phone numbers (including equivalent `0xxx` vs `+84xxx` formats) or non-empty emails (case-insensitive) on create and update, block silent auto-merging, return structured duplicate candidate warnings (`409 DUPLICATE_CUSTOMER_DETECTED`), and require an explicit reason to create/keep a separate profile (`BR-17`).

**Independent Test**: Seed customer A with `0912345678` and `a@company.vn`; attempt create/update with `+84 912-345-678` or `A@COMPANY.VN` without override -> returns `409` listing customer A with zero merge/creation; retry with `confirm_separate_creation=True` missing reason -> `400`; retry with valid reason -> creates independent customer B and logs `CREATED_SEPARATE_OVERRIDE`.

### Implementation for User Story 2

- [X] T014 [US2] Implement `phone_match_candidates` (`0xxx` <-> `+84xxx`) and `_check_duplicates_and_require_reason` (`DuplicateCustomerDetectedError` `409`) inside `src/services/customer_service.py` and `CustomerRepository.find_potential_duplicates` in `src/repositories/customer_repo.py`
- [X] T015 [US2] Handle `409 DUPLICATE_CUSTOMER_DETECTED` cleanly in `src/api/v1/sales_customers.py` and render duplicate warning table + "Chọn hồ sơ sẵn có" links + confirmation override checkbox & required reason field (preserving all inputs) in `src/web/sales_customers.py`, `src/templates/sales/customers/form.html`, and `src/templates/sales/customers/detail.html`

### Tests for User Story 2

- [X] T016 [P] [US2] Add duplicate phone (`0` vs `+84`) & case-insensitive email anti-merge tests (create + update, missing reason rejection, valid separate override + `BR-17` audit) in `tests/unit/test_customer_service.py`, `tests/contract/test_sales_customer_api.py`, and `tests/integration/test_sales_customer_management.py`

**Checkpoint**: Anti-auto-merge duplicate guard verified across service, API, and SSR forms.

---

## Phase 5: User Story 3 - Ngừng hoạt động hồ sơ không xóa lịch sử, Chặn tạo đơn mới và Bảo toàn Snapshot đơn đã chốt (Priority: P1)

**Goal**: Support `ACTIVE` <-> `INACTIVE` transitions with mandatory `BR-17` reasons (zero hard delete per `BR-16`), keep all historical `ServiceRequest`/`OrderCustomerSnapshot` data intact, block creating new orders/snapshots for `INACTIVE` customers (`FR-006`), and ensure editing `Customer` never silently alters frozen `OrderCustomerSnapshot` or original `WEBSITE` `ServiceRequest` values.

**Independent Test**: Link a `ServiceRequest` and `OrderCustomerSnapshot` to customer A; update A's name/phone/address and verify frozen snapshot & `WEBSITE` request retain original values; deactivate A (`INACTIVE`) with reason -> old history remains intact while creating a new order/snapshot for A raises `BusinessRuleViolationError`.

### Implementation for User Story 3

- [X] T017 [US3] Implement `change_status` (`ACTIVE`/`INACTIVE` with mandatory reason `BR-17`), `assert_customer_active_for_order`, and `create_order_snapshot_for_active_customer` (enforcing `BR-16` & immutable snapshot) in `src/services/customer_service.py`
- [X] T018 [P] [US3] Add `PATCH /api/v1/sales/customers/{customer_id}/status` in `src/api/v1/sales_customers.py`, `POST /sales/customers/{customer_id}/status` in `src/web/sales_customers.py`, and status modal/form controls in `src/templates/sales/customers/detail.html`

### Tests for User Story 3

- [X] T019 [P] [US3] Add unit, contract, and integration tests in `tests/unit/test_customer_service.py`, `tests/contract/test_sales_customer_api.py`, and `tests/integration/test_sales_customer_management.py` verifying: `INACTIVE` preserves requests/orders (`BR-16`), blocks new orders (`FR-006`), customer edit does not mutate `OrderCustomerSnapshot` or `WEBSITE` `ServiceRequest` fields, and mandatory reason checks

**Checkpoint**: `INACTIVE` protection, history preservation (`BR-16`), and snapshot immutability verified.

---

## Phase 6: User Story 4 - Xem chi tiết liên kết Yêu cầu/Đơn, Nhật ký thay đổi (`BR-17`) và Kiểm soát quyền nghiêm ngặt (`NFR-01`, `BR-18`) (Priority: P2)

**Goal**: Display linked `ServiceRequest` & `OrderCustomerSnapshot` history plus immutable `CustomerAuditLog` (`Asia/Ho_Chi_Minh`) on customer detail, enforce `NFR-01` RBAC (`SAL` read+write, `MGR` read-only, `DSP`/`ADM`/`GST` blocked), verify `BR-18` keeps internal customer data out of `PUB-04`, and seed demo customers.

**Independent Test**: `sal_test` views linked requests/orders & `BR-17` audit trail and mutates cleanly; `mgr_test` receives `200` on read routes (with write controls hidden in UI) and `403` on write routes; `dsp_test`/`adm_test` get `403` on both read and write; `PUB-04` lookup returns zero internal customer fields.

### Implementation for User Story 4

- [X] T020 [US4] Record atomic `CustomerAuditLog` (`BR-17`) on all create/override/update/status actions in `src/services/customer_service.py` and return `related_requests`, `related_orders`, and `audit_logs` (`Asia/Ho_Chi_Minh`) in `get_customer_detail`
- [X] T021 [P] [US4] Enforce exact backend RBAC (`[SAL, MGR]` on GET read routes; `[SAL]` only on create/edit/status mutation routes per `NFR-01`) in `src/api/v1/sales_customers.py` and `src/web/sales_customers.py`, and render read-only `MGR` view + related requests/orders + `BR-17` audit table in `src/templates/sales/customers/detail.html`
- [X] T022 [P] [US4] Add idempotent demo customer seed `seed_demo_customers(db)` in `src/core/seed.py` (invoked from `seed_initial_data`) creating `CUS-DEMO-001` (`ACTIVE`) and `CUS-DEMO-002` (`INACTIVE`)

### Tests for User Story 4

- [X] T023 [P] [US4] Add RBAC, related requests/orders lookup, `BR-17` audit log, and `BR-18` public lookup isolation tests in `tests/contract/test_sales_customer_api.py` and `tests/integration/test_sales_customer_management.py` verifying `SAL` vs `MGR` read-only vs `DSP`/`ADM`/`401` and `PUB-04` isolation

**Checkpoint**: All 4 user stories, RBAC boundaries, and audit history complete.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final OpenAPI check, zero `print()` verification, full regression suite, and knowledge graph sync.

- [X] T024 Check `/openapi.json` includes `/api/v1/sales/customers*` schemas and verify zero `print()` calls exist across all SAL-01 `src/` files
- [X] T025 Check `Cache-Control: no-store` headers on `/sales/customers` and `/api/v1/sales/customers` responses
- [X] T026 Run full test suite (`pytest tests/ -q`) and validate all scenarios in [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/013-customer-profile-management/quickstart.md)
- [X] T027 Run `graphify update .` to synchronize `graphify-out/` knowledge graph after completing SAL-01

---

## Dependencies & Execution Order

- **Setup (Phase 1)** → **Foundational (Phase 2)** (BLOCKING) → **US1 (Phase 3 - MVP)** → **US2 (Phase 4)** & **US3 (Phase 5)** & **US4 (Phase 6)** → **Polish (Phase 7)**.
- Parallel tasks (`[P]`) operate on distinct model, schema, repository, template, seed, and test files.

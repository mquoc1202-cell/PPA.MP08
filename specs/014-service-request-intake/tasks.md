---

description: "Task list for Sales Service Request Intake & Clarification (SAL-02)"
---

# Tasks: Sales Service Request Intake & Clarification (SAL-02)

**Input**: Design documents from `specs/014-service-request-intake/`
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/data-model.md), [sales-intake-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/contracts/sales-intake-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/quickstart.md)

**Tests**: Automated unit, contract, and integration test tasks are included per Constitution Principle IV (`TDD`), SRS Mục 4.1, `BR-01`, `BR-02`, `BR-10`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-03`, `NFR-08`, and `NFR-12`.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) in priority order so each slice can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Exact repository file paths and canonical `data-model.md` `Entity.field` citations are provided for every implementation task.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verify baseline tests pass before adding SAL-02 request intake & clarification capabilities.

- [X] T001 Verify SAL-01 and PUB-02/03/04 baseline tests pass (`pytest tests/unit/test_customer_service.py tests/integration/test_sales_customer_management.py tests/integration/test_public_confirmation_token.py -q`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Schema extensions (`ServiceRequest`, `LookupTokenAuditLog`), new immutable tables (`ServiceRequestClarification`, `ServiceRequestAuditLog`), SQLite migrations, Pydantic DTOs, and Repository methods.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T002 Extend `ServiceRequest` in `src/models/service_request.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/data-model.md) (`ServiceRequest.assigned_user_id`, `ServiceRequest.linked_from_request_id`, `ServiceRequest.closed_reason`, `ServiceRequest.version`) and extend `LookupTokenAuditLog` in `src/models/lookup_token.py` citing `data-model.md` (`LookupTokenAuditLog.verification_method`)
- [X] T003 [P] Create `ServiceRequestClarification` and `ClarificationChannel` in `src/models/service_request_clarification.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/data-model.md) (`ServiceRequestClarification.id`, `.service_request_id`, `.contact_channel`, `.summary`, `.supplemental_details_json`, `.actor_user_id`, `.actor_username`, `.created_at`)
- [X] T004 [P] Create `ServiceRequestAuditLog` and `ServiceRequestAuditAction` in `src/models/service_request_audit.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/data-model.md) (`ServiceRequestAuditLog.id`, `.service_request_id`, `.action`, `.previous_status`, `.new_status`, `.actor_user_id`, `.actor_username`, `.reason`, `.change_summary`, `.created_at`)
- [X] T005 Export new SAL-02 models in `src/models/__init__.py` and add safe SQLite `ALTER TABLE` column migrations in `src/main.py` (`lifespan`) for `service_requests.{assigned_user_id, linked_from_request_id, closed_reason, version}` and `lookup_token_audit_logs.verification_method`
- [X] T006 [P] Create Pydantic v2 intake & clarification schemas in `src/schemas/sales_request.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/data-model.md) (`InternalServiceRequestCreate`, `AttachCustomerRequest.customer_id`, `.version`, `AddClarificationRequest.contact_channel`, `.summary`, `.supplemental_details`, `.version`, `TransitionRequestStatusPayload.target_status`, `.reason`, `.version`, `VerifiedTokenReissueRequest.verification_method`, `.reason`, `SalesRequestInboxItem`, `SalesRequestDetail`) and add optional `verification_method` to `src/schemas/lookup_token.py`
- [X] T007 [P] Extend `ServiceRequestRepository` in `src/repositories/service_request_repo.py` (`list_inbox_paginated`, `get_detail_by_code`, `update_with_version_lock`), create `ServiceRequestAuditRepository` in `src/repositories/service_request_audit_repo.py`, and update `LookupTokenRepository` / `LookupTokenService` in `src/repositories/lookup_token_repo.py` & `src/services/lookup_token_service.py` to persist `verification_method`

**Checkpoint**: Foundation ready — SAL-02 models, migrations, schemas, and repositories are ready.

---

## Phase 3: User Story 1 - Hộp yêu cầu tập trung & Tiếp nhận yêu cầu nội bộ (`INTERNAL`) đồng nhất với website (`WEBSITE`) (Priority: P1) 🎯 MVP

**Goal**: Provide a unified `WEBSITE` & `INTERNAL` request inbox with multi-filter, search, and pagination (`NFR-06`), plus `SAL` creation of `INTERNAL` requests covering `FREIGHT`, `RENTAL`, and `WAREHOUSE` (`BR-02`, `BR-10`, `NFR-12`) with optional `ACTIVE` customer attachment and initial 192-bit lookup token issuance.

**Independent Test**: As `sal_test`, view both `WEBSITE` and newly created `INTERNAL` requests in `/sales/requests` filtered by source/service/status/search; verify creating an `INTERNAL` request across all 3 service types validates required fields, preserves SSR inputs on `400`, and saves `source=INTERNAL`, `status=NEW`.

### Implementation for User Story 1

- [X] T008 [US1] Implement `list_inbox` and `create_internal_request` in `src/services/sales_intake_service.py` reusing `ServiceRequestService._validate_and_prepare` (`BR-02`, `BR-10`, `NFR-12`), verifying optional `customer_id` is `ACTIVE` (`SAL-01`), issuing optional 192-bit token (`NFR-03`), and recording `CREATED_INTERNAL` audit (`BR-17`)
- [X] T009 [P] [US1] Create `GET /api/v1/sales/intake/requests`, `POST /api/v1/sales/intake/requests`, and `GET /api/v1/sales/intake/requests/{request_code}` endpoints in `src/api/v1/sales_intake.py` per [sales-intake-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/contracts/sales-intake-contract.yaml) and register in `src/api/v1/api_router.py`
- [X] T010 [P] [US1] Create `src/templates/sales/requests/inbox.html`, `src/templates/sales/requests/create.html`, and `src/templates/sales/requests/detail.html` inheriting `src/templates/base.html` (`0px` BMW Design DNA, `thead.table-light`, empty state `bi-inbox`, 3-service dynamic form sections preserving inputs on `400`)
- [X] T011 [US1] Create SSR router `src/web/sales_requests_intake.py` (`GET /sales/requests`, `GET/POST /sales/requests/create`, `GET /sales/requests/{request_code}`), mount cleanly AFTER `web_sales_tokens_router` in `src/main.py` and `tests/conftest.py`, and add `"Hộp Yêu Cầu"` nav link for `SAL` & `MGR` in `src/templates/base.html`

### Tests for User Story 1

- [X] T012 [P] [US1] Add unit, contract, and integration tests in `tests/unit/test_sales_intake_service.py`, `tests/contract/test_sales_intake_api.py`, and `tests/integration/test_sales_intake_workflow.py` covering unified inbox filters/search/pagination and `INTERNAL` 3-service creation (`FREIGHT`, `RENTAL`, `WAREHOUSE`) with input preservation

**Checkpoint**: User Story 1 delivers unified request inbox and `INTERNAL` intake for all 3 services.

---

## Phase 4: User Story 2 - Bảo toàn dữ liệu khách gửi ban đầu & Lưu thông tin làm rõ bổ sung trước khi báo giá (Priority: P1)

**Goal**: Preserve immutable `WEBSITE` customer-submitted data while storing supplemental `TPL-SAL-002` clarifications in `ServiceRequestClarification`, attaching `ACTIVE` `Customer` profiles (`SAL-01`), and blocking `INACTIVE` customer attachment or premature transition to `QUOTING` when customer/details are incomplete.

**Independent Test**: On a `WEBSITE` request, attempt `CLARIFYING -> QUOTING` before attaching `ACTIVE` customer -> `400`; attempt attaching `INACTIVE` customer -> `400`; attach `ACTIVE` customer and add clarification updating service details -> original `WEBSITE` fields remain untouched while `QUOTING` succeeds.

### Implementation for User Story 2

- [X] T013 [US2] Implement `attach_customer` (enforcing `CustomerService.assert_customer_active_for_order` & optimistic `version` check) and `add_clarification` (sanitizing `NFR-12`, writing `ServiceRequestClarification` without touching raw `ServiceRequest.customer_name`/`contact_name`/`phone_*`/`service_details_json`, validating merged supplemental constraints) in `src/services/sales_intake_service.py`
- [X] T014 [P] [US2] Wire `POST /api/v1/sales/intake/requests/{request_code}/customer` & `/clarifications` in `src/api/v1/sales_intake.py` and SSR `POST /sales/requests/{request_code}/customer` & `/clarifications` in `src/web/sales_requests_intake.py` + `detail.html`

### Tests for User Story 2

- [X] T015 [P] [US2] Add unit, contract, and integration tests verifying original `WEBSITE` fields remain 100% unchanged after clarifications, `INACTIVE` customer rejection (`400`), `QUOTING` completeness gate (`400`), and concurrent `version` conflict (`409`)

**Checkpoint**: `WEBSITE` origin preservation, `Customer` matching, and `TPL-SAL-002` clarification workflow verified.

---

## Phase 5: User Story 3 - Kiểm soát vòng đời trạng thái yêu cầu (`Mục 4.1 SRS`) & Đóng hồ sơ có lý do (Priority: P1)

**Goal**: Strictly enforce SRS Section 4.1 state machine (`NEW -> CLARIFYING <-> QUOTING -> CONFIRMED` and `CLOSED_LOST` with mandatory reason, blocking skipping/downgrading `CONFIRMED` and preserving closed records per `BR-16`).

**Independent Test**: Reject `NEW -> QUOTING`, `NEW -> CONFIRMED`, `CLOSED_LOST` without reason, and downgrading `CONFIRMED`; permit `NEW -> CLARIFYING -> QUOTING -> CLARIFYING` and `CLOSED_LOST` with reason while keeping record inspectable.

### Implementation for User Story 3

- [X] T016 [US3] Implement `transition_status` in `src/services/sales_intake_service.py` strictly enforcing SRS 4.1 transition map, `QUOTING` readiness check (`ACTIVE` customer + complete service fields), mandatory reason for `CLOSED_LOST` & `QUOTING -> CLARIFYING`, `version` optimistic lock, and `ServiceRequestAuditLog` (`BR-17`)
- [X] T017 [P] [US3] Wire `PATCH /api/v1/sales/intake/requests/{request_code}/status` in `src/api/v1/sales_intake.py`, SSR `POST /sales/requests/{request_code}/status` in `src/web/sales_requests_intake.py`, and valid status controls + `CLOSED_LOST` modal in `src/templates/sales/requests/detail.html`

### Tests for User Story 3

- [X] T018 [P] [US3] Add state machine unit, contract, and integration tests covering every valid/invalid transition in SRS 4.1, mandatory `CLOSED_LOST` reason, `BR-16` record preservation, and concurrent transition `409`

**Checkpoint**: SRS 4.1 state machine & `BR-16` archival integrity verified.

---

## Phase 6: User Story 4 - Xác minh thủ công cấp lại token khi khách mất (`NFR-03`) & Phân quyền / Bảo mật (`NFR-01`, `BR-18`) (Priority: P2)

**Goal**: Require manual identity verification (`verification_method` + `reason`) when `SAL` revokes & reissues a lost lookup token from `SAL-02` detail view (displaying new token once, revoking old immediately, zero plaintext in logs `NFR-08`), enforce `SAL` write vs `MGR` read-only vs `DSP`/`ADM` blocked (`NFR-01`), and verify `BR-18` keeps clarifications/audit/verification hidden from `PUB-04`.

**Independent Test**: Reissue token missing `verification_method` -> `400`; provide `verification_method` + `reason` -> old token fails `PUB-04` immediately (`404`), new token shown once (`0` logs `NFR-08`); `mgr_test` reads (`200`) and gets `403` on writes; `dsp_test`/`adm_test` get `403` everywhere; `PUB-04` leaks zero internal clarification/audit strings.

### Implementation for User Story 4

- [X] T019 [US4] Implement `reissue_token_with_verification` in `src/services/sales_intake_service.py` enforcing non-empty `verification_method` (3–200 chars) and `reason` (3–500 chars), calling `LookupTokenService.reissue_token_by_sal`, and appending `TOKEN_REISSUED` to `ServiceRequestAuditLog` without logging plaintext token (`NFR-08`)
- [X] T020 [P] [US4] Wire `POST /api/v1/sales/intake/requests/{request_code}/token/reissue` in `src/api/v1/sales_intake.py` and SSR `POST /sales/requests/{request_code}/token/reissue-verified` (one-time session banner with `no-store`) + read-only `MGR` rendering in `src/web/sales_requests_intake.py` & `detail.html`
- [X] T021 [P] [US4] Enforce exact backend RBAC across all routes (`SAL`+`MGR` read, `SAL`-only write per `NFR-01`) in `src/api/v1/sales_intake.py` & `src/web/sales_requests_intake.py`

### Tests for User Story 4

- [X] T022 [P] [US4] Add unit, contract, and integration tests covering `verification_method` requirement, immediate revocation against `PUB-04`, zero plaintext/hash tokens in `caplog` (`NFR-08`), `MGR` read-only vs `DSP`/`ADM`/`401` (`NFR-01`), and `BR-18` `PUB-04` isolation from clarifications & audit logs

**Checkpoint**: Verified token re-issuance, RBAC boundaries, and `BR-18` public isolation verified.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final OpenAPI check, zero `print()` check, full regression verification, and knowledge graph sync.

- [X] T023 Verify `/openapi.json` registers all `/api/v1/sales/intake/requests*` schemas and confirm zero `print()` statements in SAL-02 `src/` modules
- [X] T024 Run full test suite (`pytest tests/ -q`) validating SAL-02 alongside PUB-01..05, SAL-01, and TRN-01..05 per [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/014-service-request-intake/quickstart.md)
- [X] T025 Run `graphify update .` to synchronize `graphify-out/` knowledge graph

---

## Dependencies & Execution Order

- **Setup (Phase 1)** → **Foundational (Phase 2)** (BLOCKING) → **US1 (Phase 3 - MVP)** → **US2 (Phase 4)** & **US3 (Phase 5)** & **US4 (Phase 6)** → **Polish (Phase 7)**.
- Parallel tasks (`[P]`) touch distinct model, schema, repository, template, and test files.

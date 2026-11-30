---

description: "Task list for WHS-02 Lập và xác nhận phiếu nhập kho"
---

# Tasks: WHS-02 Lập và xác nhận phiếu nhập kho (Warehouse Inbound Receipt)

**Input**: Design documents from `/specs/028-warehouse-inbound-receipt/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md), [warehouse-inbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/contracts/warehouse-inbound-api.md)

**Tests**: Required per Constitution Principle IV (TDD is non-negotiable for business rules, concurrency, RBAC, and `PUB-04` isolation). Write tests FIRST and verify they fail before writing implementation code in each user story.

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) to enable independent implementation, verification, and MVP delivery (`US1` first).

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths included in every task

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Configure evidence storage path, extend warehouse audit enum, and prepare SQLite auto-migration.

- [X] T001 Add `WAREHOUSE_EVIDENCE_UPLOAD_DIR` (`storage/warehouse_evidence`) setting in `src/core/config.py`
- [X] T002 [P] Extend `WarehouseAuditAction` and `ck_warehouse_lot_audit_action_valid` in `src/models/warehouse_lot_audit.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md) (`WarehouseAuditAction`)
- [X] T003 [P] Add SQLite startup auto-migration in `src/main.py` for [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md) (`WarehouseLot.first_inbound_at`, `WarehouseLotLine.total_received_quantity`, and safe `warehouse_lot_audits` `ck_warehouse_lot_audit_action_valid` upgrade preserving existing rows)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core models, Pydantic contracts, data access layer, and `WHS-01` lot summary/detail integration required before all user stories.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T004 Extend `WarehouseLot` and `WarehouseLotLine` in `src/models/warehouse_lot.py` with `WarehouseLot.first_inbound_at`, `inbound_receipts` relationship, and `WarehouseLotLine.total_received_quantity` per [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md) (`WarehouseLot.first_inbound_at`, `WarehouseLotLine.total_received_quantity`)
- [X] T005 Create `InboundReceiptStatus`, `WarehouseInboundReceipt`, and `WarehouseInboundReceiptLine` SQLAlchemy models in `src/models/warehouse_inbound.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md) (`InboundReceiptStatus`, `WarehouseInboundReceipt.id`, `WarehouseInboundReceipt.receipt_code`, `WarehouseInboundReceipt.warehouse_lot_id`, `WarehouseInboundReceipt.service_order_id`, `WarehouseInboundReceipt.status`, `WarehouseInboundReceipt.received_at`, `WarehouseInboundReceipt.handover_person`, `WarehouseInboundReceipt.cargo_condition`, `WarehouseInboundReceipt.has_discrepancy`, `WarehouseInboundReceipt.discrepancy_reason`, `WarehouseInboundReceipt.notes`, `WarehouseInboundReceipt.evidence_orig_filename`, `WarehouseInboundReceipt.evidence_stored_filename`, `WarehouseInboundReceipt.evidence_mime_type`, `WarehouseInboundReceipt.evidence_size_bytes`, `WarehouseInboundReceipt.created_by_user_id`, `WarehouseInboundReceipt.created_by_username`, `WarehouseInboundReceipt.confirmed_by_user_id`, `WarehouseInboundReceipt.confirmed_by_username`, `WarehouseInboundReceipt.confirmed_at`, `WarehouseInboundReceipt.cancelled_by_user_id`, `WarehouseInboundReceipt.cancelled_by_username`, `WarehouseInboundReceipt.cancelled_at`, `WarehouseInboundReceipt.cancel_reason`, `WarehouseInboundReceipt.confirm_idempotency_key`, `WarehouseInboundReceipt.version`, `WarehouseInboundReceipt.created_at`, `WarehouseInboundReceipt.updated_at`, `WarehouseInboundReceiptLine.id`, `WarehouseInboundReceiptLine.inbound_receipt_id`, `WarehouseInboundReceiptLine.warehouse_lot_line_id`, `WarehouseInboundReceiptLine.item_code_snapshot`, `WarehouseInboundReceiptLine.item_description_snapshot`, `WarehouseInboundReceiptLine.counting_unit_snapshot`, `WarehouseInboundReceiptLine.planned_quantity_snapshot`, `WarehouseInboundReceiptLine.received_quantity`, `WarehouseInboundReceiptLine.line_condition`, `WarehouseInboundReceiptLine.line_notes`)
- [X] T006 [P] Export `InboundReceiptStatus`, `WarehouseInboundReceipt`, and `WarehouseInboundReceiptLine` in `src/models/__init__.py`
- [X] T007 [P] Create `src/schemas/warehouse_inbound.py` (`InboundReceiptLineInput`, `InboundReceiptDraftRequest`, `InboundReceiptConfirmRequest`, `InboundReceiptCancelRequest`, `InboundReceiptLineOutput`, `InboundReceiptSummaryItem`, `InboundReceiptDetail`) and extend `WarehouseLotLineItem`, `WarehouseUnitTotalItem`, `WarehouseLotDetail` in `src/schemas/warehouse.py` per [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md)
- [X] T008 Implement `WarehouseInboundRepository` in `src/repositories/warehouse_inbound_repo.py` (receipt lookup by code, lot receipt listing with status filter, draft insert/replace-lines, optimistic-locked `DRAFT -> POSTED` & `DRAFT -> CANCELLED` conditional updates, atomic line stock/total increment + `has_transactions` update, first-inbound `WarehouseLot`/`ServiceOrder` transition, and `WarehouseLotAuditLog` append)
- [X] T009 Update `WarehouseService._to_detail()` and `_compute_unit_totals()` in `src/services/warehouse_service.py` to populate `total_received_quantity`, `variance_quantity`, `first_inbound_display`, `open_draft_receipt_count`, `can_create_receipt`, and `inbound_receipts` summaries

**Checkpoint**: Foundation ready — user story implementation can now begin in priority order (`US1` -> `US2` -> `US3`).

---

## Phase 3: User Story 1 - Lập phiếu nhập nháp và xác nhận tăng tồn một lần (Priority: P1) 🎯 MVP

**Goal**: Cho phép `WHS` lập phiếu nhập `DRAFT` cho đơn/lô hợp lệ (`CONFIRMED`/`IN_PROGRESS` và `WAITING_RECEIPT`/`IN_STORAGE`, không nhận `COMPLETED`/`CANCELLED`), xác nhận `POSTED` trong một giao dịch nguyên tử để tăng tồn kho đúng 1 lần, đồng bộ lô sang `IN_STORAGE` và đơn sang `IN_PROGRESS` ở đợt nhập đầu tiên, chống xác nhận lặp/đồng thời và không cập nhật một phần khi lỗi (`NFR-05`).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_inbound_service.py tests/contract/test_warehouse_inbound_api.py tests/integration/test_warehouse_inbound_workflow.py -k "us1" -v` — chứng minh lập `DRAFT` giữ tồn `0`, xác nhận `POSTED` tăng tồn đúng 1 lần + đồng bộ trạng thái lô/đơn, xác nhận lại hoặc đồng thời không tăng tồn lần hai, dữ liệu lỗi rollback hoàn toàn.

### Tests for User Story 1 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T010 [P] [US1] Write US1 unit tests in `tests/unit/test_warehouse_inbound_service.py` (valid `DRAFT` with zero stock effect; rejection when order/lot `COMPLETED`/`CANCELLED`/`DRAFT`/`QUOTED`, empty lines, non-positive qty, cross-lot line, duplicate line; atomic `POSTED` single increment + `WAITING_RECEIPT->IN_STORAGE` + `CONFIRMED->IN_PROGRESS` + `has_transactions=True`; idempotent re-confirm & `ThreadPoolExecutor` concurrency; partial-failure rollback per `NFR-05`)
- [X] T011 [P] [US1] Write US1 contract API tests in `tests/contract/test_warehouse_inbound_api.py` covering `GET/POST /api/v1/warehouse/lots/{lot_code}/inbound-receipts`, `GET /api/v1/warehouse/inbound-receipts/{receipt_code}`, and `POST /api/v1/warehouse/inbound-receipts/{receipt_code}/confirm` (201, 200 idempotent replay, 400 rollback, 404)
- [X] T012 [P] [US1] Write US1 SSR integration test in `tests/integration/test_warehouse_inbound_workflow.py` covering `/warehouse-lots/{lot_code}` -> `/receipts/new` -> save `DRAFT` -> confirm `POSTED` -> lot `IN_STORAGE`, order `IN_PROGRESS`, double-submit safety, and HTTP 400 form input retention

### Implementation for User Story 1

- [X] T013 [US1] Implement US1 business logic (`create_draft_receipt`, `confirm_receipt`, `list_lot_receipts`, `get_receipt_detail`, `_generate_receipt_code`, shared `_WAREHOUSE_LOCK`, `TPL-WHS-001` required fields, `received_at` `+15m` guard, `NFR-12` XSS text sanitization) in `src/services/warehouse_inbound_service.py`
- [X] T014 [US1] Implement US1 JSON endpoints (`GET/POST /lots/{lot_code}/inbound-receipts`, `GET /inbound-receipts/{receipt_code}`, `POST /inbound-receipts/{receipt_code}/confirm`) in `src/api/v1/warehouse_inbound.py` and mount `warehouse_inbound_router` in `src/api/v1/api_router.py` per [warehouse-inbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/contracts/warehouse-inbound-api.md)
- [X] T015 [US1] Implement US1 SSR endpoints (`GET /warehouse-lots/{lot_code}/receipts/new`, `POST /warehouse-lots/{lot_code}/receipts`, `GET /warehouse-lots/{lot_code}/receipts/{receipt_code}`, `POST /warehouse-lots/{lot_code}/receipts/{receipt_code}/confirm` with HTTP 400 form retention & HTTP 303 redirects) in `src/web/warehouse_inbound.py` and mount `web_warehouse_inbound_router` in `src/main.py`
- [X] T016 [P] [US1] Create `src/templates/warehouse/receipt_form.html` (`TPL-WHS-001` form inheriting `base.html`, `0px` / `rounded-0`, red `*` indicators, format helper hints, HTTP 400 form value preservation, GSAP entrance respecting `prefers-reduced-motion`)
- [X] T017 [P] [US1] Create `src/templates/warehouse/receipt_detail.html` (header/lines table, `POSTED` confirm modal) and update `src/templates/warehouse/detail.html` with "Phiếu Nhập Kho (WHS-02)" section, open `DRAFT` count banner (`WHS-06` visibility), "Lập Phiếu Nhập Mới" CTA, `thead class="table-light"`, and `bi-inbox` empty state

**Checkpoint**: User Story 1 (MVP) is complete and passes all US1 tests independently.

---

## Phase 4: User Story 2 - Nhập nhiều đợt, xử lý chênh lệch và quản lý nháp trước khi chốt (Priority: P2)

**Goal**: Cho phép nhập nhiều đợt nối tiếp trên cùng lô `IN_STORAGE`, ghi nhận thực nhận khác dự kiến (vượt hoặc đánh dấu chênh lệch/thiếu hụt) kèm lý do chênh lệch (`BR-12`) và tệp bằng chứng `PDF/JPG/PNG <= 5 MB` (`NFR-07`) mà không tự sửa `planned_quantity` hay `locked_amount_vnd` của đơn, đồng thời cho phép sửa/hủy `DRAFT` và khóa bất biến sau `POSTED` (hướng dẫn sang `WHS-05`).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_inbound_service.py tests/contract/test_warehouse_inbound_api.py tests/integration/test_warehouse_inbound_workflow.py -k "us2" -v` — chứng minh nhận 2 đợt liên tiếp, chặn vượt dự kiến không lý do, bảo toàn `planned_quantity` & giá đơn, từ chối file sai magic bytes/`>5MB`, sửa/hủy `DRAFT` thành công, và chặn sửa/hủy `POSTED`.

### Tests for User Story 2 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T018 [P] [US2] Write US2 unit tests in `tests/unit/test_warehouse_inbound_service.py` (multi-batch cumulative receipts retaining `IN_STORAGE`; `BR-12` discrepancy reason required on cumulative over-receipt or `has_discrepancy=True` while preserving `planned_quantity` & `ServiceOrder.locked_amount_vnd`; `DRAFT` edit & `CANCELLED` lifecycle; rejection of edit/cancel on `POSTED`/`CANCELLED` referencing `WHS-05`)
- [X] T019 [P] [US2] Write US2 contract API tests in `tests/contract/test_warehouse_inbound_api.py` covering `PUT /inbound-receipts/{receipt_code}`, `POST/GET /inbound-receipts/{receipt_code}/evidence` (`PDF`/`JPG`/`PNG` magic-byte check, 0-byte & >`5 MB` rejection per `NFR-07`), and `POST /inbound-receipts/{receipt_code}/cancel` (400 on `POSTED`, 409 version conflict)
- [X] T020 [P] [US2] Write US2 SSR integration test in `tests/integration/test_warehouse_inbound_workflow.py` covering multi-batch receiving UI, discrepancy reason validation + form input preservation + `NFR-07` upload/download, `DRAFT` update/cancel workflow, and locked `POSTED` receipt UI with `WHS-05` notice

### Implementation for User Story 2

- [X] T021 [US2] Extend `src/services/warehouse_inbound_service.py` with `update_draft_receipt`, `cancel_draft_receipt`, `attach_draft_evidence`, `get_evidence_file`, `BR-12` cumulative variance & discrepancy reason enforcement, `NFR-07` magic-byte & `<= 5 MB` validator, and orphan file cleanup on rollback
- [X] T022 [US2] Add US2 JSON endpoints (`PUT /inbound-receipts/{receipt_code}`, `POST /inbound-receipts/{receipt_code}/evidence`, `GET /inbound-receipts/{receipt_code}/evidence`, `POST /inbound-receipts/{receipt_code}/cancel`) in `src/api/v1/warehouse_inbound.py` per [warehouse-inbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/contracts/warehouse-inbound-api.md)
- [X] T023 [US2] Add US2 SSR endpoints (`POST /warehouse-lots/{lot_code}/receipts/{receipt_code}/update`, `POST /warehouse-lots/{lot_code}/receipts/{receipt_code}/cancel`, `GET /warehouse-lots/{lot_code}/receipts/{receipt_code}/evidence`, plus `evidence_file` handling in `POST /receipts`) in `src/web/warehouse_inbound.py`
- [X] T024 [P] [US2] Update `src/templates/warehouse/receipt_form.html` and `src/templates/warehouse/receipt_detail.html` to support `DRAFT` edit form with value retention, `has_discrepancy`/`discrepancy_reason` controls, `NFR-07` upload/evidence preview link, cancel confirmation modal, and `POSTED` lock notice pointing to `WHS-05`
- [X] T025 [P] [US2] Update `src/templates/warehouse/detail.html` line & unit-total tables to show `Tổng Thực Nhận` and `Chênh Lệch` alongside `Số Lượng Dự Kiến` strictly grouped by `counting_unit` (`FAQ-WHS-001`)

**Checkpoint**: User Stories 1 AND 2 both work and pass tests independently.

---

## Phase 5: User Story 3 - Toàn vẹn dòng hàng, phân quyền vai trò và cách ly thông tin nội bộ (Priority: P3)

**Goal**: Bảo vệ khóa cố định `item_code`/`counting_unit` trên `WHS-01` sau khi có phiếu `POSTED`, thực thi phân quyền chặt chẽ (`WHS` thao tác; `SAL`/`MGR`/`DSP` chỉ đọc; `FIN`/`ADM`/ẩn danh bị chặn ghi & truy cập bằng chứng), lưu vết kiểm toán `BR-17` đầy đủ và đảm bảo `PUB-04` `/tra-cuu` không rò rỉ dữ liệu phiếu nhập (`BR-18`).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_inbound_service.py tests/contract/test_warehouse_inbound_api.py tests/integration/test_warehouse_inbound_workflow.py -k "us3" -v` — chứng minh khóa `item_code`/`counting_unit` sau `POSTED`, ma trận RBAC 7 actor đầy đủ và cô lập `PUB-04` `BR-18`.

### Tests for User Story 3 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T026 [P] [US3] Write US3 unit & API RBAC tests in `tests/unit/test_warehouse_inbound_service.py` and `tests/contract/test_warehouse_inbound_api.py` (locking `WHS-01` line `item_code`/`counting_unit` once `WHS-02` `POSTED` sets `has_transactions=True`, full RBAC matrix for `WHS`, `SAL`, `MGR`, `DSP`, `FIN`, `ADM`, unauthenticated 401 on API & protected evidence endpoints, `BR-17` audit trail entries)
- [X] T027 [P] [US3] Write US3 integration & `BR-18` tests in `tests/integration/test_warehouse_inbound_workflow.py` (SSR read-only UI for `SAL`/`MGR`/`DSP`, 403 `error/403.html` on write attempts, `/login` redirect for anonymous, protected evidence download ACL, and `PUB-04` `/tra-cuu` + `/api/v1/public/progress-lookup` showing `IN_PROGRESS` without leaking receipt codes/handover/discrepancy/evidence)

### Implementation for User Story 3

- [X] T028 [US3] Synchronize `WarehouseInboundService` (`src/services/warehouse_inbound_service.py`) and `WarehouseService` (`src/services/warehouse_service.py`) using shared `_WAREHOUSE_LOCK` to enforce `has_transactions` lock on `item_code`/`counting_unit` (`BR-10`) and exact `counting_unit` integrity (`FAQ-WHS-001`)
- [X] T029 [P] [US3] Audit `src/services/progress_lookup_service.py` (`PUB-04`) to confirm `IN_PROGRESS`/`IN_STORAGE` public status response isolates all `WHS-02` internal receipt details per `BR-18`
- [X] T030 [P] [US3] Harden RBAC guards (`require_role`, `error/403.html`, `/login` redirect, protected evidence authorization) across `src/api/v1/warehouse_inbound.py` and `src/web/warehouse_inbound.py` (`NFR-01`)
- [X] T031 [P] [US3] Enforce role-based UI controls (`{% if current_user.role == 'WHS' %}`) across `src/templates/warehouse/detail.html`, `src/templates/warehouse/receipt_form.html`, and `src/templates/warehouse/receipt_detail.html`

**Checkpoint**: All user stories (US1, US2, US3) pass independent and combined test suites.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Design system audit, code hygiene, full regression test verification, OpenAPI check, and knowledge graph update.

- [X] T032 [P] Audit BMW `0px` Design System (`rounded-0` / zero rounded corners, `#1c69d4`/`#e2e8f0` tokens, Bootstrap Icons 1.11+, `bi-inbox` empty states) across `src/templates/warehouse/*.html`
- [X] T033 [P] Audit codebase for zero `print()` statements and full `get_logger(...)` usage across all new and modified `WHS-02` Python files
- [X] T034 Run complete `WHS-02` tests and full `python -m pytest` regression suite (including `WHS-01`, `SAL-*`, `RNT-*`, `TRN-*`, `PUB-*`)
- [X] T035 Validate Swagger `/docs` endpoint schemas and execute [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/quickstart.md) smoke checks
- [X] T036 Run `graphify update .` to synchronize the project knowledge graph with `WHS-02`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: `T001`–`T003` — Start immediately (`T002`, `T003` parallel).
- **Foundational (Phase 2)**: `T004`–`T009` — Depends on Phase 1; `T004` & `T005` create/extend models, `T006` & `T007` run in parallel, `T008` implements repo, `T009` integrates summary/detail fields in `WarehouseService`. **Blocks all User Stories.**
- **User Story 1 (Phase 3 - MVP)**: Depends on Phase 2. Tests `T010`–`T012` run in parallel first -> `T013` service -> `T014` API & `T015` SSR -> `T016`/`T017` templates in parallel.
- **User Story 2 (Phase 4)**: Depends on Phase 2 and extends US1 receipt module (`src/services/warehouse_inbound_service.py`, `src/api/v1/warehouse_inbound.py`, `src/web/warehouse_inbound.py`, `src/templates/warehouse/*.html`). Tests `T018`–`T020` in parallel first -> `T021` service -> `T022` API & `T023` SSR -> `T024`/`T025` templates.
- **User Story 3 (Phase 5)**: Depends on US1 & US2 receipt operations being in place so `has_transactions` lock, RBAC matrix, and `PUB-04` `BR-18` are verifiable end-to-end.
- **Polish (Phase 6)**: `T032`–`T036` after US1–US3 pass.

### Parallel Opportunities

- Phase 1: `T002` + `T003`
- Phase 2: `T006` + `T007`
- US1: (`T010` + `T011` + `T012`), then `T014` + `T015`, then `T016` + `T017`
- US2: (`T018` + `T019` + `T020`), then `T022` + `T023`, then `T024` + `T025`
- US3: (`T026` + `T027`), then `T029` + `T030` + `T031`
- Polish: `T032` + `T033`

---

## Parallel Example: User Story 1

```text
# Launch all US1 TDD test tasks together (fail first):
T010: tests/unit/test_warehouse_inbound_service.py
T011: tests/contract/test_warehouse_inbound_api.py
T012: tests/integration/test_warehouse_inbound_workflow.py

# After T013 service passes unit logic, launch UI templates together:
T016: src/templates/warehouse/receipt_form.html
T017: src/templates/warehouse/receipt_detail.html & src/templates/warehouse/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (`T001`–`T003`) + Phase 2 (`T004`–`T009`).
2. Complete Phase 3 (`T010`–`T017`).
3. **STOP & VALIDATE**: Run US1 unit + contract + SSR tests to verify `DRAFT -> POSTED` single stock increment, first-inbound lot/order sync, and `NFR-05` idempotency/concurrency.

### Incremental Delivery

1. Setup + Foundational (`T001`–`T009`) -> Shared foundation ready.
2. US1 (`T010`–`T017`) -> Core `DRAFT -> POSTED` MVP.
3. US2 (`T018`–`T025`) -> Multi-batch receipts, `BR-12` variance control, `NFR-07` evidence upload, `DRAFT` edit/cancel, `POSTED` lock -> `WHS-05`.
4. US3 (`T026`–`T031`) -> Line identity lock enforcement, `NFR-01` RBAC hardening, `PUB-04` `BR-18` isolation.
5. Polish (`T032`–`T036`) -> `0px` UI check, `0 print()` check, full `pytest` + `graphify update .`.

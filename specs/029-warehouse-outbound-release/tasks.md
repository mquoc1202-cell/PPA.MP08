---

description: "Task list for WHS-03 Lập và xác nhận phiếu xuất từng phần"
---

# Tasks: WHS-03 Lập và xác nhận phiếu xuất từng phần (Warehouse Partial Outbound Release)

**Input**: Design documents from `/specs/029-warehouse-outbound-release/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md), [warehouse-outbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/contracts/warehouse-outbound-api.md)

**Tests**: Required per Constitution Principle IV (TDD is non-negotiable for atomic stock deduction, competing release concurrency, cross-lot forgery prevention, RBAC, and `PUB-04` isolation). Write tests FIRST and verify they fail before writing implementation code in each user story.

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) to enable independent implementation, verification, and MVP delivery (`US1` first).

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths included in every task

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Extend warehouse audit enum and prepare safe SQLite schema auto-migration for `WHS-03`.

- [X] T001 Extend `WarehouseAuditAction` (`RELEASE_DRAFT_CREATED`, `RELEASE_DRAFT_UPDATED`, `RELEASE_CANCELLED`, `RELEASE_POSTED`) and update `ck_warehouse_lot_audit_action_valid` in `src/models/warehouse_lot_audit.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md) (`WarehouseAuditAction`)
- [X] T002 [P] Update SQLite startup auto-migration in `src/main.py` for [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md) (`WarehouseLotLine.total_issued_quantity` and safe `warehouse_lot_audits` `ck_warehouse_lot_audit_action_valid` upgrade adding `RELEASE_*` actions without data loss)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core models, Pydantic contracts, data access layer with atomic stock-decrement guard, and `WHS-01`/`WHS-02` lot detail synchronization required before all user stories.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T003 Extend `WarehouseLot` (`outbound_receipts` relationship) and `WarehouseLotLine` (`total_issued_quantity`) in `src/models/warehouse_lot.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md) (`WarehouseLotLine.total_issued_quantity`)
- [X] T004 Create `OutboundReceiptStatus`, `WarehouseOutboundReceipt`, and `WarehouseOutboundReceiptLine` SQLAlchemy models in `src/models/warehouse_outbound.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md) (`OutboundReceiptStatus`, `WarehouseOutboundReceipt.id`, `WarehouseOutboundReceipt.receipt_code`, `WarehouseOutboundReceipt.warehouse_lot_id`, `WarehouseOutboundReceipt.service_order_id`, `WarehouseOutboundReceipt.linked_transport_order_id`, `WarehouseOutboundReceipt.linked_transport_order_code`, `WarehouseOutboundReceipt.status`, `WarehouseOutboundReceipt.issued_at`, `WarehouseOutboundReceipt.recipient_name`, `WarehouseOutboundReceipt.destination_unit`, `WarehouseOutboundReceipt.notes`, `WarehouseOutboundReceipt.created_by_user_id`, `WarehouseOutboundReceipt.created_by_username`, `WarehouseOutboundReceipt.confirmed_by_user_id`, `WarehouseOutboundReceipt.confirmed_by_username`, `WarehouseOutboundReceipt.confirmed_at`, `WarehouseOutboundReceipt.cancelled_by_user_id`, `WarehouseOutboundReceipt.cancelled_by_username`, `WarehouseOutboundReceipt.cancelled_at`, `WarehouseOutboundReceipt.cancel_reason`, `WarehouseOutboundReceipt.confirm_idempotency_key`, `WarehouseOutboundReceipt.version`, `WarehouseOutboundReceipt.created_at`, `WarehouseOutboundReceipt.updated_at`, `WarehouseOutboundReceiptLine.id`, `WarehouseOutboundReceiptLine.outbound_receipt_id`, `WarehouseOutboundReceiptLine.warehouse_lot_line_id`, `WarehouseOutboundReceiptLine.item_code_snapshot`, `WarehouseOutboundReceiptLine.item_description_snapshot`, `WarehouseOutboundReceiptLine.counting_unit_snapshot`, `WarehouseOutboundReceiptLine.issued_quantity`, `WarehouseOutboundReceiptLine.line_notes`)
- [X] T005 [P] Export `OutboundReceiptStatus`, `WarehouseOutboundReceipt`, and `WarehouseOutboundReceiptLine` in `src/models/__init__.py`
- [X] T006 [P] Create `src/schemas/warehouse_outbound.py` (`OutboundReceiptLineInput`, `OutboundReceiptDraftRequest`, `OutboundReceiptConfirmRequest`, `OutboundReceiptCancelRequest`, `OutboundTransportSummary`, `OutboundReceiptLineOutput`, `OutboundReceiptSummaryItem`, `OutboundReceiptDetail`) and extend `WarehouseLotLineItem`, `WarehouseUnitTotalItem`, `WarehouseLotDetail` in `src/schemas/warehouse.py` per [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md)
- [X] T007 Implement `WarehouseOutboundRepository` in `src/repositories/warehouse_outbound_repo.py` (receipt CRUD, transport candidate lookup, optimistic-locked `DRAFT -> POSTED` & `DRAFT -> CANCELLED` conditional updates, atomic conditional per-line stock decrement `current_stock_quantity >= issued_quantity`, and `WarehouseLotAuditLog` append)
- [X] T008 Update `src/repositories/warehouse_repo.py` (`joinedload(WarehouseLot.outbound_receipts)`) and `WarehouseService._to_detail()` / `_compute_unit_totals()` in `src/services/warehouse_service.py` to populate `total_issued_quantity`, `open_draft_outbound_count`, `can_create_outbound`, and `outbound_receipts` summaries

**Checkpoint**: Foundation ready — user story implementation can now begin in priority order (`US1` -> `US2` -> `US3`).

---

## Phase 3: User Story 1 - Lập phiếu xuất nháp không giữ tồn và xác nhận xuất giảm tồn một lần (Priority: P1) 🎯 MVP

**Goal**: Cho phép `WHS` lập phiếu xuất `DRAFT` hiển thị tồn kho hiện tại mà không trừ và không giữ trước tồn (nêu rõ sẽ kiểm tra lại lúc xác nhận), xác nhận `POSTED` trừ đúng số lượng một lần duy nhất (`NFR-05`), chặn xác nhận lặp, và giữ nguyên lô ở `IN_STORAGE` cùng đơn ở `IN_PROGRESS` kể cả khi tồn về `0` để sẵn sàng nhập đợt mới (`WHS-02`) cho tới `WHS-06`.

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_outbound_service.py tests/contract/test_warehouse_outbound_api.py tests/integration/test_warehouse_outbound_workflow.py -k "us1" -v` — chứng minh `DRAFT` không trừ/không giữ tồn, `POSTED` trừ tồn 1 lần, xác nhận lặp trả idempotent không trừ tiếp, xuất hết tồn về `0` giữ nguyên `IN_STORAGE` & cho phép nhập thêm `WHS-02`.

### Tests for User Story 1 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T009 [P] [US1] Write US1 unit tests in `tests/unit/test_warehouse_outbound_service.py` (`DRAFT` displays live stock with zero deduction/no reservation; `POSTED` deducts stock + updates `total_issued_quantity` + `has_transactions=True`; idempotent repeat confirm; zero-stock release keeps lot `IN_STORAGE` & order `IN_PROGRESS` allowing follow-up `WHS-02` inbound batch; rejection of `COMPLETED`/`CANCELLED` lots/orders, empty lines, non-positive qty, `+15m` future `issued_at`)
- [X] T010 [P] [US1] Write US1 contract API tests in `tests/contract/test_warehouse_outbound_api.py` covering `GET/POST /api/v1/warehouse/lots/{lot_code}/outbound-receipts`, `GET /api/v1/warehouse/outbound-receipts/{receipt_code}`, and `POST /api/v1/warehouse/outbound-receipts/{receipt_code}/confirm` (201, 200 idempotent replay, zero-stock open lot check, 400 validation, 404)
- [X] T011 [P] [US1] Write US1 SSR integration test in `tests/integration/test_warehouse_outbound_workflow.py` covering `/warehouse-lots/{lot_code}` -> `/outbound-receipts/new` (non-reserving warning visible) -> save `DRAFT` -> confirm `POSTED` -> verify remaining stock, double-submit safety, zero-stock keeps lot open for `WHS-02`, and HTTP 400 form value retention

### Implementation for User Story 1

- [X] T012 [US1] Implement US1 business logic (`create_draft_receipt`, `confirm_receipt`, `list_lot_outbound_receipts`, `get_receipt_detail`, `_generate_receipt_code`, shared `_WAREHOUSE_LOCK`, `TPL-WHS-001` required fields, `issued_at` `+15m` guard, `NFR-12` sanitization, zero-stock non-closing guarantee) in `src/services/warehouse_outbound_service.py`
- [X] T013 [US1] Implement US1 JSON endpoints (`GET/POST /lots/{lot_code}/outbound-receipts`, `GET /outbound-receipts/{receipt_code}`, `POST /outbound-receipts/{receipt_code}/confirm`) in `src/api/v1/warehouse_outbound.py` and mount `warehouse_outbound_router` in `src/api/v1/api_router.py` per [warehouse-outbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/contracts/warehouse-outbound-api.md)
- [X] T014 [US1] Implement US1 SSR routes (`GET /warehouse-lots/{lot_code}/outbound-receipts/new`, `POST /warehouse-lots/{lot_code}/outbound-receipts`, `GET /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}`, `POST /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/confirm` with HTTP 400 form retention & HTTP 303 redirects) in `src/web/warehouse_outbound.py` and mount `web_warehouse_outbound_router` in `src/main.py`
- [X] T015 [P] [US1] Create `src/templates/warehouse/outbound_form.html` (`TPL-WHS-001` form inheriting `base.html`, `0px`/`rounded-0`, live stock column + explicit notice that `DRAFT` does not deduct/reserve stock, red `*` markers, format hints, HTTP 400 value preservation, GSAP entrance with `prefers-reduced-motion`)
- [X] T016 [P] [US1] Create `src/templates/warehouse/outbound_detail.html` (live stock display alongside issued quantities, `POSTED` confirm modal) and update `src/templates/warehouse/detail.html` with "Phiếu Xuất Kho (WHS-03)" section, "Đã Xuất" column, open `DRAFT` outbound count notice (`WHS-06`), and "Lập Phiếu Xuất Kho" CTA

**Checkpoint**: User Story 1 (MVP) is complete and passes all US1 tests independently.

---

## Phase 4: User Story 2 - Xử lý xuất cạnh tranh không âm tồn, quản lý nháp và kiểm soát liên kết vận tải (Priority: P2)

**Goal**: Đảm bảo xác nhận cạnh tranh giữa nhiều phiếu `DRAFT` không bao giờ làm tồn âm hoặc trừ một phần (`NFR-05`), phiếu thiếu tồn giữ nguyên `DRAFT` kèm tồn mới nhất; hỗ trợ sửa/hủy `DRAFT` và khóa bất biến sau `POSTED` (hướng dẫn `WHS-05`); kiểm tra đơn vận tải liên kết tùy chọn (`FREIGHT` cùng khách hàng, chưa `CANCELLED`, điểm lấy tại kho, tối đa 1 đơn/phiếu, không tự phân xe hay đổi trạng thái chuyến).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_outbound_service.py tests/contract/test_warehouse_outbound_api.py tests/integration/test_warehouse_outbound_workflow.py -k "us2" -v` — chứng minh cạnh tranh `ThreadPoolExecutor` không âm tồn, đa dòng rollback toàn phần khi 1 dòng thiếu, phiếu thua giữ `DRAFT` hiển thị tồn mới, `DRAFT` edit/cancel, `POSTED` khóa sửa/hủy/liên kết -> `WHS-05`, và kiểm tra điều kiện đơn vận tải liên kết.

### Tests for User Story 2 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T017 [P] [US2] Write US2 unit tests in `tests/unit/test_warehouse_outbound_service.py` (`ThreadPoolExecutor` competing confirmations leaving zero negative stock and failed receipt still `DRAFT`; multi-line all-or-nothing rollback when line 2 is short; `DRAFT` edit & `CANCELLED` lifecycle; `POSTED`/`CANCELLED` lock citing `WHS-05` & immutable transport link; transport link validation rejecting wrong customer, `CANCELLED` order/trip, non-warehouse pickup, `RENTAL` order, without changing trip/order status)
- [X] T018 [P] [US2] Write US2 contract API tests in `tests/contract/test_warehouse_outbound_api.py` covering `409 Conflict` with refreshed live stock on insufficient stock, `GET /lots/{lot_code}/outbound-transport-candidates`, `PUT /outbound-receipts/{receipt_code}`, and `POST /outbound-receipts/{receipt_code}/cancel` (`400` on `POSTED` -> `WHS-05`, `409` version conflict)
- [X] T019 [P] [US2] Write US2 SSR integration test in `tests/integration/test_warehouse_outbound_workflow.py` covering competing `DRAFT` confirm UI returning `409` keeping `DRAFT` & displaying refreshed live stock, editing/cancelling `DRAFT` with transport order linking, and locked `POSTED` UI showing `WHS-05` notice

### Implementation for User Story 2

- [X] T020 [US2] Extend `src/services/warehouse_outbound_service.py` with `update_draft_receipt`, `cancel_draft_receipt`, `list_transport_candidates`, `_validate_transport_order_link` (`FREIGHT`, same customer, active status, warehouse pickup, zero trip/order mutation), multi-line atomic shortfall `ConflictError` carrying refreshed live stock counts, and `POSTED` immutability lock citing `WHS-05`
- [X] T021 [US2] Add US2 JSON endpoints (`GET /lots/{lot_code}/outbound-transport-candidates`, `PUT /outbound-receipts/{receipt_code}`, `POST /outbound-receipts/{receipt_code}/cancel`) in `src/api/v1/warehouse_outbound.py` per [warehouse-outbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/contracts/warehouse-outbound-api.md)
- [X] T022 [US2] Add US2 SSR endpoints (`GET /warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/edit`, `POST .../update`, `POST .../cancel`) and handle `409 Conflict` live-stock refresh rendering on `confirm` in `src/web/warehouse_outbound.py`
- [X] T023 [P] [US2] Update `src/templates/warehouse/outbound_form.html` and `src/templates/warehouse/outbound_detail.html` for edit-mode `DRAFT`, optional linked transport order selector/coordination summary card, cancel modal, `POSTED` lock notice citing `WHS-05`, and highlighted live remaining stock on shortfall `409`

**Checkpoint**: User Stories 1 AND 2 both work and pass tests independently.

---

## Phase 5: User Story 3 - Toàn vẹn lô–dòng–đơn, phân quyền truy cập và cô lập công khai (Priority: P3)

**Goal**: Bảo vệ quan hệ sở hữu lô–dòng–đơn trên dữ liệu gửi lên (`BR-10`), áp dụng đúng ma trận phân quyền (`WHS` thao tác & chỉ nhận thông tin điều phối vận tải liên quan mà không mở quyền khách hàng rộng; `DSP`/`SAL`/`MGR` chỉ đọc; `FIN`/`ADM`/ẩn danh bị chặn), ghi nhận đầy đủ nhật ký kiểm toán (`BR-17`) và cô lập hoàn toàn chi tiết phiếu xuất khỏi `PUB-04` (`BR-18`).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_outbound_service.py tests/contract/test_warehouse_outbound_api.py tests/integration/test_warehouse_outbound_workflow.py -k "us3" -v` — chứng minh chặn giả mạo dòng lô/khách khác, ma trận RBAC 7 actor đầy đủ, nhật ký `BR-17` và cô lập `PUB-04` `BR-18`.

### Tests for User Story 3 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T024 [P] [US3] Write US3 unit & API RBAC tests in `tests/unit/test_warehouse_outbound_service.py` and `tests/contract/test_warehouse_outbound_api.py` (cross-lot / cross-customer line forgery rejection on create/update/confirm `BR-10`; full RBAC matrix for `WHS`, `DSP`, `SAL`, `MGR`, `FIN`, `ADM`, unauthenticated 401; transport coordination DTO excludes full unrelated customer data; `BR-17` audit trail verification)
- [X] T025 [P] [US3] Write US3 integration & `BR-18` isolation tests in `tests/integration/test_warehouse_outbound_workflow.py` (SSR read-only rendering for `DSP`/`SAL`/`MGR` with write attempts returning 403, `FIN`/`ADM` 403, anonymous redirect `/login`, and `PUB-04` `/api/v1/public/lookup` + `/lookup` zero leak of `GIN-` codes, recipient, destination, transport link, or stock counts)

### Implementation for User Story 3

- [X] T026 [US3] Harden lot–line–order relationship validation (`BR-10`) across `create_draft_receipt`, `update_draft_receipt`, and `confirm_receipt` plus minimal transport coordination projection in `src/services/warehouse_outbound_service.py`
- [X] T027 [P] [US3] Verify and enforce RBAC guards (`require_role`, `error/403.html`, `/login` redirect) across `src/api/v1/warehouse_outbound.py` and `src/web/warehouse_outbound.py` (`NFR-01`)
- [X] T028 [P] [US3] Enforce role-based UI visibility (`{% if current_user.role == 'WHS' %}`) across `src/templates/warehouse/detail.html`, `src/templates/warehouse/outbound_form.html`, and `src/templates/warehouse/outbound_detail.html`
- [X] T029 [P] [US3] Audit `src/services/progress_lookup_service.py` (`PUB-04`) to confirm post-outbound `IN_PROGRESS`/`IN_STORAGE` status never exposes internal outbound release data (`BR-18`)

**Checkpoint**: All user stories (US1, US2, US3) pass independent and combined test suites.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Design system audit, code hygiene, full regression suite, OpenAPI verification, and knowledge graph update.

- [X] T030 [P] Audit BMW `0px` Design System (`rounded-0`, `#1c69d4`/`#e2e8f0`, Bootstrap Icons 1.11+, `thead class="table-light"`, `bi-inbox` empty states) across `src/templates/warehouse/outbound_*.html` and `detail.html`
- [X] T031 [P] Audit codebase for zero `print()` statements and full `get_logger(...)` usage across all `WHS-03` Python modules
- [X] T032 Run complete `WHS-03` tests and full `python -m pytest` regression suite (including `WHS-01`, `WHS-02`, `SAL-*`, `RNT-*`, `TRN-*`, `PUB-*`)
- [X] T033 Validate Swagger `/docs` endpoint schemas and execute [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/quickstart.md) smoke checks
- [X] T034 Run `graphify update .` to synchronize the project knowledge graph with `WHS-03`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: `T001`–`T002` — Start immediately (`T001` + `T002` in parallel).
- **Foundational (Phase 2)**: `T003`–`T008` — Depends on Phase 1 (`T003`–`T004` models -> `T005`/`T006` parallel -> `T007` repo -> `T008` sync with `WarehouseService`). **Blocks all User Stories.**
- **User Story 1 (Phase 3 - MVP)**: Depends on Phase 2. Tests `T009`–`T011` run in parallel first -> `T012` service -> `T013` API & `T014` SSR -> `T015`/`T016` templates.
- **User Story 2 (Phase 4)**: Depends on Phase 2 & US1 base module (`warehouse_outbound*`). Tests `T017`–`T019` parallel -> `T020` service -> `T021` API & `T022` SSR -> `T023` UI templates.
- **User Story 3 (Phase 5)**: Depends on US1 & US2 operations being active so cross-lot `BR-10`, RBAC matrix, and `PUB-04` `BR-18` are verifiable end-to-end.
- **Polish (Phase 6)**: `T030`–`T034` after US1–US3 pass.

### Parallel Opportunities

- Phase 1: `T001` + `T002`
- Phase 2: `T005` + `T006`
- US1: (`T009` + `T010` + `T011`), then `T013` + `T014`, then `T015` + `T016`
- US2: (`T017` + `T018` + `T019`), then `T021` + `T022`
- US3: (`T024` + `T025`), then `T027` + `T028` + `T029`
- Polish: `T030` + `T031`

---

## Parallel Example: User Story 1

```text
# Launch all US1 TDD test tasks together (fail first):
T009: tests/unit/test_warehouse_outbound_service.py
T010: tests/contract/test_warehouse_outbound_api.py
T011: tests/integration/test_warehouse_outbound_workflow.py

# Launch US1 templates together after service & routers:
T015: src/templates/warehouse/outbound_form.html
T016: src/templates/warehouse/outbound_detail.html & src/templates/warehouse/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (`T001`–`T002`) + Phase 2 (`T003`–`T008`).
2. Complete Phase 3 (`T009`–`T016`).
3. **STOP & VALIDATE**: Run US1 tests confirming non-reserving `DRAFT`, single atomic stock deduction on `POSTED`, idempotent replay, and open lot at stock `0`.

### Incremental Delivery

1. Setup + Foundational (`T001`–`T008`) -> Shared foundation ready.
2. US1 (`T009`–`T016`) -> Core partial outbound `DRAFT -> POSTED` MVP.
3. US2 (`T017`–`T023`) -> Competing confirmation guard (`NFR-05`), `DRAFT` edit/cancel, `POSTED -> WHS-05` lock, transport link validation (`WHS-04`).
4. US3 (`T024`–`T029`) -> Cross-lot `BR-10` guard, RBAC (`NFR-01`), `PUB-04` isolation (`BR-18`).
5. Polish (`T030`–`T034`) -> UI/hygiene audits, full `pytest`, `/docs`, `graphify update .`.

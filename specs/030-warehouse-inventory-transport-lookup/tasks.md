---

description: "Task list for WHS-04 Tra cứu tồn và liên kết vận tải"
---

# Tasks: WHS-04 Tra cứu tồn và liên kết vận tải (Warehouse Inventory & Transport Linkage Lookup)

**Input**: Design documents from `/specs/030-warehouse-inventory-transport-lookup/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/data-model.md), [warehouse-inventory-api.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/contracts/warehouse-inventory-api.md)

**Tests**: Required per Constitution Principle IV (TDD is non-negotiable for multi-criteria filtering, timezone-accurate lot age, non-mixed counting units, independent WHS/DSP status, least-privilege customer scope, RBAC, and `PUB-04` isolation). Write tests FIRST and verify they fail before writing implementation code in each user story.

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) to enable independent implementation, verification, and MVP delivery (`US1` first).

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths included in every task

---

## Phase 1: Setup & Foundational Infrastructure

**Purpose**: Create Pydantic read/filter contracts (`NFR-06`, `NFR-12`) and unified repository query layer (`EXISTS` transport deduplication, eager detail loading) required before all user stories.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T001 Create `src/schemas/warehouse_inventory.py` citing [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/data-model.md) (`WarehouseInventoryFilter.lot_code`, `WarehouseInventoryFilter.customer_query`, `WarehouseInventoryFilter.inbound_from`, `WarehouseInventoryFilter.inbound_to`, `WarehouseInventoryFilter.status`, `WarehouseInventoryFilter.transport_order_code`, `WarehouseInventoryFilter.page`, `WarehouseInventoryFilter.page_size`, `WarehouseInventorySummaryItem`, `WarehouseDocumentLedgerItem`, `WarehouseLinkedOutboundRef`, `WarehouseTransportLinkageItem`, `WarehouseInventoryDetail`)
- [X] T002 Implement `WarehouseInventoryRepository` in `src/repositories/warehouse_inventory_repo.py` supporting multi-criteria filtering (`lot_code`, `customer_query`, `inbound_from`/`inbound_to` UTC bounds, `status`, `EXISTS` subquery on `WarehouseOutboundReceipt`/`Trip` for `transport_order_code` without duplicate lot rows), paginated results (`NFR-06`), and eager single-lot loading with inbound/outbound receipts, linked transport orders, and audit logs
- [X] T003 [P] Add navigation link (`Tra Cứu Tồn Kho` -> `/warehouse-inventory`) in `src/templates/base.html` for roles `WHS`, `DSP`, `SAL`, `MGR`, plus quick navigation links in `src/templates/warehouse/list.html` and `src/templates/warehouse/detail.html`

**Checkpoint**: Schemas, repository, and navigation entrypoints ready — user story implementation can proceed.

---

## Phase 2: User Story 1 - Tra cứu đa tiêu chí tồn kho theo lô, tổng nhập/xuất/tồn từng dòng và nhật ký chứng từ (Priority: P1) 🎯 MVP

**Goal**: Cho phép `WHS`/`DSP`/`SAL`/`MGR` lọc đa tiêu chí (mã lô, khách hàng, khoảng ngày nhập đầu, trạng thái lô, đơn vận tải liên kết) có phân trang không trùng dòng, xem tách bạch `dự kiến / tổng nhập / tổng xuất / tồn hiện tại` không gộp khác đơn vị (`FAQ-WHS-001`), và xem nhật ký chứng từ hợp nhất (`GRN-` nhập, `GIN-` xuất, kiểm toán `BR-17`).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_inventory_service.py tests/contract/test_warehouse_inventory_api.py tests/integration/test_warehouse_inventory_workflow.py -k "us1" -v` — chứng minh 5 bộ lọc hoạt động chuẩn xác, không trùng lô khi 1 đơn vận tải gắn nhiều phiếu xuất, tách riêng `Kiện`/`Pallet`, và hiển thị đủ nhật ký chứng từ.

### Tests for User Story 1 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T004 [P] [US1] Write US1 unit tests in `tests/unit/test_warehouse_inventory_service.py` (5-criteria filtering individually and combined; non-deduplicated single lot row when 2+ outbound receipts link same transport order; per-line planned/inbound/outbound/stock reconciliation; strict `counting_unit` separation without mixing Kiện + Pallet; unified chronological `document_ledger` combining `WHS-02`, `WHS-03` & `BR-17`; rejection of `inbound_from > inbound_to` and XSS sanitization per `NFR-12`)
- [X] T005 [P] [US1] Write US1 contract API tests in `tests/contract/test_warehouse_inventory_api.py` covering `GET /api/v1/warehouse/inventory` (all 5 filter query params, pagination meta, 400 on inverted dates/invalid status) and `GET /api/v1/warehouse/inventory/{lot_code}` (200 detail, 404 missing lot)
- [X] T006 [P] [US1] Write US1 SSR integration test in `tests/integration/test_warehouse_inventory_workflow.py` covering `/warehouse-inventory` multi-filter search + form filter preservation on 400 date error + empty state (`bi-inbox`), and `/warehouse-inventory/{lot_code}` line stock reconciliation & unified document ledger table

### Implementation for User Story 1

- [X] T007 [US1] Implement US1 business logic (`search_inventory`, `get_inventory_detail`, filter sanitization/validation `inbound_from <= inbound_to`, strict `counting_unit` grouping, and unified `document_ledger` builder) in `src/services/warehouse_inventory_service.py`
- [X] T008 [US1] Implement US1 JSON endpoints (`GET /api/v1/warehouse/inventory`, `GET /api/v1/warehouse/inventory/{lot_code}`) in `src/api/v1/warehouse_inventory.py` and mount `warehouse_inventory_router` in `src/api/v1/api_router.py` per [warehouse-inventory-api.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/contracts/warehouse-inventory-api.md)
- [X] T009 [US1] Implement US1 SSR routes (`GET /warehouse-inventory`, `GET /warehouse-inventory/{lot_code}` with HTTP 400 filter retention) in `src/web/warehouse_inventory.py` and mount `web_warehouse_inventory_router` in `src/main.py` and `tests/conftest.py`
- [X] T010 [P] [US1] Create `src/templates/warehouse/inventory_list.html` (`0px`/`rounded-0` BMW Design System, 5-criteria filter form, `thead class="table-light"`, non-mixed unit totals column, `bi-inbox` empty state, pagination bar, GSAP entrance respecting `prefers-reduced-motion`)
- [X] T011 [P] [US1] Create `src/templates/warehouse/inventory_detail.html` (`0px`/`rounded-0`, 4-column stock reconciliation `Dự Kiến / Đã Nhập / Đã Xuất / Tồn Hiện Tại`, non-mixed unit totals card, unified document ledger table `GRN-` & `GIN-`, audit trail table `BR-17`)

**Checkpoint**: User Story 1 (MVP) is complete and passes all US1 tests independently.

---

## Phase 3: User Story 2 - Tuổi lưu kho của lô có tồn và đối chiếu giao nhận độc lập với vận tải (Priority: P2)

**Goal**: Tính chính xác `ngày nhập đầu` và `số ngày lịch đã lưu` theo múi giờ `Asia/Ho_Chi_Minh` cho lô đang có tồn (`stock > 0`) kèm chú thích bắt buộc **tuổi lô, không phải tuổi từng kiện và không phải cơ sở tính phí FIFO**; hiển thị đối chiếu liên kết vận tải đa-phiếu-một-đơn bảo đảm `WHS` và `DSP` xác nhận độc lập (`POL-WHS-001`), khóa liên kết sau `POSTED` và không tự tạo/đổi trạng thái chuyến.

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_inventory_service.py tests/contract/test_warehouse_inventory_api.py tests/integration/test_warehouse_inventory_workflow.py -k "us2" -v` — chứng minh tuổi lô `0` ngày cùng ngày vs `N` ngày lịch qua nửa đêm VN, lô hết tồn/chưa nhập không báo tuổi đang tồn, chú thích FIFO/kiện bắt buộc, nhiều phiếu xuất trỏ 1 đơn vận tải độc lập với `DSP` trip completion, và liên kết `POSTED` bất biến.

### Tests for User Story 2 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T012 [P] [US2] Write US2 unit tests in `tests/unit/test_warehouse_inventory_service.py` (calendar-day `lot_age_days` in `Asia/Ho_Chi_Minh`: `0` days same HCM date even across UTC midnight boundary, `N` calendar days later; `None` / non-aged label for depleted `stock == 0` or `WAITING_RECEIPT` lots; non-package/non-FIFO disclaimer always present; `transport_linkages` aggregating 2+ outbound receipts on 1 `FREIGHT` order; verifying lookup & WHS outbound confirmation leave `Trip.status` & `ServiceOrder` unchanged until `DSP` independently processes `TRN-03`)
- [X] T013 [P] [US2] Write US2 contract API tests in `tests/contract/test_warehouse_inventory_api.py` verifying `first_inbound_date_display`, `lot_age_days`, `age_disclaimer`, `transport_linkages` grouping multiple `GIN-` receipts under 1 `ORD-`, and `is_link_locked=True` when `POSTED`
- [X] T014 [P] [US2] Write US2 SSR integration test in `tests/integration/test_warehouse_inventory_workflow.py` verifying lot age badge & mandatory non-FIFO/non-package disclaimer on `/warehouse-inventory` and `/warehouse-inventory/{lot_code}`, multi-outbound-to-single-transport coordination card showing independent `WHS` vs `DSP` workflow status, and verifying `DSP` pickup confirmation updates trip view without breaking warehouse stock

### Implementation for User Story 2

- [X] T015 [US2] Enhance `src/services/warehouse_inventory_service.py` with `compute_lot_storage_age()` (`Asia/Ho_Chi_Minh` calendar-day calculation with injectable `now_utc` for deterministic verification), mandatory `AGE_DISCLAIMER`, and `transport_linkages` builder showing independent `WHS` & `DSP` statuses plus `is_link_locked`
- [X] T016 [P] [US2] Update `src/templates/warehouse/inventory_list.html` and `src/templates/warehouse/inventory_detail.html` to render `Ngày Nhập Đầu`, `Tuổi Lưu Kho (Ngày Lịch)` badge (`0 ngày` / `N ngày` / `Hết tồn` / `Chưa nhập`), explicit non-package/non-FIFO banner, and the `WHS <-> DSP` Transport Linkage Reconciliation table

**Checkpoint**: User Stories 1 AND 2 both pass independently.

---

## Phase 4: User Story 3 - Giới hạn phạm vi dữ liệu khách hàng cho `WHS`, phân quyền vai trò (`NFR-01`) và cô lập công khai (`BR-18`) (Priority: P3)

**Goal**: Đảm bảo chi tiết vận tải hiển thị cho `WHS` chỉ chứa dữ liệu điều phối giao nhận cần thiết (không mở quyền xem danh mục toàn bộ khách hàng hay giá/tài chính), thực thi phân quyền đọc `WHS`/`DSP`/`SAL`/`MGR` vs chặn `FIN`/`ADM`/ẩn danh (`NFR-01`), và cô lập hoàn toàn khỏi `PUB-04` (`BR-18`).

**Independent Test**: Chạy `python -m pytest tests/unit/test_warehouse_inventory_service.py tests/contract/test_warehouse_inventory_api.py tests/integration/test_warehouse_inventory_workflow.py -k "us3" -v` — chứng minh least-privilege DTO, `WHS` bị chặn 403 trên `/api/v1/sales/customers` & `/sales/customers`, ma trận RBAC 7 actor trên `WHS-04`, và `PUB-04` `BR-18` zero leak.

### Tests for User Story 3 (TDD — Write FIRST, verify FAIL before implementation) ⚠️

- [X] T017 [P] [US3] Write US3 unit & API RBAC tests in `tests/unit/test_warehouse_inventory_service.py` and `tests/contract/test_warehouse_inventory_api.py` (verifying `WarehouseTransportLinkageItem` omits `locked_amount_vnd`, `tax_code`, `email`, `phone`, and unlinked customers; full RBAC matrix for `WHS`, `DSP`, `SAL`, `MGR` 200 vs `FIN`, `ADM` 403 vs unauthenticated 401; verifying `WHS` receives 403 on `GET /api/v1/sales/customers`)
- [X] T018 [P] [US3] Write US3 SSR RBAC & `PUB-04` `BR-18` integration tests in `tests/integration/test_warehouse_inventory_workflow.py` (`WHS`/`DSP`/`SAL`/`MGR` 200 read-only on `/warehouse-inventory*`; `FIN`/`ADM` 403; anonymous 303 redirect `/login`; `WHS` 403 on `/sales/customers`; `PUB-04` `/api/v1/public/lookup` + `/lookup` zero leak of `lot_age_days`, stock totals, `GRN-`/`GIN-`, or transport order codes)

### Implementation for User Story 3

- [X] T019 [US3] Audit and enforce strict least-privilege field allowlist in `src/services/warehouse_inventory_service.py` (`WarehouseTransportLinkageItem` & `WarehouseInventorySummaryItem` excluding all pricing/billing/customer directory PII) and confirm RBAC guards in `src/api/v1/warehouse_inventory.py` & `src/web/warehouse_inventory.py` (`NFR-01`)
- [X] T020 [P] [US3] Audit `src/services/progress_lookup_service.py` (`PUB-04`) and `src/templates/warehouse/inventory_*.html` to ensure zero customer financial leaks and read-only enforcement across roles

**Checkpoint**: All user stories (US1, US2, US3) pass independent and combined test suites.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Design system audit, code hygiene, full regression test verification, OpenAPI check, and knowledge graph update.

- [X] T021 [P] Audit BMW `0px` Design System (`rounded-0`, `#1c69d4`/`#e2e8f0`, Bootstrap Icons 1.11+, `thead class="table-light"`, `bi-inbox` empty states) across `src/templates/warehouse/inventory_*.html`, `list.html`, `detail.html`, and `base.html`
- [X] T022 [P] Audit codebase for zero `print()` statements and full `get_logger(...)` usage across `WHS-04` Python files
- [X] T023 Run complete `WHS-04` tests and full `python -m pytest` regression suite
- [X] T024 Validate Swagger `/docs` endpoint schemas (`/api/v1/warehouse/inventory*`) and execute [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/quickstart.md) smoke checks
- [X] T025 Run `graphify update .` to synchronize the project knowledge graph with `WHS-04`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup & Foundational)**: `T001` -> `T002`, `T003` parallel. **Blocks all User Stories.**
- **Phase 2 (US1 - MVP)**: Depends on Phase 1. Tests `T004`–`T006` parallel first -> `T007` service -> `T008` API & `T009` SSR -> `T010`/`T011` templates.
- **Phase 3 (US2)**: Depends on Phase 1 & US1 service/templates (`T012`–`T014` parallel first -> `T015` service -> `T016` templates).
- **Phase 4 (US3)**: Depends on US1 & US2 being active (`T017`–`T018` parallel -> `T019` & `T020`).
- **Phase 5 (Polish)**: `T021`–`T025` after US1–US3 pass.

### Parallel Opportunities

- Phase 1: `T002` + `T003` after `T001`
- US1: (`T004` + `T005` + `T006`), then `T008` + `T009`, then `T010` + `T011`
- US2: (`T012` + `T013` + `T014`), then `T016`
- US3: (`T017` + `T018`), then `T019` + `T020`
- Polish: `T021` + `T022`

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (`T001`–`T003`).
2. Complete Phase 2 (`T004`–`T011`).
3. **STOP & VALIDATE**: Run US1 tests confirming 5-criteria filtering, non-dedup transport queries, separate unit totals, and unified ledger.

### Incremental Delivery

1. Setup & Foundational (`T001`–`T003`) -> Shared contracts & query layer ready.
2. US1 (`T004`–`T011`) -> Core multi-criteria inventory lookup & ledger MVP.
3. US2 (`T012`–`T016`) -> Calendar-day lot age (`Asia/Ho_Chi_Minh`) + non-FIFO disclaimer + `WHS <-> DSP` transport linkage view.
4. US3 (`T017`–`T020`) -> Least-privilege transport scope + `NFR-01` RBAC + `PUB-04` `BR-18` isolation.
5. Polish (`T021`–`T025`) -> Audits, full `pytest`, `/docs`, `graphify update .`.

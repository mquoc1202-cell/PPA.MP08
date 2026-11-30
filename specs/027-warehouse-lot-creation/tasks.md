---

description: "Task list for WHS-01 — Tạo lô hàng từ đơn kho (Warehouse Lot Creation & Preparation)"
---

# Tasks: WHS-01 — Tạo lô hàng từ đơn kho (Warehouse Lot Creation & Preparation)

**Input**: Design documents from `/specs/027-warehouse-lot-creation/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/data-model.md), [warehouse-lots-api.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/contracts/warehouse-lots-api.md), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án Principle IV (TDD) — viết unit test, contract API test và integration SSR/E2E test trước khi triển khai từng User Story.

**Organization**: Tasks được nhóm theo 3 User Stories (`US1`, `US2`, `US3`) để từng story có thể triển khai và kiểm định độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể thực thi song song (khác file, không phụ thuộc task chưa hoàn tất)
- **[Story]**: Nhãn User Story (`[US1]`, `[US2]`, `[US3]`) cho các phase nghiệp vụ

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Kiểm tra baseline đơn dịch vụ (`SAL-06`, `SAL-09`) và điều hướng công khai `/warehouse` (`PUB-01`) trước khi mở rộng phân hệ kho.

- [X] T001 Verify baseline regression suite for existing `WAREHOUSE` order creation & public website passes (`pytest tests/unit/test_service_order_service.py tests/integration/test_sales_orders_workflow.py tests/integration/test_public_website.py -v`) confirming `/warehouse` remains intact for `PUB-01`
- [X] T002 Verify router registration pattern in `src/api/v1/api_router.py`, `src/main.py`, and role navigation structure in `src/templates/base.html`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Hạ tầng model, SQLite auto-migration, Pydantic DTOs và Repository layer dùng chung cho toàn bộ `US1`, `US2`, `US3`.

**⚠️ CRITICAL**: Không bắt đầu User Story trước khi Phase 2 hoàn tất.

- [X] T003 [P] Extend `WarehouseLot` & `WarehouseLotLine` SQLAlchemy models with WHS-01 preparation and line-lock columns (cites `specs/027-warehouse-lot-creation/data-model.md`: `WarehouseLot.storage_requirements`, `WarehouseLot.handling_notes`, `WarehouseLot.prepared_by_user_id`, `WarehouseLot.prepared_by_username`, `WarehouseLot.prepared_at`, `WarehouseLot.preparation_idempotency_key`, `WarehouseLot.version`, `WarehouseLotLine.item_code`, `WarehouseLotLine.has_transactions`) in `src/models/warehouse_lot.py`
- [X] T004 [P] Create `WarehouseLotAuditLog` and `WarehouseAuditAction` immutable `BR-17` audit model (cites `specs/027-warehouse-lot-creation/data-model.md`: `WarehouseLotAuditLog.warehouse_lot_id`, `WarehouseLotAuditLog.action`, `WarehouseLotAuditLog.previous_status`, `WarehouseLotAuditLog.new_status`, `WarehouseLotAuditLog.actor_user_id`, `WarehouseLotAuditLog.actor_username`, `WarehouseLotAuditLog.actor_role`, `WarehouseLotAuditLog.change_summary`, `WarehouseLotAuditLog.created_at`) in `src/models/warehouse_lot_audit.py`
- [X] T005 [P] Define WHS-01 Pydantic validation and projection DTOs (cites `specs/027-warehouse-lot-creation/data-model.md`: `WarehouseLotLineInput.item_code`, `WarehouseLotLineInput.item_description`, `WarehouseLotLineInput.counting_unit`, `WarehouseLotLineInput.planned_quantity`, `WarehouseLotCreateRequest.order_code`, `WarehouseLotCreateRequest.customer_id`, `WarehouseLotCreateRequest.expected_inbound_time`, `WarehouseLotCreateRequest.expected_outbound_time`, `WarehouseLotCreateRequest.storage_requirements`, `WarehouseLotCreateRequest.handling_notes`, `WarehouseLotCreateRequest.lines`, `WarehouseLotCreateRequest.idempotency_key`, `WarehouseLotUpdateRequest`, `WarehouseLotLineUpdateRequest`, `WarehousePendingOrderItem`, `WarehouseLotLineItem`, `WarehouseUnitTotalItem`, `WarehouseLotAuditItem`, `WarehouseLotSummaryItem`, `WarehouseLotDetail`) in `src/schemas/warehouse.py`
- [X] T006 Export `WarehouseLotAuditLog` & `WarehouseAuditAction` in `src/models/__init__.py`, add SQLite startup auto-migration for `warehouse_lots` and `warehouse_lot_lines` new columns in `src/main.py`, and implement `WarehouseRepository` (1-1 order lookup, paginated search, lot/line lock updates, audit append) in `src/repositories/warehouse_repo.py`

**Checkpoint**: Hạ tầng DB, auto-migration, DTO và Repository cho `WHS-01` sẵn sàng.

---

## Phase 3: User Story 1 — Khởi tạo/tiếp nhận hồ sơ lô 1-1 từ đơn kho `CONFIRMED` với tồn bằng `0` (Priority: P1) 🎯 MVP

**Goal**: Cho phép `WHS` tạo hoặc chuẩn bị đúng 1 hồ sơ lô `WAITING_RECEIPT` từ mỗi đơn kho `CONFIRMED` (chưa `CANCELLED`/`COMPLETED`), khóa khách hàng đúng theo đơn, giữ tồn thực tế bằng `0` trên mọi dòng, chống tạo trùng/đồng thời (`NFR-05` + `_WAREHOUSE_LOCK`), và ghi nhận `BR-17`.

**Independent Test**: Đơn kho `CONFIRMED` -> `WHS` tạo/chuẩn bị lô với mã hàng, đơn vị đếm, số lượng dự kiến `> 0`, yêu cầu bảo quản -> tạo đúng 1 lô `WAITING_RECEIPT` gắn khách hàng gốc với `current_stock_quantity == 0` trên mọi dòng; tạo lặp hoặc `ThreadPoolExecutor` đồng thời không sinh lô thứ hai (`idempotent_replay=True`); gán khách khác hoặc dùng đơn `RENTAL`/`FREIGHT`/`CANCELLED`/`COMPLETED` bị chặn `400`.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T007 [P] [US1] Create `tests/unit/test_warehouse_lot_service.py` covering `create_or_prepare_lot` 1-1 happy path (new lot and auto-seeded `SAL-06` lot preparation without duplicating), `current_stock_quantity == 0` enforcement, wrong customer rejection (`BR-10`), invalid order type/status rejection (`FREIGHT`/`RENTAL`/`CANCELLED`/`COMPLETED`), `idempotency_key` replay, `ThreadPoolExecutor` concurrency race, and `BR-17` audit logs
- [X] T008 [P] [US1] Create `tests/contract/test_warehouse_lot_api.py` asserting `POST /api/v1/warehouse/lots` (`201`/`200` with `meta.idempotent_replay`, `400` wrong customer/service/status/schedule/XSS, `404` missing order) and verifying zero duplicate lots created on replay
- [X] T009 [P] [US1] Create `tests/integration/test_warehouse_lot_workflow.py` verifying SSR `POST /warehouse-lots/create` happy path (`303 -> ?created=1`), duplicate submit `?replay=1`, and `400` validation error form retention

### Implementation for User Story 1

- [X] T010 [US1] Implement `WarehouseService` core `create_or_prepare_lot`, `_compute_unit_totals`, `_format_detail`, `_WAREHOUSE_LOCK` 1-1 atomicity, strict customer lock, and `WarehouseLotAuditLog` recording in `src/services/warehouse_service.py`
- [X] T011 [P] [US1] Implement `POST /api/v1/warehouse/lots` endpoint (`WHS`-only role guard, `meta.idempotent_replay`) in `src/api/v1/warehouse.py` and register `warehouse_router` in `src/api/v1/api_router.py`
- [X] T012 [P] [US1] Implement SSR `POST /warehouse-lots/create` and `?created=1`/`?replay=1` feedback in `src/web/warehouse.py`, mount `web_warehouse_router` in `src/main.py`, and render lot creation/preparation form on `src/templates/warehouse/list.html` and detail view skeleton on `src/templates/warehouse/detail.html`

**Checkpoint**: User Story 1 (MVP) hoàn chỉnh và PASS 100%.

---

## Phase 4: User Story 2 — Quản lý dòng hàng dự kiến, yêu cầu bảo quản & khóa mã/đơn vị sau giao dịch (Priority: P2)

**Goal**: Cho phép `WHS` bổ sung/chỉnh sửa dòng hàng (`item_code`, `item_description`, `counting_unit`, `planned_quantity`) và yêu cầu bảo quản/ghi chú tiếp nhận trước khi phát sinh giao dịch; một khi dòng đã có giao dịch (`has_transactions=True`) thì khóa `item_code` & `counting_unit`, chỉ cho thêm dòng hàng mới; và tách riêng tổng số lượng theo từng đơn vị đếm (không gộp `Kiện` + `Pallet`).

**Independent Test**: Trước giao dịch (`has_transactions=False`): sửa `item_code`, `counting_unit`, `planned_quantity`, `storage_requirements`, thêm dòng đơn vị mới `Pallet` -> cập nhật thành công, `unit_totals` tách riêng `Kiện` và `Pallet`, `current_stock_quantity == 0`. Khi đánh dấu dòng `has_transactions=True`: sửa `item_code`/`counting_unit` bị chặn `400`, trong khi `POST .../lines` thêm dòng mới vẫn thành công với tồn ban đầu `0`; khóa mọi sửa đổi khi lô `COMPLETED`/`CANCELLED`.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T013 [P] [US2] Extend `tests/unit/test_warehouse_lot_service.py` testing `update_lot_details`, `add_lot_line`, and `update_lot_line`: pre-transaction flexibility, duplicate `item_code` rejection, `has_transactions=True` locking of `item_code` & `counting_unit` while allowing new line addition, terminal `COMPLETED`/`CANCELLED` lock, optimistic `version` `ConflictError`, and strict non-mixing `unit_totals`
- [X] T014 [P] [US2] Extend `tests/contract/test_warehouse_lot_api.py` testing `PATCH /api/v1/warehouse/lots/{lot_code}`, `POST /api/v1/warehouse/lots/{lot_code}/lines`, and `PATCH /api/v1/warehouse/lots/{lot_code}/lines/{line_id}` (`200`/`201`, `400` locked `item_code`/`counting_unit` or duplicate `item_code`, `409` stale version)
- [X] T015 [P] [US2] Extend `tests/integration/test_warehouse_lot_workflow.py` verifying SSR update lot storage requirements/handling notes, add line, update pre-transaction line vs post-transaction locked UI + `400`/`409` form retention, and per-unit totals separation

### Implementation for User Story 2

- [X] T016 [US2] Implement `update_lot_details`, `add_lot_line`, and `update_lot_line` with `has_transactions` identity locking, customer immutability, `version` lock, and `BR-17` audit events in `src/services/warehouse_service.py`
- [X] T017 [P] [US2] Mount `PATCH /api/v1/warehouse/lots/{lot_code}`, `POST /api/v1/warehouse/lots/{lot_code}/lines`, and `PATCH /api/v1/warehouse/lots/{lot_code}/lines/{line_id}` in `src/api/v1/warehouse.py`
- [X] T018 [P] [US2] Mount SSR `POST /warehouse-lots/{lot_code}/update`, `POST /warehouse-lots/{lot_code}/lines`, and `POST /warehouse-lots/{lot_code}/lines/{line_id}/update` with `400`/`409` form retention in `src/web/warehouse.py`, and render storage notes editor, per-unit totals summary, and pre/post-transaction line table/forms in `src/templates/warehouse/detail.html`

**Checkpoint**: User Stories US1 và US2 PASS 100%.

---

## Phase 5: User Story 3 — Danh sách đơn kho & lô, xem trước bảo quản, phân quyền `NFR-01` & cô lập `PUB-04` (Priority: P3)

**Goal**: Cung cấp tra cứu danh sách đơn kho `CONFIRMED` chờ nhận và hồ sơ lô (tìm theo mã, khách hàng, lọc trạng thái, phân trang `NFR-06`), xem trước yêu cầu bảo quản/ghi chú trước khi nhận, cưỡng chế RBAC (`WHS` ghi vs `SAL`/`MGR`/`DSP` chỉ đọc vs `FIN`/`ADM`/anon `401`/`403`), gắn menu điều hướng trên `base.html`, và bảo đảm `PUB-04` không lộ dữ liệu kho nội bộ (`BR-18`).

**Independent Test**: Kiểm tra danh sách phân trang/tìm/lọc trên API & `/warehouse-lots`; ma trận quyền `401`/`403` cho anon/`SAL`/`MGR`/`DSP`/`FIN`/`ADM` trên mọi endpoint ghi của WHS-01; `SAL`/`MGR`/`DSP` thấy giao diện chi tiết lô + ghi chú bảo quản ở chế độ chỉ đọc; tra cứu công khai `PUB-04` cho đơn kho không làm rò rỉ `item_code`, yêu cầu bảo quản, ghi chú tiếp nhận hay tồn dòng hàng (`BR-18`).

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T019 [P] [US3] Extend `tests/unit/test_warehouse_lot_service.py` testing `list_pending_warehouse_orders` and `list_warehouse_lots` pagination/filtering/search (`NFR-06`) and `PermissionDeniedError` RBAC matrix across all roles (`WHS` write vs `SAL`/`MGR`/`DSP` read-only vs `FIN`/`ADM`)
- [X] T020 [P] [US3] Extend `tests/contract/test_warehouse_lot_api.py` covering `GET /api/v1/warehouse/orders-pending`, `GET /api/v1/warehouse/lots`, `GET /api/v1/warehouse/lots/{lot_code}` (`200`, `404`), and full `401`/`403` RBAC matrix across anonymous, `WHS`, `SAL`, `MGR`, `DSP`, `FIN`, `ADM`
- [X] T021 [P] [US3] Extend `tests/integration/test_warehouse_lot_workflow.py` verifying navbar `/warehouse-lots` visibility (`WHS`/`SAL`/`MGR`/`DSP`), SSR search/status filter & pagination (`NFR-06`), read-only storage preview for `SAL`/`MGR`/`DSP`, `403` on non-`WHS` SSR POSTs, public `/warehouse` (`PUB-01`) remaining unaffected, and `PUB-04` `/api/v1/public/lookup` hiding all internal warehouse lot secrets (`BR-18`)

### Implementation for User Story 3

- [X] T022 [US3] Implement `list_pending_warehouse_orders`, `list_warehouse_lots`, and `get_lot_detail` with `NFR-06` pagination/search/filter and `NFR-01` read/write assertions in `src/services/warehouse_service.py`
- [X] T023 [P] [US3] Mount `GET /api/v1/warehouse/orders-pending`, `GET /api/v1/warehouse/lots`, and `GET /api/v1/warehouse/lots/{lot_code}` in `src/api/v1/warehouse.py`
- [X] T024 [P] [US3] Implement SSR `GET /warehouse-lots` & `GET /warehouse-lots/{lot_code}` read access & filter state in `src/web/warehouse.py`, build complete `src/templates/warehouse/list.html` (`0px`, `thead class="table-light"`, `bi-inbox` empty states), and add `Kho Trung Chuyển` (`/warehouse-lots`) link in `src/templates/base.html`

**Checkpoint**: Cả 3 User Stories (`US1`, `US2`, `US3`) hoạt động độc lập và PASS 100%.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm định hồi quy toàn repo, tuân thủ `AGENTS.md` / Hiến pháp v1.2.1, smoke test `/openapi.json` & `/warehouse` public, và cập nhật `graphify`.

- [X] T025 Run dedicated `WHS-01` test suite (`pytest tests/unit/test_warehouse_lot_service.py tests/contract/test_warehouse_lot_api.py tests/integration/test_warehouse_lot_workflow.py -v`) and full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T026 Run `AGENTS.md` compliance checks: verify zero `print()` in `src/`, strict `-W error::UserWarning` `/openapi.json` smoke check mounting all `/api/v1/warehouse/*` routes, audit `0px` UI rules on `src/templates/warehouse/list.html` & `detail.html`, and validate all scenarios in `specs/027-warehouse-lot-creation/quickstart.md`
- [X] T027 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay (`T001` -> `T002`).
- **Foundational (Phase 2)**: Chặn toàn bộ User Stories (`T003`–`T005` song song -> `T006`).
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T006`). Tests `T007`–`T009` viết song song trước -> `T010` -> `T011`/`T012` song song.
- **User Story 2 (Phase 4)**: Phụ thuộc `US1` (`T010`–`T012`). Tests `T013`–`T015` viết song song trước -> `T016` -> `T017`/`T018` song song.
- **User Story 3 (Phase 5)**: Phụ thuộc `US1`/`US2` (`T016`–`T018`). Tests `T019`–`T021` viết song song trước -> `T022` -> `T023`/`T024` song song.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T024`.

### Parallel Opportunities

- **Phase 2**: `T003` (`warehouse_lot.py`), `T004` (`warehouse_lot_audit.py`), `T005` (`schemas/warehouse.py`).
- **Phase 3 (US1)**: `T007`–`T009` (TDD tests); `T011` + `T012` (API + Web/Templates).
- **Phase 4 (US2)**: `T013`–`T015` (TDD tests); `T017` + `T018` (API + Web/Templates).
- **Phase 5 (US3)**: `T019`–`T021` (TDD tests); `T023` + `T024` (API + List/Nav SSR).

---

## Parallel Example: User Story 1

```text
# Song song viết 3 bộ test TDD cho US1:
- T007 [P] [US1] tests/unit/test_warehouse_lot_service.py
- T008 [P] [US1] tests/contract/test_warehouse_lot_api.py
- T009 [P] [US1] tests/integration/test_warehouse_lot_workflow.py

# Sau khi T010 hoàn tất Service, chạy song song API và SSR:
- T011 [P] [US1] src/api/v1/warehouse.py + src/api/v1/api_router.py
- T012 [P] [US1] src/web/warehouse.py + src/main.py + src/templates/warehouse/
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Setup + Foundational (`T001`–`T006`).
2. Hoàn thành User Story 1 (`T007`–`T012`) và kiểm định độc lập việc tạo/chuẩn bị lô 1-1 từ đơn kho `CONFIRMED` với tồn ban đầu `0`.

### Incremental Delivery

1. Thêm User Story 2 (`T013`–`T018`) -> chỉnh sửa dòng hàng/yêu cầu bảo quản trước giao dịch, khóa mã/đơn vị sau giao dịch, và tách tổng từng đơn vị.
2. Thêm User Story 3 (`T019`–`T024`) -> tra cứu phân trang/tìm/lọc, ma trận RBAC `NFR-01`, menu điều hướng `base.html`, và cô lập `PUB-04` (`BR-18`).
3. Chạy Phase 6 (`T025`–`T027`) -> toàn repo pytest + kiểm tra tuân thủ + `graphify update .`.

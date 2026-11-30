# Tasks: Điều chỉnh chứng từ kho đã xác nhận (WHS-05)

**Input**: Design documents from `/specs/031-warehouse-document-adjustment/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/data-model.md), [warehouse-adjustment-api.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/contracts/warehouse-adjustment-api.md)

**Tests**: Required by Constitution Principle III (Strict TDD — write tests FIRST and verify RED before implementing each story).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: `US1`, `US2`, `US3`

---

## Phase 1: Setup & Shared Infrastructure

**Purpose**: Chuẩn bị tiện ích kiểm tra tệp dùng chung `NFR-07`, mở rộng audit enum `BR-17` và gắn điều hướng giao diện WHS-05.

- [X] T001 Extract or share backend `PDF`/`JPG`/`PNG` (`<= 5 MB`) magic-byte validation and safe UUID disk storage helpers in `src/core/warehouse_evidence.py` and wire `src/services/warehouse_inbound_service.py` to reuse them without duplicating logic
- [X] T002 [P] Extend `WarehouseAuditAction` and `ck_warehouse_lot_audit_action_valid` check constraint with `ADJUSTMENT_REQUESTED`, `ADJUSTMENT_APPROVED`, `ADJUSTMENT_REJECTED` per [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/data-model.md) (`WarehouseLotAuditLog` updates) in `src/models/warehouse_lot_audit.py`
- [X] T003 [P] Add `Điều Chỉnh Kho` nav item (`/warehouse-adjustments`) in `src/templates/base.html` and WHS-05 shortcut link on lot dossier in `src/templates/warehouse/detail.html`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Xây dựng mô hình dữ liệu `WarehouseAdjustmentReceipt`, hợp đồng Pydantic và tầng Repository (khoá & atomic SQL) trước khi triển khai các User Stories.

- [X] T004 Create `WarehouseAdjustmentReceipt`, `AdjustmentType`, and `AdjustmentStatus` implementing all fields and source-consistency constraints cited in [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/data-model.md) (`WarehouseAdjustmentReceipt.adjustment_code`, `.warehouse_lot_id`, `.service_order_id`, `.adjustment_type`, `.source_inbound_receipt_id`, `.source_inbound_line_id`, `.source_outbound_receipt_id`, `.source_outbound_line_id`, `.warehouse_lot_line_id`, `.item_code_snapshot`, `.item_description_snapshot`, `.counting_unit_snapshot`, `.adjustment_quantity`, `.status`, `.reason`, `.evidence_orig_filename`, `.evidence_stored_filename`, `.evidence_mime_type`, `.evidence_size_bytes`, `.requested_at`, `.requested_by_user_id`, `.requested_by_username`, `.request_idempotency_key`, `.decided_by_user_id`, `.decided_by_username`, `.decided_at`, `.decision_note`, `.decision_idempotency_key`, `.version`, `.created_at`, `.updated_at`) in `src/models/warehouse_adjustment.py`; add `WarehouseLot.adjustment_receipts` relationship in `src/models/warehouse_lot.py`; export new types in `src/models/__init__.py`
- [X] T005 [P] Create Pydantic request/response and filter schemas (`AdjustmentType`, `AdjustmentStatus`, `AdjustmentCreateRequest`, `AdjustmentApproveRequest`, `AdjustmentRejectRequest`, `AdjustmentQueueFilter`, `AdjustableSourceLineOption`, `AdjustmentSummaryItem`, `AdjustmentDetail`) matching field bounds and `NFR-12` XSS checks in [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/data-model.md) in `src/schemas/warehouse_adjustment.py`
- [X] T006 Create `WarehouseAdjustmentRepository` for source `GRN-`/`GIN-` `POSTED` retrieval, cumulative approved adjustment summation per source line, `count_pending_adjustments` (ready for `WHS-06`), paginated queue filtering, CAS status/version transitions (`PENDING -> POSTED | REJECTED`), atomic stock/received/issued SQL updates (`WarehouseLotLine.current_stock_quantity`, `.total_received_quantity`, `.total_issued_quantity` per `data-model.md`), and `BR-17` audit inserts in `src/repositories/warehouse_adjustment_repo.py`

**Checkpoint**: Database model, schemas, and locked repository ready — User Story phases can execute via TDD.

---

## Phase 3: User Story 1 - WHS đề nghị chứng từ điều chỉnh (Priority: P1) 🎯 MVP

**Goal**: Cho phép `WHS` liệt kê dòng nguồn `POSTED` còn điều chỉnh được của đơn `IN_PROGRESS` / lô `IN_STORAGE` và lập đề nghị `PENDING` (giảm nhập thừa hoặc hoàn nhập xuất thừa) kèm lý do + bằng chứng tùy chọn mà chưa thay đổi tồn kho.

**Independent Test**: Chạy kiểm thử US1 độc lập xác minh `WHS` lập được `ADJ-` `PENDING` cho `INBOUND_DECREASE` và `OUTBOUND_RETURN`, từ chối ngay khi vượt phần còn lại của nguồn hoặc vượt tồn hiện tại (`NEG-13`), từ chối đơn `COMPLETED`/`CANCELLED`/phiếu `DRAFT`, và từ chối tệp sai định dạng/quá `5 MB` (`NFR-07`).

### Tests for User Story 1 (TDD — Write FIRST, Verify RED) ⚠️

- [X] T007 [P] [US1] Write US1 unit tests covering valid `PENDING` proposal (`INBOUND_DECREASE` & `OUTBOUND_RETURN`), source immutability (`BR-11`), zero pre-approval stock impact, `BR-12` over-source & `NEG-13` negative-stock rejection at proposal time, `COMPLETED`/`CANCELLED`/`DRAFT` blocking, and `NFR-07` evidence validation in `tests/unit/test_warehouse_adjustment_service.py`
- [X] T008 [P] [US1] Write US1 contract tests for `GET /api/v1/warehouse/lots/{lot_code}/adjustments/sources`, `POST /api/v1/warehouse/lots/{lot_code}/adjustments`, `GET /api/v1/warehouse/adjustments`, `GET /api/v1/warehouse/adjustments/{adjustment_code}`, and `POST/GET .../evidence` (`201`/`200`/`400`/`404`) in `tests/contract/test_warehouse_adjustment_api.py`
- [X] T009 [P] [US1] Write US1 SSR integration tests for `/warehouse-lots/{lot_code}/adjustments/new` & `POST` submission (including multipart evidence upload and HTTP `400` input retention) and `/warehouse-adjustments` list in `tests/integration/test_warehouse_adjustment_workflow.py`

### Implementation for User Story 1

- [X] T010 [US1] Implement `WarehouseAdjustmentService` US1 methods (`list_adjustable_sources`, `create_adjustment_proposal`, `upload_evidence`, `get_evidence_file`, `list_adjustments`, `list_lot_adjustments`, `get_adjustment_detail`) with `BR-12`/`NFR-07`/`NFR-05` `request_idempotency_key`/`BR-17` logging in `src/services/warehouse_adjustment_service.py`
- [X] T011 [US1] Implement US1 JSON API endpoints (`GET .../sources`, `POST .../lots/{lot_code}/adjustments`, `GET /adjustments`, `GET .../lots/{lot_code}/adjustments`, `GET /adjustments/{code}`, `POST/GET .../evidence`) in `src/api/v1/warehouse_adjustments.py` and mount in `src/api/v1/api_router.py`
- [X] T012 [US1] Implement US1 SSR routes (`GET /warehouse-adjustments`, `GET/POST /warehouse-lots/{lot_code}/adjustments/new`, `GET .../evidence`) in `src/web/warehouse_adjustments.py`, mount in `src/main.py` and `tests/conftest.py` (`test_app`), and build `0px` Jinja2 templates `src/templates/warehouse/adjustments_list.html` and `src/templates/warehouse/adjustment_form.html`

**Checkpoint**: User Story 1 MVP functional and passing all US1 tests independently.

---

## Phase 4: User Story 2 - MGR phê duyệt hoặc từ chối điều chỉnh (Priority: P2)

**Goal**: Cho phép `MGR` xử lý hàng đợi `PENDING` để **Chấp nhận (`POSTED`)** — tái kiểm tra `BR-12` nguyên tử dưới khóa `_WAREHOUSE_LOCK` và cập nhật tồn một lần duy nhất — hoặc **Từ chối (`REJECTED`)** kèm lý do bắt buộc mà không ảnh hưởng tồn/nguồn.

**Independent Test**: Chạy kịch bản `NEG-13` (`100` nhập, `80` xuất, hoàn nhập `5` từ xuất -> tồn lên `25`), kiểm tra tái duyệt cùng `decision_idempotency_key`, kiểm tra từ chối giữ nguyên tồn và kiểm tra xung đột khi hai đề nghị cùng nhắm vào một nguồn vượt giới hạn lúc duyệt.

### Tests for User Story 2 (TDD — Write FIRST, Verify RED) ⚠️

- [X] T013 [P] [US2] Write US2 unit tests covering `NEG-13` `MGR` approval (`OUTBOUND_RETURN` 5 -> stock `20->25`, `INBOUND_DECREASE` stock check), atomic rejection when stock/source drops before approval, `idempotent_replay` double-approve protection (`NFR-05`), concurrent competing proposals, and `MGR` rejection with mandatory reason in `tests/unit/test_warehouse_adjustment_service.py`
- [X] T014 [P] [US2] Write US2 contract tests for `POST /api/v1/warehouse/adjustments/{adjustment_code}/approve` and `/reject` (`200`, `400`, `409`, `meta.idempotent_replay`) in `tests/contract/test_warehouse_adjustment_api.py`
- [X] T015 [P] [US2] Write US2 SSR workflow tests for `GET /warehouse-adjustments/{adjustment_code}`, `MGR` approve/reject form actions, and `400` validation retention on missing reject note in `tests/integration/test_warehouse_adjustment_workflow.py`

### Implementation for User Story 2

- [X] T016 [US2] Implement `approve_adjustment` and `reject_adjustment` in `src/services/warehouse_adjustment_service.py` enforcing `_WAREHOUSE_LOCK`, CAS `version`, `BR-12` re-validation, atomic stock updates (`WarehouseLotLine.current_stock_quantity`, `.total_received_quantity`, `.total_issued_quantity`), `decision_idempotency_key` replay, and `BR-17` audit records
- [X] T017 [US2] Add `POST /api/v1/warehouse/adjustments/{adjustment_code}/approve` and `/reject` endpoints in `src/api/v1/warehouse_adjustments.py`
- [X] T018 [US2] Add SSR `GET /warehouse-adjustments/{adjustment_code}` and `POST .../approve`, `POST .../reject` handlers in `src/web/warehouse_adjustments.py` and build `0px` detail & MGR decision view in `src/templates/warehouse/adjustment_detail.html`

**Checkpoint**: User Stories 1 & 2 both work end-to-end with atomic `BR-12` guarantees.

---

## Phase 5: User Story 3 - Sổ chứng từ WHS-04, đếm PENDING & Phân quyền (Priority: P3)

**Goal**: Hợp nhất chứng từ điều chỉnh vào sổ chứng từ `WHS-04` (`document_ledger`) để tái tính khớp tồn, phơi bày `pending_count` cho `WHS-06`, và kiểm chứng đầy đủ ma trận RBAC (`WHS` lập / `MGR` duyệt / `SAL`+`DSP` xem / `FIN`+`ADM`+ẩn danh bị chặn) cùng cô lập `PUB-04` (`BR-18`).

**Independent Test**: Mở `/warehouse-inventory/{lot_code}` & API tương ứng sau `GRN + GIN + ADJ` xác nhận tái dựng đúng tồn; kiểm tra toàn bộ 7 vai trò qua API & SSR; kiểm tra `PUB-04` không rò rỉ dữ liệu `ADJ-`.

### Tests for User Story 3 (TDD — Write FIRST, Verify RED) ⚠️

- [X] T019 [P] [US3] Write US3 contract tests covering 7-actor RBAC matrix (`WHS` cannot self-approve `403`, single-role `MGR` cannot propose `403`, `SAL`/`DSP` read-only `200`, `FIN`/`ADM` `403`, anonymous `401`/`303`), evidence download permission checks, and `pending_count` metadata on `/lots/{lot_code}/adjustments` in `tests/contract/test_warehouse_adjustment_api.py`
- [X] T020 [P] [US3] Write US3 end-to-end `WHS-04` unified `document_ledger` reconciliation test (`GRN +100`, `GIN -80`, `ADJ +5` -> stock `25`) and `PUB-04` (`BR-18`) zero-leak integration test in `tests/integration/test_warehouse_adjustment_workflow.py`

### Implementation for User Story 3

- [X] T021 [US3] Extend `WarehouseDocumentLedgerItem` (`doc_type` Literal `"ADJUSTMENT"`, `stock_delta_display`, `source_receipt_code` per [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/data-model.md)) in `src/schemas/warehouse_inventory.py`, eager-load `adjustment_receipts` in `src/repositories/warehouse_inventory_repo.py`, and include adjustments in `_build_document_ledger` in `src/services/warehouse_inventory_service.py`
- [X] T022 [US3] Render `ADJUSTMENT` rows (type badge, stock delta, source receipt ref, MGR decision, link to `/warehouse-adjustments/{code}`) in `src/templates/warehouse/inventory_detail.html` and lot-level adjustments summary & `pending_adjustment_count` banner in `src/templates/warehouse/detail.html`

**Checkpoint**: All 3 user stories independently tested and integrated cleanly with WHS-01..04 and ready for WHS-06.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Rà soát chất lượng mã nguồn, tài liệu OpenAPI, toàn bộ bộ test hồi quy và cập nhật đồ thị tri thức.

- [X] T023 [P] Audit zero `print()` across WHS-05 Python modules (`src/models/warehouse_adjustment.py`, `src/core/warehouse_evidence.py`, `src/schemas/warehouse_adjustment.py`, `src/repositories/warehouse_adjustment_repo.py`, `src/services/warehouse_adjustment_service.py`, `src/api/v1/warehouse_adjustments.py`, `src/web/warehouse_adjustments.py`) and zero non-`0px` `rounded-(?!0)` classes across `src/templates/warehouse/adjustment*.html`
- [X] T024 [P] Verify Swagger UI `/docs` and `/openapi.json` expose all `/api/v1/warehouse/*adjustments*` endpoints cleanly
- [X] T025 Run full regression suite `python -m pytest` (`0` failures across all modules including WHS-01..WHS-05)
- [X] T026 Run `graphify update .` to synchronize knowledge graph and verify [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/quickstart.md) scenarios pass

---

## Dependencies & Execution Order

- **Phase 1 & Phase 2 (`T001`–`T006`)**: Phải hoàn tất trước khi bắt đầu User Stories (`T004` tạo model/constraints -> `T005`, `T006`).
- **US1 (`T007`–`T012`)**: Phụ thuộc Phase 2; viết tests `T007`–`T009` song song trước, sau đó triển khai `T010` -> `T011` + `T012`.
- **US2 (`T013`–`T018`)**: Phụ thuộc US1; viết tests `T013`–`T015` song song trước, sau đó triển khai `T016` -> `T017` + `T018`.
- **US3 (`T019`–`T022`)**: Phụ thuộc US2; viết tests `T019`–`T020` song song trước, sau đó triển khai `T021` + `T022`.
- **Phase 6 (`T023`–`T026`)**: Chạy cuối cùng sau khi US1–US3 đạt 100%.

## Implementation Strategy

- **MVP First**: Hoàn thành xong Phase 3 (`US1`) đã cho phép `WHS` đề nghị điều chỉnh và bảo vệ dữ liệu `BR-12`/`NFR-07` độc lập.
- **Incremental Delivery**: Bổ sung luồng phê duyệt `MGR` ở `US2` (`NEG-13` hoàn chỉnh), sau đó nối sổ đối chiếu `WHS-04` và khóa kiểm tra RBAC/`PUB-04` ở `US3`.

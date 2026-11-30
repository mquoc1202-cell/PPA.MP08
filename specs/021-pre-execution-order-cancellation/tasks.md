# Tasks: Module SAL-09 — Hủy đơn trước thực hiện có kiểm soát

**Input**: Design documents from `/specs/021-pre-execution-order-cancellation/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/plan.md) (required), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/spec.md) (required for user stories), [research.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/data-model.md), [contracts/sales-cancellation-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/contracts/sales-cancellation-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/quickstart.md)

**Tests**: Tuân thủ Hiến pháp dự án (`.specify/memory/constitution.md` — TDD First & Test Gate), các bài test unit, contract và integration cho từng User Story ĐƯỢC VIẾT TRƯỚC (Fail trước khi implement) để kiểm chứng ràng buộc nghiệp vụ `BR-05`, `BR-13`, `BR-15`, `BR-16`, `BR-18`, `NFR-01`, `NFR-05`, `NFR-12` và tương tác đa phân hệ `SAL-06`, `SAL-07`, `SAL-08`, `PUB-04`.

**Organization**: Tasks được tổ chức theo từng User Story (`US1`, `US2`, `US3`) để có thể triển khai, kiểm thử và nghiệm thu độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc các task đang chạy dở)
- **[Story]**: Thuộc User Story nào (`US1`, `US2`, `US3`)
- Mọi task đều chỉ rõ đường dẫn file tuyệt đối tương đối từ repo root

---

## Phase 1: Setup (Shared Infrastructure & Baseline)

**Purpose**: Kiểm tra baseline kiểm thử hiện hữu (`SAL-08`) và bổ sung auto-migration cột hủy đơn cho bảng `service_orders` trên SQLite để sẵn sàng cho tầng Model/Repository.

- [X] T001 Verify existing `SAL-08` baseline tests pass before edits by running `pytest` on `tests/unit/test_order_surcharge_service.py`, `tests/contract/test_sales_surcharge_api.py`, and `tests/integration/test_sales_surcharge_workflow.py`
- [X] T002 Add SQLite idempotent column auto-migration for `service_orders.cancelled_by_user_id`, `service_orders.cancelled_by_username`, `service_orders.cancelled_at`, and `service_orders.cancellation_reason` (per `data-model.md`) in `src/main.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Xây dựng mô hình dữ liệu hủy đơn, các cột snapshot hủy trên `ServiceOrder`, các enum audit mới, Pydantic DTOs và tầng Repository dùng chung cho toàn bộ `US1`–`US3`.

**CRITICAL**: Không triển khai code nghiệp vụ User Story nào trước khi hoàn tất Phase này.

- [X] T003 Update `ServiceOrder` and `ServiceOrderAuditAction` in `src/models/service_order.py` to add `ServiceOrder.cancelled_by_user_id`, `ServiceOrder.cancelled_by_username`, `ServiceOrder.cancelled_at`, `ServiceOrder.cancellation_reason`, `ServiceOrderAuditAction.CANCELLATION_REQUESTED`, and `ServiceOrderAuditAction.CANCELLATION_REQUEST_REJECTED` (with exact types, nullability, and length constraints per `specs/021-pre-execution-order-cancellation/data-model.md`)
- [X] T004 [P] Create `ServiceOrderCancellationRequest` and `OrderCancellationRequestStatus` in `src/models/order_cancellation.py` with `ServiceOrderCancellationRequest.cancellation_code`, `.service_order_id`, `.status`, `.reason`, `.impact_summary`, `.requested_by_user_id`, `.requested_by_username`, `.requested_at`, `.reviewed_by_user_id`, `.reviewed_by_username`, `.review_notes`, `.reviewed_at`, and `.version` (with exact constraints, indexes, and foreign keys per `specs/021-pre-execution-order-cancellation/data-model.md`), and export both in `src/models/__init__.py`
- [X] T005 [P] Create Pydantic request/response schemas in `src/schemas/order_cancellation.py` (`OrderCancellationProposalRequest.reason`, `.impact_summary`; `OrderCancellationConfirmRequest.reason`, `.version`; `OrderCancellationRejectRequest.review_notes`, `.version`; `OrderCancellationRequestItem.*` matching `specs/021-pre-execution-order-cancellation/data-model.md` and `contracts/sales-cancellation-contract.yaml`)
- [X] T006 [P] Extend `ServiceOrderDetail` schema in `src/schemas/service_order.py` to include `cancelled_by_username`, `cancelled_at_display`, `cancellation_reason`, `cancellation_requests`, `can_request_cancellation`, `can_cancel_order`, and `cancellation_block_reason` (per `specs/021-pre-execution-order-cancellation/data-model.md`)
- [X] T007 Implement `OrderCancellationRepository` in `src/repositories/order_cancellation_repo.py` for CRUD, unique `CAN-YYYYMMDD-NNNN` code generation, status/version optimistic updates, `PENDING_REVIEW` queries, and inline ACID release of active `ResourceBooking` rows (updating `BookingStatus.CANCELLED` without intermediate `commit()`, solving `ResourceBookingRepository.cancel_bookings_by_reference()` auto-commit pitfall)
- [X] T008 Extend `ServiceOrderRepository` in `src/repositories/service_order_repo.py` with optimistic `update_order_status_and_cancellation(...)` and helper queries to fetch linked operational records (`Trip`, `RentalContract`, `WarehouseReceipt`) and `OrderSurcharge` counts for pre-execution `BR-15` checks

**Checkpoint**: Nền tảng dữ liệu, schemas và repositories đã sẵn sàng — bắt đầu Phase 3 (`US1` - MVP).

---

## Phase 3: User Story 1 — Đề xuất và thực hiện hủy đơn trước khi vận hành (Priority: P1) MVP

**Goal**: Cho phép `SAL` đề xuất hủy đơn (ghi nhận `TPL-SAL-002` ở trạng thái `PENDING_REVIEW`) và cho phép `MGR` hủy đơn trước thực hiện một cách nguyên tử (`NFR-05`): chuyển `ServiceOrder` và bản ghi vận hành (`Trip` / `RentalContract` / `WarehouseReceipt`) sang `CANCELLED`, giải phóng toàn bộ `ResourceBooking` đang giữ, điều chỉnh công nợ về `0` (`BR-13`), giữ nguyên snapshot thương mại/báo giá/chứng từ (`BR-16`), và ghi nhận audit log đầy đủ.

**Independent Test**: Tạo đơn `CONFIRMED` cho từng loại hình (`FREIGHT` gắn `Trip` + `ResourceBooking`, `RENTAL` gắn `RentalContract` + `ResourceBooking`, `WAREHOUSE` gắn `WarehouseReceipt` ở `EXPECTED`), đăng nhập `SAL` gửi đề xuất hủy (`POST .../cancel-requests` -> `201`), sau đó đăng nhập `MGR` xác nhận hủy (`POST .../cancel` -> `200`). Kiểm tra đơn và chứng từ vận hành đều ở `CANCELLED`, `ResourceBooking` đã giải phóng, `receivable_amount_vnd == 0`, snapshot/evidence còn nguyên vẹn, và nhật ký kiểm toán có đủ dấu vết.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T009 [P] [US1] Add shared cancellation fixtures (users `SAL`/`MGR`/`DSP`, orders across `FREIGHT`/`RENTAL`/`WAREHOUSE`, active `ResourceBooking` fixtures) in `tests/conftest.py`
- [X] T010 [P] [US1] Write unit tests for `SAL` cancellation proposal (`propose_cancellation`), `MGR` atomic cancellation (`cancel_order`) across `FREIGHT`/`RENTAL`/`WAREHOUSE`, inline `ResourceBooking` release, `BR-13` zeroed receivable, `BR-16` snapshot/evidence preservation, and audit entries in `tests/unit/test_order_cancellation_service.py`
- [X] T011 [P] [US1] Write API contract tests for `POST /api/v1/sales/orders/{order_code}/cancel-requests` (`201`) and `POST /api/v1/sales/orders/{order_code}/cancel` (`200`) matching `contracts/sales-cancellation-contract.yaml` in `tests/contract/test_sales_cancellation_api.py`
- [X] T012 [P] [US1] Write end-to-end integration tests covering `SAL` SSR proposal + `MGR` SSR cancellation across all 3 service types (`FREIGHT`, `RENTAL`, `WAREHOUSE`) and verification on `detail.html` in `tests/integration/test_sales_cancellation_workflow.py`

### Implementation for User Story 1

- [X] T013 [US1] Implement `OrderCancellationService` core methods (`propose_cancellation`, `cancel_order`, `list_order_cancellation_requests`, `_release_operational_and_bookings`, `_append_audit`) with single-transaction `NFR-05` atomicity, `BR-13` receivable zeroing, and `BR-16` artifact retention in `src/services/order_cancellation_service.py`
- [X] T014 [US1] Update `ServiceOrderService.get_order_detail(...)` in `src/services/service_order_service.py` to populate cancellation metadata (`cancelled_by_username`, `cancelled_at_display`, `cancellation_reason`), `cancellation_requests`, `can_request_cancellation`, `can_cancel_order`, and `cancellation_block_reason`
- [X] T015 [US1] Implement `POST /api/v1/sales/orders/{order_code}/cancel-requests` and `POST /api/v1/sales/orders/{order_code}/cancel` endpoints in `src/api/v1/sales_cancellations.py` and register router in `src/api/v1/api_router.py`
- [X] T016 [US1] Implement SSR handlers `POST /sales/orders/{order_code}/cancel-requests` and `POST /sales/orders/{order_code}/cancel` in `src/web/sales_cancellations.py` (with `303 See Other` redirects on success and explicit router inclusion in `src/main.py`) and pass cancellation template context in `src/web/sales_orders.py`
- [X] T017 [US1] Update `src/templates/sales/orders/detail.html` (strict `0px` radius, `#1c69d4` / `#dc2626` tokens per `frontend/DESIGN.md`) to add the "Hủy đơn trước thực hiện (SAL-09)" section showing `SAL` proposal form, `MGR` atomic cancel confirmation modal + reason input, cancellation request history table, and cancelled order summary card

**Checkpoint**: User Story 1 (MVP) hoạt động độc lập, toàn bộ unit/contract/integration tests US1 PASS.

---

## Phase 4: User Story 2 — Ngăn chặn hủy đơn sai điều kiện & kiểm soát ngoại lệ (Priority: P2)

**Goal**: Bảo vệ chặt chẽ quy tắc `BR-15` và nghiệp vụ đồng bộ `SAL-08`/`SAL-09`: từ chối hủy khi tác nghiệp đã bắt đầu (`PICKED_UP`+, `HANDED_OVER`+, `IN_STORAGE`+), khi đã thu tiền (`collected_amount_vnd > 0`), hoặc khi còn phụ phí `PENDING`/`APPROVED` (nhưng vẫn cho phép hủy nếu phụ phí chỉ là `REJECTED`), bắt buộc nhập lý do hủy (`NFR-12`), cho phép `MGR` từ chối đề xuất hủy (`POST .../reject`), và xử lý tranh chấp đồng thời bằng HTTP `409 Conflict` đồng thời giữ nguyên dữ liệu form SSR khi lỗi.

**Independent Test**: Kiểm thử các trường hợp đơn ở từng trạng thái bị chặn (`PICKED_UP`, `HANDED_OVER`, `IN_STORAGE`), đơn có `collected_amount_vnd > 0`, đơn có phụ phí `PENDING`/`APPROVED` vs `REJECTED`, request thiếu `reason`, `MGR` từ chối đề xuất (`REJECTED`), và 2 thao tác hủy/từ chối song song (`409 Conflict`); xác minh trạng thái đơn và booking không bị thay đổi khi thất bại.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T018 [P] [US2] Extend `tests/unit/test_order_cancellation_service.py` with tests for `BR-15` pre-execution blockers (freight `PICKED_UP`+, rental `HANDED_OVER`+, warehouse `IN_STORAGE`+, `collected_amount_vnd > 0`), `SAL-08` surcharge blockers (`PENDING`/`APPROVED` block vs `REJECTED` allow), mandatory reason validation (`NFR-12`), `reject_cancellation_request` (`MGR` action), and optimistic lock conflict (`ConflictError`)
- [X] T019 [P] [US2] Extend `tests/contract/test_sales_cancellation_api.py` with tests for `POST /api/v1/sales/cancellations/{cancellation_code}/reject` (`200`, `400`, `409`) and `400`/`409` error envelopes on blocked cancellations in `contracts/sales-cancellation-contract.yaml`
- [X] T020 [P] [US2] Extend `tests/integration/test_sales_cancellation_workflow.py` with SSR validation tests verifying `400` preserves form values, `MGR` rejection workflow updates request to `REJECTED` while keeping order `CONFIRMED`, and `SAL-08` `PENDING`/`APPROVED` surcharge blocks cancellation

### Implementation for User Story 2

- [X] T021 [US2] Implement `validate_cancellable(...)` (`BR-15` operation phase check, `collected_amount_vnd > 0` check, `PENDING`/`APPROVED` surcharge check allowing `REJECTED`, mandatory reason `NFR-12`) and `reject_cancellation_request(...)` (`MGR` review + optimistic lock + audit) in `src/services/order_cancellation_service.py`
- [X] T022 [US2] Add `POST /api/v1/sales/cancellations/{cancellation_code}/reject` endpoint and consistent `400`/`409` exception mapping in `src/api/v1/sales_cancellations.py`
- [X] T023 [US2] Add `POST /sales/cancellations/{cancellation_code}/reject` SSR route and HTTP `400` form-value preservation (`detail.html` re-render with `error_message` and `form_values`) in `src/web/sales_cancellations.py` and `src/templates/sales/orders/detail.html`

**Checkpoint**: User Story 2 hoàn chỉnh và đạt 100% test PASS cho các quy tắc `BR-15`, `SAL-08`, `NFR-12` và `409 Conflict`.

---

## Phase 5: User Story 3 — Bảo toàn `ServiceRequest`, phân quyền `MGR` & đồng bộ `PUB-04` (Priority: P3)

**Goal**: Giữ nguyên `ServiceRequest` gốc ở `CONFIRMED` và khóa không cho lập báo giá/tạo lại đơn (`BR-05`), cưỡng chế nghiêm ngặt RBAC (`MGR` mới được hủy/từ chối, `SAL` chỉ được đề xuất, chặn `DSP`/`WHS`/`FIN`/`ADM`/anonymous với HTTP `403` `NFR-01`), và đồng bộ trạng thái `CANCELLED` trên cổng tra cứu công khai `PUB-04` cho cả 3 loại hình (`FREIGHT`, `RENTAL`, `WAREHOUSE`) mà không rò rỉ `cancellation_reason` hay số tiền (`BR-18`).

**Independent Test**: Sau khi hủy đơn thành công: (1) xác minh `ServiceRequest` vẫn là `CONFIRMED` và không thể lập báo giá hoặc tạo lại đơn (`BR-05`), (2) kiểm tra `SAL`/`DSP`/`WHS`/`FIN`/`ADM` gọi `.../cancel` hoặc `.../reject` đều nhận HTTP `403`, và `MGR` gọi `.../cancel-requests` nhận HTTP `403`, (3) kiểm tra `GET /track?code=<request_code>` trả về `CANCELLED` cho cả 3 loại hình nhưng không chứa `cancellation_reason`, giá, hoặc tên nhân viên nội bộ (`BR-18`).

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T024 [P] [US3] Extend `tests/unit/test_order_cancellation_service.py` with tests verifying source `ServiceRequest` remains `CONFIRMED`, re-quoting (`SAL-03`) and re-ordering (`SAL-06`) stay blocked (`BR-05`), and RBAC guards enforce `MGR`-only cancel/reject and `SAL`-only propose (`NFR-01`)
- [X] T025 [P] [US3] Extend `tests/contract/test_sales_cancellation_api.py` with `401`/`403` RBAC matrix tests across `SAL`, `MGR`, `DSP`, `WHS`, `FIN`, `ADM`, and anonymous callers for all 3 endpoints
- [X] T026 [P] [US3] Extend `tests/integration/test_sales_cancellation_workflow.py` with tests verifying `PUB-04` (`GET /track?code=...` and `GET /api/v1/public/track/{code}`) displays `CANCELLED` across `FREIGHT`, `RENTAL`, and `WAREHOUSE` cancelled orders without exposing `cancellation_reason`, internal reviewer names, or prices (`BR-18`)

### Implementation for User Story 3

- [X] T027 [US3] Enforce strict RBAC role dependencies (`require_roles("SAL")` for propose; `require_roles("MGR")` for cancel & reject per `NFR-01`) in `src/api/v1/sales_cancellations.py` and `src/web/sales_cancellations.py`, plus UI role visibility checks in `src/templates/sales/orders/detail.html`
- [X] T028 [US3] Verify and enforce `ServiceRequest.status == CONFIRMED` immutability across `OrderCancellationService` (`src/services/order_cancellation_service.py`) and ensure `ServiceOrderService` / `QuotationService` (`BR-05`) keep rejecting re-order / re-quote on requests linked to a `CANCELLED` `ServiceOrder`
- [X] T029 [US3] Extend `ProgressLookupService._build_milestones_and_status(...)` in `src/services/progress_lookup_service.py` to check `(ServiceOrder.status == CANCELLED, ServiceOrder.cancelled_at)` for `FREIGHT`, `RENTAL`, and `WAREHOUSE` while explicitly filtering out `cancellation_reason`, internal usernames, and commercial prices (`BR-18`)

**Checkpoint**: Tất cả 3 User Stories (`US1`, `US2`, `US3`) hoạt động độc lập và vượt qua mọi bài kiểm thử đơn vị, hợp đồng và tích hợp.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm định hồi quy toàn cục, quét tuân thủ Hiến pháp/AGENTS.md, cập nhật knowledge graph và xác thực `quickstart.md`.

- [X] T030 Run dedicated `SAL-09` test suite (`pytest tests/unit/test_order_cancellation_service.py tests/contract/test_sales_cancellation_api.py tests/integration/test_sales_cancellation_workflow.py -v`) and then full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T031 Run `AGENTS.md` compliance checks: scan `src/` for zero `print()` statements, verify `/openapi.json` mounts all 3 `/api/v1/sales/...` cancellation paths via TestClient, and execute smoke checks in `specs/021-pre-execution-order-cancellation/quickstart.md`
- [X] T032 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay lập tức (`T001` -> `T002`).
- **Foundational (Phase 2)**: Phụ thuộc Phase 1 (`T003`–`T008` chặn toàn bộ User Stories). `T004`, `T005`, `T006` có thể chạy song song sau khi xác định xong schema ở `T003` hoặc song song trực tiếp vì khác file.
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T007`, `T008`). Trong Phase 3: test TDD `T009`–`T012` viết song song trước -> `T013` -> `T014` -> `T015`/`T016` -> `T017`.
- **User Story 2 (Phase 4)**: Phụ thuộc `T013`–`T017` của `US1` (mở rộng cùng service/routers/template). Test `T018`–`T020` viết song song trước -> `T021` -> `T022` -> `T023`.
- **User Story 3 (Phase 5)**: Có thể chạy nối tiếp ngay sau `US2` (hoặc song song phần `PUB-04` `T026`/`T029` sau Phase 2). Test `T024`–`T026` viết song song trước -> `T027` -> `T028`/`T029`.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T029`.

### Within Each User Story

- Test unit, contract, integration (`T009`–`T012`, `T018`–`T020`, `T024`–`T026`) PHẢI viết trước và fail trước khi implement code production.
- Models/Repositories hoàn tất trước Service; Service hoàn tất trước API/Web Routers và Jinja2 Template.

### Parallel Opportunities

- **Phase 2**: `T004` (`src/models/order_cancellation.py`), `T005` (`src/schemas/order_cancellation.py`), `T006` (`src/schemas/service_order.py`) chạy song song.
- **Phase 3 (US1)**: `T009`, `T010`, `T011`, `T012` chạy song song; `T015` (API router) và `T016` (SSR router) có thể implement song song sau `T013`–`T014`.
- **Phase 4 (US2)**: `T018`, `T019`, `T020` chạy song song; `T022` và `T023` chạy song song sau `T021`.
- **Phase 5 (US3)**: `T024`, `T025`, `T026` chạy song song; `T029` (`src/services/progress_lookup_service.py`) chạy song song với `T027`/`T028`.

---

## Parallel Example: User Story 1 (MVP)

```text
# 1. Viết toàn bộ test TDD cho US1 song song trước:
- T009 [P] [US1] Fixtures in tests/conftest.py
- T010 [P] [US1] Unit tests in tests/unit/test_order_cancellation_service.py
- T011 [P] [US1] Contract tests in tests/contract/test_sales_cancellation_api.py
- T012 [P] [US1] Integration tests in tests/integration/test_sales_cancellation_workflow.py

# 2. Sau khi xác nhận fail, triển khai Service -> Routers -> UI:
- T013 [US1] OrderCancellationService in src/services/order_cancellation_service.py
- T014 [US1] ServiceOrderService detail in src/services/service_order_service.py
- T015 [US1] API router in src/api/v1/sales_cancellations.py + T016 [US1] Web router in src/web/sales_cancellations.py
- T017 [US1] UI section in src/templates/sales/orders/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Phase 1 (`T001`–`T002`) và Phase 2 (`T003`–`T008`).
2. Hoàn thành Phase 3 (`T009`–`T017` — US1).
3. **STOP and VALIDATE**: Chạy riêng suite US1 (`pytest tests/... -k "propose or cancel_order"`) để kiểm chứng luồng đề xuất + hủy nguyên tử cho cả 3 loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`).

### Incremental Delivery

1. Setup + Foundational -> Sẵn sàng DB & Repository (`T001`–`T008`).
2. User Story 1 -> Luồng hủy đơn nguyên tử cốt lõi hoạt động (`T009`–`T017`).
3. User Story 2 -> Khóa chặt `BR-15`, `SAL-08`, `NFR-12`, `MGR` từ chối & `409 Conflict` (`T018`–`T023`).
4. User Story 3 -> Bảo toàn `ServiceRequest` (`BR-05`), `NFR-01` RBAC & `PUB-04` `CANCELLED` sync không lộ `BR-18` (`T024`–`T029`).
5. Polish -> Full `pytest` regression, `print()` scan, `/openapi.json` check, `graphify update .` (`T030`–`T032`).

---

## Notes

- Mọi task `[P]` đều thao tác trên file riêng biệt và không tạo phụ thuộc chéo với task đang thực thi.
- Mỗi task đều ánh xạ 1-1 với tài liệu thiết kế tại `specs/021-pre-execution-order-cancellation/` (`data-model.md`, `contracts/sales-cancellation-contract.yaml`, `plan.md`, `quickstart.md`).
- Tuyệt đối không sửa `ResourceBookingRepository.cancel_bookings_by_reference()` để tránh ảnh hưởng module khác; giải phóng booking nội bộ trong `OrderCancellationRepository` trong cùng transaction `NFR-05`.

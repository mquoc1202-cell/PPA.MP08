# Tasks: Module RNT-01 — Tra cứu và giữ xe

**Input**: Design documents from `/specs/022-rental-vehicle-reservation/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/plan.md) (required), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/spec.md) (required for user stories), [research.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/data-model.md), [rental-reservation-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/contracts/rental-reservation-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/quickstart.md)

**Tests**: Tuân thủ Hiến pháp dự án (`.specify/memory/constitution.md` — TDD First & Test Gate), các bài test unit, contract và integration cho từng User Story ĐƯỢC VIẾT TRƯỚC (Fail trước khi implement) để kiểm chứng ràng buộc `BR-05`, `BR-07`, `BR-08`, `BR-09`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-05`, `NFR-06` và tính nguyên tử khi giữ lịch đồng thời trên nguồn dữ liệu dùng chung.

**Organization**: Tasks được tổ chức theo từng User Story (`US1`, `US2`, `US3`) để có thể triển khai, kiểm thử và nghiệm thu độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc các task đang chạy dở)
- **[Story]**: Thuộc User Story nào (`US1`, `US2`, `US3`)
- Mọi task đều chỉ rõ đường dẫn file tương đối từ repo root

---

## Phase 1: Setup (Shared Infrastructure & Baseline)

**Purpose**: Kiểm tra baseline kiểm thử hiện hữu (`TRN-02` & `SAL-06`) và bổ sung auto-migration SQLite cho các cột giữ xe & phiên bản trên bảng `rental_records`.

- [X] T001 Verify existing `TRN-02` and `SAL-06` baseline tests pass before edits by running `pytest tests/unit/test_dispatch.py tests/unit/test_service_order_service.py tests/integration/test_dispatch_concurrency.py`
- [X] T002 Add SQLite idempotent column auto-migration for `RentalRecord.reserved_start_time`, `RentalRecord.reserved_end_time`, `RentalRecord.reserved_by_user_id`, `RentalRecord.reserved_by_username`, `RentalRecord.reserved_at`, and `RentalRecord.version` (per `specs/022-rental-vehicle-reservation/data-model.md`) in `src/main.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Mở rộng `RentalRecord`, tạo mới bảng nhật ký `RentalAuditLog`, định nghĩa Pydantic DTOs và tầng Repository cho `RentalRepository` & `ResourceBookingRepository` dùng chung cho toàn bộ `US1`–`US3`.

**CRITICAL**: Không triển khai code nghiệp vụ User Story nào trước khi hoàn tất Phase này.

- [X] T003 Update `RentalRecord` in `src/models/rental_record.py` to add `RentalRecord.reserved_start_time`, `RentalRecord.reserved_end_time`, `RentalRecord.reserved_by_user_id`, `RentalRecord.reserved_by_username`, `RentalRecord.reserved_at`, `RentalRecord.version`, and `audit_logs` relationship (with exact types, nullability, and defaults per `specs/022-rental-vehicle-reservation/data-model.md`)
- [X] T004 [P] Create `RentalAuditLog` and `RentalAuditAction` in `src/models/rental_audit.py` with `RentalAuditLog.rental_record_id`, `.action`, `.previous_status`, `.new_status`, `.truck_id`, `.truck_plate`, `.start_time`, `.end_time`, `.actor_user_id`, `.actor_username`, `.reason`, `.change_summary`, and `.created_at` (with exact constraints, checks, and foreign keys per `specs/022-rental-vehicle-reservation/data-model.md`), and export both in `src/models/__init__.py`
- [X] T005 [P] Create Pydantic schemas in `src/schemas/rental.py` (`RentalAvailabilityQuery.truck_type`, `.min_capacity_kg`, `.start_time`, `.end_time`; `RentalReserveRequest.truck_id`, `.start_time`, `.end_time`, `.notes`, `.version`; `AvailableTruckItem.*`; `RentalAuditItem.*`; `RentalSummaryItem.*`; `RentalDetail.*` matching `specs/022-rental-vehicle-reservation/data-model.md`)
- [X] T006 [P] Extend `ResourceBookingRepository` in `src/repositories/booking_repo.py` with `has_unreleased_blocking_work(...)` / `get_unreleased_truck_ids(...)` (checking `BookingStatus.IN_PROGRESS` and active unreturned `Trip`/`RentalRecord` jobs for `BR-09`) and `add_rental_booking_inline(...)` (appending `ResourceBooking` with `resource_type='TRUCK'`, `service_type='RENTAL'`, `status='CONFIRMED'` without intermediate `commit()`, per `specs/022-rental-vehicle-reservation/data-model.md`)
- [X] T007 Implement `RentalRepository` in `src/repositories/rental_repo.py` for paginated/searchable `RentalRecord` listing (joined with `ServiceOrder`, `Customer`, `Truck`), code lookup (`get_by_rental_code`), conditional optimistic lock update `reserve_with_version_lock(...)` (`WHERE id = :id AND version = :v AND status = 'UNASSIGNED'`), `sync_order_operational_status(...)`, and `add_audit_log(...)`

**Checkpoint**: Nền tảng dữ liệu, DTOs và repositories đã sẵn sàng — bắt đầu Phase 3 (`US1` - MVP).

---

## Phase 3: User Story 1 — Tra cứu xe khả dụng và giữ xe cho đơn thuê đã xác nhận (Priority: P1) MVP

**Goal**: Cho phép `DSP` mở danh sách đơn thuê, từ đơn `CONFIRMED` ở trạng thái `UNASSIGNED` lọc xe khả dụng theo loại xe, tải trọng mong muốn và khoảng `[bắt đầu, kết thúc)`, chọn 1 xe đạt chuẩn còn trống lịch để giữ xe: tạo 1 `ResourceBooking(TRUCK, RENTAL, CONFIRMED)` dùng chung (không gắn tài xế), chuyển `RentalRecord` sang `RESERVED`, đồng bộ `ServiceOrder.operational_status = RESERVED`, hiển thị đồng nhất trên `/schedule`, và ghi `RentalAuditLog(RESERVE_CREATED)`.

**Independent Test**: Tạo đơn `RENTAL` ở trạng thái `CONFIRMED` (`UNASSIGNED`) cùng nhiều xe đạt/không đạt chuẩn; đăng nhập `DSP` lọc `available-trucks` theo loại/tải trọng/khung giờ, sau đó submit giữ 1 xe qua API và SSR. Xác minh `RentalRecord.status == 'RESERVED'`, gắn đúng 1 xe, có đúng 1 `ResourceBooking` loại `RENTAL` (0 driver booking), `ServiceOrder.status == 'CONFIRMED'`, `ServiceOrder.operational_status == 'RESERVED'`, `/schedule` hiển thị lịch thuê, và có `RentalAuditLog`.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T008 [P] [US1] Add shared `rental_reservation_factory` fixture (creating `RENTAL` `ServiceOrder` in `CONFIRMED` + `RentalRecord` in `UNASSIGNED` and `Truck` fleet fixtures) in `tests/conftest.py`
- [X] T009 [P] [US1] Write unit tests for `list_rentals`, `get_rental_detail`, `search_available_trucks` (type, capacity, window), and atomic `reserve_vehicle` (`UNASSIGNED -> RESERVED`, 1 `ResourceBooking` `RENTAL`/`TRUCK`, `ServiceOrder.operational_status == RESERVED`, `RentalAuditLog RESERVE_CREATED`) in `tests/unit/test_rental_reservation_service.py`
- [X] T010 [P] [US1] Write API contract tests for `GET /api/v1/rentals`, `GET /api/v1/rentals/{rental_code}`, `GET /api/v1/rentals/{rental_code}/available-trucks`, and `POST /api/v1/rentals/{rental_code}/reserve` (`200`) matching `contracts/rental-reservation-contract.yaml` in `tests/contract/test_rentals_api.py`
- [X] T011 [P] [US1] Write end-to-end SSR integration tests covering `/rentals`, `/rentals/{rental_code}`, `/rentals/{rental_code}/reserve`, `/schedule` shared booking display, and `/sales/orders/{order_code}` status sync in `tests/integration/test_rental_reservation_workflow.py`

### Implementation for User Story 1

- [X] T012 [US1] Implement `RentalReservationService` core methods (`list_rentals`, `get_rental_detail`, `search_available_trucks`, `reserve_vehicle`) with atomic single-transaction `ResourceBooking` creation and `RentalAuditLog` recording in `src/services/rental_reservation_service.py`
- [X] T013 [P] [US1] Implement API endpoints (`GET /rentals`, `GET /rentals/{rental_code}`, `GET /rentals/{rental_code}/available-trucks`, `POST /rentals/{rental_code}/reserve`) in `src/api/v1/rentals.py` and mount router in `src/api/v1/api_router.py`
- [X] T014 [P] [US1] Implement SSR web routes (`GET /rentals`, `GET /rentals/{rental_code}`, `POST /rentals/{rental_code}/reserve` with `303 See Other` redirects) in `src/web/rentals.py` and include router in `src/main.py` and `tests/conftest.py`
- [X] T015 [US1] Add "Thuê Xe" navigation entry for `DSP`, `SAL`, `MGR` in `src/templates/base.html` and create paginated/searchable `src/templates/rentals/list.html` (`0px` Design System, `thead class="table-light"`, `bi-inbox` empty state)
- [X] T016 [US1] Create `src/templates/rentals/detail.html` (`0px` Design System) displaying rental scope, commercial snapshot summary, `DSP` availability filter form, eligible trucks selection list, reserve submit + notes input, and `BR-17` audit trail table

**Checkpoint**: User Story 1 (MVP) hoạt động độc lập, toàn bộ unit/contract/integration tests US1 PASS.

---

## Phase 4: User Story 2 — Ngăn chặn xe không đủ điều kiện, chống trùng lịch liên phân hệ và kiểm soát đồng thời (Priority: P2)

**Goal**: Bảo vệ chặt chẽ `BR-07`, `BR-08`, `BR-09`, Mục 5 & `NFR-05`: loại trừ xe `MAINTENANCE`/`INACTIVE` hoặc thiếu tải trọng (`BR-08`), phát hiện chồng lịch `[bắt đầu, kết thúc)` trên nguồn `ResourceBooking` dùng chung của cả `FREIGHT` và `RENTAL` (cho phép chạm biên `end_A == start_B`), chặn xe đang có `IN_PROGRESS` chưa trả dù quá hạn (`BR-09`), chặn ngày bắt đầu quá khứ, hỗ trợ idempotent replay khi gửi lại cùng thao tác giữ xe, và serialized locking bảo đảm 2 thao tác đồng thời chỉ có tối đa 1 thành công (thất bại trả `409 ScheduleConflictError` kèm `conflicting_bookings`).

**Independent Test**: Kiểm thử xe `MAINTENANCE`/`INACTIVE`, thiếu `capacity_kg`, chồng lịch với `FREIGHT` `Trip` và `RENTAL` `RentalRecord` (kể cả ranh giới `end_A == start_B`), xe `IN_PROGRESS` quá hạn, idempotent double-submit, và 2 luồng `ThreadPoolExecutor` đồng thời giữ cùng 1 xe; xác minh không có booking kép hay dữ liệu dở dang và lỗi `409` trả đầy đủ chi tiết lịch xung đột trên API và SSR.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T017 [P] [US2] Extend `tests/unit/test_rental_reservation_service.py` with tests for `BR-08` (`MAINTENANCE`/`INACTIVE`/under-capacity rejection), `BR-07` cross-service overlap (`FREIGHT` & `RENTAL`) vs boundary touching (`end_A == start_B`), `BR-09` unreleased `IN_PROGRESS` blocker, past-time guard, idempotent replay (`idempotent_replay=True`), and `ThreadPoolExecutor` concurrent race reservation
- [X] T018 [P] [US2] Extend `tests/contract/test_rentals_api.py` with contract tests for invalid intervals/ineligible vehicles (`400`) and `409 Conflict` (`ScheduleConflictError` containing `conflicting_bookings` details)
- [X] T019 [P] [US2] Extend `tests/integration/test_rental_reservation_workflow.py` with SSR `409 Conflict` tests verifying conflict schedule table renders (`reference_code`, `service_type`, `start_time`, `end_time`) and form inputs are preserved on `400`/`409` errors

### Implementation for User Story 2

- [X] T020 [US2] Harden `RentalReservationService` in `src/services/rental_reservation_service.py` with process `threading.RLock()` concurrency guard, past-start validation, `BR-07`/`BR-08`/`BR-09` shared checks, idempotent replay handling, and structured `ScheduleConflictError(conflicting_bookings=...)`
- [X] T021 [US2] Handle `ScheduleConflictError` (`409` conflict payload + SSR re-render with `conflicting_bookings` and preserved filter/form inputs) in `src/api/v1/rentals.py` and `src/web/rentals.py`
- [X] T022 [US2] Add HTTP `409` schedule conflict alert table (`reference_code`, `service_type`, `start_time`, `end_time`, `status`) and form input preservation (`filter_*`, `reserve_form_data`) in `src/templates/rentals/detail.html`

**Checkpoint**: User Story 2 hoàn chỉnh và đạt 100% test PASS cho `BR-07`, `BR-08`, `BR-09`, idempotency và concurrency lock `NFR-05`.

---

## Phase 5: User Story 3 — Kiểm soát nguồn gốc đơn hợp lệ và phân quyền truy cập (Priority: P3)

**Goal**: Bảo đảm giữ xe `RNT-01` chỉ thực hiện được từ đơn thuê xe `CONFIRMED` ở trạng thái `UNASSIGNED` (chặn yêu cầu website/báo giá chưa chốt, đơn đã hủy `CANCELLED`, hoặc đơn đã `RESERVED` trở đi — yêu cầu qua `RNT-02`), giữ nguyên giá chốt thương mại (`POL-RNT-001`), cưỡng chế `NFR-01` (`DSP` thao tác, `SAL`/`MGR` chỉ đọc, chặn `WHS`/`FIN`/`ADM`/anonymous), và giữ nguyên ẩn thông tin nội bộ trên `PUB-04` (`BR-18`).

**Independent Test**: Kiểm thử giữ xe từ `ServiceOrder` chưa `CONFIRMED`/`CANCELLED` hoặc `RentalRecord` đã `RESERVED`, kiểm tra ma trận RBAC `401`/`403` cho toàn bộ vai trò (`DSP`, `SAL`, `MGR`, `WHS`, `FIN`, `ADM`, anonymous), xác nhận `SAL`/`MGR` mở `/rentals/{code}` không có form giữ xe, và `PUB-04` không rò rỉ biển số xe hay ghi chú giữ xe.

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T023 [P] [US3] Extend `tests/unit/test_rental_reservation_service.py` with tests rejecting unconfirmed/cancelled/non-`UNASSIGNED` rentals (`BR-05`, directing `RESERVED` overrides to `RNT-02`), asserting `ServiceOrder.locked_amount_vnd` immutability, and asserting `DSP`-only write RBAC (`NFR-01`)
- [X] T024 [P] [US3] Extend `tests/contract/test_rentals_api.py` with full RBAC matrix tests (`401` unauthenticated; `403` for `WHS`/`FIN`/`ADM` on read endpoints; `403` for `SAL`/`MGR`/`WHS`/`FIN`/`ADM` on `/available-trucks` and `/reserve`)
- [X] T025 [P] [US3] Extend `tests/integration/test_rental_reservation_workflow.py` verifying read-only rendering for `SAL`/`MGR` on `/rentals/{rental_code}`, `403` on non-`DSP` SSR `POST /reserve`, and `BR-18` privacy on `PUB-04` lookup after reservation

### Implementation for User Story 3

- [X] T026 [US3] Enforce strict `ServiceOrder.status == CONFIRMED` + `RentalRecord.status == UNASSIGNED` source eligibility (`BR-05`) and `NFR-01` `require_role` guards across `src/services/rental_reservation_service.py`, `src/api/v1/rentals.py`, and `src/web/rentals.py`
- [X] T027 [US3] Enforce `DSP`-only UI action visibility and clear read-only guidance banner for `SAL`/`MGR` in `src/templates/rentals/list.html` and `src/templates/rentals/detail.html`

**Checkpoint**: Toàn bộ 3 User Stories (`US1`, `US2`, `US3`) hoạt động độc lập và vượt qua mọi bài kiểm thử đơn vị, hợp đồng và tích hợp.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm định hồi quy toàn repo, rà soát tuân thủ Hiến pháp/`AGENTS.md`, cập nhật `graphify` và chạy kiểm chứng `quickstart.md`.

- [X] T028 Run dedicated `RNT-01` test suite (`pytest tests/unit/test_rental_reservation_service.py tests/contract/test_rentals_api.py tests/integration/test_rental_reservation_workflow.py -v`) and full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T029 Run `AGENTS.md` compliance checks: scan `src/` for zero `print()` statements, verify `/openapi.json` mounts all 4 `/api/v1/rentals...` routes via TestClient, and execute smoke validations in `specs/022-rental-vehicle-reservation/quickstart.md`
- [X] T030 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay lập tức (`T001` -> `T002`).
- **Foundational (Phase 2)**: Phụ thuộc Phase 1 (`T003`–`T007` chặn toàn bộ User Stories). `T004`, `T005`, `T006` có thể chạy song song vì khác file.
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T007`). Trong Phase 3: tests TDD `T008`–`T011` viết song song trước -> `T012` -> `T013`/`T014` -> `T015`/`T016`.
- **User Story 2 (Phase 4)**: Phụ thuộc `T012`–`T016` của `US1`. Tests `T017`–`T019` viết song song trước -> `T020` -> `T021` -> `T022`.
- **User Story 3 (Phase 5)**: Phụ thuộc `T020`–`T022` (mở rộng cùng service/routers/templates). Tests `T023`–`T025` viết song song trước -> `T026`/`T027`.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T027`.

### Parallel Opportunities

- **Phase 2**: `T004` (`src/models/rental_audit.py`), `T005` (`src/schemas/rental.py`), `T006` (`src/repositories/booking_repo.py`).
- **Phase 3 (US1)**: Toàn bộ TDD tests `T008`–`T011`; cặp router `T013` (`src/api/v1/rentals.py`) + `T014` (`src/web/rentals.py`); cặp templates `T015` + `T016`.
- **Phase 4 (US2)**: Toàn bộ TDD tests `T017`–`T019`.
- **Phase 5 (US3)**: Toàn bộ TDD tests `T023`–`T025`.

---

## Parallel Example: User Story 1 (MVP)

```text
# 1. Viết toàn bộ test TDD cho US1 song song trước:
- T008 [P] [US1] Rental fixture in tests/conftest.py
- T009 [P] [US1] Unit tests in tests/unit/test_rental_reservation_service.py
- T010 [P] [US1] Contract tests in tests/contract/test_rentals_api.py
- T011 [P] [US1] Integration tests in tests/integration/test_rental_reservation_workflow.py

# 2. Sau khi xác nhận fail (RED), triển khai Service -> API & SSR Routers -> Templates:
- T012 [US1] RentalReservationService in src/services/rental_reservation_service.py
- T013 [P] [US1] API endpoints in src/api/v1/rentals.py + T014 [P] [US1] SSR routes in src/web/rentals.py
- T015 [US1] base.html + rentals/list.html -> T016 [US1] rentals/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Phase 1 (`T001`–`T002`) và Phase 2 (`T003`–`T007`).
2. Hoàn thành Phase 3 (`T008`–`T016` — US1).
3. **STOP and VALIDATE**: Chạy suite US1 kiểm chứng luồng tìm kiếm xe khả dụng và giữ xe (`UNASSIGNED -> RESERVED` + `ResourceBooking`).

### Incremental Delivery

1. Setup + Foundational -> Sẵn sàng DB `RentalRecord` + `RentalAuditLog` + Repositories (`T001`–`T007`).
2. User Story 1 -> Luồng `DSP` lọc và giữ xe hoạt động hoàn chỉnh trên API, SSR `/rentals` và `/schedule` (`T008`–`T016`).
3. User Story 2 -> Khóa chặt `BR-07`, `BR-08`, `BR-09`, idempotent replay và concurrency lock `NFR-05` (`T017`–`T022`).
4. User Story 3 -> Bảo toàn `ServiceOrder CONFIRMED` (`BR-05`), phân quyền `NFR-01` & riêng tư `BR-18` (`T023`–`T027`).
5. Polish -> Full `pytest`, zero `print()`, `/openapi.json`, `graphify update .` (`T028`–`T030`).

---

## Notes

- Mọi task `[P]` thao tác trên file riêng biệt và không tạo phụ thuộc chéo với task đang thực thi.
- Mỗi task đều trích dẫn trực tiếp `specs/022-rental-vehicle-reservation/data-model.md`, `contracts/rental-reservation-contract.yaml`, và `quickstart.md`.
- Không sửa đổi hành vi gán tài xế của `DispatchService` (`FREIGHT`) và không tạo `ResourceBooking` cho `DRIVER` vì `RENTAL` là thuê xe không kèm tài xế.

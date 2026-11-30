# Tasks: Module RNT-02 — Đổi hoặc bỏ giữ xe

**Input**: Design documents from `/specs/023-rental-reservation-modification/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/plan.md) (required), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/spec.md) (required for user stories), [research.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/data-model.md), [rental-modification-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/contracts/rental-modification-contract.yaml), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/quickstart.md)

**Tests**: Tuân thủ Hiến pháp dự án (`.specify/memory/constitution.md` — TDD First & Test Gate), các bài test unit, contract và integration cho từng User Story ĐƯỢC VIẾT TRƯỚC (Fail trước khi implement) để kiểm chứng ràng buộc `BR-05`, `BR-07`, `BR-08`, `BR-09`, `BR-16`, `BR-17`, `BR-18`, `NFR-01`, `NFR-05`, `NFR-12`, tính nguyên tử bảo toàn booking cũ khi đổi thất bại và tách biệt bỏ giữ với `SAL-09`.

**Organization**: Tasks được tổ chức theo từng User Story (`US1`, `US2`, `US3`) để có thể triển khai, kiểm thử và nghiệm thu độc lập từng phần.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc các task đang chạy dở)
- **[Story]**: Thuộc User Story nào (`US1`, `US2`, `US3`)
- Mọi task đều chỉ rõ đường dẫn file tương đối từ repo root

---

## Phase 1: Setup (Shared Infrastructure & Baseline)

**Purpose**: Xác minh baseline kiểm thử `RNT-01` & `SAL-09` đang đạt và bổ sung auto-migration SQLite cho cột ghi chú trao đổi khách hàng trên bảng `rental_audit_logs`.

- [X] T001 Verify existing `RNT-01` and `SAL-09` baseline tests pass before edits by running `pytest tests/unit/test_rental_reservation_service.py tests/contract/test_rentals_api.py tests/integration/test_rental_reservation_workflow.py`
- [X] T002 Add SQLite idempotent column auto-migration for `RentalAuditLog.customer_communication_note` (`rental_audit_logs`) per `specs/023-rental-reservation-modification/data-model.md` in `src/main.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Mở rộng `RentalAuditLog`, Pydantic DTOs (`src/schemas/rental.py`) và tầng Repository (`ResourceBookingRepository` & `RentalRepository`) để phục vụ đồng bộ cho toàn bộ `US1`–`US3`.

**CRITICAL**: Không triển khai code nghiệp vụ User Story nào trước khi hoàn tất Phase này.

- [X] T003 [P] Add `RentalAuditLog.customer_communication_note` column (with exact type and nullability per `specs/023-rental-reservation-modification/data-model.md`) in `src/models/rental_audit.py`
- [X] T004 [P] Extend `src/schemas/rental.py` with `RentalModifyReservationRequest` (`.truck_id`, `.start_time`, `.end_time`, `.reason`, `.customer_communication_note`, `.version`), `RentalReleaseReservationRequest` (`.reason`, `.customer_communication_note`, `.version`), `RentalAuditItem.customer_communication_note`, and `RentalDetail` flags (`.can_modify_reservation`, `.can_release_reservation`, `.modify_block_reason`) per `specs/023-rental-reservation-modification/data-model.md`
- [X] T005 [P] Add inline `cancel_bookings_by_reference_inline(...)` (updating active `ResourceBooking` rows to `CANCELLED` without calling `commit()`) in `src/repositories/booking_repo.py`
- [X] T006 Extend `RentalRepository` in `src/repositories/rental_repo.py` with `modify_reservation_with_version_lock(...)` (`WHERE id = :id AND version = :v AND status = 'RESERVED'`), `release_with_version_lock(...)`, and `customer_communication_note` support in `add_audit_log(...)`

**Checkpoint**: Nền tảng dữ liệu, DTOs và repositories đã sẵn sàng — bắt đầu Phase 3 (`US1` - MVP).

---

## Phase 3: User Story 1 — Đổi xe hoặc khung thời gian giữ xe trước bàn giao (Priority: P1) MVP

**Goal**: Cho phép `DSP` từ hồ sơ thuê đang `RESERVED` lọc lại xe khả dụng (`mode=modify`, loại trừ giữ chỗ hiện tại của chính `rental_code`), sau đó đổi sang xe khác và/hoặc điều chỉnh khung thời gian giữ `[bắt đầu, kết thúc)` kèm `reason` và `customer_communication_note`, thay thế booking cũ thành booking mới trong 1 giao dịch nguyên tử, đồng bộ `/schedule` và ghi nhận `RentalAuditLog(RESERVE_UPDATED)`.

**Independent Test**: Tạo hồ sơ thuê `RESERVED` giữ xe A trong `[T1, T2)`, đăng nhập `DSP`, tìm kiếm `available-trucks?mode=modify`, đổi sang xe B hoặc dời khung giờ trên chính xe A (`[T1+1h, T2+1h)`), sau đó xác minh `RentalRecord.status == 'RESERVED'`, booking cũ của xe A thành `CANCELLED`, có đúng 1 booking `CONFIRMED` mới, `/schedule` hiển thị nhất quán cho vận tải/thuê xe, và `RentalAuditLog` có bản ghi `RESERVE_UPDATED`.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T007 [P] [US1] Write unit tests for `search_available_trucks(..., mode='modify')` and atomic `modify_reservation(...)` (switching trucks AND shifting timeframe on same truck excluding self-booking, `RESERVE_UPDATED` audit with `reason` & `customer_communication_note`) in `tests/unit/test_rental_modification_service.py`
- [X] T008 [P] [US1] Write API contract tests for `GET /api/v1/rentals/{rental_code}/available-trucks?mode=modify` and `POST /api/v1/rentals/{rental_code}/modify-reservation` (`200`) matching `contracts/rental-modification-contract.yaml` in `tests/contract/test_rental_modification_api.py`
- [X] T009 [P] [US1] Write end-to-end SSR integration tests covering `/rentals/{rental_code}` modify form (`RESERVED -> RESERVED`), `/rentals/{rental_code}/modify-reservation` redirect, `/schedule` updated display, and `/sales/orders/{order_code}` sync in `tests/integration/test_rental_modification_workflow.py`

### Implementation for User Story 1

- [X] T010 [US1] Extend `RentalReservationService` in `src/services/rental_reservation_service.py` with `mode` (`reserve`/`modify`) on `search_available_trucks(...)`, `can_modify_reservation`/`can_release_reservation` population in `_to_detail(...)`, and atomic `modify_reservation(...)` replacing `ResourceBooking` inline inside `_RESERVATION_LOCK`
- [X] T011 [P] [US1] Update `GET /available-trucks` (`mode` query param) and add `POST /rentals/{rental_code}/modify-reservation` endpoint in `src/api/v1/rentals.py`
- [X] T012 [P] [US1] Extend `rentals_detail_view` (`mode=modify` trucks when `RESERVED`) and add SSR `POST /rentals/{rental_code}/modify-reservation` in `src/web/rentals.py`
- [X] T013 [US1] Add **Đổi Xe / Đổi Khung Giờ Giữ (RNT-02)** panel (truck selection, start/end inputs, mandatory `reason` and `customer_communication_note`, `customer_communication_note` column/display in audit table) in `src/templates/rentals/detail.html`

**Checkpoint**: User Story 1 (MVP) hoạt động độc lập, toàn bộ tests US1 PASS.

---

## Phase 4: User Story 2 — Bảo toàn giữ chỗ cũ khi đổi thất bại và cho phép bỏ giữ xe về `UNASSIGNED` (Priority: P2)

**Goal**: Đảm bảo khi đổi xe/khung giờ thất bại (`BR-07` trùng lịch `FREIGHT`/`RENTAL`, `BR-08` xe `MAINTENANCE`/`INACTIVE`, `BR-09` xe `IN_PROGRESS` chưa trả, hoặc thua tranh chấp đồng thời `ThreadPoolExecutor`), **giữ chỗ cũ và xe cũ không hề bị mất**; đồng thời cung cấp thao tác **bỏ giữ xe (`release_reservation`)** đưa `RentalRecord` về `UNASSIGNED`, giải phóng `ResourceBooking`, đồng bộ `ServiceOrder.operational_status = 'UNASSIGNED'` mà **giữ nguyên `ServiceOrder.status == 'CONFIRMED'`** (muốn hủy đơn phải qua `SAL-09`).

**Independent Test**: Thử đổi hồ sơ `RESERVED` sang xe hỏng/trùng lịch/đang bận hoặc đua đa luồng -> xác minh lỗi `400`/`409` trả về và booking cũ vẫn `CONFIRMED`; sau đó gọi bỏ giữ xe (`release-reservation`) kèm lý do & ghi chú trao đổi -> xác minh booking thành `CANCELLED`, xe rảnh trên `/schedule`, `RentalRecord` về `UNASSIGNED` sẵn sàng giữ mới qua `RNT-01`, và `ServiceOrder.status == 'CONFIRMED'`.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T014 [P] [US2] Extend `tests/unit/test_rental_modification_service.py` with tests asserting old `ResourceBooking` remains untouched when `modify_reservation` fails (`BR-07` cross-service `FREIGHT`/`RENTAL` overlap, `BR-08` inactive/maintenance, `BR-09` unreleased `IN_PROGRESS`, `ThreadPoolExecutor` concurrent race), plus full `release_reservation` verification (`RESERVED -> UNASSIGNED`, `ServiceOrder CONFIRMED` untouched, `RESERVE_RELEASED` audit, subsequent `RNT-01` re-reserve allowed)
- [X] T015 [P] [US2] Extend `tests/contract/test_rental_modification_api.py` with tests for `POST /api/v1/rentals/{rental_code}/release-reservation` (`200`, `409` conflict) and `409` rollback verification on `modify-reservation`
- [X] T016 [P] [US2] Extend `tests/integration/test_rental_modification_workflow.py` with SSR `409 Conflict` rollback preservation test and full SSR `release-reservation` workflow verifying `/rentals/{code}` returns to `UNASSIGNED`, `/schedule` clears old booking, and `/sales/orders/{order_code}` stays `CONFIRMED`

### Implementation for User Story 2

- [X] T017 [US2] Implement `release_reservation(...)` inside `_RESERVATION_LOCK` (conditional release `RESERVED -> UNASSIGNED`, inline `cancel_bookings_by_reference_inline`, `ServiceOrder.operational_status = UNASSIGNED`, `RESERVE_RELEASED` audit) in `src/services/rental_reservation_service.py`
- [X] T018 [P] [US2] Add `POST /api/v1/rentals/{rental_code}/release-reservation` endpoint in `src/api/v1/rentals.py`
- [X] T019 [P] [US2] Add SSR `POST /rentals/{rental_code}/release-reservation` handler with `400`/`409` error rendering and form input retention (`modify_form_data`, `release_form_data`) in `src/web/rentals.py`
- [X] T020 [US2] Add **Bỏ Giữ Xe Về UNASSIGNED (RNT-02)** panel with confirmation modal, `SAL-09` separation note, and form retention on errors in `src/templates/rentals/detail.html`

**Checkpoint**: User Story 2 hoàn chỉnh và đạt 100% test PASS cho rollback an toàn và luồng bỏ giữ xe `RESERVED -> UNASSIGNED`.

---

## Phase 5: User Story 3 — Khóa trạng thái tiền bàn giao, bắt buộc lý do/trao đổi, bất biến giá chốt và phân quyền `DSP` (Priority: P3)

**Goal**: Chặn hoàn toàn đổi/bỏ giữ khi hồ sơ không ở trạng thái `RESERVED` (`UNASSIGNED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, hoặc `ServiceOrder CANCELLED`), chặn no-op hoặc thiếu `reason`/`customer_communication_note` (`NFR-12`), chặn sửa giá chốt/phạm vi qua `extra="forbid"` (`POL-RNT-001`, `BR-13`), cưỡng chế `DSP`-only write vs `SAL`/`MGR` read-only (`NFR-01`), và giữ `BR-18` trên `PUB-04`.

**Independent Test**: Thử gọi đổi/bỏ giữ trên `UNASSIGNED`, `HANDED_OVER`, `CANCELLED`, gửi thiếu lý do/ghi chú trao đổi, gửi kèm field thương mại (`locked_amount_vnd`), và thử toàn bộ ma trận RBAC (`401`/`403` cho anon, `SAL`, `MGR`, `WHS`, `FIN`, `ADM`); xác nhận `SAL`/`MGR` xem chỉ đọc không thấy form đổi/bỏ giữ và `PUB-04` không lộ `reason`/`customer_communication_note`/biển số.

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T021 [P] [US3] Extend `tests/unit/test_rental_modification_service.py` with tests rejecting `UNASSIGNED`/`HANDED_OVER`/`COMPLETED`/`CANCELLED` modifications, no-op identical payloads, past-start windows, missing `reason` or `customer_communication_note` (`NFR-12`), `ServiceOrder.locked_amount_vnd` immutability, and `DSP`-only `PermissionDeniedError` (`NFR-01`)
- [X] T022 [P] [US3] Extend `tests/contract/test_rental_modification_api.py` with `extra="forbid"` commercial-mutation rejection (`400`/`422`) and complete `401`/`403` RBAC matrix across `SAL`, `MGR`, `WHS`, `FIN`, `ADM`, and anonymous callers for both `RNT-02` endpoints
- [X] T023 [P] [US3] Extend `tests/integration/test_rental_modification_workflow.py` verifying `400` preserves `reason`/`customer_communication_note` SSR inputs, `SAL`/`MGR` see read-only `/rentals/{code}` without modify/release forms, non-`DSP` SSR `POST` returns `403`, and `PUB-04` isolates internal negotiation notes (`BR-18`)

### Implementation for User Story 3

- [X] T024 [US3] Harden pre-handover state gates (`order.status == CONFIRMED` and `rental.status == RESERVED`), no-op guard, past-start guard, and `DSP` role assertions in `src/services/rental_reservation_service.py`, `src/api/v1/rentals.py`, and `src/web/rentals.py`
- [X] T025 [US3] Ensure `DSP`-only visibility for RNT-02 modify/release forms and read-only audit banner for `SAL`/`MGR` in `src/templates/rentals/detail.html`

**Checkpoint**: Tất cả 3 User Stories (`US1`, `US2`, `US3`) hoạt động độc lập và vượt qua mọi bài kiểm thử.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm định hồi quy toàn repo, quét tuân thủ Hiến pháp/`AGENTS.md`, kiểm chứng `quickstart.md` và cập nhật `graphify`.

- [X] T026 Run dedicated `RNT-02` test suite (`pytest tests/unit/test_rental_modification_service.py tests/contract/test_rental_modification_api.py tests/integration/test_rental_modification_workflow.py -v`) and full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T027 Run `AGENTS.md` compliance checks: scan `src/` for zero `print()` statements, verify `/openapi.json` mounts both `/api/v1/rentals/{rental_code}/modify-reservation` and `/api/v1/rentals/{rental_code}/release-reservation`, and validate scenarios in `specs/023-rental-reservation-modification/quickstart.md`
- [X] T028 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay lập tức (`T001` -> `T002`).
- **Foundational (Phase 2)**: Phụ thuộc Phase 1 (`T003`–`T006` chặn toàn bộ User Stories). `T003`, `T004`, `T005` có thể chạy song song vì khác file.
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T006`). Trong Phase 3: tests TDD `T007`–`T009` viết song song trước -> `T010` -> `T011`/`T012` -> `T013`.
- **User Story 2 (Phase 4)**: Phụ thuộc `T010`–`T013` của `US1`. Tests `T014`–`T016` viết song song trước -> `T017` -> `T018`/`T019` -> `T020`.
- **User Story 3 (Phase 5)**: Phụ thuộc `T017`–`T020`. Tests `T021`–`T023` viết song song trước -> `T024`/`T025`.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T025`.

### Parallel Opportunities

- **Phase 2**: `T003` (`src/models/rental_audit.py`), `T004` (`src/schemas/rental.py`), `T005` (`src/repositories/booking_repo.py`).
- **Phase 3 (US1)**: `T007`, `T008`, `T009` (TDD tests); `T011` (`src/api/v1/rentals.py`) + `T012` (`src/web/rentals.py`).
- **Phase 4 (US2)**: `T014`, `T015`, `T016` (TDD tests); `T018` + `T019`.
- **Phase 5 (US3)**: `T021`, `T022`, `T023` (TDD tests).

---

## Parallel Example: User Story 1 (MVP)

```text
# 1. Viết toàn bộ test TDD cho US1 song song trước:
- T007 [P] [US1] Unit tests in tests/unit/test_rental_modification_service.py
- T008 [P] [US1] Contract tests in tests/contract/test_rental_modification_api.py
- T009 [P] [US1] Integration tests in tests/integration/test_rental_modification_workflow.py

# 2. Sau khi xác nhận fail (RED), triển khai Service -> API/SSR Routers -> Template:
- T010 [US1] modify_reservation & search_available_trucks(mode=modify) in src/services/rental_reservation_service.py
- T011 [P] [US1] API endpoints in src/api/v1/rentals.py + T012 [P] [US1] SSR routes in src/web/rentals.py
- T013 [US1] UI section in src/templates/rentals/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Phase 1 (`T001`–`T002`) và Phase 2 (`T003`–`T006`).
2. Hoàn thành Phase 3 (`T007`–`T013` — US1).
3. **STOP and VALIDATE**: Chạy riêng suite US1 kiểm chứng đổi xe/khung giờ nguyên tử và đồng bộ `/schedule`.

### Incremental Delivery

1. Setup + Foundational -> Sẵn sàng DB `customer_communication_note` & inline `ResourceBooking` release (`T001`–`T006`).
2. User Story 1 -> Đổi xe hoặc đổi khung giờ giữ xe (`RESERVED -> RESERVED`, `T007`–`T013`).
3. User Story 2 -> Rollback an toàn bảo toàn booking cũ + Bỏ giữ về `UNASSIGNED` không hủy đơn (`T014`–`T020`).
4. User Story 3 -> Khóa trạng thái `RESERVED`, bắt buộc lý do/trao đổi, bất biến giá chốt & RBAC `DSP` (`T021`–`T025`).
5. Polish -> Full `pytest`, zero `print()`, `/openapi.json`, `graphify update .` (`T026`–`T028`).

---

## Notes

- Không bao giờ gọi `ResourceBookingRepository.cancel_bookings_by_reference()` trong `RNT-02` vì hàm đó tự gọi `commit()`; luôn dùng `cancel_bookings_by_reference_inline()` trong cùng transaction với `_RESERVATION_LOCK`.
- Bỏ giữ xe chỉ đưa `RentalRecord` về `UNASSIGNED`, giữ nguyên `ServiceOrder CONFIRMED` (muốn hủy đơn phải qua `SAL-09`).

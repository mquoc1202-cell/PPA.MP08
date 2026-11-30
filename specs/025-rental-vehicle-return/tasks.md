---

description: "Actionable task list for RNT-04 Ghi nhận trả xe"
---

# Tasks: Ghi Nhận Trả Xe (RNT-04)

**Input**: Design documents from `specs/025-rental-vehicle-return/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/025-rental-vehicle-return/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/025-rental-vehicle-return/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/025-rental-vehicle-return/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/025-rental-vehicle-return/data-model.md), [rentals-return-api.md](file:///d:/PPA.MP08_GROUP3/specs/025-rental-vehicle-return/contracts/rentals-return-api.md)

**Tests**: Bắt buộc theo Constitution Principle IV (TDD — viết test RED trước khi triển khai từng User Story).  
**Organization**: Chia theo 3 User Stories (`US1`, `US2`, `US3`) để kiểm chứng độc lập từng lát cắt giá trị.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc tác vụ chưa hoàn thành)
- **[Story]**: Nhãn User Story (`[US1]`, `[US2]`, `[US3]`) cho các phase nghiệp vụ

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Kiểm tra nền kiểm thử `RNT-01`/`RNT-02`/`RNT-03` và chuẩn bị auto-migration SQLite cho các cột nhận lại xe.

- [X] T001 Verify baseline rental test suites pass (`pytest tests/unit/test_rental_reservation_service.py tests/unit/test_rental_modification_service.py tests/unit/test_rental_handover_service.py -v`)
- [X] T002 [P] Register SQLite auto-migration helper for new `rental_records` return columns (`specs/025-rental-vehicle-return/data-model.md`: `RentalRecord.actual_return_at`, `RentalRecord.return_recorded_at`, `RentalRecord.return_by_user_id`, `RentalRecord.return_by_username`, `RentalRecord.return_person_name`, `RentalRecord.return_person_phone`, `RentalRecord.return_odometer_km`, `RentalRecord.return_body_condition`, `RentalRecord.return_fuel_level`, `RentalRecord.return_accessories`, `RentalRecord.return_needs_maintenance`, `RentalRecord.return_maintenance_note`, `RentalRecord.late_minutes`, `RentalRecord.return_idempotency_key`) in `src/main.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Mở rộng database model, schema validation và repository primitives cho `RNT-04`.

- [X] T003 [P] Extend `RentalRecord` with return columns and non-negative constraints (`specs/025-rental-vehicle-return/data-model.md`: `RentalRecord.actual_return_at`, `RentalRecord.return_recorded_at`, `RentalRecord.return_by_user_id`, `RentalRecord.return_by_username`, `RentalRecord.return_person_name`, `RentalRecord.return_person_phone`, `RentalRecord.return_odometer_km`, `RentalRecord.return_body_condition`, `RentalRecord.return_fuel_level`, `RentalRecord.return_accessories`, `RentalRecord.return_needs_maintenance`, `RentalRecord.return_maintenance_note`, `RentalRecord.late_minutes`, `RentalRecord.return_idempotency_key`) in `src/models/rental_record.py`
- [X] T004 [P] Add `RentalReturnRequest`, `RentalReturnNoteCreateRequest`, and extend `RentalSummaryItem` & `RentalDetail` (`specs/025-rental-vehicle-return/data-model.md`) in `src/schemas/rental.py`
- [X] T005 [P] Add `complete_rental_bookings_inline(...)` (updating `ResourceBooking.status = COMPLETED` and `end_time = actual_return_at` without internal commit) in `src/repositories/booking_repo.py`
- [X] T006 Add `confirm_return_with_version_lock(...)` (requiring `status == HANDED_OVER AND version == expected_version`) and return conflict query helpers in `src/repositories/rental_repo.py` (depends on T003)

**Checkpoint**: Nền schema, DTO validation và repository transaction primitives sẵn sàng cho US1–US3.

---

## Phase 3: User Story 1 — Đối chiếu tình trạng trả xe và giải phóng phương tiện (Priority: P1) 🎯 MVP

**Goal**: Cho phép `DSP` đối chiếu biên bản bàn giao (`RNT-03`) và ghi nhận trả xe (`HANDED_OVER -> RETURNED`), kiểm tra `ODO trả >= ODO giao`, `thời điểm trả` trong `[actual_handover_at, hiện tại]`, đính kèm ít nhất 1 bằng chứng `PDF`/`JPG`/`PNG <= 5 MB` (`NFR-07`, `stage='RETURN'`), giải phóng `ResourceBooking` tại `actual_return_at`, giữ nguyên vẹn phần bàn giao gốc (`TPL-RNT-001`), giữ đơn hàng `IN_PROGRESS` (`operational_status=RETURNED`) và ghi nhật ký `RETURNED`.

**Independent Test**: Từ hồ sơ `HANDED_OVER`, `DSP` gửi trả xe hợp lệ -> `RentalRecord` chuyển `RETURNED`, tính đúng `distance_traveled_km = return_odometer_km - handover_odometer_km`, `ResourceBooking` chuyển `COMPLETED` kết thúc đúng `actual_return_at`, mọi trường & bằng chứng `HANDOVER` giữ nguyên, đơn `IN_PROGRESS`; ODO trả nhỏ hơn ODO giao, thời điểm trả trước bàn giao hoặc tương lai, hoặc sai tệp `NFR-07` bị chặn `400` giữ `HANDED_OVER`.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T007 [P] [US1] Write unit tests for `confirm_return` happy path (`HANDED_OVER -> RETURNED`, `ResourceBooking -> COMPLETED` at `actual_return_at`, early return freeing schedule, non-overwrite of `RNT-03` handover data & evidences, `RETURNED` audit) and rejections (`return_odometer_km < handover_odometer_km`, `actual_return_at < actual_handover_at` or future, missing/invalid `NFR-07` files, non-`HANDED_OVER` statuses) in `tests/unit/test_rental_return_service.py`
- [X] T008 [P] [US1] Write API contract tests for `POST /api/v1/rentals/{rental_code}/return` (`multipart/form-data` `200`, `400`/`422` ODO/time/file validation errors) and `GET /api/v1/rentals/{rental_code}/evidence/{evidence_id}/download` serving `RETURN` evidences in `tests/contract/test_rental_return_api.py`
- [X] T009 [P] [US1] Write SSR integration workflow tests covering `RNT-03 -> RNT-04` handover vs return comparison table, `400` form retention on invalid ODO/file, `303 ?returned=1`, `/schedule` displaying `COMPLETED` release at actual return time, and next rental reserve allowed after early return in `tests/integration/test_rental_return_workflow.py`

### Implementation for User Story 1

- [X] T010 [US1] Implement `confirm_return(...)`, ODO/handover window comparison (`distance_traveled_km`, `[actual_handover_at, now]`), `NFR-07` `stage='RETURN'` evidence persistence, `RentalDetail` handover+return projection in `src/services/rental_reservation_service.py` (cites `specs/025-rental-vehicle-return/data-model.md`)
- [X] T011 [P] [US1] Add `POST /api/v1/rentals/{rental_code}/return` (`multipart/form-data`) endpoint in `src/api/v1/rentals.py` per `specs/025-rental-vehicle-return/contracts/rentals-return-api.md`
- [X] T012 [P] [US1] Add SSR `POST /rentals/{rental_code}/return` (`multipart/form-data` with form retention via `return_form_data`) in `src/web/rentals.py`
- [X] T013 [US1] Add **Đối Chiếu & Ghi Nhận Trả Xe (RNT-04 / TPL-RNT-001)** form and side-by-side Handover vs Return comparison panel in `src/templates/rentals/detail.html`

**Checkpoint**: User Story 1 (MVP) đạt 100% test PASS.

---

## Phase 4: User Story 2 — Cờ quá hạn chưa trả (`BR-09`), thời gian vượt hạn khi trả muộn và đề nghị phụ phí `SAL-08` (Priority: P2)

**Goal**: Tự động bật cờ quá hạn (`is_overdue`, `overdue_minutes`) khi đang `HANDED_OVER` vượt `reserved_end_time` (chặn giao việc mới theo `BR-09` và hiển thị xung đột tương lai), tính & hiển thị số phút trả muộn (`late_minutes`, `late_duration_display`) khi trả trễ **không tự phạt tiền**, và tích hợp xem/đề nghị phụ phí `SAL-08` ngay trên hồ sơ thuê.

**Independent Test**: Tạo hồ sơ `HANDED_OVER` đã qua `reserved_end_time` -> `/rentals` và `/rentals/{code}` hiện `QUÁ HẠN` + `overdue_future_conflicts` và chặn điều phối khác `409 BR-09`; khi trả xe trễ -> `late_minutes > 0` hiển thị thời lượng vượt nhưng `ServiceOrder.locked_amount_vnd` = ban đầu (`0` phạt tự động); `DSP` gửi đề nghị phụ phí `SAL-08` tạo khoản `PENDING` gắn `order_code`.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T014 [P] [US2] Extend `tests/unit/test_rental_return_service.py` with tests asserting dynamic `is_overdue`/`overdue_minutes` + `overdue_future_conflicts` while `HANDED_OVER` past `reserved_end_time`, `BR-09` blocking of any new `TRN-02`/`RNT-01`/`RNT-03` on overdue truck, `late_minutes` calculation on late return with zero automatic fine/price mutation, and `SAL-08` surcharge summary linkage
- [X] T015 [P] [US2] Extend `tests/contract/test_rental_return_api.py` asserting API `is_overdue`/`overdue_future_conflicts` before return, `late_minutes`/`late_duration_display` on late return without price change, and `DSP` proposing `SAL-08` surcharge via `POST /api/v1/sales/orders/{order_code}/surcharges` updates `surcharge_count`/`pending_surcharge_count`
- [X] T016 [P] [US2] Extend `tests/integration/test_rental_return_workflow.py` verifying `QUÁ HẠN` badge on `/rentals` list and `/rentals/{code}` detail + `BR-09` warning, late-return excess duration display without penalty, and end-to-end `DSP` surcharge submission (`SAL-08`) from rental detail page

### Implementation for User Story 2

- [X] T017 [US2] Compute dynamic `is_overdue`/`overdue_minutes`/`overdue_duration_display`/`overdue_future_conflicts`, `late_minutes`/`late_duration_display` (`0` auto-fine), and query linked `SAL-08` `ServiceOrderSurcharge` counts (`specs/025-rental-vehicle-return/data-model.md`: `RentalRecord.late_minutes`, `RentalSummaryItem.is_overdue`, `RentalDetail.overdue_future_conflicts`, `RentalDetail.surcharge_count`) in `src/services/rental_reservation_service.py`
- [X] T018 [P] [US2] Render red `QUÁ HẠN` badge & overdue duration on `src/templates/rentals/list.html`
- [X] T019 [P] [US2] Render overdue `BR-09` alert + future conflict list, late return duration comparison (with zero auto-fine notice), and `SAL-08` surcharge proposal shortcut/summary on `src/templates/rentals/detail.html` and `src/web/rentals.py`

**Checkpoint**: User Stories US1 và US2 PASS 100%, đồng bộ chặt `BR-09` và `SAL-08`.

---

## Phase 5: User Story 3 — Đặt `MAINTENANCE` theo `TRN-01`, bất biến biên bản, ghi chú bổ sung, idempotency, RBAC và bảo mật `PUB-04` (Priority: P3)

**Goal**: Tích hợp chuyển xe sang `MAINTENANCE` theo `TRN-01` sau khi trả (chặn đặt `MAINTENANCE` và cảnh báo nếu còn lịch tương lai nhưng vẫn hoàn tất `RETURNED`), hỗ trợ `return_idempotency_key` chống gửi lặp (`NFR-05`) & `ThreadPoolExecutor` concurrency guard, bảo toàn bất biến dữ liệu trả, cho phép `DSP` thêm ghi chú bổ sung giai đoạn `RETURN`, cưỡng chế `DSP`-only write vs `SAL`/`MGR` read-only (`NFR-01`), và cô lập hoàn toàn dữ liệu nhận lại khỏi `PUB-04` (`BR-18`).

**Independent Test**: Trả xe chọn `needs_maintenance=true` khi không còn lịch tương lai -> xe sang `MAINTENANCE`; khi còn lịch tương lai -> hồ sơ đạt `RETURNED` kèm `maintenance_applied=false` và `maintenance_conflicting_bookings`; gửi lặp trả `idempotent_replay=true`; thử sửa/xóa biên bản trả bị chặn, `DSP` thêm `return-notes` gắn tác giả/thời gian; ma trận RBAC `401`/`403` cho anon/`SAL`/`MGR`/`WHS`/`FIN`/`ADM`; `PUB-04` chỉ có `RENTAL_RETURNED` an toàn (`BR-18`).

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T020 [P] [US3] Extend `tests/unit/test_rental_return_service.py` verifying `needs_maintenance=True` transitions clean truck to `MAINTENANCE`, preserves `RETURNED` with `maintenance_applied=False` + conflict details when future booking exists, `return_idempotency_key` replay, `ThreadPoolExecutor` concurrent return race, post-return immutability + `add_return_note` (`HANDED_OVER`/`COMPLETED` rejections, `DSP`-only `PermissionDeniedError`)
- [X] T021 [P] [US3] Extend `tests/contract/test_rental_return_api.py` covering `POST /api/v1/rentals/{rental_code}/return-notes` (`200`, `400` XSS/short note or invalid state), `200` `meta.idempotent_replay == true` on duplicate return, `needs_maintenance` `TRN-01` behavior, and complete `401`/`403` RBAC matrix across anonymous, `SAL`, `MGR`, `WHS`, `FIN`, `ADM`
- [X] T022 [P] [US3] Extend `tests/integration/test_rental_return_workflow.py` verifying SSR `TRN-01` maintenance success vs blocked future-booking alert (`?maint_blocked=1`), `?replay=1` banner, read-only return protocol view + download for `SAL`/`MGR` without `DSP` forms, `403` on non-`DSP` SSR POSTs, `NFR-12` XSS + `400` note retention, and `PUB-04` `/api/v1/public/lookup` exposing `RENTAL_RETURNED` without leaking ODO/damages/notes/evidences (`BR-18`)

### Implementation for User Story 3

- [X] T023 [US3] Implement post-commit `TruckService.change_truck_status(..., TruckStatus.MAINTENANCE)` integration (setting `maintenance_applied`/`maintenance_block_reason`/`maintenance_conflicting_bookings` without rolling back `RETURNED`), `return_idempotency_key` replay handling, and `add_return_note(...)` (`RentalNoteStage.RETURN`) in `src/services/rental_reservation_service.py` (cites `specs/025-rental-vehicle-return/data-model.md`)
- [X] T024 [P] [US3] Mount `POST /api/v1/rentals/{rental_code}/return-notes` (`src/api/v1/rentals.py`) and SSR `POST /rentals/{rental_code}/return-notes` (`src/web/rentals.py`) with `DSP` role guard, `&maint_blocked=1` warning rendering, and `400` note retention
- [X] T025 [US3] Project `BR-18`-safe `RENTAL_RETURNED` milestone and `"Đã trả xe thuê"` public status for `RETURNED` rentals in `src/services/progress_lookup_service.py`
- [X] T026 [US3] Render immutable Return Protocol summary card (Handover vs Return diff, ODO traveled, late duration, `TRN-01` maintenance status/conflict alert), `RETURN` evidence downloads, `RETURN` addendum notes timeline & `DSP`-only form (`COMPLETED` disabled) in `src/templates/rentals/detail.html`

**Checkpoint**: Cả 3 User Stories (`US1`, `US2`, `US3`) hoạt động độc lập và PASS 100%.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm định hồi quy toàn repo, tuân thủ `AGENTS.md`/`Constitution VI`, smoke check `/openapi.json` và cập nhật `graphify`.

- [X] T027 Run dedicated `RNT-04` test suite (`pytest tests/unit/test_rental_return_service.py tests/contract/test_rental_return_api.py tests/integration/test_rental_return_workflow.py -v`) and full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T028 Run `AGENTS.md` compliance checks: scan `src/` for zero `print()`, verify `/openapi.json` mounts `/api/v1/rentals/{rental_code}/return` and `/api/v1/rentals/{rental_code}/return-notes`, audit `0px` UI rules on `src/templates/rentals/list.html` and `src/templates/rentals/detail.html`, and validate all scenarios in `specs/025-rental-vehicle-return/quickstart.md`
- [X] T029 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay (`T001` -> `T002`).
- **Foundational (Phase 2)**: Chặn toàn bộ User Stories (`T003`–`T005` song song -> `T006`).
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T006`). Tests `T007`–`T009` viết song song trước -> `T010` -> `T011`/`T012` song song -> `T013`.
- **User Story 2 (Phase 4)**: Phụ thuộc `US1` (`T010`–`T013`). Tests `T014`–`T016` viết song song trước -> `T017` -> `T018`/`T019` song song.
- **User Story 3 (Phase 5)**: Phụ thuộc `US2` (`T017`–`T019`). Tests `T020`–`T022` viết song song trước -> `T023` -> `T024`/`T025` song song -> `T026`.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T026`.

### Parallel Opportunities

- **Phase 2**: `T003` (`rental_record.py`), `T004` (`schemas/rental.py`), `T005` (`booking_repo.py`).
- **Phase 3 (US1)**: `T007`–`T009` (TDD tests); `T011` + `T012` (routers).
- **Phase 4 (US2)**: `T014`–`T016` (TDD tests); `T018` + `T019` (list/detail views).
- **Phase 5 (US3)**: `T020`–`T022` (TDD tests); `T024` + `T025` (routers & `PUB-04`).

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Setup + Foundational (`T001`–`T006`).
2. Hoàn thành User Story 1 (`T007`–`T013`).
3. **STOP and VALIDATE**: Chạy riêng test suite US1 xác nhận `HANDED_OVER -> RETURNED` giải phóng lịch tại `actual_return_at` và bảo toàn phần bàn giao.

### Incremental Delivery

1. Setup + Foundational (`T001`–`T006`).
2. User Story 1 -> Đối chiếu giao-nhận `TPL-RNT-001` & giải phóng xe (`T007`–`T013`).
3. User Story 2 -> Cờ quá hạn `BR-09`, trả muộn không tự phạt & `SAL-08` (`T014`–`T019`).
4. User Story 3 -> Bảo dưỡng `TRN-01`, bất biến, idempotency, RBAC & `PUB-04` (`T020`–`T026`).
5. Polish -> Full `pytest`, compliance checks & `graphify update .` (`T027`–`T029`).

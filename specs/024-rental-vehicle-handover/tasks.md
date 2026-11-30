---

description: "Actionable task list for RNT-03 Lập biên bản bàn giao xe"
---

# Tasks: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Input**: Design documents from `specs/024-rental-vehicle-handover/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/024-rental-vehicle-handover/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/024-rental-vehicle-handover/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/024-rental-vehicle-handover/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/024-rental-vehicle-handover/data-model.md), [rentals-handover-api.md](file:///d:/PPA.MP08_GROUP3/specs/024-rental-vehicle-handover/contracts/rentals-handover-api.md)

**Tests**: Bắt buộc theo Constitution Principle IV (TDD — viết test RED trước khi triển khai từng User Story).  
**Organization**: Các tác vụ được chia theo 3 User Stories (`US1`, `US2`, `US3`) để triển khai và kiểm chứng độc lập từng lát cắt giá trị.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể thực hiện song song (khác file, không phụ thuộc tác vụ chưa hoàn thành)
- **[Story]**: Nhãn User Story (`[US1]`, `[US2]`, `[US3]`) cho các phase nghiệp vụ

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Kiểm tra cấu trúc lưu trữ tệp bằng chứng và xác nhận nền kiểm thử `RNT-01`/`RNT-02` hiện hành trước khi mở rộng `RNT-03`.

- [X] T001 Verify handover evidence directory `src/static/uploads/rental_evidence/` bootstrap safety and baseline rental tests pass via `pytest tests/unit/test_rental_reservation_service.py tests/unit/test_rental_modification_service.py`
- [X] T002 [P] Register SQLite auto-migration helper for new `rental_records` handover columns (`specs/024-rental-vehicle-handover/data-model.md`: `RentalRecord.actual_handover_at`, `RentalRecord.handover_recorded_at`, `RentalRecord.handover_by_user_id`, `RentalRecord.handover_by_username`, `RentalRecord.handover_receiver_name`, `RentalRecord.handover_receiver_phone`, `RentalRecord.handover_odometer_km`, `RentalRecord.handover_body_condition`, `RentalRecord.handover_fuel_level`, `RentalRecord.handover_accessories`, `RentalRecord.handover_idempotency_key`, `RentalRecord.identity_verification_required`, `RentalRecord.identity_verification_note`, `RentalRecord.identity_doc_retention_until`) in `src/main.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Mô hình dữ liệu, schema hợp đồng và phương thức repository nền tảng chặn toàn bộ US1–US3.

- [X] T003 [P] Extend `RentalRecord` with handover columns and child relationships (`specs/024-rental-vehicle-handover/data-model.md`: `RentalRecord.actual_handover_at`, `RentalRecord.handover_recorded_at`, `RentalRecord.handover_by_user_id`, `RentalRecord.handover_by_username`, `RentalRecord.handover_receiver_name`, `RentalRecord.handover_receiver_phone`, `RentalRecord.handover_odometer_km`, `RentalRecord.handover_body_condition`, `RentalRecord.handover_fuel_level`, `RentalRecord.handover_accessories`, `RentalRecord.handover_idempotency_key`, `RentalRecord.identity_verification_required`, `RentalRecord.identity_verification_note`, `RentalRecord.identity_doc_retention_until`) in `src/models/rental_record.py`
- [X] T004 [P] Create `RentalEvidence` model (`specs/024-rental-vehicle-handover/data-model.md`: `RentalEvidence.rental_record_id`, `RentalEvidence.stage`, `RentalEvidence.file_path`, `RentalEvidence.file_name`, `RentalEvidence.file_size_bytes`, `RentalEvidence.mime_type`, `RentalEvidence.is_identity_copy`, `RentalEvidence.retention_expires_at`, `RentalEvidence.uploaded_by_user_id`, `RentalEvidence.uploaded_by_username`, `RentalEvidence.created_at`) in `src/models/rental_evidence.py` and export in `src/models/__init__.py`
- [X] T005 [P] Create `RentalHandoverNote` append-only model (`specs/024-rental-vehicle-handover/data-model.md`: `RentalHandoverNote.rental_record_id`, `RentalHandoverNote.stage`, `RentalHandoverNote.note`, `RentalHandoverNote.author_user_id`, `RentalHandoverNote.author_username`, `RentalHandoverNote.created_at`) in `src/models/rental_handover_note.py` and export in `src/models/__init__.py`
- [X] T006 [P] Add Pydantic schemas `RentalHandoverRequest`, `RentalHandoverNoteCreateRequest`, `RentalEvidenceItem`, `RentalHandoverNoteItem`, and extend `RentalDetail` (`specs/024-rental-vehicle-handover/data-model.md`) in `src/schemas/rental.py`
- [X] T007 [P] Add `transition_bookings_status_inline(...)` without internal commit in `src/repositories/booking_repo.py`
- [X] T008 Add repository methods `confirm_handover_with_version_lock(...)`, `has_active_handover_for_truck(...)`, `sync_order_in_progress_handover(...)`, `add_evidence(...)`, `get_evidence_by_id(...)`, and `add_handover_note(...)` in `src/repositories/rental_repo.py` (depends on T003–T005)

**Checkpoint**: Database schema, DTO validation và repository primitives sẵn sàng cho User Stories US1–US3.

---

## Phase 3: User Story 1 — Lập và xác nhận biên bản bàn giao xe (Priority: P1) 🎯 MVP

**Goal**: Cho phép `DSP` lập và xác nhận biên bản bàn giao xe (`TPL-RNT-001` & `NFR-07`) cho hồ sơ `RESERVED` thuộc đơn `CONFIRMED`: chuyển nguyên tử `RESERVED -> HANDED_OVER`, đơn `CONFIRMED -> IN_PROGRESS`, lịch xe `CONFIRMED -> IN_PROGRESS`, lưu bằng chứng `PDF`/`JPG`/`PNG <= 5 MB`, ghi nhận người giao/người nhận, và bảo đảm không lưu mặc định bản sao giấy tờ định danh trừ khi hợp đồng yêu cầu (kèm thời hạn lưu trữ & phân quyền).

**Independent Test**: Từ đơn `CONFIRMED` + hồ sơ `RESERVED`, `DSP` gửi đầy đủ thông tin `TPL-RNT-001` và ít nhất 1 ảnh/PDF hợp lệ -> hồ sơ sang `HANDED_OVER`, đơn sang `IN_PROGRESS`, booking sang `IN_PROGRESS`, audit ghi `HANDED_OVER`, và tệp tải về đúng nội dung; thiếu tệp, sai định dạng, vượt `5 MB` hoặc ODO âm bị chặn `400` và giữ `RESERVED`.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T009 [P] [US1] Write unit tests for `confirm_handover` happy path (`RESERVED -> HANDED_OVER`, `ServiceOrder -> IN_PROGRESS`, `ResourceBooking -> IN_PROGRESS`, `HANDED_OVER` audit, late recording timestamp separation, default non-storage of ID copies vs contract-enabled retention expiry) and `NFR-07` file validation rejections (`> 5 MB`, empty file, spoofed extension, missing file, negative ODO) in `tests/unit/test_rental_handover_service.py`
- [X] T010 [P] [US1] Write API contract tests for `POST /api/v1/rentals/{rental_code}/handover` (`multipart/form-data` `200`, `400`/`422` missing/invalid files or fields, `extra="forbid"` rejection) and `GET /api/v1/rentals/{rental_code}/evidence/{evidence_id}/download` in `tests/contract/test_rental_handover_api.py`
- [X] T011 [P] [US1] Write SSR integration workflow tests covering `RNT-01 -> RNT-03` handover confirmation, form input retention on `400` file/field errors, `/schedule` showing `IN_PROGRESS`, and `/sales/orders/{order_code}` transitioning to `IN_PROGRESS` (blocking `SAL-09` cancellation) in `tests/integration/test_rental_handover_workflow.py`

### Implementation for User Story 1

- [X] T012 [US1] Implement `confirm_handover(...)`, `NFR-07` magic-byte file validator (`<= 5 MB` PDF/JPG/PNG), safe disk storage helper, identity-copy policy enforcement (`RentalRecord.identity_verification_required`, `RentalEvidence.is_identity_copy`, `RentalEvidence.retention_expires_at`), and `get_evidence_download_info(...)` in `src/services/rental_reservation_service.py` (cites `specs/024-rental-vehicle-handover/data-model.md`)
- [X] T013 [P] [US1] Add `POST /api/v1/rentals/{rental_code}/handover` (`multipart/form-data`) and `GET /api/v1/rentals/{rental_code}/evidence/{evidence_id}/download` endpoints in `src/api/v1/rentals.py` per `specs/024-rental-vehicle-handover/contracts/rentals-handover-api.md`
- [X] T014 [P] [US1] Add SSR `POST /rentals/{rental_code}/handover` (`multipart/form-data` with form input retention via `handover_form_data`) and `GET /rentals/{rental_code}/evidence/{evidence_id}/download` routes in `src/web/rentals.py`
- [X] T015 [US1] Add **Lập Biên Bản Bàn Giao Xe (RNT-03)** form (`TPL-RNT-001` fields, hidden `handover_idempotency_key` UUID, optional contract identity-verification toggle, multi-file upload, input retention) in `src/templates/rentals/detail.html`

**Checkpoint**: User Story 1 (MVP) vượt qua toàn bộ unit, contract và integration tests US1.

---

## Phase 4: User Story 2 — Kiểm soát sẵn sàng thực tế (`BR-09`), khóa khung giờ giữ chỗ và chống giao trùng lặp (`NFR-05`) (Priority: P2)

**Goal**: Chặn bàn giao khi xe chưa trả/chưa giải phóng từ công việc trước (`BR-09`) hoặc xe không `ACTIVE` (`BR-08`), chặn bàn giao ngoài khung giờ `[reserved_start_time, reserved_end_time)` (yêu cầu chỉnh lịch qua `RNT-02` trước, không âm thầm tạo chồng lịch), hỗ trợ gửi lại an toàn bằng `idempotency_key` (không nhân đôi biên bản/tệp), và ngăn giao cùng xe lần hai hay tranh chấp đồng thời (`ThreadPoolExecutor`).

**Independent Test**: Thử bàn giao xe đang bận `IN_PROGRESS` ở đơn khác -> `409 Conflict` giữ `RESERVED`; thử bàn giao trước `reserved_start_time` hoặc sau `reserved_end_time` -> `400` yêu cầu chỉnh lịch qua `RNT-02`; gửi lại cùng `idempotency_key` sau thành công -> `200` (`idempotent_replay=true`) không tạo thêm bằng chứng; chạy 2 luồng `ThreadPoolExecutor` trên cùng hồ sơ/cùng xe -> chỉ 1 thành công, luồng sau nhận xung đột.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T016 [P] [US2] Extend `tests/unit/test_rental_handover_service.py` with tests for `BR-09` unreleased freight/rental truck rejection (`409`), `BR-08` maintenance/inactive rejection, out-of-window handover timestamp rejection (requiring `RNT-02`, zero silent booking mutation), idempotent replay returning `idempotent_replay=True` without duplicate `RentalEvidence`, second rental blocked from handing over same truck, and `ThreadPoolExecutor` concurrency race
- [X] T017 [P] [US2] Extend `tests/contract/test_rental_handover_api.py` with tests for `409 Conflict` (`BR-09` / stale `version` / second rental using same truck), `400` out-of-window rejection, and `200` `meta.idempotent_replay == true` on duplicate handover submission with identical `idempotency_key`
- [X] T018 [P] [US2] Extend `tests/integration/test_rental_handover_workflow.py` covering SSR `RNT-02` reschedule -> `RNT-03` handover after initially out-of-window rejection, SSR `409 Conflict` preserving entered form values, and idempotent double-POST redirect `?replay=1`

### Implementation for User Story 2

- [X] T019 [US2] Enforce strict `BR-08`/`BR-09` readiness check, `[reserved_start_time, reserved_end_time)` window guard, active-truck double-handover guard, and `_RESERVATION_LOCK` + `idempotency_key` replay handling (`specs/024-rental-vehicle-handover/data-model.md`: `RentalRecord.handover_idempotency_key`, `RentalDetail.idempotent_replay`) in `src/services/rental_reservation_service.py`
- [X] T020 [US2] Ensure `meta={"idempotent_replay": detail.idempotent_replay}` in JSON API (`src/api/v1/rentals.py`), `&replay=1` redirect banner in SSR (`src/web/rentals.py`), and `RNT-02` quick link hint on `400`/`409` handover banner in `src/templates/rentals/detail.html`

**Checkpoint**: User Stories US1 và US2 PASS 100%, bảo toàn chống giao trùng và chồng lịch.

---

## Phase 5: User Story 3 — Bất biến biên bản đã xác nhận, ghi chú bổ sung, phân quyền `DSP`/`SAL`/`MGR` và bảo mật `PUB-04` (Priority: P3)

**Goal**: Bảo vệ biên bản đã xác nhận khỏi mọi chỉnh sửa/xóa sau khi `HANDED_OVER`, cho phép `DSP` thêm ghi chú bổ sung nối tiếp có tác giả & thời gian (`RentalHandoverNote`), cưỡng chế `DSP`-only write vs `SAL`/`MGR` chỉ đọc (`403` với `SAL`/`MGR`/`WHS`/`FIN`/`ADM`, `401` nếu chưa đăng nhập, hạn chế tải tệp định danh theo thời hạn lưu trữ), và cô lập hoàn toàn dữ liệu bàn giao nội bộ khỏi `PUB-04` (`BR-18`).

**Independent Test**: Trên hồ sơ `HANDED_OVER`, mọi nỗ lực gọi lại bàn giao mới (khác key) hoặc gửi trên `UNASSIGNED`/`RETURNED`/`COMPLETED`/`CANCELLED` bị chặn; `DSP` thêm ghi chú bổ sung nối tiếp thành công và thấy đủ `author_username` + `created_at` bên dưới biên bản gốc bất biến; ma trận RBAC `401`/`403` cho `SAL`/`MGR`/`WHS`/`FIN`/`ADM` đạt 100%; `POST /api/v1/public/lookup` chỉ hiện thông tin công khai an toàn (`BR-18`) và tuyệt đối không chứa tên người nhận/người giao, ODO, tình trạng xe, ảnh/PDF hay ghi chú bổ sung.

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T021 [P] [US3] Extend `tests/unit/test_rental_handover_service.py` verifying handover rejection on `UNASSIGNED`/`RETURNED`/`COMPLETED`/`CANCELLED`, confirmed-protocol immutability, `add_handover_note` append-only creation (`RentalHandoverNote` with author & timestamp, blocked on `UNASSIGNED`/`RESERVED`/`COMPLETED`/`CANCELLED`), `DSP`-only `PermissionDeniedError` (`SAL`/`MGR`/`WHS`/`FIN`/`ADM`), and expired identity-copy download blocking
- [X] T022 [P] [US3] Extend `tests/contract/test_rental_handover_api.py` covering `POST /api/v1/rentals/{rental_code}/handover-notes` (`200`, `400` XSS/short note or invalid status), and full `401`/`403` RBAC matrix across anonymous, `SAL`, `MGR`, `WHS`, `FIN`, `ADM` on `/handover`, `/handover-notes`, and `/evidence/{id}/download`
- [X] T023 [P] [US3] Extend `tests/integration/test_rental_handover_workflow.py` verifying read-only confirmed handover view + evidence download + addendum display for `SAL`/`MGR` (without `DSP` write forms), `403` on non-`DSP` SSR POSTs, `NFR-12` XSS escaping & `400` addendum input retention, and `PUB-04` `/api/v1/public/lookup` (`BR-18`) hiding all internal handover fields, evidence names, and addendum notes

### Implementation for User Story 3

- [X] T024 [US3] Implement `add_handover_note(...)` (append-only on `HANDED_OVER`/`RETURNED`, `NFR-12` sanitization, `DSP`-only gate) and identity-copy retention/role check inside `get_evidence_download_info(...)` in `src/services/rental_reservation_service.py` (cites `specs/024-rental-vehicle-handover/data-model.md`: `RentalHandoverNote.note`, `RentalHandoverNote.author_username`, `RentalHandoverNote.created_at`, `RentalEvidence.retention_expires_at`)
- [X] T025 [P] [US3] Mount `POST /api/v1/rentals/{rental_code}/handover-notes` (`src/api/v1/rentals.py`) and SSR `POST /rentals/{rental_code}/handover-notes` (`src/web/rentals.py`) with `DSP` role dependency and `400` form retention
- [X] T026 [US3] Verify and project only `BR-18`-safe public handover timestamp milestone (excluding receiver/actor, ODO, body/fuel/accessories, plate, evidence, and addendum notes) for `RENTAL` orders in `src/services/progress_lookup_service.py`
- [X] T027 [US3] Render immutable confirmed handover summary card, downloadable `PDF`/`JPG`/`PNG` evidence list, append-only addendum notes timeline, `DSP`-only addendum form (`COMPLETED`/`CANCELLED` disabled), and `SAL`/`MGR` read-only banner in `src/templates/rentals/detail.html`

**Checkpoint**: Cả 3 User Stories (`US1`, `US2`, `US3`) hoạt động độc lập và PASS toàn bộ kiểm thử.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm thử hồi quy toàn hệ thống, quét tuân thủ Hiến pháp/`AGENTS.md`, smoke check `/openapi.json`, đối chiếu `quickstart.md` và cập nhật `graphify`.

- [X] T028 Run dedicated `RNT-03` test suite (`pytest tests/unit/test_rental_handover_service.py tests/contract/test_rental_handover_api.py tests/integration/test_rental_handover_workflow.py -v`) and full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T029 Run `AGENTS.md` compliance checks: scan `src/` for zero `print()` statements, verify `/openapi.json` mounts `/api/v1/rentals/{rental_code}/handover`, `/api/v1/rentals/{rental_code}/handover-notes`, and `/api/v1/rentals/{rental_code}/evidence/{evidence_id}/download`, audit `0px` UI rules (`Constitution VI`) on `src/templates/rentals/detail.html`, and validate all scenarios in `specs/024-rental-vehicle-handover/quickstart.md`
- [X] T030 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay (`T001` -> `T002`).
- **Foundational (Phase 2)**: Chặn mọi User Story (`T003`–`T007` chạy song song vì khác file -> `T008`).
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T008`). Tests `T009`–`T011` viết song song trước -> `T012` -> `T013`/`T014` song song -> `T015`.
- **User Story 2 (Phase 4)**: Phụ thuộc `T012`–`T015` của `US1`. Tests `T016`–`T018` viết song song trước -> `T019` -> `T020`.
- **User Story 3 (Phase 5)**: Phụ thuộc `T019`–`T020`. Tests `T021`–`T023` viết song song trước -> `T024` -> `T025`/`T026` song song -> `T027`.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T027`.

### Parallel Opportunities

- **Phase 2**: `T003` (`rental_record.py`), `T004` (`rental_evidence.py`), `T005` (`rental_handover_note.py`), `T006` (`schemas/rental.py`), `T007` (`booking_repo.py`).
- **Phase 3 (US1)**: `T009`, `T010`, `T011` (TDD tests); `T013` (`api/v1/rentals.py`) + `T014` (`web/rentals.py`).
- **Phase 4 (US2)**: `T016`, `T017`, `T018` (TDD tests).
- **Phase 5 (US3)**: `T021`, `T022`, `T023` (TDD tests); `T025` + `T026`.

---

## Parallel Example: User Story 1 (MVP)

```text
# 1. Viết toàn bộ TDD tests cho US1 song song:
- T009 [P] [US1] Unit tests in tests/unit/test_rental_handover_service.py
- T010 [P] [US1] Contract tests in tests/contract/test_rental_handover_api.py
- T011 [P] [US1] Integration tests in tests/integration/test_rental_handover_workflow.py

# 2. Sau khi xác nhận fail (RED), triển khai Service -> Routers -> UI:
- T012 [US1] confirm_handover & NFR-07 validator in src/services/rental_reservation_service.py
- T013 [P] [US1] API endpoints in src/api/v1/rentals.py + T014 [P] [US1] SSR routes in src/web/rentals.py
- T015 [US1] UI handover panel in src/templates/rentals/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Phase 1 (`T001`–`T002`) và Phase 2 (`T003`–`T008`).
2. Hoàn thành Phase 3 (`T009`–`T015` — US1).
3. **STOP and VALIDATE**: Chạy riêng bộ test US1 kiểm chứng bàn giao nguyên tử `RESERVED -> HANDED_OVER` và đính kèm tệp `NFR-07`.

### Incremental Delivery

1. Setup + Foundational -> Sẵn sàng DB `rental_records`, `rental_evidences`, `rental_handover_notes` (`T001`–`T008`).
2. User Story 1 -> Biên bản bàn giao đầy đủ `TPL-RNT-001` & `NFR-07`, `HANDED_OVER` (`T009`–`T015`).
3. User Story 2 -> Khóa sẵn sàng `BR-09`, khóa khung giữ chỗ & idempotency `NFR-05` (`T016`–`T020`).
4. User Story 3 -> Bất biến biên bản, ghi chú bổ sung, RBAC `DSP`/`SAL`/`MGR` & cô lập `PUB-04` (`T021`–`T027`).
5. Polish -> Full `pytest`, zero `print()`, `/openapi.json`, `graphify update .` (`T028`–`T030`).

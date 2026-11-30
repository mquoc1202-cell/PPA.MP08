---

description: "Task list for RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)"
---

# Tasks: RNT-05 — Hoàn tất hồ sơ thuê xe (Rental Record Completion)

**Input**: Design documents from `/specs/026-rental-record-completion/`  
**Prerequisites**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/plan.md), [spec.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/spec.md), [research.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/research.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/data-model.md), [rentals-completion-api.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/contracts/rentals-completion-api.md), [quickstart.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/quickstart.md)

**Tests**: Bắt buộc theo Hiến pháp dự án Principle IV (TDD) — viết test unit, contract API và integration SSR/E2E trước khi triển khai từng User Story.

**Organization**: Tasks được nhóm theo 3 User Stories (`US1`, `US2`, `US3`) để từng story hoàn chỉnh và kiểm thử độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (khác file, không phụ thuộc task chưa xong)
- **[Story]**: Nhãn User Story (`[US1]`, `[US2]`, `[US3]`) cho các phase nghiệp vụ

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Khởi tạo kiểm tra môi trường nền và bộ test thuê xe `RNT-01`..`RNT-04` trước khi bổ sung `RNT-05`.

- [X] T001 Verify repository prerequisites and baseline rental test suite pass (`pytest tests/unit/test_rental_return_service.py tests/contract/test_rental_return_api.py tests/integration/test_rental_return_workflow.py -v`) and confirm upload directory handling via `RENTAL_EVIDENCE_UPLOAD_DIR`
- [X] T002 Verify SQLite startup auto-migration loop for `rental_records` and table auto-creation hooks in `src/main.py` and `src/models/__init__.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Hạ tầng model, migration, DTO validation và repository transaction primitives dùng chung cho toàn bộ `US1`, `US2`, `US3`.

**⚠️ CRITICAL**: Không bắt đầu User Story trước khi Phase 2 hoàn tất.

- [X] T003 [P] Add 5 completion columns & `completion_exceptions` relationship to `RentalRecord` (cites `specs/026-rental-record-completion/data-model.md`: `RentalRecord.completed_at`, `RentalRecord.completed_by_user_id`, `RentalRecord.completed_by_username`, `RentalRecord.completion_note`, `RentalRecord.completion_idempotency_key`) in `src/models/rental_record.py`
- [X] T004 [P] Create `RentalCompletionException` and `RentalCompletionExceptionAuditLog` SQLAlchemy models with strict `CHECK` constraints (cites `specs/026-rental-record-completion/data-model.md`: `RentalCompletionException.exception_code`, `RentalCompletionException.rental_record_id`, `RentalCompletionException.category`, `RentalCompletionException.title`, `RentalCompletionException.description`, `RentalCompletionException.proposed_resolution`, `RentalCompletionException.reference_amount_vnd`, `RentalCompletionException.evidence_original_name`, `RentalCompletionException.evidence_stored_name`, `RentalCompletionException.evidence_content_type`, `RentalCompletionException.evidence_size_bytes`, `RentalCompletionException.status`, `RentalCompletionException.requested_by_user_id`, `RentalCompletionException.requested_by_username`, `RentalCompletionException.requested_by_role`, `RentalCompletionException.requested_at`, `RentalCompletionException.reviewed_by_user_id`, `RentalCompletionException.reviewed_by_username`, `RentalCompletionException.review_notes`, `RentalCompletionException.reviewed_at`, `RentalCompletionException.idempotency_key`, `RentalCompletionException.version`, `RentalCompletionExceptionAuditLog.exception_id`, `RentalCompletionExceptionAuditLog.rental_record_id`, `RentalCompletionExceptionAuditLog.action`, `RentalCompletionExceptionAuditLog.previous_status`, `RentalCompletionExceptionAuditLog.new_status`, `RentalCompletionExceptionAuditLog.actor_user_id`, `RentalCompletionExceptionAuditLog.actor_username`, `RentalCompletionExceptionAuditLog.actor_role`, `RentalCompletionExceptionAuditLog.notes`, `RentalCompletionExceptionAuditLog.created_at`) in `src/models/rental_completion_exception.py`
- [X] T005 [P] Define RNT-05 Pydantic DTOs and extend `RentalDetail` (cites `specs/026-rental-record-completion/data-model.md`: `RentalCompleteRequest.completion_note`, `RentalCompleteRequest.idempotency_key`, `RentalCompleteRequest.version`, `RentalCompletionExceptionCreateRequest.category`, `RentalCompletionExceptionCreateRequest.title`, `RentalCompletionExceptionCreateRequest.description`, `RentalCompletionExceptionCreateRequest.proposed_resolution`, `RentalCompletionExceptionCreateRequest.reference_amount_vnd`, `RentalCompletionExceptionCreateRequest.idempotency_key`, `RentalCompletionExceptionReviewRequest.decision`, `RentalCompletionExceptionReviewRequest.review_notes`, `RentalCompletionExceptionReviewRequest.version`, `RentalSurchargeViewItem`, `RentalPaymentReadOnlySummary`, `RentalCompletionExceptionItem`, `RentalDetail`) in `src/schemas/rental.py`
- [X] T006 Export new models in `src/models/__init__.py`, add SQLite auto-migration columns (`completed_at`, `completed_by_user_id`, `completed_by_username`, `completion_note`, `completion_idempotency_key`) in `src/main.py`, and add `confirm_completion_with_version_lock`, `sync_service_order_completed_inline`, and exception CRUD/audit lock methods in `src/repositories/rental_repo.py`

**Checkpoint**: Hạ tầng dữ liệu, migration và khóa lạc quan `RNT-05` sẵn sàng — có thể triển khai User Stories.

---

## Phase 3: User Story 1 — Chốt hoàn tất hồ sơ thuê khi đủ hai biên bản và sạch phụ phí `PENDING` (Priority: P1) 🎯 MVP

**Goal**: Cho phép `DSP` chốt hoàn tất hồ sơ `RETURNED -> COMPLETED` chỉ khi đủ biên bản + bằng chứng bàn giao (`RNT-03`) & nhận lại (`RNT-04`) và không còn phụ phí `PENDING` (`SAL-08`), đồng bộ đơn dịch vụ sang `COMPLETED` nhưng **giữ nguyên số dư thanh toán thực tế** (không ép `PAID`), chống gửi lặp (`NFR-05`) & đồng thời, và ghi nhận nhật ký kiểm toán `BR-17`.

**Independent Test**: Chuẩn bị hồ sơ `RETURNED` gắn đơn `UNPAID` hoặc `PARTIALLY_PAID` -> thử chốt khi còn phụ phí `PENDING` hoặc thiếu biên bản bị chặn `400` -> xử lý hết phụ phí `PENDING` -> `DSP` xác nhận hoàn tất -> hồ sơ & đơn đạt `COMPLETED`, `collected_amount_vnd` & `payment_status` giữ nguyên 100%, gửi lặp trả `idempotent_replay=true`, và `PAY-02` vẫn thu tiếp được phần còn lại trên đơn `COMPLETED`.

### Tests for User Story 1 (TDD — Write First, Fail Before Implementation)

- [X] T007 [P] [US1] Create `tests/unit/test_rental_completion_service.py` covering `confirm_completion` happy path (`RETURNED -> COMPLETED` syncs `ServiceOrder.status = COMPLETED` while preserving `UNPAID`/`PARTIALLY_PAID` balance), precondition rejections (non-`RETURNED` statuses, missing handover/return evidence, `PENDING` `SAL-08` block), `completion_idempotency_key` replay, and `ThreadPoolExecutor` optimistic lock concurrency race
- [X] T008 [P] [US1] Create `tests/contract/test_rental_completion_api.py` asserting `POST /api/v1/rentals/{rental_code}/complete` (`200` with `meta.idempotent_replay`, `400` missing protocol/pending surcharge, `409` stale version) and verifying `POST /api/v1/payments/orders/{order_code}/collections` still accepts collections on `COMPLETED` order
- [X] T009 [P] [US1] Create `tests/integration/test_rental_completion_workflow.py` verifying SSR `/rentals/{rental_code}` completion form & redirect `?completed=1` / `?replay=1`, `400`/`409` validation feedback preservation, and `/orders/{order_code}` synced to `COMPLETED` with unchanged payment balance

### Implementation for User Story 1

- [X] T010 [US1] Implement `_evaluate_completion_eligibility` (checking `RETURNED`, complete `RNT-03` + `RNT-04` protocols + evidences, and `SurchargeService.assert_no_pending_surcharges_for_order`) and atomic `confirm_completion` (syncing `ServiceOrder.status = COMPLETED` / `operational_status = COMPLETED` without touching payment balances, logging `RentalAuditAction.COMPLETED`) in `src/services/rental_reservation_service.py`
- [X] T011 [P] [US1] Mount `POST /api/v1/rentals/{rental_code}/complete` in `src/api/v1/rentals.py` (`DSP`-only role guard, `RentalCompleteRequest`, returning `meta={"idempotent_replay": ...}`)
- [X] T012 [P] [US1] Mount SSR `POST /rentals/{rental_code}/complete` and `?completed=1`/`?replay=1` context handling in `src/web/rentals.py`, and render completion confirmation form & precondition alert banner in `src/templates/rentals/detail.html`

**Checkpoint**: User Story 1 (MVP) hoàn chỉnh và PASS 100%.

---

## Phase 4: User Story 2 — Đối soát quyết định phụ phí (`SAL-08`) và thông tin thanh toán chỉ đọc trên hồ sơ thuê (Priority: P2)

**Goal**: Hiển thị đầy đủ danh sách phụ phí `SAL-08` (trạng thái `PENDING`/`APPROVED`/`REJECTED`, lý do, số tiền, người/thời điểm/ghi chú duyệt, link tải bằng chứng) và khối tổng hợp phải thu/thanh toán **chỉ đọc** trên hồ sơ thuê, thể hiện rõ nguyên tắc `APPROVED` tăng phải thu, `REJECTED` không tăng, và không chứa thao tác thu tiền/đặt cọc.

**Independent Test**: Đơn thuê có báo giá chốt + 1 phụ phí `APPROVED` + 1 phụ phí `REJECTED` + thu một phần (`PARTIALLY_PAID`) -> mở `/rentals/{code}` và `GET /api/v1/rentals/{code}` hiển thị đúng `total_receivable_vnd = locked_amount_vnd + approved_surcharge_vnd`, phụ phí `REJECTED` chỉ hiển thị tham khảo không cộng phải thu, thông tin người duyệt `MGR` đầy đủ, và không tồn tại nút thu tiền hay quản lý đặt cọc trên trang thuê xe.

### Tests for User Story 2 (TDD — Write First, Fail Before Implementation)

- [X] T013 [P] [US2] Extend `tests/unit/test_rental_completion_service.py` verifying `RentalDetail.surcharges` and `RentalDetail.payment_summary` calculations (`APPROVED` increases `total_receivable_vnd`, `REJECTED` adds `0`, reviewer metadata & `remaining_amount_vnd` match `ServiceOrderService._compute_financial_summary`)
- [X] T014 [P] [US2] Extend `tests/contract/test_rental_completion_api.py` asserting `GET /api/v1/rentals/{rental_code}` includes `surcharges` (with `APPROVED`/`REJECTED` reviewer details) and read-only `payment_summary`
- [X] T015 [P] [US2] Extend `tests/integration/test_rental_completion_workflow.py` verifying SSR `/rentals/{rental_code}` renders `SAL-08` surcharge decision table and read-only financial summary (`APPROVED` added, `REJECTED` excluded) without payment-collection or deposit controls

### Implementation for User Story 2

- [X] T016 [US2] Implement `_build_surcharges_and_payment_summary` reusing `ServiceOrder` & `ServiceOrderSurcharge` (`APPROVED`/`REJECTED`/`PENDING` breakdown, read-only receivable/collected/remaining summary) in `src/services/rental_reservation_service.py`
- [X] T017 [P] [US2] Render read-only `SAL-08` surcharge decision table and read-only `PAY-01`/`PAY-02` financial summary card (`0px` theme, empty state `bi-inbox`) in `src/templates/rentals/detail.html`

**Checkpoint**: User Stories US1 và US2 PASS 100%.

---

## Phase 5: User Story 3 — Khóa bất biến sau hoàn tất, chứng từ bổ sung ngoại lệ (`DSP`/`SAL` -> `MGR`), RBAC và `PUB-04` (`BR-18`) (Priority: P3)

**Goal**: Khóa bất biến hồ sơ và hai biên bản sau khi `COMPLETED` (cấm mở lại hay chỉnh sửa biên bản), triển khai quy trình lập **chứng từ bổ sung xử lý ngoại lệ** (`DSP`/`SAL` tạo `PENDING` kèm bằng chứng `NFR-07`, `MGR` duyệt/từ chối kèm ghi chú chỉ đạo, kiểm soát đồng thời & nhật ký `BR-17`), thực thi RBAC `401`/`403` đầy đủ, và phản ánh trạng thái/mốc `RENTAL_COMPLETED` an toàn trên `PUB-04` (`BR-18`).

**Independent Test**: Hồ sơ đã `COMPLETED`: thử `modify`, `return`, `handover-notes`, `return-notes` bị chặn; `DSP`/`SAL` tạo chứng từ ngoại lệ kèm file PNG -> `PENDING` (hồ sơ giữ nguyên `COMPLETED`); `DSP`/`SAL`/`WHS`/`FIN`/`ADM` thử duyệt -> `403`; `MGR` duyệt/từ chối -> `APPROVED`/`REJECTED` bất biến kèm audit log + tải được bằng chứng; `PUB-04` trả `COMPLETED` + `RENTAL_COMPLETED` và 0 lộ dữ liệu nội bộ (`BR-18`).

### Tests for User Story 3 (TDD — Write First, Fail Before Implementation)

- [X] T018 [P] [US3] Extend `tests/unit/test_rental_completion_service.py` covering post-`COMPLETED` immutability guards, `create_completion_exception` (`DSP`/`SAL` allowed, non-`COMPLETED` rejected, `NFR-07`/`NFR-12` validation, `idempotency_key`), `review_completion_exception` (`MGR`-only, `ThreadPoolExecutor` concurrency race, double-review rejection), evidence retrieval permissions, and `RentalCompletionExceptionAuditLog` trail
- [X] T019 [P] [US3] Extend `tests/contract/test_rental_completion_api.py` covering `POST .../completion-exceptions`, `POST .../completion-exceptions/{exception_code}/decision`, `GET .../completion-exceptions/{exception_code}/evidence`, and complete `401`/`403` RBAC matrix across anonymous, `DSP`, `SAL`, `MGR`, `WHS`, `FIN`, `ADM`
- [X] T020 [P] [US3] Extend `tests/integration/test_rental_completion_workflow.py` verifying SSR locked `COMPLETED` view, `DSP`/`SAL` creating exception + `400` input retention, `MGR` approving/rejecting exception (`?exception_decided=1`), `403` segregation-of-duties checks, and `PUB-04` `/api/v1/public/lookup` exposing `RENTAL_COMPLETED` without leaking internal data (`BR-18`)

### Implementation for User Story 3

- [X] T021 [US3] Implement `create_completion_exception`, `review_completion_exception`, and `get_completion_exception_evidence_file` (with strict `DSP`/`SAL` vs `MGR` RBAC, `NFR-07`/`NFR-12`, `NFR-05` idempotency, optimistic `version` lock under `_RESERVATION_LOCK`, and immutable `RentalCompletionExceptionAuditLog` entries) plus post-`COMPLETED` immutability verification in `src/services/rental_reservation_service.py`
- [X] T022 [P] [US3] Mount `POST /api/v1/rentals/{rental_code}/completion-exceptions`, `POST /api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/decision`, and `GET /api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/evidence` in `src/api/v1/rentals.py`
- [X] T023 [P] [US3] Mount SSR `POST /rentals/{rental_code}/completion-exceptions`, `POST /rentals/{rental_code}/completion-exceptions/{exception_code}/decision`, and exception form/banner retention in `src/web/rentals.py`
- [X] T024 [P] [US3] Project `BR-18`-safe `RENTAL_COMPLETED` milestone and `"Hoàn thành dịch vụ thuê xe"` (`COMPLETED`) public status in `src/services/progress_lookup_service.py`
- [X] T025 [US3] Render `COMPLETED` immutability lock summary card and `#rnt05-completion-exceptions` section (exception table + audit timestamps + evidence downloads + `DSP`/`SAL` create form + `MGR` approve/reject form) in `src/templates/rentals/detail.html`

**Checkpoint**: Cả 3 User Stories (`US1`, `US2`, `US3`) PASS 100%.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm định hồi quy toàn repo, tuân thủ `AGENTS.md` / Hiến pháp v1.2.1, smoke test `/openapi.json` và cập nhật `graphify`.

- [X] T026 Run dedicated `RNT-05` test suite (`pytest tests/unit/test_rental_completion_service.py tests/contract/test_rental_completion_api.py tests/integration/test_rental_completion_workflow.py -v`) and full repository regression suite (`pytest`) ensuring 100% pass with zero failures
- [X] T027 Run `AGENTS.md` compliance checks: scan `src/` for zero `print()`, verify `/openapi.json` mounts `/api/v1/rentals/{rental_code}/complete`, `/api/v1/rentals/{rental_code}/completion-exceptions`, `/api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/decision`, and `/api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/evidence`, audit `0px` UI rules on `src/templates/rentals/detail.html` & `list.html`, and validate all scenarios in `specs/026-rental-record-completion/quickstart.md`
- [X] T028 Update persistent repository knowledge graph via `graphify update .` (per `.agents/rules/graphify.md`) after completing all code edits

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Chạy ngay (`T001` -> `T002`).
- **Foundational (Phase 2)**: Chặn toàn bộ User Stories (`T003`–`T005` song song -> `T006`).
- **User Story 1 (Phase 3 - MVP)**: Phụ thuộc Phase 2 (`T006`). Tests `T007`–`T009` viết song song trước -> `T010` -> `T011`/`T012` song song.
- **User Story 2 (Phase 4)**: Phụ thuộc `US1` (`T010`–`T012`). Tests `T013`–`T015` viết song song trước -> `T016` -> `T017`.
- **User Story 3 (Phase 5)**: Phụ thuộc `US1`/`US2` (`T016`–`T017`). Tests `T018`–`T020` viết song song trước -> `T021` -> `T022`/`T023`/`T024` song song -> `T025`.
- **Polish (Phase 6)**: Chạy sau khi hoàn tất `T001`–`T025`.

### Parallel Opportunities

- **Phase 2**: `T003` (`rental_record.py`), `T004` (`rental_completion_exception.py`), `T005` (`schemas/rental.py`).
- **Phase 3 (US1)**: `T007`–`T009` (TDD tests); `T011` + `T012` (API + Web/Template).
- **Phase 4 (US2)**: `T013`–`T015` (TDD tests).
- **Phase 5 (US3)**: `T018`–`T020` (TDD tests); `T022` + `T023` + `T024` (API + SSR + `PUB-04`).

---

## Parallel Example: User Story 1

```text
# Song song viết 3 bộ test TDD cho US1 trước khi sửa logic:
- T007 [P] [US1] tests/unit/test_rental_completion_service.py
- T008 [P] [US1] tests/contract/test_rental_completion_api.py
- T009 [P] [US1] tests/integration/test_rental_completion_workflow.py

# Sau khi T010 hoàn tất Service, chạy song song API và SSR:
- T011 [P] [US1] src/api/v1/rentals.py
- T012 [P] [US1] src/web/rentals.py + src/templates/rentals/detail.html
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Hoàn thành Setup + Foundational (`T001`–`T006`).
2. Hoàn thành User Story 1 (`T007`–`T012`) và kiểm định độc lập luồng chốt `RETURNED -> COMPLETED` giữ nguyên số dư thanh toán.

### Incremental Delivery

1. Thêm User Story 2 (`T013`–`T017`) -> đối soát phụ phí `SAL-08` và tài chính chỉ đọc.
2. Thêm User Story 3 (`T018`–`T025`) -> khóa bất biến sau hoàn tất, quy trình chứng từ bổ sung ngoại lệ (`DSP`/`SAL` -> `MGR`), ma trận RBAC đầy đủ và `PUB-04` `BR-18`.
3. Chạy Phase 6 (`T026`–`T028`) -> toàn repo pytest + kiểm tra tuân thủ + `graphify update .`.

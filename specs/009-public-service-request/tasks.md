---

description: "Task list for implementing 009-public-service-request (PUB-02 Public Service Request Intake)"
---

# Tasks: 009-public-service-request (PUB-02)

**Input**: Design documents from `/specs/009-public-service-request/`  
**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/public-request-contract.yaml`, `quickstart.md`

**Tests**: Automated tests (`pytest`) are required by the project constitution (Principle IV) and explicitly mapped to each User Story below.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) so each increment can be implemented and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story mapping (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Every task includes exact repository file paths and cites `data-model.md` for constrained fields

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Baseline check and exception handler extension for rate limiting

- [X] T001 Verify baseline test suite passes (`pytest tests/ -q`) and inspect `src/web/public.py`, `src/api/v1/api_router.py`, and `src/core/exceptions.py`
- [X] T002 [P] Add `RateLimitExceededError` domain exception and HTTP 429 JSON handler in `src/core/exceptions.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core `ServiceRequest` & `RequestLotLine` persistence, validation schemas, repository, and service layer required by all PUB-02 stories

**⚠️ CRITICAL**: No user story phase can begin until this phase is complete

- [X] T003 Create `ServiceRequest` and `RequestLotLine` ORM models with `RequestSource` and `ServiceRequestStatus` enums in `src/models/service_request.py` citing `data-model.md` (`ServiceRequest.id`, `ServiceRequest.request_code`, `ServiceRequest.service_type`, `ServiceRequest.source`, `ServiceRequest.status`, `ServiceRequest.customer_name`, `ServiceRequest.contact_name`, `ServiceRequest.phone_raw`, `ServiceRequest.phone_normalized`, `ServiceRequest.email`, `ServiceRequest.notes`, `ServiceRequest.consent_accepted`, `ServiceRequest.consent_at`, `ServiceRequest.submission_key`, `ServiceRequest.client_ip`, `ServiceRequest.service_details_json`, `ServiceRequest.created_at`, `ServiceRequest.updated_at`, `RequestLotLine.id`, `RequestLotLine.service_request_id`, `RequestLotLine.item_description`, `RequestLotLine.counting_unit`, `RequestLotLine.quantity`)
- [X] T004 Export `ServiceRequest`, `RequestLotLine`, `RequestSource`, and `ServiceRequestStatus` in `src/models/__init__.py`
- [X] T005 [P] Create Pydantic v2 input and `BR-18` receipt schemas (`RequestLotLineInput`, `RequestLotLineOutput`, `PublicServiceRequestCreate`, `PublicServiceRequestReceipt`) in `src/schemas/service_request.py` citing `data-model.md` (`ServiceRequest.service_type`, `ServiceRequest.customer_name`, `ServiceRequest.contact_name`, `ServiceRequest.phone_normalized`, `ServiceRequest.email`, `ServiceRequest.notes`, `ServiceRequest.consent_accepted`, `ServiceRequest.submission_key`, `ServiceRequest.service_details_json`, `RequestLotLine.item_description`, `RequestLotLine.counting_unit`, `RequestLotLine.quantity`) and omitting `ServiceRequest.client_ip` per `BR-18`
- [X] T006 Create `ServiceRequestRepository` extending `BaseRepository` in `src/repositories/service_request_repo.py` with `get_by_submission_key()`, `get_by_request_code()`, `count_recent_by_ip()`, and atomic `create_with_lot_lines()`
- [X] T007 Implement `ServiceRequestService` (`generate_submission_key()`, `normalize_phone()`, `sanitize_plain_text()`, `Asia/Ho_Chi_Minh` present/future datetime check, `BR-02`/`BR-07`/`BR-10` validation, `REQ-YYYYMMDD-XXXXXX` code generation, idempotency lookup, and `5 requests/IP/10min` rate limit) in `src/services/service_request_service.py`

**Checkpoint**: Foundation ready — PUB-02 user stories can now proceed

---

## Phase 3: User Story 1 - Gửi yêu cầu dịch vụ theo đúng nhóm dịch vụ (Priority: P1) 🎯 MVP

**Goal**: Khách truy cập (`GST`) chưa đăng nhập gửi yêu cầu thành công cho cả 3 dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) qua `/requests/new` và `POST /api/v1/public/requests`, lưu đúng 1 `ServiceRequest` trạng thái `NEW` nguồn `WEBSITE` mà không tự tạo `Customer`/`Quote`/`ServiceOrder`/`ResourceBooking`.

**Independent Test**: Gửi `POST /requests/new` và `POST /api/v1/public/requests` hợp lệ cho `FREIGHT`, `RENTAL`, và `WAREHOUSE` (nhiều dòng `RequestLotLine`); xác nhận DB lưu đúng 1 bản ghi `NEW` nguồn `WEBSITE` và 0 bản ghi `Truck`/`ResourceBooking`/`User`.

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST and verify they FAIL before implementing US1 routes/UI**

- [X] T008 [P] [US1] Write unit tests for `ServiceRequestService` 3-service validation (`BR-02`, `BR-07`, `BR-10`), `REQ-*` generation, and phone normalization in `tests/unit/test_service_request_service.py`
- [X] T009 [P] [US1] Write contract tests for `POST /api/v1/public/requests` (201 creation for all 3 services, `NEW`/`WEBSITE` status, zero operational side effects) in `tests/contract/test_public_request_api.py`
- [X] T010 [P] [US1] Write integration tests for `GET /requests/new?service=...` pre-selection and valid `POST /requests/new` submission across `FREIGHT`, `RENTAL`, and `WAREHOUSE` in `tests/integration/test_public_service_request.py`

### Implementation for User Story 1

- [X] T011 [P] [US1] Create `src/templates/public/request_form.html` extending `src/templates/public_base.html` with common fields, dynamic `FREIGHT`/`RENTAL`/`WAREHOUSE` sections, and add/remove `WAREHOUSE` lot line rows (`BR-10`)
- [X] T012 [P] [US1] Implement `POST /api/v1/public/requests` endpoint in `src/api/v1/public_requests.py` and register it in `src/api/v1/api_router.py`
- [X] T013 [US1] Upgrade `GET /requests/new` and add `POST /requests/new` handler in `src/web/public.py` storing `last_submitted_request_code` in session and redirecting `303` to `/requests/confirmation`

**Checkpoint**: User Story 1 (MVP) works end-to-end for all 3 services via both SSR web form and REST API

---

## Phase 4: User Story 2 - Kiểm tra dữ liệu đầu vào và xác nhận sử dụng thông tin liên hệ (Priority: P1)

**Goal**: Khi thiếu trường bắt buộc, sai định dạng SĐT/email, sai khoảng thời gian, số lượng không dương hoặc chưa tích xác nhận sử dụng dữ liệu (`POL-COM-001`), hệ thống không tạo bản ghi, chỉ rõ từng trường lỗi và giữ nguyên toàn bộ dữ liệu hợp lệ đã nhập.

**Independent Test**: Gửi form thiếu trường bắt buộc theo dịch vụ, nhập SĐT không hợp lệ, thời gian quá khứ, hoặc bỏ tích xác nhận dữ liệu; xác nhận HTTP `400`, thông báo lỗi chỉ rõ từng trường, giữ nguyên giá trị hợp lệ trên form, và số lượng `ServiceRequest` trong DB không đổi.

### Tests for User Story 2 ⚠️

- [X] T014 [P] [US2] Add unit and integration tests for missing consent (`POL-COM-001`), invalid phone/email, past/inverted datetimes (`BR-07`), non-positive weight/lot quantity (`BR-10`), and full form input preservation on HTTP `400` in `tests/unit/test_service_request_service.py` and `tests/integration/test_public_service_request.py`

### Implementation for User Story 2

- [X] T015 [US2] Enhance structured per-field error mapping (`field_errors`) in `src/services/service_request_service.py` and `src/web/public.py` so `POST /requests/new` returns HTTP `400` with preserved `form_data` and `lot_lines`
- [X] T016 [US2] Add data-usage disclosure box (`POL-COM-001` contact purpose & supporting staff), required consent checkbox, and per-field inline error rendering (`is-invalid` + error feedback) in `src/templates/public/request_form.html`

**Checkpoint**: Field-level validation, input preservation, and consent gate verified

---

## Phase 5: User Story 3 - Chống gửi trùng khi mạng chậm và chống lạm dụng / mã độc (Priority: P1)

**Goal**: Gửi lặp cùng `submission_key` chỉ tạo 1 bản ghi và trả cùng kết quả; gửi vượt 5 yêu cầu mới/IP trong 10 phút bị chặn `429` kèm thông báo thử lại mà không chặn PUB-01; đầu vào chứa `<script>`/HTML nguy hiểm hoặc vượt độ dài bị vô hiệu hóa (`NFR-12`).

**Independent Test**: Gửi 2 lần cùng `submission_key` → 1 bản ghi trong DB; gửi 6 lần với `submission_key` khác nhau từ cùng IP trong 10 phút → lần thứ 6 trả `429` trong khi `GET /` và `GET /services` vẫn `200`; gửi `<script>alert(1)</script>` → không thực thi và chuỗi không chứa `<script>`.

### Tests for User Story 3 ⚠️

- [X] T017 [P] [US3] Add unit tests for `submission_key` idempotency, concurrent `IntegrityError` handling, `5/IP/10min` rate limit threshold, and XSS plain-text neutralization (`NFR-12`) in `tests/unit/test_service_request_service.py`
- [X] T018 [P] [US3] Add integration & contract tests for double-submit idempotency, HTTP `429` rate limit (without blocking `GET /`), and XSS neutralization in `tests/integration/test_public_service_request.py` and `tests/contract/test_public_request_api.py`

### Implementation for User Story 3

- [X] T019 [US3] Handle `IntegrityError` race conditions on `ServiceRequest.submission_key` in `src/repositories/service_request_repo.py` and enforce idempotency-before-rate-limit order in `src/services/service_request_service.py`
- [X] T020 [US3] Handle `RateLimitExceededError` (`429`) cleanly in `src/web/public.py` (preserving form values and showing retry-after notice) and `src/api/v1/public_requests.py`
- [X] T021 [US3] Add client-side double-click submit guard paired with server `submission_key` in `src/templates/public/request_form.html`

**Checkpoint**: Idempotency, rate limiting (`NFR-12`), and XSS safety verified

---

## Phase 6: User Story 4 - Hiển thị thông tin tiếp nhận ban đầu sau khi gửi thành công (Priority: P2)

**Goal**: Sau khi gửi thành công, hiển thị màn hình `/requests/confirmation` (đọc từ signed session, không lộ mã yêu cầu trên URL) gồm mã `REQ-...`, thời điểm tiếp nhận `Asia/Ho_Chi_Minh`, loại dịch vụ, tóm tắt nhu cầu, kênh liên hệ công ty và thông báo phân biệt đã tiếp nhận với đã giữ xe / chốt giá.

**Independent Test**: Gửi thành công trên `/requests/new`, theo redirect tới `/requests/confirmation`; kiểm tra hiển thị `REQ-...`, múi giờ `Asia/Ho_Chi_Minh`, tóm tắt đúng dữ liệu vừa gửi, không lộ `client_ip` (`BR-18`), và nhấn gửi yêu cầu mới cấp `submission_key` mới.

### Tests for User Story 4 ⚠️

- [X] T022 [P] [US4] Add integration tests for `GET /requests/confirmation` receipt rendering, `BR-18` absence of `client_ip`/internal fields, session guard redirect when empty, and fresh `submission_key` on `/requests/new` in `tests/integration/test_public_service_request.py`

### Implementation for User Story 4

- [X] T023 [P] [US4] Create `src/templates/public/request_receipt.html` displaying `REQ-*`, `Asia/Ho_Chi_Minh` timestamp, service summary, warehouse lot lines, support contact info, distinction notice, and link to start a new request (`/requests/new`)
- [X] T024 [US4] Implement `GET /requests/confirmation` in `src/web/public.py` reading `last_submitted_request_code` from `request.session` and remove obsolete `src/templates/public/request_placeholder.html`

**Checkpoint**: End-to-end receipt flow and `BR-18` privacy boundary verified

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Responsive verification (`NFR-06`), logging hygiene, full regression test run, quickstart verification, and Graphify sync

- [X] T025 [P] Audit responsive layout at `390 px` mobile and `1366×768` desktop (`NFR-06`) and BMW Design DNA (`0px` border-radius) across `src/templates/public/request_form.html` and `src/templates/public/request_receipt.html`
- [X] T026 [P] Verify centralized `get_logger` usage (without logging sensitive phone/notes/PII) and zero `print()` statements in `src/web/public.py`, `src/api/v1/public_requests.py`, `src/services/service_request_service.py`, and `src/repositories/service_request_repo.py`
- [X] T027 Run full test suite (`pytest tests/ -q`) and verify 100% pass rate including existing PUB-01 & ERP tests
- [X] T028 Execute end-to-end validation scenarios in `specs/009-public-service-request/quickstart.md`
- [X] T029 Run `graphify update .` after implementation to keep `graphify-out/` knowledge graph synchronized

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Starts immediately (`T001`, `T002`)
- **Foundational (Phase 2)**: Depends on Setup (`T003` → `T004` → `T006` → `T007`; `T005` runs in parallel after `T003`) — BLOCKS all user stories
- **User Story 1 (Phase 3 - MVP)**: Depends on Foundational (`T008`–`T010` tests first, `T011`–`T012` parallel, then `T013`)
- **User Story 2 (Phase 4)**: Depends on US1 (`T014` → `T015` → `T016`)
- **User Story 3 (Phase 5)**: Depends on Foundational & US1 (`T017`–`T018` → `T019`–`T021`)
- **User Story 4 (Phase 6)**: Depends on US1 (`T022` → `T023`–`T024`)
- **Polish (Phase 7)**: Depends on completion of US1–US4

### Parallel Opportunities

- **Foundational**: `T005` (`schemas/service_request.py`) can run alongside `T004`/`T006`
- **US1**: `T008`, `T009`, `T010` (tests) and `T011`, `T012` (template & REST API) can run in parallel
- **US2/US3/US4**: Test tasks (`T014`, `T017`, `T018`, `T022`) and `T023` (`request_receipt.html`) can run in parallel
- **Polish**: `T025` and `T026` can run in parallel before `T027`–`T029`

---

## Parallel Example: User Story 1

```bash
# Write US1 tests in parallel first:
Task: "T008 [P] [US1] Unit tests in tests/unit/test_service_request_service.py"
Task: "T009 [P] [US1] Contract tests in tests/contract/test_public_request_api.py"
Task: "T010 [P] [US1] Integration tests in tests/integration/test_public_service_request.py"

# Implement template & API router in parallel:
Task: "T011 [P] [US1] Template src/templates/public/request_form.html"
Task: "T012 [P] [US1] API endpoint in src/api/v1/public_requests.py & api_router.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational)
2. Complete Phase 3 (User Story 1)
3. **STOP and VALIDATE**: Test `GET /requests/new`, `POST /requests/new`, and `POST /api/v1/public/requests` across all 3 services (`FREIGHT`, `RENTAL`, `WAREHOUSE`)

### Incremental Delivery

1. Setup + Foundational → `ServiceRequest` + `RequestLotLine` + validation/idempotency/rate-limit core ready
2. Add **US1** → Full 3-service intake form & REST API working (MVP)
3. Add **US2** → Field-level error highlighting, input preservation & `POL-COM-001` consent enforcement
4. Add **US3** → Slow-network duplicate guard, `5/IP/10min` rate limit & XSS neutralization verified
5. Add **US4** → Session-protected receipt page `/requests/confirmation` replacing PUB-01 placeholder
6. Polish → Responsive audit (`390 px` & `1366×768`), full `pytest`, `quickstart.md`, and `graphify update .`

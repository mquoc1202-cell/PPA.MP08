# Tasks: PAY-02 — Ghi nhận thu tiền (Payment Collection Recording)

**Input**: Design documents from `specs/034-payment-collection-recording/`

**Prerequisites**: [plan.md](./plan.md) · [spec.md](./spec.md) · [research.md](./research.md) · [data-model.md](./data-model.md) · [contracts/payment-collection-api.md](./contracts/payment-collection-api.md)

**Tests**: TDD theo Constitution Principle IV — viết test → RED → implement → GREEN.

**Organization**: Tasks nhóm theo user story (`US1`, `US2`, `US3`) để kiểm thử và triển khai độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (tệp khác nhau, không phụ thuộc lẫn nhau)
- **[Story]**: User story tương ứng (`[US1]`, `[US2]`, `[US3]`)

---

## Phase 1: Setup (Config, Models & Pydantic Schemas)

**Purpose**: Cấu hình thư mục bằng chứng, khai báo bảng `payment_transactions`, mở rộng audit action và Pydantic schemas.

- [X] T001 Thêm `PAYMENT_EVIDENCE_UPLOAD_DIR` vào `Settings` trong `src/core/config.py`

- [X] T002 Tạo SQLAlchemy model `PaymentTransaction` (kèm enums `PaymentMethod`, `PaymentTransactionStatus`, `PaymentTransactionType`) trong `src/models/payment_transaction.py`, trích dẫn đầy đủ ràng buộc các trường `PaymentTransaction.transaction_code`, `PaymentTransaction.service_order_id`, `PaymentTransaction.transaction_type`, `PaymentTransaction.status`, `PaymentTransaction.amount_vnd`, `PaymentTransaction.actual_paid_at`, `PaymentTransaction.payment_method`, `PaymentTransaction.reference_code`, `PaymentTransaction.normalized_reference_key`, `PaymentTransaction.notes`, `PaymentTransaction.evidence_orig_name`, `PaymentTransaction.evidence_stored_name`, `PaymentTransaction.evidence_content_type`, `PaymentTransaction.evidence_size_bytes`, `PaymentTransaction.recorded_by_user_id`, `PaymentTransaction.recorded_by_username`, `PaymentTransaction.recorded_at`, `PaymentTransaction.idempotency_key` và `PaymentTransaction.created_at` từ `specs/034-payment-collection-recording/data-model.md` (§1.1)

- [X] T003 Thêm `PAYMENT_RECORDED = "PAYMENT_RECORDED"` vào `ServiceOrderAuditAction`, cập nhật `CheckConstraint ck_service_order_audit_action_valid` và relationship `payment_transactions` trong `src/models/service_order.py`; export `PaymentTransaction`, `PaymentMethod`, `PaymentTransactionStatus`, `PaymentTransactionType` trong `src/models/__init__.py` (theo `specs/034-payment-collection-recording/data-model.md` §1.2)

- [X] T004 [P] Tạo `RecordPaymentRequest` (kiểm tra `RecordPaymentRequest.amount_vnd`, `RecordPaymentRequest.actual_paid_at`, `RecordPaymentRequest.payment_method`, `RecordPaymentRequest.reference_code`, `RecordPaymentRequest.notes`, `RecordPaymentRequest.idempotency_key` theo `specs/034-payment-collection-recording/data-model.md` §2.1, bắt buộc tham chiếu khi `BANK_TRANSFER`, chống future > 15 phút và khử XSS `NFR-12`) và `PaymentTransactionItem` trong `src/schemas/payment_transaction.py`

- [X] T005 [P] Mở rộng `ReceivableDetail` trong `src/schemas/payment_receivable.py` thêm `payment_transactions` và `can_record_payment` theo `specs/034-payment-collection-recording/data-model.md` (§2.3)

- [X] T006 Cập nhật auto-migration SQLite trong `src/main.py` để mở rộng `ck_service_order_audit_action_valid` thêm `'PAYMENT_RECORDED'`

**Checkpoint**: Models và schemas import sạch, không phá vỡ 290 existing tests.

---

## Phase 2: Foundational (Repository & Router Wiring)

**Purpose**: Truy vấn & cập nhật CAS nguyên tử cho `PaymentTransaction` và `ServiceOrder.collected_amount_vnd`.

⚠️ **CRITICAL**: Hoàn tất trước khi triển khai service và routers.

- [X] T007 Tạo `PaymentRepository` trong `src/repositories/payment_repo.py` với:
  - `get_order_by_code(order_code)` và `list_by_order_id(service_order_id)`
  - `get_by_transaction_code(transaction_code)`
  - `exists_transaction_code(transaction_code)`
  - `get_by_idempotency_key(service_order_id, idempotency_key)`
  - `find_existing_bank_transfer_reference(service_order_id, normalized_reference_key)`
  - `increment_order_collection_with_version_lock(order_id, expected_version, expected_collected_vnd, delta_vnd)` (CAS UPDATE trên `ServiceOrder`, không sửa `status`/`operational_status`)
  - `create_transaction(...)` và `add_service_order_audit_log(...)`

- [X] T008 Eager-load `ServiceOrder.payment_transactions` trong `ReceivableRepository` (`src/repositories/receivable_repo.py`) và đăng ký routers `finance_payments` trong `src/api/v1/api_router.py`, `src/main.py` và `tests/conftest.py`

**Checkpoint**: Repository & routing infrastructure sẵn sàng.

---

## Phase 3: User Story 1 — Ghi nhận thu tiền CASH / BANK_TRANSFER (Priority: P1) 🎯 MVP

**Goal**: `FIN` ghi từng lần thu `CASH` / `BANK_TRANSFER` (bắt buộc tham chiếu + bằng chứng tùy chọn) cho đơn `CONFIRMED`/`IN_PROGRESS`/`COMPLETED`, tạo giao dịch `POSTED`, cập nhật số đã thu/còn lại và `UNPAID -> PARTIALLY_PAID -> PAID` mà không đổi trạng thái vận hành (`BR-06`).

**Independent Test**: Đơn `2.200.000` thu `1.000.000` (`CASH`) → `PARTIALLY_PAID`, còn `1.200.000`; thu tiếp `1.200.000` (`BANK_TRANSFER` + ref) → `PAID`, còn `0`; trạng thái vận hành giữ nguyên.

### Tests cho User Story 1 (TDD — viết TRƯỚC)

- [X] T009 [P] [US1] Tạo `tests/unit/test_payment_collection_service.py` cho US1:
  - `test_pay02_two_stage_collection_cash_then_bank_transfer_and_br06` (2.200.000 thu 1.000.000 CASH + 1.200.000 BANK_TRANSFER + bằng chứng PNG → `PAID`, không đổi trạng thái vận hành)
  - `test_pay02_requires_reference_for_bank_transfer_and_rejects_future_timestamp`
  - `test_pay02_allows_collection_after_post_paid_approved_surcharge`

- [X] T010 [P] [US1] Tạo `tests/contract/test_payment_collection_api.py` cho US1:
  - `test_post_and_list_payment_collections_and_evidence_download_api`

### Implementation cho User Story 1

- [X] T011 [US1] Tạo `PaymentService` trong `src/services/payment_service.py` triển khai:
  - `record_collection(order_code, payload, evidence_filename, evidence_bytes, actor_*) -> PaymentTransactionItem`: kiểm tra `_assert_fin_write`, xác thực bằng chứng `NFR-07` via `QuoteService._validate_evidence_payload()`, lưu file an toàn (rollback xóa file nếu DB lỗi), CAS update `ServiceOrder.collected_amount_vnd`, tạo `PaymentTransaction(POSTED)`, ghi audit `PAYMENT_RECORDED`, `logger.info` không log nội dung nhạy cảm
  - `list_order_payments(order_code, actor_role)` và `get_payment_detail(transaction_code, actor_role)` và `get_evidence_file(transaction_code, actor_role)`

- [X] T012 [US1] Cập nhật `ReceivableService.get_receivable_detail()` (`src/services/receivable_service.py`) để map `payment_transactions` (từ `order.payment_transactions`) và tính `can_record_payment`

- [X] T013 [US1] Tạo `src/api/v1/finance_payments.py` với `GET /orders/{order_code}/payments`, `POST /orders/{order_code}/payments` (`Form` + optional `UploadFile`), `GET /payments/{transaction_code}`, `GET /payments/{transaction_code}/evidence` theo `contracts/payment-collection-api.md` (§1)

- [X] T014 [US1] Tạo `src/web/finance_payments.py` với `POST /finance/receivables/{order_code}/payments` (303 redirect khi thành công, 400/409 re-render `detail.html` giữ nguyên input) và `GET /finance/payments/{transaction_code}/evidence` (`nosniff`); cập nhật `src/web/finance_receivables.py` truyền `payment_form_data` mặc định

- [X] T015 [US1] Cập nhật `src/templates/finance/receivables/detail.html`: hiển thị bảng **Lịch Sử Giao Dịch Thu Tiền (`POSTED`)** kèm link tải bằng chứng, lưu ý "Bản ghi thu nội bộ, không phải xác nhận ngân hàng" và form **Ghi Nhận Thu Tiền (PAY-02)** cho `FIN` khi `detail.can_record_payment` (`rounded-0`, dấu `*` đỏ, helper text, giữ input khi lỗi)

**Checkpoint**: US1 unit & contract tests ALL GREEN.

---

## Phase 4: User Story 2 — Chống thu vượt, đồng thời, lặp khóa & trùng tham chiếu (Priority: P2)

**Goal**: Chặn thu vượt số còn phải thu (`NEG-17`), đồng thời hai người ghi không thu vượt (`NFR-05`), gửi lặp cùng `idempotency_key` trả giao dịch cũ, chặn trùng `reference_code` chuyển khoản trên cùng đơn và chỉ rõ mã giao dịch đã có, chặn đơn `CANCELLED`/`PAID`.

**Independent Test**: Thu vượt `1.200.001` → 400; 2 threads thu `800.000` khi còn `1.200.000` → chỉ 1 thành công; lặp key → 200 replay; trùng `VCB-001` (khác hoa/thường/khoảng trắng) → 400 kèm mã `PAY-...`; `CANCELLED`/`PAID` → 400.

### Tests cho User Story 2 (TDD — viết TRƯỚC)

- [X] T016 [P] [US2] Bổ sung unit tests US2 vào `tests/unit/test_payment_collection_service.py`:
  - `test_pay02_reject_over_collection_cancelled_and_paid_orders`
  - `test_pay02_idempotent_replay_and_duplicate_bank_reference_same_order`
  - `test_pay02_allows_same_bank_reference_on_different_orders`
  - `test_pay02_concurrent_collections_never_exceed_remaining_neg17` (`ThreadPoolExecutor`)

- [X] T017 [P] [US2] Bổ sung contract tests US2 vào `tests/contract/test_payment_collection_api.py`:
  - `test_api_over_collection_idempotent_replay_duplicate_bank_ref_and_invalid_evidence` (`400`, `200` replay, fake exe `.pdf` rejected `NFR-07`)

### Implementation cho User Story 2

- [X] T018 [US2] Rà soát và hoàn thiện trong `PaymentService.record_collection()` (`src/services/payment_service.py`): xử lý chính xác `ConflictError` (HTTP 409) khi CAS fail, `idempotent_replay=True` trước mọi kiểm tra số dư khi trùng `idempotency_key`, và kiểm tra trùng `normalized_reference_key` chỉ rõ `existing.transaction_code`

**Checkpoint**: US1 + US2 tests ALL GREEN (gồm `ThreadPoolExecutor` concurrency).

---

## Phase 5: User Story 3 — Bất biến `POSTED`, RBAC chặt chẽ & Cô lập `PUB-04` (Priority: P3)

**Goal**: Giao dịch `POSTED` không sửa/xóa (`BR-14`); chỉ `FIN` ghi thu, `SAL`/`MGR` chỉ đọc, `DSP`/`WHS`/`ADM`/ẩn danh bị chặn không lộ dữ liệu đơn trong lỗi (`NFR-01`); `PUB-04` không lộ giao dịch thu tiền (`BR-18`).

**Independent Test**: Kiểm chứng RBAC đủ 7 đối tượng trên API & Web + không lộ mã đơn/số dư khi `DSP`/`WHS`/`SAL` gửi yêu cầu ghi thu hoặc tải bằng chứng + `PUB-04` an toàn.

### Tests cho User Story 3 (TDD — viết TRƯỚC)

- [X] T019 [P] [US3] Bổ sung contract tests US3 vào `tests/contract/test_payment_collection_api.py`:
  - `test_pay02_immutability_and_strict_rbac_no_error_leakage` (`SAL`/`MGR`/`DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` không rò rỉ thông tin đơn; `PUT`/`PATCH`/`DELETE` trả `405`; `DSP`/`WHS`/`ADM` tải bằng chứng bị `403`)

- [X] T020 [P] [US3] Tạo `tests/integration/test_payment_collection_workflow.py` kiểm thử E2E SSR PAY-02 + form error retention + `PUB-04` isolation (`BR-18`) + đồng thời SSR/API

### Implementation cho User Story 3

- [X] T021 [US3] Kiểm tra thứ tự bảo vệ trong `PaymentService`, `finance_payments.py` (API + Web) và `progress_lookup_service.py`: xác nhận quyền được kiểm tra **trước** truy vấn DB ở thao tác ghi/đọc, không rò rỉ thông tin đơn ngoài quyền trong message lỗi và `PUB-04` không truy vấn `PaymentTransaction`

**Checkpoint**: Toàn bộ tests PAY-02 pass 100%.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm tra logging, UI Constitution VI, regression toàn hệ thống và cập nhật graphify.

- [X] T022 [P] Kiểm tra không có `print()` trong tất cả tệp PAY-02 mới/sửa và `logger = get_logger(...)` không ghi thông tin nhạy cảm
- [X] T023 [P] Kiểm tra giao diện phần thu tiền trên `src/templates/finance/receivables/detail.html` tuân thủ `rounded-0`, Bootstrap Icons, dấu `*` đỏ, empty state `bi-inbox`
- [X] T024 Chạy toàn bộ regression suite `python -m pytest --tb=short -q` bảo đảm `100%` pass không hồi quy
- [X] T025 Chạy `graphify update .` tại `d:\PPA.MP08_GROUP3` để cập nhật knowledge graph

---

## Dependencies & Execution Order

- **Phase 1 (T001–T006)** → **Phase 2 (T007–T008)** → **Phase 3 (T009–T015 MVP)** → **Phase 4 (T016–T018)** → **Phase 5 (T019–T021)** → **Phase 6 (T022–T025)**.
- Parallel: `T004 ∥ T005`, `T009 ∥ T010`, `T016 ∥ T017`, `T019 ∥ T020`, `T022 ∥ T023`.

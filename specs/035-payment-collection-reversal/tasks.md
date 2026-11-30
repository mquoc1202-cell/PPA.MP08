# Tasks: PAY-03 — Đảo khoản thu nhập sai (Payment Collection Reversal)

**Input**: Design documents from `specs/035-payment-collection-reversal/`

**Prerequisites**: [plan.md](./plan.md) · [spec.md](./spec.md) · [research.md](./research.md) · [data-model.md](./data-model.md) · [contracts/payment-reversal-api.md](./contracts/payment-reversal-api.md)

**Tests**: TDD theo Constitution Principle IV — viết test → RED → implement → GREEN.

**Organization**: Tasks nhóm theo user story (`US1`, `US2`, `US3`) để kiểm thử và triển khai độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (tệp khác nhau, không phụ thuộc lẫn nhau)
- **[Story]**: User story tương ứng (`[US1]`, `[US2]`, `[US3]`)

---

## Phase 1: Setup (Models, Schemas & SQLite Migration)

**Purpose**: Mở rộng bảng `payment_transactions` hỗ trợ liên kết đảo toàn phần (`UNIQUE`), audit action `PAYMENT_REVERSED`, Pydantic schemas và auto-migration SQLite.

- [X] T001 Mở rộng model `PaymentTransaction` trong `src/models/payment_transaction.py`, trích dẫn đầy đủ ràng buộc các trường `PaymentTransaction.reversed_transaction_id` (`FK -> payment_transactions.id`, `UNIQUE`, `INDEX`), `PaymentTransaction.reversed_transaction_code`, `PaymentTransaction.reversed_by_transaction_code`, `PaymentTransaction.reversal_reason`, ràng buộc `ck_pay_tx_reversal_req` và index `ix_pay_tx_rev_idem` từ `specs/035-payment-collection-reversal/data-model.md` (§1.1)

- [X] T002 [P] Thêm `PAYMENT_REVERSED = "PAYMENT_REVERSED"` vào `ServiceOrderAuditAction` và cập nhật `CheckConstraint ck_service_order_audit_action_valid` trong `src/models/service_order.py` theo `specs/035-payment-collection-reversal/data-model.md` (§1.2)

- [X] T003 [P] Mở rộng `src/schemas/payment_transaction.py`: tạo `ReversePaymentRequest` (`ConfigDict(extra="forbid")`, `ReversePaymentRequest.reason`, `ReversePaymentRequest.idempotency_key` theo `specs/035-payment-collection-reversal/data-model.md` §2.1) và mở rộng `PaymentTransactionItem` với `PaymentTransactionItem.reversed_transaction_code`, `PaymentTransactionItem.reversed_by_transaction_code`, `PaymentTransactionItem.reversal_reason`, `PaymentTransactionItem.is_reversal`, `PaymentTransactionItem.can_reverse`, `PaymentTransactionItem.reversal_notice` theo `specs/035-payment-collection-reversal/data-model.md` (§2.2)

- [X] T004 Cập nhật auto-migration SQLite trong `src/main.py`: bổ sung 4 cột đảo thu + `UNIQUE INDEX` `uq_payment_transactions_reversed_tx_id` trên `payment_transactions`, và mở rộng `ck_service_order_audit_action_valid` thêm `'PAYMENT_REVERSED'`

**Checkpoint**: Models và schemas import sạch, không phá vỡ 301 existing tests.

---

## Phase 2: Foundational (Repository Atomic CAS Methods)

**Purpose**: Truy vấn & cập nhật CAS nguyên tử cho thao tác đảo khoản thu trên `PaymentTransaction` và `ServiceOrder`.

⚠️ **CRITICAL**: Hoàn tất trước khi triển khai service và routers.

- [X] T005 Mở rộng `PaymentRepository` trong `src/repositories/payment_repo.py` với:
  - Cập nhật `find_existing_bank_transfer_reference()` để chỉ kiểm tra các giao dịch `transaction_type == 'COLLECTION'` ở trạng thái `POSTED` (cho phép thu lại đúng mã chuyển khoản sau khi đã đảo bản nhập sai)
  - `get_reversal_by_idempotency_key(reversed_transaction_id, idempotency_key)`
  - `mark_transaction_reversed_with_lock(tx_id, rev_code)` (CAS UPDATE `POSTED -> REVERSED` với `WHERE id == tx_id AND transaction_type == 'COLLECTION' AND status == 'POSTED' AND reversed_by_transaction_code IS NULL`)
  - `decrement_order_collection_with_version_lock(order_id, expected_version, expected_collected_vnd, delta_vnd)` (CAS UPDATE trừ ròng `collected_amount_vnd`, `WHERE collected_amount_vnd >= delta_vnd`, tuyệt đối không sửa `status`/`operational_status`)
  - Cập nhật `create_transaction()` nhận các tham số `reversed_transaction_id`, `reversed_transaction_code`, `reversal_reason`

**Checkpoint**: Repository layer sẵn sàng hỗ trợ CAS 2 bảng.

---

## Phase 3: User Story 1 — Đảo toàn bộ khoản thu `POSTED` & khôi phục số dư (Priority: P1) 🎯 MVP

**Goal**: `FIN` đảo toàn phần 1 khoản thu gốc `POSTED` chưa đảo kèm lý do (`3..500` ký tự), giữ nguyên bản gốc & bằng chứng (`REVERSED`), sinh bản ghi đảo `REV-...` liên kết hai chiều, trừ ròng `collected_amount_vnd`, cập nhật `UNPAID` / `PARTIALLY_PAID` và giữ nguyên trạng thái vận hành `COMPLETED` (`BR-06`, `NEG-18`).

**Independent Test**: Đơn `2.200.000` đã thu `1.000.000` (`PARTIALLY_PAID`, còn `1.200.000`) → `FIN` đảo `1.000.000` với lý do → `collected_amount_vnd == 0`, `remaining == 2.200.000`, `UNPAID`, bản gốc giữ nguyên chứng từ, đơn `COMPLETED` vẫn `COMPLETED`.

### Tests cho User Story 1 (TDD — viết TRƯỚC)

- [X] T006 [P] [US1] Tạo `tests/unit/test_payment_reversal_service.py` cho US1:
  - `test_pay03_mandatory_reconciliation_example_reverses_to_unpaid_and_keeps_evidence` (2.200.000 đã thu 1.000.000 có bằng chứng PNG → đảo toàn phần → `collected = 0`, `remaining = 2.200.000`, `UNPAID`, bản gốc `REVERSED` giữ nguyên chứng từ + audit `PAYMENT_REVERSED`)
  - `test_pay03_partial_remaining_and_completed_order_stays_completed_br06` (thu 2 lần 600.000 + 400.000 trên đơn `COMPLETED`, đảo 400.000 → `PARTIALLY_PAID`, `collected = 600.000`, `remaining = 1.600.000`, `COMPLETED` giữ nguyên `BR-06`)

- [X] T007 [P] [US1] Tạo `tests/contract/test_payment_reversal_api.py` cho US1:
  - `test_post_reverse_payment_and_linked_ledger_api` (`POST /api/v1/finance/payments/{tx}/reverse` → `201`, bản `REV-...` liên kết hai chiều, `GET .../payments` và `GET /api/v1/finance/receivables/{order_code}` hiển thị đầy đủ chuỗi thu/đảo & `can_reverse`)

### Implementation cho User Story 1

- [X] T008 [US1] Mở rộng `PaymentService` trong `src/services/payment_service.py`:
  - Cập nhật `to_item(tx, order_code, *, actor_role=None, idempotent_replay=False)` ánh xạ đầy đủ trường đảo thu & tính `can_reverse = (actor_role == 'FIN' and tx.transaction_type == 'COLLECTION' and tx.status == 'POSTED')` và `reversal_notice`
  - Bổ sung `_generate_reversal_code()` (`REV-YYYYMMDD-XXXXXX`)
  - Triển khai `reverse_collection(transaction_code, payload: ReversePaymentRequest, *, actor_user_id, actor_username, actor_role) -> PaymentTransactionItem` với kiểm tra quyền `FIN` trước DB, idempotency, validate chỉ đảo `COLLECTION` `POSTED`, CAS 2 bảng, tạo `REVERSAL`, ghi audit `PAYMENT_REVERSED`, và `logger.info` an toàn

- [X] T009 [US1] Cập nhật `ReceivableService.get_receivable_detail()` (`src/services/receivable_service.py`) truyền `actor_role=actor_role` khi dựng `payment_transactions` (tái sử dụng mapping/can_reverse chuẩn từ `PaymentService`)

- [X] T010 [US1] Thêm `POST /payments/{transaction_code}/reverse` (`ReversePaymentRequest`, trả `201 Created` hoặc `200 OK` replay) vào `src/api/v1/finance_payments.py` theo `contracts/payment-reversal-api.md` (§1)

- [X] T011 [US1] Thêm `POST /finance/payments/{transaction_code}/reverse` (chuyển hướng `303` về `/finance/receivables/{order_code}?payment_reversed=1&tx=...`, re-render `detail.html` 400/409 giữ nguyên `reversal_form_data`) vào `src/web/finance_payments.py` và cập nhật flash + `reversal_form_data` trong `src/web/finance_receivables.py`

- [X] T012 [US1] Cập nhật `src/templates/finance/receivables/detail.html`: hiển thị trạng thái `REVERSED` / loại `REVERSAL`, badge liên kết hai chiều (`Đảo cho PAY-...` / `Đã đảo bởi REV-...`), lý do đính chính, ghi chú không phát sinh hoàn tiền ngân hàng, và nút/modal **Đảo Khoản Thu (FIN)** chỉ khi `tx.can_reverse` (`rounded-0`, Bootstrap Icons, dấu `*` đỏ, giữ input nếu có lỗi)

**Checkpoint**: US1 unit & contract tests ALL GREEN.

---

## Phase 4: User Story 2 — Chống đảo lặp, đảo khoản đảo, một phần & đồng thời (Priority: P2)

**Goal**: Chặn đảo lần 2, đảo một phần, đảo bản ghi `REVERSAL`, hai phiên `FIN` đảo đồng thời (`NEG-18`, `NFR-05`), hỗ trợ replay idempotency key, và cho phép thu lại số đúng sau khi đảo (PAY-02).

**Independent Test**: Đảo lần 2 → 400; 2 threads đảo đồng thời → chỉ 1 thành công; đảo `REVERSAL` hoặc gửi kèm `amount_vnd` → 400; gửi lặp cùng `idempotency_key` → 200 replay; thu lại bằng chính `reference_code` ngân hàng cũ sau khi đã đảo → thành công.

### Tests cho User Story 2 (TDD — viết TRƯỚC)

- [X] T013 [P] [US2] Bổ sung unit tests US2 vào `tests/unit/test_payment_reversal_service.py`:
  - `test_pay03_reject_double_reversal_partial_attempt_and_reversing_a_reversal`
  - `test_pay03_idempotent_replay_and_recollect_with_same_bank_reference_after_reversal`
  - `test_pay03_concurrent_reversals_execute_at_most_once_neg18` (`ThreadPoolExecutor`)

- [X] T014 [P] [US2] Bổ sung contract tests US2 vào `tests/contract/test_payment_reversal_api.py`:
  - `test_api_rejects_second_reversal_reversal_of_reversal_partial_amount_and_supports_replay` (`400`, `200` replay)

### Implementation cho User Story 2

- [X] T015 [US2] Rà soát thứ tự xử lý idempotency replay, thông báo chỉ rõ `orig_tx.reversed_by_transaction_code` khi đảo lặp, và xử lý `ConflictError` (`409`) khi CAS 1 hoặc CAS 2 fail trong `PaymentService.reverse_collection()` (`src/services/payment_service.py`)

**Checkpoint**: US1 + US2 tests ALL GREEN (gồm `ThreadPoolExecutor` concurrency).

---

## Phase 5: User Story 3 — RBAC chặt chẽ, Bất biến & Cô lập `PUB-04` / `BR-15` (Priority: P3)

**Goal**: Chỉ `FIN` đảo; `SAL`/`MGR` chỉ đọc chuỗi thu/đảo; `DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` không rò rỉ dữ liệu đơn (`NFR-01`); bản gốc và bản đảo bất biến (`BR-14`); `PUB-04` không lộ giao dịch đảo (`BR-18`); đơn chưa thực hiện sau khi đảo hết thu về `0` đủ điều kiện hủy (`BR-15`).

**Independent Test**: Kiểm chứng RBAC đủ 7 đối tượng trên API & Web + không lộ dữ liệu khi gọi trái quyền + `PUB-04` an toàn + SSR E2E đảo khoản thu và hủy đơn `BR-15`.

### Tests cho User Story 3 (TDD — viết TRƯỚC)

- [X] T016 [P] [US3] Bổ sung contract tests US3 vào `tests/contract/test_payment_reversal_api.py`:
  - `test_pay03_rbac_strict_isolation_and_immutability` (`SAL`/`MGR`/`DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` khi `POST /reverse` không lộ thông tin đơn/giao dịch; `SAL`/`MGR` chỉ xem được chuỗi thu/đảo và không thấy nút đảo trên SSR; `PUT`/`PATCH`/`DELETE` trả `405`)

- [X] T017 [P] [US3] Tạo `tests/integration/test_payment_reversal_workflow.py`: kiểm thử E2E SSR đảo khoản thu + giữ input khi lỗi lý do (`NFR-12` XSS / ngắn < 3 ký tự) + thu lại qua PAY-02 + kiểm tra đơn chưa thực hiện đảo về `0` đủ điều kiện hủy `BR-15` (SAL-09) + cô lập `PUB-04` (`BR-18`)

### Implementation cho User Story 3

- [X] T018 [US3] Rà soát `PaymentService.reverse_collection()`, `src/api/v1/finance_payments.py`, `src/web/finance_payments.py` và `src/services/progress_lookup_service.py` bảo đảm thứ tự kiểm tra quyền trước truy vấn DB và `PUB-04` không truy vấn `PaymentTransaction`

**Checkpoint**: Toàn bộ tests PAY-03 pass 100%.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm tra logging, UI Constitution VI, regression toàn hệ thống và cập nhật graphify.

- [X] T019 [P] Kiểm tra không có `print()` trong toàn bộ tệp PAY-03 mới/sửa và `logger = get_logger(...)` không ghi thông tin nhạy cảm
- [X] T020 [P] Kiểm tra giao diện chuỗi thu/đảo & modal đảo trên `src/templates/finance/receivables/detail.html` tuân thủ `rounded-0`, Bootstrap Icons, dấu `*` đỏ
- [X] T021 Chạy toàn bộ regression suite `python -m pytest --tb=short -q` bảo đảm `100%` pass không hồi quy
- [X] T022 Chạy `graphify update .` tại `d:\PPA.MP08_GROUP3` để cập nhật knowledge graph

---

## Dependencies & Execution Order

- **Phase 1 (T001–T004)** → **Phase 2 (T005)** → **Phase 3 (T006–T012 MVP)** → **Phase 4 (T013–T015)** → **Phase 5 (T016–T018)** → **Phase 6 (T019–T022)**.
- Parallel: `T002 ∥ T003`, `T006 ∥ T007`, `T013 ∥ T014`, `T016 ∥ T017`, `T019 ∥ T020`.

# Tasks: PAY-04 — Tra cứu công nợ và lịch sử (Receivables & Payment History Lookup)

**Input**: Design documents from `specs/036-payment-debt-history-lookup/`

**Prerequisites**: [plan.md](./plan.md) · [spec.md](./spec.md) · [research.md](./research.md) · [data-model.md](./data-model.md) · [contracts/receivable-lookup-api.md](./contracts/receivable-lookup-api.md)

**Tests**: TDD theo Constitution Principle IV — viết test → RED → implement → GREEN.

**Organization**: Tasks nhóm theo user story (`US1`, `US2`, `US3`) để kiểm thử và triển khai độc lập.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (tệp khác nhau, không phụ thuộc lẫn nhau)
- **[Story]**: User story tương ứng (`[US1]`, `[US2]`, `[US3]`)

---

## Phase 1: Setup (Models, Schemas & SQLite Migration)

**Purpose**: Tạo model `PaymentDueDateAuditLog`, mở rộng audit action `PAYMENT_DUE_DATE_UPDATED`, mở rộng Pydantic schemas và cập nhật auto-migration SQLite.

- [X] T001 Tạo SQLAlchemy model `PaymentDueDateAuditLog` trong `src/models/payment_due_date_log.py`, trích dẫn đầy đủ ràng buộc các trường `PaymentDueDateAuditLog.service_order_id`, `PaymentDueDateAuditLog.previous_due_date`, `PaymentDueDateAuditLog.new_due_date`, `PaymentDueDateAuditLog.was_overdue_before`, `PaymentDueDateAuditLog.remaining_amount_snapshot_vnd`, `PaymentDueDateAuditLog.reason`, `PaymentDueDateAuditLog.updated_by_user_id`, `PaymentDueDateAuditLog.updated_by_username`, `PaymentDueDateAuditLog.updated_by_role`, `PaymentDueDateAuditLog.idempotency_key`, `PaymentDueDateAuditLog.created_at`, ràng buộc `ck_pay_due_log_rem_nonneg`, `ck_pay_due_log_reason_len` và index `ix_pay_due_log_order_idem` từ `specs/036-payment-debt-history-lookup/data-model.md` (§1.1)

- [X] T002 [P] Thêm `PAYMENT_DUE_DATE_UPDATED = "PAYMENT_DUE_DATE_UPDATED"` vào `ServiceOrderAuditAction`, cập nhật `CheckConstraint ck_service_order_audit_action_valid` và relationship `due_date_logs` trong `src/models/service_order.py`; export `PaymentDueDateAuditLog` trong `src/models/__init__.py` theo `specs/036-payment-debt-history-lookup/data-model.md` (§1.2)

- [X] T003 [P] Mở rộng `src/schemas/payment_receivable.py`: tạo `UpdatePaymentDueDateRequest` (`UpdatePaymentDueDateRequest.payment_due_date`, `UpdatePaymentDueDateRequest.reason`, `UpdatePaymentDueDateRequest.version`, `UpdatePaymentDueDateRequest.idempotency_key` theo `specs/036-payment-debt-history-lookup/data-model.md` §2.1), `DueDateChangeItem` (`DueDateChangeItem.previous_due_date_display`, `DueDateChangeItem.new_due_date_display`, `DueDateChangeItem.was_overdue_before`, `DueDateChangeItem.remaining_amount_snapshot_vnd`, `DueDateChangeItem.reason` theo §2.2), và mở rộng `ReceivableSummaryItem` (`customer_id`, `payment_due_date_iso`), `ReceivableAggregateTotals` (`overdue_count`, `overdue_remaining_vnd`, `snapshot_at_display`) và `ReceivableDetail` (`version`, `due_date_history`, `can_update_due_date`) theo §2.3

- [X] T004 Cập nhật auto-migration SQLite trong `src/main.py` để mở rộng `ck_service_order_audit_action_valid` thêm `'PAYMENT_DUE_DATE_UPDATED'`

**Checkpoint**: Models và schemas import sạch, không phá vỡ 310 existing tests.

---

## Phase 2: Foundational (Repository Filters & Due-Date CAS Methods)

**Purpose**: Mở rộng truy vấn lọc đa chiều, danh sách khách hàng lọc và cập nhật CAS ngày đến hạn cho `ReceivableRepository`.

⚠️ **CRITICAL**: Hoàn tất trước khi triển khai service và routers.

- [X] T005 Mở rộng `ReceivableRepository` trong `src/repositories/receivable_repo.py` với:
  - Mở rộng `list_receivable_orders()` hỗ trợ thêm `customer_id`, `due_date_from`, `due_date_to`
  - Eager-load `ServiceOrder.due_date_logs` trong `_base_detail_query()`
  - `list_filter_customers()` trả về danh sách cặp `(customer_id, customer_code, customer_name)` duy nhất từ `ServiceOrder` / `OrderCustomerSnapshot`
  - `get_due_date_log_by_idempotency_key(service_order_id, idempotency_key)`
  - `update_payment_due_date_with_version_lock(order_id, expected_version, new_due_date)` (CAS UPDATE trên `ServiceOrder`, tuyệt đối không sửa lịch `Trip` / `RentalRecord` / `WarehouseLot`)
  - `create_due_date_log(...)`

**Checkpoint**: Repository layer sẵn sàng cho lọc đa chiều và cập nhật ngày đến hạn nguyên tử.

---

## Phase 3: User Story 1 — Tra cứu công nợ đa chiều, cờ quá hạn `NEG-20` & tổng hợp khớp bộ lọc (Priority: P1) 🎯 MVP

**Goal**: `FIN`, `SAL`, `MGR` lọc công nợ theo khách hàng, loại dịch vụ, trạng thái thanh toán, trạng thái đơn, khoảng ngày đến hạn, cờ quá hạn và mã đơn; cờ quá hạn đúng quy tắc `NEG-20` (đúng hạn hôm nay chưa quá hạn); khối tổng hợp tính đúng toàn tập đơn theo bộ lọc, không đếm đôi, không cộng khoản đảo `REVERSAL`, không tính đơn `CANCELLED`, gắn mốc snapshot `Asia/Ho_Chi_Minh`.

**Independent Test**: Tạo tập đơn hỗn hợp (hôm nay hết hạn `UNPAID`, hôm qua quá hạn `PARTIALLY_PAID`, hôm qua đã `PAID`, `CANCELLED`, đơn có thu & đảo `1.000.000`, phân trang nhiều trang) → lọc đơn lẻ/tổ hợp → kiểm tra cờ `is_payment_overdue` và `summary_totals` khớp tuyệt đối toàn bộ tập lọc.

### Tests cho User Story 1 (TDD — viết TRƯỚC)

- [X] T006 [P] [US1] Tạo `tests/unit/test_payment_debt_lookup_service.py` cho US1:
  - `test_pay04_overdue_flag_boundary_neg20_and_post_paid_surcharge_reopen` (đúng ngày đến hạn = `False`; hôm qua + còn dư = `True`; hôm qua + `PAID` = `False`; `CANCELLED` = `False`; duyệt phụ phí sau `PAID` + quá hạn = `True`)
  - `test_pay04_multi_filter_totals_match_full_set_without_double_count_or_reversal_addition` (lọc theo `customer_id`, `service_type`, `payment_status`, `due_date_from..to`, `overdue_only`, `search`; phân trang `page_size=2` vẫn giữ nguyên tổng toàn tập, không đếm đôi nhiều dòng phí, không cộng `REVERSAL` làm tăng đã thu, loại trừ `CANCELLED`)
  - `test_pay04_rejects_invalid_due_date_range` (`due_date_from > due_date_to` → `BusinessRuleViolationError`)

- [X] T007 [P] [US1] Tạo `tests/contract/test_payment_debt_lookup_api.py` cho US1:
  - `test_get_receivables_lookup_filters_and_overdue_totals_api` (`GET /api/v1/finance/receivables` lọc đa chiều + `overdue_only=true/false` + kiểm tra `meta.summary_totals` gồm `overdue_count`, `overdue_remaining_vnd`, `snapshot_at_display`)

### Implementation cho User Story 1

- [X] T008 [US1] Mở rộng `ReceivableService` trong `src/services/receivable_service.py`:
  - Cập nhật `_to_summary_row()` gán `customer_id` và `payment_due_date_iso`
  - Mở rộng `list_receivables()` nhận `customer_id`, `due_date_from`, `due_date_to`, `overdue_only`; validate `due_date_from <= due_date_to`; tính `overdue_count`, `overdue_remaining_vnd`, `snapshot_at_display` trên toàn tập đơn khớp bộ lọc
  - Bổ sung `list_filter_customers(actor_role)` kiểm tra `_assert_full_read_access(actor_role)`

- [X] T009 [US1] Mở rộng `GET /api/v1/finance/receivables` trong `src/api/v1/finance_receivables.py` nhận thêm `customer_id`, `due_date_from`, `due_date_to`, `overdue_only`

- [X] T010 [US1] Mở rộng `GET /finance/receivables` trong `src/web/finance_receivables.py` nhận thêm `customer_id`, `due_date_from`, `due_date_to`, `overdue_status`, gọi `list_filter_customers()` và bắt `BusinessRuleViolationError` khi khoảng ngày không hợp lệ

- [X] T011 [US1] Cập nhật `src/templates/finance/receivables/list.html`: thêm lọc khách hàng (`customer_id`), khoảng ngày đến hạn (`due_date_from`, `due_date_to`), cờ quá hạn (`overdue_status`), thẻ/chỉ số **Quá Hạn Thanh Toán** (`overdue_count`, `overdue_remaining_vnd`) & mốc snapshot `snapshot_at_display`, và truyền đủ filter params qua các link phân trang (`rounded-0`, Bootstrap Icons)

**Checkpoint**: US1 unit & contract tests ALL GREEN.

---

## Phase 4: User Story 2 — Xem chi tiết chuỗi thu/đảo & cập nhật ngày đến hạn (SAL / FIN) có lịch sử quá hạn (Priority: P2)

**Goal**: Từ chi tiết công nợ xem đầy đủ báo giá chốt, phụ phí, chuỗi thu/đảo (chỉ đọc dữ liệu nguồn) và lịch sử thay đổi hạn; chỉ `SAL` hoặc `FIN` cập nhật được ngày đến hạn cho đơn chưa `CANCELLED` kèm lý do (`3..500` ký tự) và `version` CAS lock, ghi audit `PAYMENT_DUE_DATE_UPDATED` & `PaymentDueDateAuditLog` bảo toàn `was_overdue_before` và không sửa lịch vận hành (`BR-06`, `BR-17`).

**Independent Test**: `SAL` và `FIN` cập nhật ngày đến hạn cho đơn chưa hủy đang quá hạn → hạn mới & cờ quá hạn cập nhật lại, lịch `Trip`/`RentalRecord`/`WarehouseLot` giữ nguyên, `due_date_history` vẫn ghi rõ `was_overdue_before=True` + ngày cũ/mới + lý do; đơn `CANCELLED` hoặc sai `version` → từ chối `400`/`409`.

### Tests cho User Story 2 (TDD — viết TRƯỚC)

- [X] T012 [P] [US2] Bổ sung unit tests US2 vào `tests/unit/test_payment_debt_lookup_service.py`:
  - `test_pay04_sal_and_fin_update_due_date_preserves_overdue_history_and_ops_schedule` (`SAL` và `FIN` gia hạn đơn đang quá hạn → cờ quá hạn chuyển `False`, `due_date_history` giữ nguyên 2 mốc + `was_overdue_before=True`, lịch `Trip` không đổi)
  - `test_pay04_due_date_update_rejects_cancelled_order_stale_version_and_supports_replay` (`CANCELLED` → 400, sai `version` → `ConflictError`, trùng `idempotency_key` → `idempotent_replay=True`)

- [X] T013 [P] [US2] Bổ sung contract tests US2 vào `tests/contract/test_payment_debt_lookup_api.py`:
  - `test_patch_due_date_and_history_api` (`PATCH /api/v1/finance/receivables/{order_code}/due-date` trả `200`, sai `version` trả `409`, `CANCELLED` trả `400`, `GET /receivables/{order_code}` trả `due_date_history` và `can_update_due_date`)

### Implementation cho User Story 2

- [X] T014 [US2] Bổ sung trong `ReceivableService` (`src/services/receivable_service.py`):
  - `_assert_due_date_write_access(actor_role)` (CHỈ `SAL` hoặc `FIN`)
  - Ánh xạ `due_date_history`, `version`, `can_update_due_date` trong `get_receivable_detail()`
  - Triển khai `update_payment_due_date(order_code, payload: UpdatePaymentDueDateRequest, *, actor_user_id, actor_username, actor_role) -> DueDateChangeItem` với CAS `version`, `was_overdue_before` snapshot, tạo `PaymentDueDateAuditLog`, ghi `ServiceOrderAuditLog(PAYMENT_DUE_DATE_UPDATED)` và `logger.info` an toàn

- [X] T015 [US2] Thêm `PATCH /receivables/{order_code}/due-date` vào `src/api/v1/finance_receivables.py` theo `contracts/receivable-lookup-api.md` (§1.2)

- [X] T016 [US2] Thêm `POST /finance/receivables/{order_code}/due-date` vào `src/web/finance_receivables.py` (303 redirect `?due_date_updated=1`; 400/409 re-render `detail.html` giữ nguyên `due_date_form_data`) và cập nhật `due_date_form_data` trong `_render_detail_response()`

- [X] T017 [US2] Cập nhật `src/templates/finance/receivables/detail.html`: hiển thị bảng **Lịch Sử Thay Đổi Ngày Đến Hạn (BR-17)** (gồm badge `"Đã quá hạn trước khi sửa"` nếu `was_overdue_before`) và biểu mẫu cập nhật ngày đến hạn chỉ khi `detail.can_update_due_date` (`rounded-0`, dấu `*` đỏ, giữ input khi lỗi)

**Checkpoint**: US1 + US2 tests ALL GREEN.

---

## Phase 5: User Story 3 — RBAC nghiêm ngặt (`SAL`/`FIN` vs `MGR` vs `DSP`/`WHS`/`ADM`) & Cô lập `PUB-04` (Priority: P3)

**Goal**: Chỉ `SAL` và `FIN` sửa được ngày đến hạn (`MGR` chỉ đọc dù xem được toàn bộ báo cáo); `DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` không rò rỉ dữ liệu đơn ở tra cứu tổng hợp lẫn đổi hạn; `PUB-04` hoàn toàn cô lập (`BR-18`).

**Independent Test**: Kiểm chứng đủ 7 đối tượng trên API & Web + không lộ mã đơn/số dư khi gọi trái quyền + E2E SSR lọc/phân trang/gia hạn hạn thanh toán + `PUB-04` an toàn.

### Tests cho User Story 3 (TDD — viết TRƯỚC)

- [X] T018 [P] [US3] Bổ sung contract tests US3 vào `tests/contract/test_payment_debt_lookup_api.py`:
  - `test_pay04_rbac_sal_fin_vs_mgr_readonly_and_blocked_roles` (`MGR` đọc 200 nhưng `PATCH .../due-date` & SSR `POST .../due-date` trả `403` và không thấy form đổi hạn; `DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` ở `/receivables` và `/due-date` không lộ dữ liệu đơn)

- [X] T019 [P] [US3] Tạo `tests/integration/test_payment_debt_lookup_workflow.py` kiểm thử E2E SSR danh sách lọc đa chiều + tổng khớp mọi trang + mở chi tiết + `SAL`/`FIN` đổi ngày đến hạn (gồm retention khi lỗi `NFR-12`) + `PUB-04` isolation (`BR-18`)

### Implementation cho User Story 3

- [X] T020 [US3] Rà soát thứ tự kiểm tra quyền trong `ReceivableService.update_payment_due_date()`, `ReceivableService.list_receivables()`, `finance_receivables.py` (API + Web) và `progress_lookup_service.py` bảo đảm phân quyền chạy trước truy vấn DB và `PUB-04` không truy vấn `PaymentDueDateAuditLog`

**Checkpoint**: Toàn bộ tests PAY-04 pass 100%.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Kiểm tra logging, UI Constitution VI, regression toàn hệ thống và cập nhật graphify.

- [X] T021 [P] Kiểm tra không có `print()` trong toàn bộ tệp PAY-04 mới/sửa và `logger = get_logger(...)` không ghi thông tin nhạy cảm
- [X] T022 [P] Kiểm tra giao diện `src/templates/finance/receivables/list.html` và `src/templates/finance/receivables/detail.html` tuân thủ `rounded-0`, Bootstrap Icons, dấu `*` đỏ, empty state `bi-inbox`
- [X] T023 Chạy toàn bộ regression suite `python -m pytest --tb=short -q` bảo đảm `100%` pass không hồi quy
- [X] T024 Chạy `graphify update .` tại `d:\PPA.MP08_GROUP3` để cập nhật knowledge graph

---

## Dependencies & Execution Order

- **Phase 1 (T001–T004)** → **Phase 2 (T005)** → **Phase 3 (T006–T011 MVP)** → **Phase 4 (T012–T017)** → **Phase 5 (T018–T020)** → **Phase 6 (T021–T024)**.
- Parallel: `T002 ∥ T003`, `T006 ∥ T007`, `T012 ∥ T013`, `T018 ∥ T019`, `T021 ∥ T022`.

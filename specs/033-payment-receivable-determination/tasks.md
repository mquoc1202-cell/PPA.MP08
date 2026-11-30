# Tasks: PAY-01 — Xác định khoản phải thu (Payment Receivable Determination)

**Input**: Design documents from `specs/033-payment-receivable-determination/`

**Prerequisites**: [plan.md](./plan.md) · [spec.md](./spec.md) · [research.md](./research.md) · [data-model.md](./data-model.md) · [contracts/payment-receivables-api.md](./contracts/payment-receivables-api.md)

**Tests**: TDD theo Constitution Principle IV — viết test → RED → implement → GREEN.

**Organization**: Tasks được nhóm theo user story (`US1`, `US2`, `US3`) để hỗ trợ triển khai và kiểm thử độc lập từng lát cắt nghiệp vụ.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Có thể chạy song song (tệp khác nhau, không phụ thuộc lẫn nhau)
- **[Story]**: User story tương ứng (`[US1]`, `[US2]`, `[US3]`)
- Đường dẫn tệp cụ thể được nêu rõ trong mô tả từng task

---

## Phase 1: Setup (Models & Pydantic Schemas)

**Purpose**: Khai báo model dữ liệu ngoại lệ sau hủy, mở rộng enum audit, tạo schema Pydantic và cập nhật auto-migration SQLite.

- [X] T001 Tạo SQLAlchemy model `CancellationFinancialException` (và enum `CancellationExceptionStatus`) trong `src/models/payment_exception.py` cho bảng `cancellation_financial_exceptions`, trích dẫn đầy đủ ràng buộc các trường `CancellationFinancialException.exception_code`, `CancellationFinancialException.service_order_id`, `CancellationFinancialException.amount_vnd`, `CancellationFinancialException.status`, `CancellationFinancialException.reason`, `CancellationFinancialException.reference_note`, `CancellationFinancialException.approved_by_user_id`, `CancellationFinancialException.approved_by_username`, `CancellationFinancialException.approved_at`, `CancellationFinancialException.idempotency_key` và `CancellationFinancialException.created_at` từ `specs/033-payment-receivable-determination/data-model.md` (§1.1)

- [X] T002 Thêm `FINANCE_EXCEPTION_APPROVED = "FINANCE_EXCEPTION_APPROVED"` vào `ServiceOrderAuditAction` và cập nhật `CheckConstraint ck_service_order_audit_action_valid` trong `src/models/service_order.py`; thêm relationship `financial_exceptions` trên `ServiceOrder`; đồng thời export `CancellationFinancialException` trong `src/models/__init__.py` (theo `specs/033-payment-receivable-determination/data-model.md` §1.2)

- [X] T003 [P] Tạo các Pydantic DTO trong `src/schemas/payment_receivable.py`: `ReceivableReferenceQuoteItem`, `ReceivableSurchargeBreakdownItem`, `CancellationExceptionItem`, `ReceivableSummaryItem`, `ReceivableAggregateTotals`, `ReceivableDetail`, `ReceivableCoordinationItem` theo `specs/033-payment-receivable-determination/data-model.md` (§2.1–§2.8)

- [X] T004 [P] Tạo `CreateCancellationExceptionRequest` trong `src/schemas/payment_receivable.py` với validation và khử XSS (`ServiceRequestService.sanitize_plain_text` / regex cấm HTML-script `NFR-12`) cho các trường có ràng buộc `CreateCancellationExceptionRequest.amount_vnd`, `CreateCancellationExceptionRequest.reason`, `CreateCancellationExceptionRequest.reference_note` và `CreateCancellationExceptionRequest.idempotency_key` theo `specs/033-payment-receivable-determination/data-model.md` (§2.4)

- [X] T005 Bổ sung auto-migration SQLite trong `src/main.py` (`lifespan`) để mở rộng `CheckConstraint ck_service_order_audit_action_valid` của `service_order_audit_logs` thêm `'FINANCE_EXCEPTION_APPROVED'` trên DB hiện hữu

**Checkpoint**: Import models và schemas sạch, existing tests không bị phá vỡ.

---

## Phase 2: Foundational (Repository & Router Skeleton)

**Purpose**: Lớp truy vấn dữ liệu tổng hợp đơn phải thu, báo giá tham chiếu, phụ phí và ngoại lệ sau hủy — điều kiện tiên quyết trước mọi user story.

⚠️ **CRITICAL**: Không bắt đầu service/endpoints của user story trước khi phase này xong.

- [X] T006 Tạo `ReceivableRepository` trong `src/repositories/receivable_repo.py` với các method ORM (không dùng raw SQL nối chuỗi):
  - `list_receivable_orders(service_type, payment_status, order_status, include_cancelled, search)` (eager-load `customer_snapshot`, `service_request`, `surcharges`, `financial_exceptions`, operational links để `_derive_live_tracking` hoạt động không N+1)
  - `get_order_for_receivable(order_code: str) -> Optional[ServiceOrder]`
  - `list_other_quotes_for_request(service_request_id: int, locked_quote_code: str) -> List[Quote]`
  - `exists_exception_code(exception_code: str) -> bool`
  - `get_exception_by_idempotency_key(service_order_id: int, idempotency_key: str) -> Optional[CancellationFinancialException]`
  - `create_exception_record(...)` và `add_service_order_audit_log(...)`

- [X] T007 Đăng ký `finance_receivables` API router trong `src/api/v1/api_router.py`, Web SSR router trong `src/main.py` và `tests/conftest.py` (`test_app`), đồng thời thêm tab điều hướng "Khoản Phải Thu" (`/finance/receivables`) vào `src/templates/base.html` cho vai trò `['FIN', 'SAL', 'MGR']`

**Checkpoint**: Cấu trúc phân tầng và router mount sẵn sàng cho TDD các User Story.

---

## Phase 3: User Story 1 — Xác định chuẩn khoản phải thu theo giá chốt & phụ phí duyệt (Priority: P1) 🎯 MVP

**Goal**: `FIN` (cùng `SAL`/`MGR` chỉ đọc) tra cứu được danh sách đơn cần thu và mở chi tiết cấu phần khoản phải thu (`giá chốt + phụ phí APPROVED`), hiển thị tách biệt báo giá nháp & phụ phí `PENDING`/`REJECTED` không được cộng, giữ nguyên số còn phải thu khi đơn `COMPLETED` (`BR-06`).

**Independent Test**: Tạo đơn `CONFIRMED` giá chốt `2.000.000`, phụ phí `APPROVED` `200.000`, phụ phí `PENDING` `100.000` (kèm báo giá nháp khác) → `FIN` xem chi tiết xác nhận `total_receivable_vnd == 2200000`, `remaining_amount_vnd == 2200000`, `UNPAID`; từ chối phụ phí chờ không đổi tổng; hoàn tất dịch vụ `COMPLETED` vẫn giữ `UNPAID` và `remaining == 2200000`.

### Tests cho User Story 1 (TDD — viết TRƯỚC khi implement)

- [X] T008 [P] [US1] Tạo `tests/unit/test_payment_receivable_service.py` kiểm thử US1:
  - `test_pay01_mandatory_reconciliation_example_br13_and_neg16` (2.000.000 + 200.000 APPROVED + 100.000 PENDING + báo giá DRAFT → 2.200.000; từ chối PENDING → giữ nguyên 2.200.000)
  - `test_pay01_completed_order_retains_unpaid_balance_br06` (`COMPLETED` không tự tạo thu hay chuyển `PAID`)
  - `test_pay01_partially_paid_and_paid_status_derivation`

- [X] T009 [P] [US1] Tạo `tests/contract/test_payment_receivable_api.py` kiểm thử US1 API contracts:
  - `test_list_receivables_fin_summary_and_filters`
  - `test_get_receivable_detail_components_and_exclusions` (`locked_quote_lines`, `approved_surcharges`, `non_approved_surcharges`, `reference_other_quotes`)

### Implementation cho User Story 1

- [X] T010 [US1] Tạo `ReceivableService` trong `src/services/receivable_service.py` triển khai:
  - `list_receivables(...) -> Tuple[List[ReceivableSummaryItem], ReceivableAggregateTotals, int]` tái sử dụng `ServiceOrderService._derive_live_tracking()` và `_compute_financial_summary()` để tránh nhân đôi công thức `BR-13`/`BR-06`, mặc định loại đơn `CANCELLED` khi `include_cancelled=False`, lọc chuẩn `service_type`/`payment_status`/`order_status`/`search` và tính `ReceivableAggregateTotals` trên tập đơn hiệu lực
  - `get_receivable_detail(order_code, actor_role) -> ReceivableDetail` trả đầy đủ cấu phần giá chốt, dòng phí gốc, phụ phí `APPROVED`, phụ phí `PENDING`/`REJECTED` (loại trừ), báo giá khác trên cùng `ServiceRequest` (loại trừ) và timeline audit

- [X] T011 [US1] Tạo `src/api/v1/finance_receivables.py` với `GET /api/v1/finance/receivables` và `GET /api/v1/finance/receivables/{order_code}` cho vai trò `[FIN, SAL, MGR]` theo `contracts/payment-receivables-api.md` (§1.1–§1.2)

- [X] T012 [US1] Tạo `src/web/finance_receivables.py` với `GET /finance/receivables` và `GET /finance/receivables/{order_code}` cho vai trò `[FIN, SAL, MGR]` theo `contracts/payment-receivables-api.md` (§2)

- [X] T013 [P] [US1] Tạo template `src/templates/finance/receivables/list.html` kế thừa `base.html`: header `#1a2129`, KPI summary cards (phải thu hiệu lực / đã thu / còn lại / số đơn), bộ lọc (khách hàng/tìm mã, loại dịch vụ, trạng thái thanh toán, trạng thái đơn, checkbox xem cả đơn hủy), bảng `table-light` với `rounded-0`, badges chuẩn màu (`#22c55e`, `#1c69d4`, `#f59e0b`, `#6c757d`), empty state `bi-inbox`, GSAP stagger

- [X] T014 [P] [US1] Tạo template `src/templates/finance/receivables/detail.html` kế thừa `base.html`: hiển thị rõ giá báo giá chốt & bảng dòng phí, phụ phí `APPROVED`, mục tham khảo phụ phí `PENDING`/`REJECTED` & báo giá không hiệu lực ("Chưa tính vào tổng phải thu"), tổng phải thu, hạn thanh toán, đã thu, còn lại, trạng thái thanh toán, nhật ký `ServiceOrderAuditLog`

**Checkpoint**: Chạy `python -m pytest tests/unit/test_payment_receivable_service.py tests/contract/test_payment_receivable_api.py -v` → ALL GREEN cho US1.

---

## Phase 4: User Story 2 — Bất biến nguồn giá, đơn hủy `CANCELLED` & nghĩa vụ ngoại lệ (Priority: P2)

**Goal**: Chặn `FIN` sửa giá báo giá gốc/phụ phí; đưa đơn `CANCELLED` ra khỏi danh sách cần thu với phải thu hiệu lực `0` (`NOT_APPLICABLE`) nhưng giữ nguyên giá chốt lịch sử; cho phép `FIN` lập & phê duyệt hồ sơ nghĩa vụ tài chính ngoại lệ tách biệt cho đơn `CANCELLED` với idempotency & audit `BR-17`.

**Independent Test**: `FIN` không sửa được giá báo giá/phụ phí (`403` + `can_edit_pricing_sources=false`); đơn `CANCELLED` giá gốc `3.000.000` không xuất hiện ở danh sách mặc định, chi tiết hiển thị `total_receivable_vnd=0`, `NOT_APPLICABLE`, `locked_amount_vnd=3000000`; `FIN` tạo ngoại lệ `500.000` thành công (`201`), replay cùng key (`200`), không làm mở lại đơn hay đổi phải thu chuẩn `0`.

### Tests cho User Story 2 (TDD — viết TRƯỚC khi implement)

- [X] T015 [P] [US2] Bổ sung unit tests US2 vào `tests/unit/test_payment_receivable_service.py`:
  - `test_pay01_cancelled_order_zero_effective_receivable_preserves_history`
  - `test_pay01_create_cancellation_exception_success_and_idempotency`
  - `test_pay01_reject_exception_on_non_cancelled_order_and_xss_payload`

- [X] T016 [P] [US2] Bổ sung contract tests US2 vào `tests/contract/test_payment_receivable_api.py`:
  - `test_cancelled_order_excluded_by_default_and_accessible_with_flag`
  - `test_post_cancellation_exception_fin_only_and_idempotent_replay`
  - `test_fin_cannot_mutate_quote_or_approve_surcharge_fr005`

### Implementation cho User Story 2

- [X] T017 [US2] Mở rộng `ReceivableService` (`src/services/receivable_service.py`) với `create_cancellation_exception(...)` (lock `_RECEIVABLE_LOCK`, idempotency key check, kiểm tra chỉ `FIN`, đơn phải ở `CANCELLED`, sinh mã `EXC-YYYYMMDD-XXXXXX`, lưu `CancellationFinancialException`, ghi `ServiceOrderAuditLog` action `FINANCE_EXCEPTION_APPROVED`, `logger.info` không log nội dung nhạy cảm) và bảo đảm `AggregateTotals` / danh sách mặc định luôn loại `CANCELLED`

- [X] T018 [US2] Bổ sung endpoint `POST /api/v1/finance/receivables/{order_code}/exceptions` (`201` / `200` idempotent replay / `400` / `403` / `422`) vào `src/api/v1/finance_receivables.py` và route `POST /finance/receivables/{order_code}/exceptions` vào `src/web/finance_receivables.py` (chỉ `FIN`, redirect `303` khi thành công, HTTP `400` giữ nguyên form inputs khi lỗi XSS/validation)

- [X] T019 [US2] Cập nhật `src/templates/finance/receivables/detail.html`: hiển thị banner & thông tin giá báo giá gốc lịch sử khi `order_status == 'CANCELLED'`, bảng danh sách hồ sơ nghĩa vụ tài chính ngoại lệ tách biệt, và form lập/phê duyệt nghĩa vụ ngoại lệ chỉ hiển thị khi `detail.can_create_cancellation_exception` (`FIN` + `CANCELLED`) kèm giữ lại giá trị form khi lỗi (`rounded-0`, dấu `*` đỏ ở trường bắt buộc)

**Checkpoint**: Chạy tests US1 + US2 → ALL GREEN.

---

## Phase 5: User Story 3 — Ma trận phân quyền chặt chẽ & Cô lập công khai `PUB-04` (Priority: P3)

**Goal**: Đảm bảo `FIN`, `SAL`, `MGR` đọc đúng quyền trên phân hệ khoản phải thu; `DSP` (`FREIGHT`/`RENTAL`) và `WHS` (`WAREHOUSE`) chỉ xem được màn hình/endpoint phối hợp tối giản thuộc loại dịch vụ mình được phép mà không thấy số dư/giá chốt hay đơn ngoài phạm vi; `ADM`, ẩn danh và `PUB-04` bị chặn hoàn toàn.

**Independent Test**: Thử đủ 7 đối tượng (`FIN`, `SAL`, `MGR`, `DSP`, `WHS`, `ADM`, ẩn danh) trên `/finance/receivables`, `/finance/receivables/{order_code}`, `/finance/coordination/{order_code}` và API tương ứng; kiểm chứng `POST /api/v1/public/lookup` không chứa giá chốt, phụ phí, số dư hay ngoại lệ tài chính.

### Tests cho User Story 3 (TDD — viết TRƯỚC khi implement)

- [X] T020 [P] [US3] Bổ sung contract tests RBAC vào `tests/contract/test_payment_receivable_api.py`:
  - `test_pay01_full_rbac_matrix_fin_sal_mgr_dsp_whs_adm_anon` (`DSP`/`WHS`/`ADM` bị `403` ở `/receivables`; `DSP` chỉ xem được `FREIGHT`/`RENTAL` tại `/coordination`, `403` ở `WAREHOUSE`; `WHS` chỉ xem được `WAREHOUSE`, `403` ở `FREIGHT`/`RENTAL`; `SAL`/`MGR` bị `403` ở `POST /exceptions`)

- [X] T021 [P] [US3] Tạo `tests/integration/test_payment_receivable_workflow.py` kiểm thử E2E SSR & cô lập `PUB-04` (`BR-18`):
  - Luồng UI `/finance/receivables` → `/finance/receivables/{order_code}` cho `FIN`, `SAL`/`MGR` read-only
  - Luồng UI `/finance/coordination/{order_code}` cho `DSP` và `WHS` (kiểm chứng không lộ số tiền)
  - Luồng UI tạo ngoại lệ cho đơn `CANCELLED` bằng `FIN` (bao gồm form validation `400` giữ input và XSS rejection)
  - Kiểm tra `POST /api/v1/public/lookup` (`PUB-04`) không rò rỉ bất kỳ thông tin tài chính/ngoại lệ nào

### Implementation cho User Story 3

- [X] T022 [US3] Hoàn thiện `get_coordination_info(order_code, actor_role) -> ReceivableCoordinationItem` trong `src/services/receivable_service.py`: kiểm tra phạm vi dịch vụ chặt chẽ (`DSP` ∈ `{FREIGHT, RENTAL}`, `WHS` ∈ `{WAREHOUSE}`, ngoài phạm vi → `PermissionDeniedError`), chỉ trả về thông tin phối hợp tối giản (không bao gồm số tiền hay dòng giá)

- [X] T023 [US3] Bổ sung `GET /api/v1/finance/receivables/{order_code}/coordination` vào `src/api/v1/finance_receivables.py`, `GET /finance/coordination/{order_code}` vào `src/web/finance_receivables.py`, và tạo template `src/templates/finance/receivables/coordination.html` (hiển thị trạng thái thanh toán, hạn thanh toán, cờ quá hạn, số phụ phí chờ duyệt cần lưu ý trước khi kết thúc dịch vụ; `rounded-0`, Bootstrap Icons)

- [X] T024 [US3] Kiểm tra chéo `src/services/progress_lookup_service.py` (`PUB-04`) và bổ sung liên kết từ `/sales/orders/{order_code}` (chỉ cho `SAL`/`MGR`) tới `/finance/receivables/{order_code}` nếu hữu ích, không làm thay đổi quyền `PUB-04`

**Checkpoint**: Toàn bộ unit, contract, integration tests PAY-01 đều GREEN.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Rà soát chất lượng mã nguồn, logging, giao diện Constitution VI, hồi quy toàn hệ thống và cập nhật graphify.

- [X] T025 [P] Kiểm tra không có lệnh `print()` trong toàn bộ file PAY-01 mới/sửa; xác nhận `logger = get_logger(...)` được dùng đúng chuẩn và không log dữ liệu nhạy cảm
- [X] T026 [P] Kiểm tra tuân thủ Constitution VI trên `list.html`, `detail.html`, `coordination.html`: `rounded-0`, Bootstrap Icons (không emoji), màu tokens chuẩn (`#1a2129`, `#1c69d4`, `#22c55e`, `#f59e0b`, `#dc2626`), empty states `bi-inbox`, GSAP entrance
- [X] T027 Chạy toàn bộ regression suite `python -m pytest --tb=short -q` bảo đảm `100%` pass không hồi quy
- [X] T028 Chạy `graphify update .` tại `d:\PPA.MP08_GROUP3` để cập nhật knowledge graph

---

## Dependencies & Execution Order

### Phase Dependencies
- **Phase 1 (Setup)**: Bắt đầu ngay (T001 → T002; T003 ∥ T004; T005).
- **Phase 2 (Foundational)**: Phụ thuộc Phase 1 — **BLOCKS** US1..US3.
- **Phase 3 (US1 P1 🎯 MVP)**: Phụ thuộc Phase 2; sau khi xong có thể demo/kiểm thử độc lập xác định khoản phải thu chuẩn.
- **Phase 4 (US2 P2)**: Phụ thuộc Phase 2 và tích hợp trên service/detail từ US1.
- **Phase 5 (US3 P3)**: Phụ thuộc Phase 2 và hoàn chỉnh ma trận RBAC / coordination / `PUB-04`.
- **Phase 6 (Polish)**: Phụ thuộc Phase 3–5.

### Parallel Opportunities
- Phase 1: `T003` ∥ `T004` (hoặc tuần tự cùng file `payment_receivable.py`).
- Phase 3: `T008` ∥ `T009`, `T013` ∥ `T014`.
- Phase 4: `T015` ∥ `T016`.
- Phase 5: `T020` ∥ `T021`.
- Phase 6: `T025` ∥ `T026`.

---

## Implementation Strategy

1. **MVP First**: Hoàn tất Phase 1 + Phase 2 + Phase 3 (`T001`–`T014`) → xác minh ví dụ đối chiếu `2.000.000 + 200.000 = 2.200.000` và quy tắc `BR-06`.
2. **Hardening**: Hoàn tất Phase 4 (`T015`–`T019`) → bảo vệ bất biến nguồn giá, đơn `CANCELLED` & hồ sơ nghĩa vụ ngoại lệ.
3. **RBAC & Isolation**: Hoàn tất Phase 5 (`T020`–`T024`) → khóa chặt phân quyền `FIN`/`SAL`/`MGR`/`DSP`/`WHS`/`ADM` và `PUB-04`.
4. **Verification**: Hoàn tất Phase 6 (`T025`–`T028`) → full `pytest` + `graphify update .`.

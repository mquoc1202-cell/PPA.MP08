# Research: PAY-01 — Xác định khoản phải thu (Payment Receivable Determination)

**Feature Branch**: `033-payment-receivable-determination`  
**Researched**: 2026-11-29  
**Researcher**: speckit-plan agent

---

## 1. Hiện trạng codebase liên quan PAY-01

### 1.1 `ServiceOrder` & Tính toán tài chính hiện có (`src/models/service_order.py`, `src/services/service_order_service.py`)

**Kết quả kiểm tra**:
- `ServiceOrder` đã lưu sẵn:
  - `locked_quote_code`, `locked_quote_version`, `locked_amount_vnd` (int VND, CHECK > 0)
  - `ServiceOrderLine` (ảnh chụp bất biến các dòng phí của báo giá được chấp thuận)
  - `collected_amount_vnd` (int, default 0)
  - `payment_due_date` (Date, indexed)
  - Quan hệ `surcharges` -> `ServiceOrderSurcharge` (`APPROVED`, `PENDING`, `REJECTED`), `quotes` -> `Quote` qua `service_request_id`.
- `ServiceOrderService._compute_financial_summary(order, live_status)` và `_derive_live_tracking(order)` đã tính đúng quy tắc `BR-13` & `SRS 4.3`:
  - `CANCELLED` → `total_receivable_vnd = 0`, `remaining_amount_vnd = 0`, `payment_status = "NOT_APPLICABLE"`, `is_payment_overdue = False`, bảo toàn `locked_amount_vnd`.
  - Active (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`) → `total_receivable = locked_amount_vnd + sum(APPROVED surcharges)`, `remaining = max(0, total_receivable - collected)`, `UNPAID` / `PARTIALLY_PAID` / `PAID`.

**Khoảng trống cần giải quyết cho PAY-01**:
1. `sales_orders.py` (`API + Web`) hiện chỉ cho phép `SAL` và `MGR` truy cập — `FIN` chưa có không gian tra cứu danh sách & chi tiết khoản phải thu, chưa có liên kết trong `base.html` ngoài `Phụ Phí`.
2. Chưa có bảng/mô-đun lưu và phê duyệt **hồ sơ nghĩa vụ tài chính ngoại lệ** cho đơn `CANCELLED` (`FR-008`, `BR-17`, `NFR-12`).
3. Chưa có API/SSR chuyên biệt tách bạch rõ:
   - Danh sách cần thu mặc định **loại bỏ đơn `CANCELLED`** (`include_cancelled=False` default), hỗ trợ lọc theo trạng thái thanh toán/loại dịch vụ/tìm kiếm, kèm tổng hợp số liệu tài chính (`summary totals`).
   - Chi tiết cấu phần khoản phải thu bao gồm cả **tham chiếu báo giá nháp/không hiệu lực** trên cùng `ServiceRequest` và **phụ phí `PENDING`/`REJECTED`** được gắn nhãn rõ ràng "Chưa tính vào tổng phải thu".
   - Endpoint **thông tin phối hợp tối giản** theo phạm vi dịch vụ cho `DSP` (`FREIGHT`/`RENTAL`) và `WHS` (`WAREHOUSE`) (`FR-009`) mà không để lộ dữ liệu chi tiết giá chốt/số dư/ngoại lệ tài chính hay đơn ngoài quyền (`NEG-21`).

---

### 1.2 Bảo vệ nguồn giá báo giá & phụ phí (`FR-005`)

**Kết quả kiểm tra**:
- Quote endpoints (`src/api/v1/sales_quotes.py`): chỉ cho phép `SAL` chỉnh sửa/phát hành và `SAL`/`MGR` theo quy trình quy định; `FIN` hoàn toàn bị từ chối (`403`).
- Surcharge endpoints (`src/api/v1/sales_surcharges.py`): `FIN` không nằm trong `_ALLOWED_PROPOSE_BY_ROLE` (không thể tạo phụ phí mới) và không thể duyệt (`MGR` only -> `403`).
- Tại tầng `ReceivableService` mới: cũng không mở bất kỳ API chỉnh sửa `locked_amount_vnd`, `ServiceOrderLine`, hay `ServiceOrderSurcharge`, và đặt explicit guard cho mọi thao tác ngoài luồng.

> **Decision**: Tái sử dụng `ServiceOrderService._derive_live_tracking()` và `_compute_financial_summary()` để tránh trùng lặp công thức tính tiền (`DRY`).  
> **Rationale**: Giữ một nguồn chân lý duy nhất cho logic `BR-13` và trạng thái sống (`live_status`) giữa `SAL-07` và `PAY-01`.  
> **Alternatives considered**: Viết lại hàm tính tiền mới trong `ReceivableService` — bị loại vì dễ lệch logic khi `PAY-02/03` mở rộng.

---

### 1.3 Thiết kế mô hình `CancellationFinancialException` (Hồ sơ nghĩa vụ tài chính ngoại lệ sau hủy)

**Yêu cầu từ `spec.md` FR-008 & SRS `BR-17` / `NFR-05` / `NFR-12`**:
- Áp dụng CHỈ cho đơn `CANCELLED` (hoặc `live_status == CANCELLED`).
- Chỉ `FIN` mới được tạo và phê duyệt (`approved_by_user_id`, `approved_by_username`, `approved_at`).
- Cần:
  - `exception_code`: `EXC-YYYYMMDD-XXXXXX` duy nhất
  - `service_order_id`: FK `service_orders.id` (ON DELETE RESTRICT)
  - `amount_vnd`: Integer `CHECK > 0` (`BR-03`)
  - `reason`: String(1000) NOT NULL (sanitized chống XSS `NFR-12`)
  - `reference_note`: String(500) NULLABLE (số biên bản thỏa thuận/hồ sơ đối chiếu ngoài hệ thống, sanitized)
  - `status`: `'APPROVED'` (mặc định được Tài chính phê duyệt khi ghi nhận theo spec: "theo hồ sơ được Tài chính phê duyệt"; giữ enum cho khả năng mở rộng an toàn nếu cần sau này)
  - `idempotency_key`: String(80) NULLABLE, unique-scoped per order hoặc indexed (`NFR-05`)
  - Nhật ký kiểm toán bất biến: ghi `ServiceOrderAuditLog` với action `FINANCE_EXCEPTION_APPROVED` (`BR-17`).

> **Decision**: Tạo model `CancellationFinancialException` trong `src/models/payment_exception.py` (kế thừa pattern của `src/models/rental_completion_exception.py` và `src/models/order_surcharge.py`), đồng thời mở rộng `ServiceOrderAuditAction` thêm `FINANCE_EXCEPTION_APPROVED`.  
> **Rationale**: Bảo đảm tách biệt hoàn toàn khoản ngoại lệ sau hủy khỏi `ServiceOrder.locked_amount_vnd` và công nợ chuẩn (`BR-13`), đồng thời có dấu vết `BR-17` trên cả hồ sơ ngoại lệ lẫn timeline đơn.  
> **Alternatives considered**: Lưu vào `ServiceOrderSurcharge` — bị loại hoàn toàn vì sẽ cộng nhầm vào quy trình phụ phí chuẩn của `MGR` và vi phạm nguyên tắc đơn `CANCELLED` có phải thu chuẩn bằng `0`.

---

### 1.4 Cô lập `PUB-04` (`BR-18`) & Thông tin phối hợp `DSP`/`WHS` (`FR-009`, `FR-010`)

**Kết quả kiểm tra**:
- `src/services/progress_lookup_service.py` đã dùng strict allowlist `PublicProgressView`, KHÔNG chứa `locked_amount_vnd`, `surcharges`, `total_receivable_vnd`, `collected_amount_vnd`, `remaining_amount_vnd`, `payment_status`, `payment_due_date` hay `exception_obligations`.
- Cần thêm bộ kiểm thử xác nhận `PUB-04` không rò rỉ dữ liệu tài chính kể cả khi có phụ phí `APPROVED`, trạng thái thanh toán `PARTIALLY_PAID` hay hồ sơ ngoại lệ `CancellationFinancialException`.
- Đối với `DSP` và `WHS`: tạo riêng projection schema `ReceivableCoordinationItem` + endpoint `/api/v1/finance/receivables/{order_code}/coordination` và route SSR `/finance/coordination/{order_code}` chỉ trả về: `order_code`, `service_type`, `order_status`, `payment_status`, `payment_due_date_display`, `is_payment_overdue`, `has_pending_surcharges`, `pending_surcharge_count`, `coordination_guidance` — kiểm tra phạm vi dịch vụ (`DSP` -> `FREIGHT`/`RENTAL`, `WHS` -> `WAREHOUSE`, sai loại -> `403`).

---

### 1.5 Kiểm tra điều hướng giao diện (`src/templates/base.html`) & SQLite Auto-Migration (`src/main.py`)

- `src/templates/base.html`: Thêm mục điều hướng `Khoản Phải Thu` (`/finance/receivables`) cho vai trò `['FIN', 'SAL', 'MGR']` (`active_tab == 'finance_receivables'`).
- `src/main.py`: Tạo bảng mới `cancellation_financial_exceptions` tự động qua `Base.metadata.create_all(bind=engine)` và bổ sung migration mở rộng CheckConstraint `ck_service_order_audit_action_valid` thêm `'FINANCE_EXCEPTION_APPROVED'` cho DB SQLite có sẵn.

---

## 2. Quyết định kỹ thuật tổng hợp

| Chủ đề | Quyết định | Lý do |
|---|---|---|
| Nguồn tính toán phải thu chuẩn | Tái sử dụng `ServiceOrderService._compute_financial_summary()` & `_derive_live_tracking()` | DRY, đảm bảo khớp 100% `SAL-07` và `BR-13` |
| Báo giá không hiệu lực & phụ phí không duyệt | Đọc qua `ReceivableRepository` để hiển thị vùng tham khảo, không cộng tổng | Minh bạch đối chiếu (`FR-002`, `FR-004`) |
| Nghĩa vụ tài chính ngoại lệ sau hủy | Bảng riêng `cancellation_financial_exceptions` + `ServiceOrderAuditAction.FINANCE_EXCEPTION_APPROVED` | Tách biệt khỏi phải thu chuẩn của đơn `CANCELLED` (`FR-008`) |
| Danh sách cần thu mặc định | `include_cancelled=False` loại đơn `CANCELLED`; có chế độ xem lịch sử đơn hủy (`status=CANCELLED` / `include_cancelled=true`) | Khớp `PAY-01` & `BR-13` |
| Phân quyền `DSP` / `WHS` | Endpoint & view phối hợp riêng (`ReceivableCoordinationItem`), khóa chặt loại dịch vụ và ẩn toàn bộ chi tiết số tiền/giá | Tuân thủ `NFR-01` & `06_Payment_Tracking.pdf` |
| Giao diện | Jinja2 + Bootstrap 5 + `rounded-0` + Bootstrap Icons + GSAP `power2.out` | Tuân thủ Constitution Principle VI |

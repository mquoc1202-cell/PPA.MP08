# API & SSR Contracts: PAY-04 — Tra cứu công nợ và lịch sử

**Feature Branch**: `036-payment-debt-history-lookup`  
**API Prefix**: `/api/v1/finance`  
**Auth**: Session cookie (HTTP-Only), kiểm tra quyền server-side trước khi truy vấn DB (`NFR-01`)

---

## 1. Mở rộng tra cứu danh sách công nợ

### 1.1 `GET /api/v1/finance/receivables` (`src/api/v1/finance_receivables.py`)

**Phân quyền**: `FIN`, `SAL`, `MGR` (`DSP`, `WHS`, `ADM` → `403`; ẩn danh → `401`).

**Query Parameters mở rộng**:
- `customer_id: Optional[int]` — lọc theo ID khách hàng của đơn.
- `service_type: Optional[str]` — `FREIGHT` / `RENTAL` / `WAREHOUSE`.
- `payment_status: Optional[str]` — `UNPAID` / `PARTIALLY_PAID` / `PAID` / `NOT_APPLICABLE`.
- `order_status: Optional[str]` — `CONFIRMED` / `IN_PROGRESS` / `COMPLETED` / `CANCELLED`.
- `due_date_from: Optional[date]` & `due_date_to: Optional[date]` — lọc khoảng ngày đến hạn (nếu `due_date_from > due_date_to` → `400`).
- `overdue_only: Optional[bool]` — `true`: chỉ đơn đang quá hạn; `false`: chỉ đơn chưa quá hạn (gồm đúng hạn, `PAID`, `CANCELLED`).
- `include_cancelled: bool = False`
- `search: Optional[str]`
- `page: int = 1`, `page_size: int = 15`

**Response 200**: `ApiResponse[List[ReceivableSummaryItem]]` với `meta.summary_totals` (`ReceivableAggregateTotals` gồm `overdue_count`, `overdue_remaining_vnd`, `snapshot_at_display`) tính trên toàn tập kết quả lọc.

---

### 1.2 `PATCH /api/v1/finance/receivables/{order_code}/due-date`

**Mô tả**: `SAL` hoặc `FIN` cập nhật ngày đến hạn (`payment_due_date`) của đơn dịch vụ chưa hủy (`!= CANCELLED`) kèm lý do và kiểm soát phiên bản (`version`), ghi audit `PAYMENT_DUE_DATE_UPDATED` & `PaymentDueDateAuditLog` (bảo toàn dấu vết `was_overdue_before`).

**Phân quyền**: CHỈ `SAL`, `FIN` (`MGR`, `DSP`, `WHS`, `ADM` → `403` trước khi chạm dữ liệu đơn; ẩn danh → `401`).

**Request JSON (`UpdatePaymentDueDateRequest`)**:
- `payment_due_date` (`YYYY-MM-DD`, bắt buộc)
- `reason` (`3..500` ký tự, bắt buộc, `NFR-12`)
- `version` (nguyên dương `>= 1`, bắt buộc)
- `idempotency_key` (tùy chọn `<= 80` ký tự)

**Status Codes**:
- `200 OK`: Cập nhật thành công hoặc idempotent replay (`meta.idempotent_replay`).
- `400 Bad Request`: Đơn đã `CANCELLED`, lý do vi phạm độ dài / `NFR-12`, hoặc ngày sai định dạng.
- `409 Conflict`: Sai `version` (dữ liệu đã thay đổi đồng thời `NFR-05`).
- `403 Forbidden`: Không thuộc `SAL`/`FIN`.
- `404 Not Found`: Không tìm thấy đơn.

---

## 2. SSR Web Routes (`src/web/finance_receivables.py`)

| Route | Method | Phân quyền | Hành vi |
|---|---|---|---|
| `/finance/receivables` | `GET` | `FIN`, `SAL`, `MGR` | Mở rộng bộ lọc với khách hàng (`customer_id`), khoảng ngày đến hạn (`due_date_from`, `due_date_to`), trạng thái quá hạn (`overdue_status`: `OVERDUE`/`NOT_OVERDUE`); phân trang giữ nguyên đủ tham số lọc; hiển thị snapshot `snapshot_at_display`, `overdue_count`, `overdue_remaining_vnd`. |
| `/finance/receivables/{order_code}` | `GET` | `FIN`, `SAL`, `MGR` | Hiển thị thêm bảng **Lịch Sử Thay Đổi Ngày Đến Hạn** (`was_overdue_before` badge) và biểu mẫu cập nhật ngày đến hạn cho `SAL` / `FIN` khi `detail.can_update_due_date`. |
| `/finance/receivables/{order_code}/due-date` | `POST` | `SAL`, `FIN` | Submit form đổi ngày đến hạn; thành công → `303` redirect `?due_date_updated=1`; lỗi `400`/`409` → re-render `detail.html` giữ nguyên `due_date_form_data` (`payment_due_date`, `reason`, `idempotency_key`). |

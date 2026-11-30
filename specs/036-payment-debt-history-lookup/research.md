# Research: PAY-04 — Tra cứu công nợ và lịch sử

**Feature Branch**: `036-payment-debt-history-lookup`  
**Researched**: 2026-11-29  
**Researcher**: speckit-plan agent

---

## 1. Phân tích nền tảng hiện có (PAY-01, PAY-02, PAY-03)

### 1.1 Quy tắc quá hạn (`NEG-20`, SRS §4.3)
- `ServiceOrderService._compute_financial_summary()` đã cài đặt sẵn:
  `today_hcm = self.quote_service._now_hcm().date()`
  `is_overdue = bool(today_hcm > order.payment_due_date and remaining > 0)` (và luôn `False` khi đơn `CANCELLED`).
- Nhờ vậy, đúng ngày đến hạn (`today_hcm == order.payment_due_date`) vẫn trả `False`, đơn `PAID` (`remaining == 0`) trả `False`, đơn `CANCELLED` trả `False`.

### 1.2 Bộ lọc và tổng hợp công nợ trên toàn tập kết quả (`POL-ADM-002`, `ADM-05`)
- Hiện `ReceivableService.list_receivables()` và `ReceivableRepository.list_receivable_orders()` mới hỗ trợ lọc `service_type`, `payment_status`, `order_status`, `include_cancelled`, `search`.
- Cần bổ sung cho PAY-04:
  - Lọc theo `customer_id` (lọc chính xác theo khách hàng của đơn), `due_date_from`, `due_date_to` (chặn `due_date_from > due_date_to` bằng HTTP 400), và `overdue_only` / `overdue_status` (`OVERDUE` / `NOT_OVERDUE`).
  - Tổng hợp trên **tất cả bản ghi khớp bộ lọc trước khi cắt trang** (`filtered` list), gồm `overdue_count`, `overdue_remaining_vnd`, và `snapshot_at_display` (giờ `Asia/Ho_Chi_Minh`).
  - Mỗi đơn được xử lý đúng 1 vòng lặp theo `ServiceOrder.id` — đảm bảo không bao giờ đếm đôi dù đơn có nhiều `ServiceOrderLine` hay nhiều `PaymentTransaction` (`COLLECTION`/`REVERSAL`), và chỉ tính trên các đơn `is_receivable_active == True` (`!= CANCELLED`).

### 1.3 Cập nhật ngày đến hạn & bảo toàn lịch sử quá hạn trước đó (`BR-17`, `NFR-05`)
- Theo `docs/06_Payment_Tracking.pdf`: **Chỉ `SAL` hoặc `FIN`** được cập nhật ngày đến hạn khi đơn chưa `CANCELLED`, kèm lý do bắt buộc và audit (`MGR` chỉ xem, không sửa).
- **Quyết định lưu trữ lịch sử hạn**:
  - **Decision**: Tạo bảng bất biến `payment_due_date_logs` (`PaymentDueDateAuditLog`) lưu `previous_due_date`, `new_due_date`, `was_overdue_before` (`Boolean`), `remaining_amount_snapshot_vnd`, `reason`, `updated_by_*`, `created_at`, `idempotency_key`; đồng thời ghi `ServiceOrderAuditLog` với `action = PAYMENT_DUE_DATE_UPDATED`.
  - **Rationale**: Lưu cột cấu trúc `was_overdue_before` + `previous_due_date` giúp hiển thị rõ ràng dấu vết quá hạn trước khi gia hạn ngay cả khi ngày mới đã lùi ra tương lai, đồng thời giữ đồng bộ toàn bộ audit đơn hàng.
  - **Alternatives considered**: Chỉ ghi text vào `ServiceOrderAuditLog` — bị loại vì khó truy vấn/hiển thị cấu trúc ngày cũ/mới và cờ từng quá hạn.

### 1.4 Không sửa lịch vận hành & Cô lập `PUB-04`
- Câu `UPDATE ServiceOrder SET payment_due_date = :new_due_date, version = version + 1 WHERE id = :id AND version = :expected_version AND status != 'CANCELLED'` tuyệt đối không chạm `Trip`, `RentalRecord` hay `WarehouseLot`.
- `ProgressLookupService` (`PUB-04`) không truy vấn `PaymentTransaction`, `PaymentDueDateAuditLog` hay các trường công nợ (`BR-18`).

# Research: PAY-03 — Đảo khoản thu nhập sai (Payment Collection Reversal)

**Feature Branch**: `035-payment-collection-reversal`  
**Researched**: 2026-11-29  
**Researcher**: speckit-plan agent

---

## 1. Phân tích tích hợp với PAY-01, PAY-02 & SAL-09

### 1.1 Sổ cái `payment_transactions` hiện có (`PAY-02`)
- Bảng `payment_transactions` tại `src/models/payment_transaction.py` đã khai báo sẵn `PaymentTransactionType.COLLECTION` / `PaymentTransactionType.REVERSAL` và `PaymentTransactionStatus.POSTED` / `PaymentTransactionStatus.REVERSED`.
- Tuy nhiên bản PAY-02 chưa có các cột liên kết hai chiều giữa bản ghi đảo (`REVERSAL`) và bản ghi gốc bị đảo (`COLLECTION`), cũng chưa có trường lưu lý do đính chính trên bản ghi đảo.

> **Decision**: Bổ sung 4 cột vào `PaymentTransaction`: `reversed_transaction_id` (`FK -> payment_transactions.id`, `UNIQUE`, `INDEX`, nullable), `reversed_transaction_code`, `reversed_by_transaction_code`, và `reversal_reason` (`String(500)`).  
> **Rationale**: Ràng buộc `UNIQUE` trên `reversed_transaction_id` cung cấp bảo vệ cấp cơ sở dữ liệu khiến một giao dịch gốc tuyệt đối không bao giờ có quá 1 bản ghi đảo `REVERSAL`, ngay cả dưới tác động race-condition đa tiến trình.  
> **Alternatives considered**: Tạo bảng riêng `payment_reversals` — bị loại vì `PAY-03` và `PAY-04` yêu cầu xem liền mạch chuỗi thu/đảo trên cùng một sổ cái giao dịch thống nhất.

### 1.2 Tham chiếu chuyển khoản (`BANK_TRANSFER`) sau khi đảo
- Ở PAY-02, ràng buộc chống trùng tham chiếu chuyển khoản trên cùng đơn (`find_existing_bank_transfer_reference`) kiểm tra các giao dịch `POSTED`.
- Khi một giao dịch thu chuyển khoản bị đảo, bản gốc chuyển trạng thái sang `REVERSED`, đồng thời bản ghi đảo (`REVERSAL`) kế thừa `payment_method` và `reference_code` để đối chiếu nhưng giữ `normalized_reference_key = None` (và truy vấn chống trùng chỉ lọc `transaction_type == 'COLLECTION' AND status == 'POSTED'`).
- Nhờ vậy, sau khi đảo khoản thu chuyển khoản nhập sai số tiền, Tài chính vẫn có thể ghi lại giao dịch đúng với chính số chứng từ chuyển khoản thật đó qua PAY-02.

### 1.3 Cơ chế CAS hai tầng chống đảo đúp & trừ âm (`NEG-18`, `NFR-05`)
- Kết hợp 3 lớp bảo vệ trong `PaymentService.reverse_collection()`:
  1. `_PAYMENT_LOCK` + `db.expire_all()`.
  2. CAS 1 đánh dấu bản gốc `POSTED -> REVERSED` kèm điều kiện `WHERE id = orig_id AND status = 'POSTED' AND transaction_type = 'COLLECTION' AND reversed_by_transaction_code IS NULL`.
  3. CAS 2 giảm `ServiceOrder.collected_amount_vnd = collected_amount_vnd - orig.amount_vnd` kèm `WHERE id = order_id AND version = expected_version AND collected_amount_vnd = expected_collected AND collected_amount_vnd >= orig.amount_vnd` — tuyệt đối không đụng `ServiceOrder.status` hay `ServiceOrder.operational_status` (`BR-06`).
- Nếu có bất kỳ xung đột CAS nào, transaction rollback toàn bộ và trả `ConflictError` (HTTP `409`).

### 1.4 Đồng bộ điều kiện hủy đơn (`BR-15` / `SAL-09`) và `BR-06`
- `OrderCancellationService.evaluate_cancellation_eligibility()` kiểm tra `int(order.collected_amount_vnd or 0) > 0`. Vì PAY-03 trừ ròng `collected_amount_vnd` nguyên tử, khi đảo hết khoản thu về `0 VND`, đơn chưa thực hiện tự động thỏa điều kiện không còn khoản thu hiệu lực theo `BR-15`.
- `ServiceOrderService._compute_financial_summary()` tự động tính lại `remaining_amount_vnd` và `payment_status` (`UNPAID` nếu `collected == 0`, `PARTIALLY_PAID` nếu `0 < collected < total`) mà không sửa đổi trạng thái đơn `COMPLETED` (`BR-06`).

### 1.5 Idempotency & NFR-01 RBAC
- Kiểm tra `idempotency_key` của thao tác đảo (`get_reversal_by_idempotency_key(reversed_transaction_id=orig.id, idempotency_key=...)`) chạy TRƯỚC bước kiểm tra `orig.status == REVERSED`, đảm bảo gửi lặp yêu cầu đảo do nghẽn mạng trả lại đúng bản ghi đảo `REV-...` đã tạo (HTTP `200 OK`) với `idempotent_replay=True`.
- Kiểm tra quyền `_assert_fin_write_access(actor_role)` chạy ĐẦU TIÊN trước mọi truy vấn DB, ngăn hoàn toàn việc rò rỉ dữ liệu đơn hay giao dịch qua lỗi `403`.

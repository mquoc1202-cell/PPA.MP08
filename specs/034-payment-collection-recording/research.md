# Research: PAY-02 — Ghi nhận thu tiền (Payment Collection Recording)

**Feature Branch**: `034-payment-collection-recording`  
**Researched**: 2026-11-29  
**Researcher**: speckit-plan agent

---

## 1. Phân tích tích hợp với PAY-01 & Surcharge/Quote infrastructure

### 1.1 Liên kết với `ServiceOrder` & `ReceivableService` (`PAY-01`)
- `ServiceOrder.collected_amount_vnd` (Integer, default 0) và `ServiceOrder.version` đã tồn tại.
- `ServiceOrderService._compute_financial_summary()` tính sẵn `remaining_amount_vnd`, `payment_status` (`UNPAID`/`PARTIALLY_PAID`/`PAID`/`NOT_APPLICABLE`) dựa trên `collected_amount_vnd` mà không cần sửa công thức khi PAY-02 cập nhật `collected_amount_vnd` nguyên tử!
- `ReceivableDetail` (`src/schemas/payment_receivable.py`) và template `src/templates/finance/receivables/detail.html` vừa được xây ở PAY-01 — gắn trực tiếp phần lịch sử giao dịch thu tiền (`POSTED`) và biểu mẫu ghi nhận thu tiền (`FIN` only) ngay tại `/finance/receivables/{order_code}` mang lại luồng làm việc liền mạch cho `FIN`.

### 1.2 Kiểm chứng bằng chứng chứng từ (`NFR-07`)
- `QuoteService._validate_evidence_payload(filename, raw_bytes)` đã kiểm tra chặt magic bytes (`%PDF-`, `\xff\xd8\xff`, `\x89PNG\r\n\x1a\n`), extension `.pdf`/`.jpg`/`.jpeg`/`.png`, và giới hạn `<= 5 MB`.
- `SurchargeService` cho phép tải file với header `X-Content-Type-Options: nosniff` + `Content-Disposition`.

> **Decision**: Tái sử dụng `QuoteService._validate_evidence_payload()` cho tệp bằng chứng tùy chọn của phiếu thu và lưu thư mục riêng `settings.PAYMENT_EVIDENCE_UPLOAD_DIR` (`PAYMENT_EVIDENCE_UPLOAD_DIR`).  
> **Rationale**: Không nhân đôi logic kiểm tra chữ ký tệp (anti-masquerade NFR-07).  
> **Alternatives considered**: Viết validator tệp mới — bị loại để giữ DRY.

### 1.3 Thiết kế bảng `payment_transactions` (Sẵn sàng cho PAY-02 & PAY-03)
- Bảng `payment_transactions` cần lưu bản ghi bất biến (`POSTED` / `REVERSED`), phân biệt `transaction_type` (`COLLECTION` ở PAY-02; dự phòng `REVERSAL` ở PAY-03), lưu `actual_paid_at`, `payment_method` (`CASH` / `BANK_TRANSFER`), `reference_code`, `normalized_reference_key`, `notes`, các cột metadata file bằng chứng, `recorded_by_*`, `recorded_at`, và `idempotency_key`.
- Chống trùng tham chiếu chuyển khoản (`BANK_TRANSFER`) trên **cùng một đơn**: chuẩn hóa `reference_code.strip().upper()` thành `normalized_reference_key` và kiểm tra trước khi tạo giao dịch mới trên cùng `service_order_id` (lưu ý chỉ kiểm tra trùng đối với `payment_method == 'BANK_TRANSFER'`, nếu đã tồn tại bản ghi `POSTED` cùng đơn thì từ chối và chỉ rõ `existing.transaction_code`).

### 1.4 Kiểm soát đồng thời & thu không vượt số dư (`NFR-05`, `NEG-17`)
- Kết hợp 2 lớp bảo vệ:
  1. `_PAYMENT_LOCK = threading.Lock()` + `self.db.expire_all()` đọc lại số liệu mới nhất trong phiên.
  2. Câu lệnh CAS `UPDATE service_orders SET collected_amount_vnd = collected_amount_vnd + amount_vnd, version = version + 1 WHERE id = order_id AND version = expected_version AND collected_amount_vnd = expected_collected AND status != 'CANCELLED'` ngay trong transaction.
- Nếu 2 luồng cùng gửi đồng thời trên cùng đơn: chỉ 1 luồng commit được; luồng thứ 2 đọc thấy số dư mới nhất (nếu vượt số dư còn lại → báo `BusinessRuleViolationError` 400; nếu xung đột CAS → `ConflictError` 409). Tổng `collected_amount_vnd` không bao giờ vượt `total_receivable_vnd`.

### 1.5 Bảo mật thông báo lỗi & Phân quyền (`NFR-01`)
- Kiểm tra vai trò `_assert_fin_write(actor_role)` / `_assert_read_access(actor_role)` PHẢI chạy **TRƯỚC** khi truy vấn đơn hoặc kiểm tra tham chiếu chuyển khoản — bảo đảm người dùng không có quyền (`DSP`, `WHS`, `SAL`, `MGR`, `ADM`) nhận thuần `403 PermissionDeniedError` mà không rò rỉ bất kỳ thông tin đơn, số dư hay mã giao dịch nào.
- Tệp bằng chứng (`GET /api/v1/finance/payments/{code}/evidence`) chỉ mở cho `FIN`, `SAL`, `MGR` (`DSP`/`WHS`/`ADM`/ẩn danh bị chặn).

### 1.6 `ServiceOrderAuditAction`
- Bổ sung `PAYMENT_RECORDED = "PAYMENT_RECORDED"` vào `ServiceOrderAuditAction` + `CheckConstraint ck_service_order_audit_action_valid` + auto-migration trong `src/main.py`.

# Quickstart Validation Guide: PAY-04 — Tra cứu công nợ và lịch sử

**Feature Branch**: `036-payment-debt-history-lookup`  
**Created**: 2026-11-29

---

## Prerequisites

- Đã hoàn tất PAY-01, PAY-02, PAY-03.
- Tạo bảng `payment_due_date_logs` & mở rộng `ck_service_order_audit_action_valid` với `'PAYMENT_DUE_DATE_UPDATED'`.

---

## Validation Commands

```powershell
# Chạy tests chuyên biệt PAY-04
python -m pytest tests/unit/test_payment_debt_lookup_service.py tests/contract/test_payment_debt_lookup_api.py tests/integration/test_payment_debt_lookup_workflow.py -v

# Chạy toàn bộ regression suite
python -m pytest --tb=short -q
```

---

## Validation Scenarios

1. **Cờ quá hạn & Bộ lọc đa chiều (`NEG-20`, `POL-ADM-002`)**:
   - Tạo tập đơn: đơn đến hạn hôm nay `UNPAID` (chưa quá hạn), đơn đến hạn hôm qua `PARTIALLY_PAID` (quá hạn), đơn đến hạn hôm qua đã `PAID` (không quá hạn), đơn `CANCELLED` (không quá hạn), đơn nhiều dòng phí & giao dịch thu/đảo.
   - Kiểm tra lọc theo `customer_id`, `service_type`, `payment_status`, `due_date_from..due_date_to`, `overdue_only`, `search`.
   - Kiểm tra `summary_totals` trên kết quả phân trang (`page_size=2`) khớp tuyệt đối toàn bộ tập lọc (`overdue_count`, `overdue_remaining_vnd`, không đếm đôi, không cộng `REVERSAL` làm tăng thu).
2. **Cập nhật ngày đến hạn & Bảo toàn lịch sử quá hạn (`BR-17`)**:
   - `SAL` và `FIN` đổi ngày đến hạn đơn quá hạn sang tương lai với lý do hợp lệ → `is_payment_overdue` đổi sang `False`, lịch sử `due_date_logs` vẫn lưu rõ `was_overdue_before = True` + ngày cũ + ngày mới + lý do; lịch vận hành (`Trip`/`RentalRecord`/`WarehouseLot`) không thay đổi.
   - Đổi ngày trên đơn `CANCELLED` hoặc sai `version` → từ chối `400` / `409`.
3. **RBAC & Cô lập `PUB-04` (`NFR-01`, `NEG-21`, `BR-18`)**:
   - `MGR` xem được danh sách, tổng hợp và lịch sử hạn thanh toán, bị `403` khi cố sửa ngày đến hạn.
   - `DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` không rò rỉ dữ liệu đơn; `PUB-04` không lộ công nợ hay lịch sử đổi hạn.

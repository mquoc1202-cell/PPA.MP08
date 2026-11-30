# Quickstart Validation Guide: PAY-03 — Đảo khoản thu nhập sai

**Feature Branch**: `035-payment-collection-reversal`  
**Created**: 2026-11-29

---

## Prerequisites

- Đã hoàn tất PAY-01 & PAY-02 (`ServiceOrder`, `PaymentTransaction`, `PaymentService`, `/finance/receivables/{order_code}`).
- Bổ sung 4 cột đảo thu trên `payment_transactions` & giá trị audit `PAYMENT_REVERSED`.

---

## Validation Commands

```powershell
# Chạy tests chuyên biệt PAY-03
python -m pytest tests/unit/test_payment_reversal_service.py tests/contract/test_payment_reversal_api.py tests/integration/test_payment_reversal_workflow.py -v

# Chạy toàn bộ regression suite
python -m pytest --tb=short -q
```

---

## Validation Scenarios

1. **Ví dụ đối chiếu bắt buộc (Đảo 1.000.000 trên tổng 2.200.000)**:
   - Đơn tổng `2.200.000` (giá chốt `2.000.000` + phụ phí `APPROVED` `200.000`), đã thu `1.000.000` (`PAY-...`, `PARTIALLY_PAID`, còn `1.200.000`).
   - `FIN` đảo giao dịch `PAY-...` kèm lý do → tạo bản ghi đảo `REV-...` (`1.000.000`, `REVERSAL`), bản gốc thành `REVERSED` giữ nguyên số tiền & chứng từ, `collected_amount_vnd = 0`, `remaining_amount_vnd = 2.200.000`, `payment_status = UNPAID`.
2. **Độc lập vận hành khi đơn `COMPLETED` (`BR-06`, `NEG-18`)**:
   - Đơn `COMPLETED` đã `PAID` bị `FIN` đảo 1 khoản thu → thanh toán về `UNPAID`/`PARTIALLY_PAID`, nhưng `order_status` và `operational_status` vẫn là `COMPLETED`.
3. **Chống đảo lần 2, đồng thời, một phần & đảo khoản đảo (`NEG-18`, `NFR-05`)**:
   - Gửi lặp cùng `idempotency_key` → `200 OK` replay.
   - Đảo lần 2 với key mới / 2 luồng `ThreadPoolExecutor` đồng thời → chỉ 1 thành công, luồng còn lại bị từ chối (`400`/`409`).
   - Đảo bản ghi `REV-...` hoặc gửi kèm số tiền đảo một phần → `400`.
4. **RBAC, bất biến & cô lập `PUB-04` (`NFR-01`, `BR-14`, `BR-18`) & Hủy đơn (`BR-15`)**:
   - Chỉ `FIN` được đảo; `SAL`/`MGR` chỉ xem lịch sử thu/đảo; `DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` không rò rỉ dữ liệu đơn; `PUB-04` không lộ giao dịch đảo hay lý do; đơn chưa thực hiện sau khi đảo hết thu về `0` đủ điều kiện hủy `BR-15`.

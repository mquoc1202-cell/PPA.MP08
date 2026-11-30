# Quickstart Validation Guide: PAY-02 — Ghi nhận thu tiền

**Feature Branch**: `034-payment-collection-recording`  
**Created**: 2026-11-29

---

## Prerequisites

- Đã hoàn tất PAY-01 (`ServiceOrder`, `ReceivableService`, `/finance/receivables/{order_code}`).
- Khởi tạo bảng `payment_transactions` & mở rộng `ck_service_order_audit_action_valid` với `PAYMENT_RECORDED`.

---

## Validation Commands

```powershell
# Chạy tests chuyên biệt PAY-02
python -m pytest tests/unit/test_payment_collection_service.py tests/contract/test_payment_collection_api.py tests/integration/test_payment_collection_workflow.py -v

# Chạy toàn bộ regression suite
python -m pytest --tb=short -q
```

---

## Validation Scenarios

1. **Ví dụ đối chiếu bắt buộc (2.200.000 thu 2 lần)**:
   - Đơn có `total_receivable_vnd = 2.200.000` (`UNPAID`).
   - `FIN` ghi lần 1: `1.000.000` bằng `CASH` → `201 Created`, `collected=1.000.000`, `remaining=1.200.000`, `payment_status=PARTIALLY_PAID`, trạng thái vận hành không đổi (`BR-06`).
   - `FIN` ghi lần 2: `1.200.000` bằng `BANK_TRANSFER`, `reference_code="VCB-001"` + optional PNG evidence → `201 Created`, `collected=2.200.000`, `remaining=0`, `payment_status=PAID`.
2. **Chống thu vượt, đồng thời & gửi lặp (`NEG-17`, `NFR-05`)**:
   - Thử thu `1.200.001` khi còn `1.200.000` → `400`.
   - Hai thread `FIN` cùng thu `800.000` khi còn `1.200.000` → chỉ 1 thành công, 1 bị từ chối; tổng `collected == 800.000 <= 1.200.000`.
   - Gửi lại cùng `idempotency_key` → `200 OK` (`idempotent_replay=true`), không cộng đôi.
   - Gửi giao dịch `BANK_TRANSFER` khác trên cùng đơn dùng lại `" vcb-001 "` → `400` kèm mã `PAY-...` của giao dịch trước đó.
3. **Đơn không đủ điều kiện (`CANCELLED` / `PAID`) & Bất biến (`BR-14`)**:
   - Đơn `CANCELLED` hoặc `PAID` → `400`.
   - Không có `PUT`/`PATCH`/`DELETE` sửa hoặc xóa bản ghi `POSTED`.
4. **RBAC & Không lộ thông tin lỗi (`NFR-01`, `BR-18`)**:
   - `SAL`/`MGR` đọc được lịch sử giao dịch & tải bằng chứng, bị `403` khi `POST .../payments`.
   - `DSP`/`WHS`/`ADM`/ẩn danh bị `403`/`401` tại mọi endpoint giao dịch & bằng chứng (kể cả khi truyền mã đơn không tồn tại hoặc mã thật — không lộ tên/số dư đơn).
   - `PUB-04` không lộ giao dịch thu tiền.

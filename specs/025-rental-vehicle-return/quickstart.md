# Quickstart Validation Guide: Ghi Nhận Trả Xe (RNT-04)

**Feature**: `025-rental-vehicle-return` | **Prerequisites**: Hồ sơ thuê xe đang ở trạng thái `HANDED_OVER` (đã qua `RNT-03` có `actual_handover_at` và `handover_odometer_km`).

## Kịch bản 1 (US1 — Đối chiếu, ghi nhận trả xe hợp lệ & giải phóng xe)

1. Đăng nhập `DSP` (`dsp_test`) vào `/rentals/{rental_code}` (hồ sơ `HANDED_OVER`).
2. Nhập ODO trả nhỏ hơn ODO giao hoặc thời điểm trả trước bàn giao / sai tệp `NFR-07` -> hệ thống trả `400`, giữ nguyên form và giữ trạng thái `HANDED_OVER`.
3. Nhập `ODO trả >= ODO giao`, `thời điểm trả` hợp lệ trong `[actual_handover_at, hiện tại]`, người trả, thân xe, nhiên liệu, phụ kiện và đính kèm ảnh/PDF hợp lệ (`<= 5 MB`) -> chuyển `RETURNED` (`303 ?returned=1` / API `200`), `/schedule` chuyển booking sang `COMPLETED` với `end_time = actual_return_at`, dữ liệu bàn giao `RNT-03` còn nguyên vẹn, đơn hàng vẫn ở `IN_PROGRESS`.

## Kịch bản 2 (US2 — Cờ quá hạn chưa trả `BR-09`, trả muộn & phụ phí `SAL-08`)

1. Với hồ sơ đang `HANDED_OVER` đã qua `reserved_end_time`, kiểm tra `/rentals` và `/rentals/{rental_code}` -> hiển thị badge `QUÁ HẠN` kèm danh sách lịch tương lai xung đột; giữ/giao xe đó cho hồ sơ khác đều bị chặn `409 Conflict` (`BR-09`).
2. Xác nhận trả muộn sau `reserved_end_time` -> `late_minutes > 0` hiển thị thời gian vượt trên biên bản trả, `ServiceOrder.locked_amount_vnd` và khoản phải thu giữ nguyên (`0` tiền phạt tự động).
3. Từ hồ sơ thuê, tạo đề nghị phụ phí qua `SAL-08` (`/api/v1/sales/orders/{order_code}/surcharges` hoặc SSR) -> tạo phụ phí `PENDING` chờ `MGR` duyệt.

## Kịch bản 3 (US3 — Đặt `MAINTENANCE` theo `TRN-01`, bất biến, idempotency, RBAC & `PUB-04`)

1. Trả xe có chọn `needs_maintenance=true`:
   * Không còn lịch tương lai -> xe tự động chuyển `MAINTENANCE`.
   * Còn lịch tương lai của đơn khác -> hồ sơ vẫn chuyển `RETURNED` giải phóng kỳ thuê vừa trả, hiển thị cảnh báo kèm lịch tương lai xung đột để điều phối xử lý theo `TRN-01`/`RNT-02` trước.
2. Gửi lặp cùng `idempotency_key` -> trả `200` (`idempotent_replay=true`), không nhân đôi tệp; `DSP` thêm ghi chú bổ sung phần trả (`return-notes`); `SAL`/`MGR` chỉ đọc; `PUB-04` chỉ hiển thị mốc công khai `RENTAL_RETURNED` không lộ ODO/hư hỏng/ghi chú (`BR-18`).

## Lệnh chạy kiểm thử

```powershell
pytest tests/unit/test_rental_return_service.py tests/contract/test_rental_return_api.py tests/integration/test_rental_return_workflow.py -v
pytest
```

# Quickstart Validation Guide: Lập Biên Bản Bàn Giao Xe (RNT-03)

**Feature**: `024-rental-vehicle-handover` | **Prerequisites**: Đơn thuê xe ở trạng thái `CONFIRMED` và đã giữ xe qua `RNT-01` (`RentalRecord.status == 'RESERVED'`, `ResourceBooking.status == 'CONFIRMED'`).

## Kịch bản 1 (US1 — Lập & xác nhận biên bản bàn giao chuẩn `TPL-RNT-001` & `NFR-07`)

1. Đăng nhập tài khoản `DSP` (`dsp_test`) và truy cập `/rentals/{rental_code}` (hồ sơ đang `RESERVED` trong khung thời gian hiện tại `[reserved_start_time, reserved_end_time)`).
2. Nhập đầy đủ trên panel **Lập Biên Bản Bàn Giao Xe (RNT-03)**:
   * Thời gian bàn giao thực tế (nằm trong khung đã giữ, không ở tương lai).
   * Người đại diện nhận xe, số kilomet giao (`>= 0`), tình trạng thân xe, nhiên liệu, danh sách phụ kiện.
   * Đính kèm ít nhất 1 tệp ảnh/PDF hợp lệ (`<= 5 MB`, phần mở rộng `.jpg`/`.png`/`.pdf`).
3. Bấm xác nhận -> kiểm chứng:
   * HTTP `303` về `/rentals/{rental_code}?handed_over=1` (API trả `200`).
   * Trạng thái hồ sơ là `HANDED_OVER`, đơn thuê tương ứng là `IN_PROGRESS` (`SAL-09` nút hủy đơn chuẩn không còn khả dụng).
   * Trên `/schedule`, booking của xe chuyển trạng thái `IN_PROGRESS`.
   * Audit log ghi sự kiện `HANDED_OVER` kèm tác nhân `DSP`, người nhận và ODO giao.

## Kịch bản 2 (US2 — Chặn `BR-09`, ngoài khung giữ chỗ, double-submit & giao trùng xe)

1. Thử xác nhận bàn giao khi xe được chọn đang còn booking `IN_PROGRESS` từ một chuyến vận tải/đơn thuê khác (`BR-09`) -> hệ thống từ chối `409 Conflict`, giữ nguyên `RESERVED`.
2. Thử nhập thời điểm bàn giao thực tế nằm ngoài `[reserved_start_time, reserved_end_time)` -> hệ thống từ chối `400 Bad Request` kèm thông báo điều chỉnh khung giờ qua `RNT-02` trước, giữ nguyên form đã nhập và không tạo booking chồng lịch mới.
3. Sau khi bàn giao thành công với `idempotency_key`, thử gửi lại cùng `idempotency_key` -> API trả `200` (`meta.idempotent_replay = true`) và không tạo trùng tệp/biên bản; thử dùng cùng xe bàn giao cho hồ sơ thuê thứ 2 khi chưa trả xe -> hệ thống từ chối `409 Conflict`.

## Kịch bản 3 (US3 — Bất biến, ghi chú bổ sung, RBAC `DSP`/`SAL`/`MGR` & bảo mật `PUB-04`)

1. Trên hồ sơ đã `HANDED_OVER`, `DSP` xem biên bản gốc ở chế độ chỉ đọc (không có nút sửa/xóa) và gửi thêm ghi chú bổ sung qua form **Ghi chú bổ sung** -> ghi chú mới xuất hiện kèm tên tác giả và thời gian, dữ liệu biên bản gốc không đổi.
2. Đăng nhập `sal_test` (`SAL`) và `mgr_test` (`MGR`) vào `/rentals/{rental_code}` -> thấy đầy đủ biên bản & tải được tệp đính kèm nhưng không có form bàn giao hay thêm ghi chú; thử POST vào các route ghi bằng `SAL`/`MGR`/`WHS`/`FIN`/`ADM` đều bị chặn `403`.
3. Tra cứu đơn thuê bằng `POST /api/v1/public/lookup` (`PUB-04`) -> không lộ người nhận/người giao nội bộ, ODO, tình trạng thân xe, nhiên liệu, phụ kiện, ảnh/PDF đính kèm hay ghi chú bổ sung (`BR-18`).

## Lệnh chạy kiểm thử

```powershell
pytest tests/unit/test_rental_handover_service.py tests/contract/test_rental_handover_api.py tests/integration/test_rental_handover_workflow.py -v
pytest
```

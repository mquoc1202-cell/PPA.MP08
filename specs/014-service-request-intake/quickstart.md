# Quickstart Validation Guide: Sales Service Request Intake & Clarification (SAL-02)

**Feature**: `014-service-request-intake` (`SAL-02`)

## Validation Scenarios

1. **Scenario 1 — Hộp yêu cầu thống nhất & Tạo yêu cầu `INTERNAL` (`US1`, `BR-02`, `BR-10`)**:
   - Đăng nhập `sal_test`; mở `/sales/requests` kiểm tra thấy cả yêu cầu `WEBSITE` (đã gửi từ PUB-02) và tạo mới yêu cầu `INTERNAL` (`FREIGHT`, `RENTAL`, `WAREHOUSE`).
   - Xác nhận thiếu trường bắt buộc / sai khoảng thời gian / thiếu đơn vị kho -> `400` bảo toàn form; hợp lệ -> `201` / `303` với `source=INTERNAL`, `status=NEW`.
2. **Scenario 2 — Bảo toàn gốc `WEBSITE`, Làm rõ `TPL-SAL-002` & Chặn `QUOTING` thiếu KH `ACTIVE` (`US2`)**:
   - Trên yêu cầu `WEBSITE` trạng thái `NEW` -> chuyển `CLARIFYING`.
   - Thử chuyển `CLARIFYING -> QUOTING` khi chưa gắn khách hàng -> bị từ chối (`400`).
   - Thử gắn khách hàng `INACTIVE` -> bị từ chối (`400`).
   - Gắn khách hàng `ACTIVE`, ghi bản làm rõ bổ sung cập nhật thông số chi tiết -> xác nhận dữ liệu gốc khách gửi ban đầu hoàn toàn nguyên vẹn, sau đó chuyển `CLARIFYING -> QUOTING` thành công.
3. **Scenario 3 — Máy trạng thái SRS 4.1 & Đóng `CLOSED_LOST` có lý do (`US3`, `BR-16`)**:
   - Từ `NEW` nhảy thẳng `QUOTING` hoặc `CONFIRMED` -> bị từ chối (`400`).
   - Từ `QUOTING` chuyển về `CLARIFYING` -> hợp lệ.
   - Đóng `CLOSED_LOST` thiếu lý do -> `400`; có lý do -> chuyển `CLOSED_LOST` và giữ nguyên hồ sơ (`BR-16`).
   - Yêu cầu `CONFIRMED` cố hạ cấp về `CLARIFYING` / `CLOSED_LOST` -> bị từ chối (`400`).
4. **Scenario 4 — Cấp lại token kèm xác minh thủ công & Phân quyền / Cô lập `BR-18` (`US4`, `NFR-01`, `NFR-03`, `NFR-08`)**:
   - Thiếu `verification_method` -> `400`; đủ `verification_method` + `reason` -> thu hồi token cũ ngay lập tức (thử tra `PUB-04` thất bại `404`), cấp token mới 1 lần (`0` log plaintext token).
   - `mgr_test` đọc được (`200`), bị `403` ở mọi mutation; `dsp_test` / `adm_test` bị `403` cả đọc và ghi; `PUB-04` không lộ làm rõ nội bộ hay lý do đóng (`BR-18`).

## Automated Verification Command

```powershell
pytest tests/unit/test_sales_intake_service.py tests/contract/test_sales_intake_api.py tests/integration/test_sales_intake_workflow.py -v
pytest tests/ -q
```

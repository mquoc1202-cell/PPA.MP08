# Quickstart Validation Guide: Public Progress Lookup (PUB-04)

**Feature**: `011-public-progress-lookup` (`PUB-04`)

## Prerequisites

- Môi trường Python 3.11+ đã cài phụ thuộc (`pip install -r requirements.txt`).
- Đã hoàn tất PUB-01 (`public_contents`), PUB-02 (`service_requests`), PUB-03 (`request_lookup_tokens`), và TRN-01..05 (`trips`, `trip_events`, `trip_issues`).

## Validation Scenarios

1. **Scenario 1 — Tra cứu thành công bằng Mã yêu cầu & Mã đơn dùng chung Token (`US1`, `BR-05`)**:
   - Tạo `ServiceRequest` nguồn `WEBSITE` và liên kết 1-1 với `order_code` + `Trip` có `TripEvent` thực tế (`PICKUP_CONFIRMED`, `DEPARTURE_CONFIRMED`).
   - Gọi `POST /api/v1/public/lookup` và `POST /lookup` lần lượt với `request_code + token` và `order_code + cùng token`.
   - Kỳ vọng: HTTP `200`, hiển thị `request_code`, `order_code`, `public_status`, toàn bộ mốc thực tế theo `Asia/Ho_Chi_Minh`, và `Cache-Control: no-store`. Không tạo vị trí GPS giả.
2. **Scenario 2 — Cập nhật mốc vận hành mới xuất hiện ngay ở lần tra cứu sau (`US1`)**:
   - Nhân viên `DSP` cập nhật thêm sự kiện `DELIVERY_CONFIRMED` hoặc `ISSUE_LOGGED` trên `Trip` liên kết.
   - Gọi tra cứu lại bằng `POST /api/v1/public/lookup`.
   - Kỳ vọng: Mốc mới xuất hiện ngay trong `milestones` ở lần tra cứu tiếp theo.
3. **Scenario 3 — Bảo vệ ranh giới dữ liệu `BR-18` & Làm sạch XSS `NFR-12` (`US2`)**:
   - Đính kèm `client_ip`, `notes`, `email`, `phone_raw`, `Trip.sender_phone`, `TripIssue.description`, `TripIssue.handled_by`, `Truck.plate_number`, `Driver.license_number` trong DB.
   - Kiểm tra cả raw JSON `POST /api/v1/public/lookup` và HTML `POST /lookup`: **0 giá trị nhạy cảm nào** bị rò rỉ trong response body.
   - Gửi `<script>alert(1)</script>` vào trường tra cứu -> bị chặn/làm sạch an toàn, không phản chiếu script thực thi.
4. **Scenario 4 — Phản hồi chung chống dò mã & Chặn tạm 10 lần sai/IP trong 15 phút (`US3`, `NFR-03`)**:
   - Thử sai với: mã không tồn tại, mã đúng + token sai, token đã `REVOKED` bởi `SAL`, và token quá `expires_at`.
   - Kỳ vọng: cả 4 đều trả về **cùng status `404` và cùng thông báo chung** (`"Không tìm thấy hồ sơ khớp với mã và token đã nhập, hoặc thông tin tra cứu không còn hiệu lực."`).
   - Gửi liên tiếp 10 lần thất bại từ cùng IP `X-Forwarded-For` trong 15 phút -> lần thứ 11 trả `429` thông báo chặn tạm chung; đồng thời `GET /`, `GET /services`, `GET /faq`, `GET /contact` từ cùng IP vẫn trả `200`.
5. **Scenario 5 — Giao diện Desktop/Mobile & Bảo mật Log (`US4`, `NFR-06`, `NFR-08`)**:
   - Mở `GET /lookup` không cần đăng nhập; xác nhận token không nằm trên URL sau `POST /lookup`; kiểm tra `caplog` không chứa token bản rõ hay hash token.

## Automated Verification Command

```powershell
pytest tests/unit/test_progress_lookup_service.py tests/contract/test_public_lookup_api.py tests/integration/test_public_progress_lookup.py -v
pytest tests/ -q
```

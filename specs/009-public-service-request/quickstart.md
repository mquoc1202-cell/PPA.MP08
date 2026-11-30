# Quickstart & Validation Guide: 009-public-service-request (PUB-02)

**Feature**: Website Công Khai — Gửi Yêu Cầu Dịch Vụ (`PUB-02`)  
**References**: [spec.md](spec.md) | [data-model.md](data-model.md) | [public-request-contract.yaml](contracts/public-request-contract.yaml)

## 1. Prerequisites

1. Đảm bảo `008-public-website-info` (`PUB-01`) đã có sẵn để điều hướng từ `/services/{slug}` sang `/requests/new?service=...`.
2. Khởi chạy server cục bộ:
   ```powershell
   uvicorn src.main:app --reload --port 8000
   ```
   Bảng `service_requests` và `request_lot_lines` được khởi tạo tự động trong `lifespan`.

## 2. Automated Verification

```powershell
pytest tests/unit/test_service_request_service.py tests/integration/test_public_service_request.py tests/contract/test_public_request_api.py -v
pytest tests/ -v
```

## 3. End-to-End Manual Validation Scenarios

### Scenario 1: Điều hướng từ PUB-01 và gửi yêu cầu hợp lệ cho 3 dịch vụ
1. Mở trang chi tiết dịch vụ `Vận tải nội địa` (`/services/van-tai-noi-dia`), bấm **"Gửi Yêu Cầu Dịch Vụ"**.
2. **Expected**: Mở `/requests/new?service=FREIGHT` với tab/dịch vụ **Vận tải** được chọn sẵn và hiển thị phần giải thích sử dụng dữ liệu liên hệ (`POL-COM-001`).
3. Nhập đầy đủ thông tin chung + điểm lấy/giao, mô tả hàng, khối lượng dương (`1500` kg), thời gian lấy ở tương lai, tích xác nhận sử dụng dữ liệu và gửi.
4. **Expected**: Chuyển sang `/requests/confirmation`, hiển thị mã `REQ-...`, thời điểm `Asia/Ho_Chi_Minh`, tóm tắt nhu cầu và lưu ý chưa phải giữ xe/chốt giá. Kiểm tra DB chỉ tạo 1 `ServiceRequest` trạng thái `NEW` nguồn `WEBSITE`, không tạo `Customer`/`Quote`/`ServiceOrder`/`ResourceBooking`.
5. Lặp lại tương tự với `RENTAL` (kiểm tra `expected_end_time > expected_start_time`) và `WAREHOUSE` (nhập 2 dòng hàng `10 KIỆN` và `3 PALLET`, kiểm tra lưu tách biệt không cộng gộp).

### Scenario 2: Kiểm tra lỗi đầu vào, giữ dữ liệu hợp lệ và cổng xác nhận
1. Thử bỏ trống trường bắt buộc hoặc nhập SĐT sai (`123`), thời gian quá khứ, hoặc chưa tích xác nhận sử dụng dữ liệu rồi bấm gửi.
2. **Expected**: HTTP `400`, hiển thị rõ từng trường lỗi, **giữ nguyên** toàn bộ các trường hợp lệ đã nhập, không tạo bản ghi mới.

### Scenario 3: Chống gửi trùng & Rate limit & Chống XSS (`NFR-12`)
1. Gửi lặp 2 lần cùng `submission_key` qua `POST /api/v1/public/requests` (hoặc double-POST form). **Expected**: Chỉ 1 bản ghi được tạo trong DB và cả 2 lần trả cùng `request_code`.
2. Gửi liên tiếp từ cùng IP tới lượt thứ 6 trong 10 phút với các `submission_key` khác nhau. **Expected**: Lượt thứ 6 bị chặn (`429`) với thông báo thử lại sau, trong khi trang `/` và `/services` vẫn truy cập bình thường.
3. Nhập `<script>alert(1)</script>` vào ghi chú/tên hàng hóa. **Expected**: Kịch bản script không thực thi trên trang xác nhận hay khi hiển thị lại biểu mẫu.

### Scenario 4: Kiểm tra hiển thị desktop & mobile (`NFR-06`)
1. Mở `/requests/new` và `/requests/confirmation` trên DevTools ở `1366×768` và `390×844` (`390 px`).
2. **Expected**: Các trường nhập, bảng dòng hàng kho, nút gửi và thông báo lỗi hiển thị rõ, không tràn ngang toàn trang.

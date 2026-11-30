# Quickstart & Validation Guide: 008-public-website-info (PUB-01)

**Feature**: Website Công Khai — Thông Tin Công Ty và Dịch Vụ (`PUB-01`)  
**References**: [spec.md](spec.md) | [data-model.md](data-model.md) | [public-website-contract.yaml](contracts/public-website-contract.yaml)

## 1. Prerequisites

1. Môi trường Python 3.11+ đã cài đặt các gói trong `requirements.txt`.
2. Khởi chạy server cục bộ để kiểm tra thủ công:
   ```powershell
   uvicorn src.main:app --reload --port 8000
   ```
   Khi khởi động, `seed_initial_data()` tự động tạo bảng `public_contents` và nạp dữ liệu mẫu gồm: Trang chủ, Giới thiệu, 3 dịch vụ (`Vận tải nội địa`, `Thuê xe không kèm tài xế`, `Kho lưu ngắn hạn`), Loại xe/tải trọng tham khảo, Kho, Quy trình, FAQ, Liên hệ (`PUBLISHED`), cùng tối thiểu 1 trang `DRAFT` và 1 trang `HIDDEN`.

## 2. Automated Verification

Chạy toàn bộ bộ kiểm thử tự động bao gồm unit test, integration test của PUB-01 và regression test của hệ thống:

```powershell
pytest tests/unit/test_public_content_service.py tests/integration/test_public_website.py -v
pytest tests/ -v
```

## 3. End-to-End Manual Validation Scenarios

### Scenario 1: Khách vãng lai truy cập Trang chủ & 3 dịch vụ (`GST`)
1. Mở cửa sổ trình duyệt ẩn danh (chưa đăng nhập), truy cập `http://127.0.0.1:8000/`.
2. **Expected**:
   - Hiển thị Trang chủ Website Công Khai (`200 OK`), không bị ép redirect về `/login`.
   - Thấy rõ phần giới thiệu công ty, 3 nhóm dịch vụ chính, nút **"Đăng nhập nội bộ"** (`/login`), và các mục điều hướng (`Giới thiệu`, `Dịch vụ`, `Đội xe & Kho`, `Quy trình`, `FAQ`, `Liên hệ`).
   - Nhấp vào từng dịch vụ tại `/services` và `/services/{slug}`; nếu có giá hiển thị thì thấy rõ nhãn **Giá tham khảo — không phải báo giá cam kết**.

### Scenario 2: Chặn nội dung Nháp / Ẩn (`DRAFT` / `HIDDEN`)
1. Khi chưa đăng nhập, truy cập trực tiếp đường dẫn của bản ghi nháp/ẩn trong dữ liệu seed (ví dụ `/pages/khuyen-mai-nhap` hoặc `/services/khuyen-mai-nhap`).
2. **Expected**: Hệ thống trả về trang `404 Not Found`, tuyệt đối không hiển thị nội dung chưa xuất bản.

### Scenario 3: Chọn kênh liên hệ & điều hướng gửi yêu cầu chọn sẵn dịch vụ
1. Vào trang chi tiết dịch vụ `Vận tải nội địa` (`/services/van-tai-noi-dia`).
2. Nhấp vào số hotline (`tel:`) / email (`mailto:`) để kiểm tra đúng thông tin liên hệ công khai.
3. Nhấp nút **"Gửi yêu cầu dịch vụ"**.
4. **Expected**: Trình duyệt mở `/requests/new?service=FREIGHT`, hiển thị dịch vụ **Vận tải nội địa** được chọn sẵn cùng thông báo luồng gửi trực tuyến chờ PUB-02 và kênh liên hệ trực tiếp.

### Scenario 4: Tách biệt khu vực nội bộ & responsive (`NFR-06`, `BR-18`)
1. Thử mở `http://127.0.0.1:8000/dashboard` khi chưa đăng nhập → **Expected**: Redirect về `/login` (`007` protection vẫn giữ nguyên).
2. Kiểm tra trên DevTools ở 2 kích thước **`1366×768`** (desktop) và **`390×844`** (mobile `390 px`): không tràn ngang toàn trang (`scrollWidth <= clientWidth`), nút điều hướng và CTA không bị che khuất.
3. Mở nguồn HTML của các trang `/`, `/fleet`, `/warehouse` → **Expected**: Không xuất hiện dữ liệu nội bộ (biển số xe vận hành thực tế, tài xế riêng tư, lịch booking, công nợ, ghi chú nội bộ).

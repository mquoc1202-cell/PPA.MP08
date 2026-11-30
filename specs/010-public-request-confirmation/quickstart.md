# Quickstart & Validation Guide: 010-public-request-confirmation (PUB-03)

**Feature**: Website Công Khai — Nhận Mã, Token Tra Cứu và Hướng Dẫn Sau Khi Gửi (`PUB-03`)  
**References**: [spec.md](spec.md) | [data-model.md](data-model.md) | [lookup-token-contract.yaml](contracts/lookup-token-contract.yaml)

## 1. Prerequisites

1. `009-public-service-request` (`PUB-02`) đã hoạt động; bảng `request_lookup_tokens` và `lookup_token_audit_logs` được khởi tạo tự động khi chạy ứng dụng.
2. Khởi chạy server cục bộ:
   ```powershell
   uvicorn src.main:app --reload --port 8000
   ```

## 2. Automated Verification

```powershell
pytest tests/unit/test_lookup_token_service.py tests/integration/test_public_confirmation_token.py tests/contract/test_sales_token_api.py -v
pytest tests/ -q
```

## 3. End-to-End Manual Validation Scenarios

### Scenario 1: Cấp token 128-bit+ ngay trên trang gửi thành công (`PUB-03`, `NFR-03`)
1. Mở `/requests/new`, điền đầy đủ form hợp lệ và bấm **"Gửi Yêu Cầu Dịch Vụ"**.
2. **Expected**:
   - Chuyển sang `/requests/confirmation` (thanh địa chỉ URL **không** chứa token hay mã yêu cầu).
   - Hiển thị đầy đủ: mã yêu cầu (`REQ-...`), thời điểm tiếp nhận (`Asia/Ho_Chi_Minh`), loại dịch vụ, tóm tắt nhu cầu, thông tin liên hệ công ty, và **token tra cứu** kèm nút sao chép + giải thích cần giữ riêng.
   - Thông báo nêu rõ chưa giữ xe / chưa chốt báo giá.
   - Kiểm tra DB `request_lookup_tokens`: chỉ có `token_hash` (64 ký tự hex SHA-256), không có token gốc.

### Scenario 2: An toàn khi lưu thất bại (`PUB-03` AC #4)
1. Gửi biểu mẫu thiếu trường bắt buộc hoặc chưa tích xác nhận dữ liệu.
2. **Expected**: Không hiển thị mã yêu cầu giả hay token giả; có thể sửa và gửi lại mà không sinh bản ghi đôi.

### Scenario 3: `SAL` thu hồi & cấp lại token sau xác minh thủ công (`NFR-03`, `BR-17`)
1. Đăng nhập với tài khoản vai trò `SAL` (ví dụ `sal_user`), mở `/sales/requests/token?request_code=REQ-...`.
2. Nhập lý do xác minh thủ công (ví dụ: `"Khách gọi hotline xác nhận đúng SĐT & tên liên hệ, báo mất token"`) và bấm **"Thu Hồi & Cấp Lại Token"**.
3. **Expected**:
   - Hệ thống vô hiệu hóa token cũ (`REVOKED`), tạo bản băm token mới (`ACTIVE`), hiển thị token mới một lần cho `SAL` và ghi nhật ký `REISSUED` trong bảng `lookup_token_audit_logs`.
   - Kiểm tra file/console log ứng dụng: **không** chứa token bản rõ (`NFR-08`).
   - Thử gọi API bằng tài khoản `DSP` hoặc chưa đăng nhập → bị chặn (`403` / `401`).

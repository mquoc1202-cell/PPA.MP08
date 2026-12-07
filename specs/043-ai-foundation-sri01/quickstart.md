# Quickstart Validation Guide: AI Foundation & SRI-01

## 1. Cấu hình môi trường (tùy chọn Gemini)
- **Chế độ Offline / Fallback (không cần key):** Để trống `GEMINI_API_KEY` trong `.env`. Hệ thống tự chạy bộ quy tắc tiếng Việt deterministic (`used_fallback=true`).
- **Chế độ Hybrid với Gemini API:** Điền `GEMINI_API_KEY` vào `.env` và đặt `AI_ENABLED=true`.

## 2. Chạy kiểm thử tự động (sau khi triển khai)
```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_ai_gateway.py tests/unit/test_sri01_normalization.py tests/contract/test_ai_sri01_api.py tests/integration/test_sri01_workflow.py -v
```

## 3. Kịch bản xác minh nhanh trên giao diện
1. Đăng nhập tài khoản `sal_user` tại `/login`.
2. Mở chi tiết một yêu cầu dịch vụ tại `/sales/requests/{request_code}`.
3. Nhấn **Chuẩn hóa nội dung (AI)** → kiểm tra hiển thị song song bản gốc & bản chuẩn hóa, đánh dấu các chỗ đã đổi (`tấn` → `kg`, SĐT, ngày/giờ) và cảnh báo mơ hồ (nếu có).
4. Thử bấm **Chấp nhận** / **Sửa & Lưu** / **Từ chối** → kiểm tra bản gốc của yêu cầu không bị ghi đè, trạng thái review và `AIInteractionLog` được lưu đầy đủ.
5. Đăng nhập `mgr_user` hoặc `adm_user`, gọi `GET /api/v1/ai/logs` để kiểm tra log truy vết và xác nhận không lộ API key.

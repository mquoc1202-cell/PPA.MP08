# Quickstart Validation Guide: SRI-02

## 1. Chạy kiểm thử tự động (sau khi triển khai)
```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_sri02_duplicate.py tests/contract/test_ai_sri02_api.py tests/integration/test_sri02_workflow.py -v
```

## 2. Kịch bản xác minh nhanh trên giao diện
1. Đăng nhập tài khoản `sal_user` tại `/login`.
2. Tạo 2 yêu cầu dịch vụ có cùng SĐT và loại dịch vụ `FREIGHT` (lưu ý: không tự gộp hồ sơ).
3. Mở chi tiết yêu cầu thứ hai tại `/sales/requests/{request_code}` → bấm **Kiểm tra trùng (AI)**.
4. Kiểm tra danh sách tối đa 5 ứng viên hiển thị kèm điểm tương đồng và lý do khớp; chọn **Xác nhận trùng** / **Liên kết bổ sung** / **Không trùng**.
5. Đăng nhập `mgr_user`, gọi `GET /api/v1/ai/sri-02/metrics` và `GET /api/v1/ai/logs?use_case_code=SRI-02` để đối chiếu feedback và tỷ lệ cảnh báo bị bỏ qua.

# Quickstart Validation Guide: SRI-03

## 1. Chạy kiểm thử tự động (sau khi triển khai)
```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_sri03_classification.py tests/contract/test_ai_sri03_api.py tests/integration/test_sri03_workflow.py -v
```

## 2. Kịch bản xác minh nhanh trên giao diện
1. Đăng nhập tài khoản `sal_user` tại `/login`.
2. Mở chi tiết yêu cầu dịch vụ tại `/sales/requests/{request_code}` → bấm **Phân loại (AI)** ở thẻ `SRI-03`.
3. Kiểm tra hiển thị `predicted_service_type`, `predicted_intent`, `predicted_priority`, `confidence_score`, và danh sách dấu hiệu giải thích (`signals`).
4. Chọn **Chấp nhận** hoặc **Sửa nhãn & Lưu** → kiểm tra `ServiceRequest` gốc không bị tự động thay đổi trái phép và feedback được đồng bộ vào `AIInteractionLog`.
5. Đăng nhập `mgr_user`, gọi `GET /api/v1/ai/sri-03/metrics` để kiểm tra phân bố nhãn và tỷ lệ false alarm.

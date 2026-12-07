# Quickstart Validation Guide: SRI-04

## 1. Chạy kiểm thử tự động (sau khi triển khai)
```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_sri04_extraction.py tests/contract/test_ai_sri04_api.py tests/integration/test_sri04_workflow.py -v
```

## 2. Kịch bản xác minh nhanh trên giao diện
1. Đăng nhập tài khoản `sal_user` tại `/login`.
2. Mở chi tiết yêu cầu dịch vụ tại `/sales/requests/{request_code}` → bấm **Trích xuất thông tin (AI)** ở thẻ `SRI-04`.
3. Kiểm tra bảng hiển thị từng trường kèm `source_span`, `confidence`, trạng thái `EXTRACTED` và cảnh báo Stage 1 (nếu có).
4. Sửa giá trị một trường bất kỳ rồi bấm **Lưu xác nhận trường** → kiểm tra trạng thái chuyển `CONFIRMED`/`CORRECTED` và đồng bộ feedback về `AIInteractionLog`.
5. Đăng nhập `mgr_user`, gọi `GET /api/v1/ai/sri-04/metrics` để xem tỷ lệ trường được `CONFIRMED` / `CORRECTED`.

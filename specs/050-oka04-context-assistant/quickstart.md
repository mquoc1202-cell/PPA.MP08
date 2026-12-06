# Quickstart Validation: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Feature**: `050-oka04-context-assistant` | **Date**: 2026-12-03

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_oka04_context.py tests/contract/test_ai_oka04_api.py tests/integration/test_oka04_workflow.py -v
```

### Kết quả kỳ vọng
1. Kiểm tra đủ các trạng thái chính & ngoại lệ của `ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`: không đề xuất chuyển trạng thái trái SRS (chặn `COMPLETED` khi thiếu POD, chặn hủy `ORDER` khi đã `IN_PROGRESS`).
2. `stale_context = True` khi `expected_status` hoặc `expected_version` lệch với DB.
3. Không thay đổi dữ liệu gốc; `action_url` chỉ trả về cho vai trò có quyền.

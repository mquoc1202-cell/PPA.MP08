# Quickstart Validation: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Feature**: `047-sri05-clarification-handover` | **Date**: 2026-12-02

## 1. Điều kiện tiên quyết

- Python 3.11+ đã cài đặt các gói trong môi trường dự án (`fastapi`, `sqlalchemy`, `pydantic`, `pytest`, `httpx`).
- Biến cấu hình `SRI05_ENABLED=true` trong cấu hình ứng dụng (mặc định `true`). Không bắt buộc có `GEMINI_API_KEY` để chạy kiểm thử vì hệ thống hỗ trợ deterministic fallback.

## 2. Kịch bản kiểm thử tự động

Sau khi triển khai, chạy bộ kiểm thử unit, contract và integration cho `SRI-05` cùng toàn bộ chuỗi `SRI-01..05`:

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_sri05_clarification.py tests/contract/test_ai_sri05_api.py tests/integration/test_sri05_workflow.py -v
```

### Kết quả kỳ vọng

1. **Unit test (`test_sri05_clarification.py`)**:
   - Kiểm tra >= 50 tình huống đại diện (`FREIGHT`, `RENTAL`, `WAREHOUSE`, thiếu trường, mâu thuẫn, đủ trường): `>= 95%` bao phủ đúng trường bắt buộc còn thiếu.
   - `100%` trường đã xác nhận từ `ServiceRequest` hoặc `SRI-04` không bị hỏi lại.
   - `100%` câu hỏi và tóm tắt không chứa cam kết giá/lịch xe vô căn cứ.
2. **Contract & RBAC test (`test_ai_sri05_api.py`)**:
   - `SAL` gọi được `POST /api/v1/ai/sri-05/requests/{request_code}/generate` và `POST /api/v1/ai/sri-05/drafts/{draft_id}/review`; phát hiện `409 Conflict` khi sai `version`.
   - Chỉ `MGR`/`ADM` gọi được `GET /api/v1/ai/sri-05/metrics`; `SAL` nhận `403`.
   - `SRI05_ENABLED=false` trả lỗi kill-switch sạch sẽ.
3. **Integration SSR test (`test_sri05_workflow.py`)**:
   - `SAL` mở `/sales/requests/{request_code}`, bấm sinh câu hỏi làm rõ, chỉnh sửa nội dung câu hỏi/tóm tắt, chấm điểm hữu ích `1..5`, lưu thành công và đồng bộ feedback về `AIInteractionLog`.

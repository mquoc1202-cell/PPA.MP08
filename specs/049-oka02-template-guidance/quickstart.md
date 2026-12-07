# Quickstart Validation: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Feature**: `049-oka02-template-guidance` | **Date**: 2026-12-02

## Kịch bản kiểm thử tự động

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_oka02_template.py tests/contract/test_ai_oka02_api.py tests/integration/test_oka02_workflow.py -v
```

### Kết quả kỳ vọng
1. Trên bộ >= 20 tình huống chuẩn, top-3 retrieval chứa đúng biểu mẫu/SOP `ACTIVE` trong `>= 95%` case.
2. `0%` đề xuất `SUPERSEDED` làm tài liệu hiện hành; mở trực tiếp bản `SUPERSEDED` hiển thị cảnh báo + link tới bản `ACTIVE`.
3. Phân tách rõ 3 nhóm trường (`SYSTEM`, `USER_INPUT`, `APPROVAL_REQUIRED`), không điền giả dữ liệu.
4. RBAC chặn `403` với tài liệu trái quyền; SSR `/knowledge/templates` hoạt động đầy đủ.

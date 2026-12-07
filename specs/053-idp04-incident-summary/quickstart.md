# Quickstart Validation: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Feature**: `053-idp04-incident-summary` | **Date**: 2026-12-03

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_idp04_summary.py tests/contract/test_ai_idp04_api.py tests/integration/test_idp04_workflow.py -v
```

### Kết quả kỳ vọng
1. Trên >= 50 tình huống tóm tắt: `>= 90%` không bỏ sót dữ kiện bắt buộc, `100%` số liệu khớp nguồn, `0%` kết luận trách nhiệm/bồi thường/duyệt phụ phí.
2. Lưu ghi chú nội bộ giữ tách biệt bản AI gốc, hỗ trợ optimistic lock `version`.
3. SSR `/idp` tạo và lưu tóm tắt thành công.

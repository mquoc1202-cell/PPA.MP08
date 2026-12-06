# Quickstart Validation: IDP-01 Phân Loại Và Trích Xuất Chứng Từ

**Feature**: `051-idp01-document-extraction` | **Date**: 2026-12-03

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_idp01_extraction.py tests/contract/test_ai_idp01_api.py tests/integration/test_idp01_workflow.py -v
```

### Kết quả kỳ vọng
1. Đánh giá phân loại 6 nhóm chứng từ (30+ mẫu mỗi loại / 180+ mẫu): `F1 >= 0.95`, `exact/normalized match >= 0.95` cho mã hồ sơ, ngày, số tiền, số lượng.
2. Từ chối file giả mạo magic bytes hoặc vượt 5 MB; file lỗi AI vẫn giữ nguyên tệp gốc và giới hạn retry `<= 3`.
3. Ô mờ / `confidence < 0.70` không điền đoán giá trị (`value=None`), chuyển review; sửa trường ghi riêng vào `IdpFieldEditHistory`, không tạo chứng từ `POSTED`.

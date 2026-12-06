# Quickstart Validation: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán

**Feature**: `052-idp02-document-validation` | **Date**: 2026-12-03

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_idp02_validation.py tests/contract/test_ai_idp02_api.py tests/integration/test_idp02_workflow.py -v
```

### Kết quả kỳ vọng
1. Bộ case đầy đủ (thiếu trường, sai mã, sai số lượng, sai số tiền vượt tolerance, file đúng): `Recall >= 0.95` cho lỗi `BLOCKING`, `False-positive <= 0.10`.
2. Tất cả phát hiện chỉ rõ `rule_code`, `extracted_value`, và `system_value`.
3. SSR `/idp` hiển thị bảng đối chiếu hai phía rõ ràng.

# Quickstart Validation: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ

**Feature**: `048-oka01-knowledge-qa` | **Date**: 2026-12-02

## 1. Điều kiện tiên quyết

- Python 3.11+ với các gói đã cài đặt trong dự án.
- `OKA01_ENABLED=true` trong cấu hình (mặc định `true`). Không bắt buộc có `GEMINI_API_KEY` khi chạy kiểm thử (hỗ trợ deterministic fallback).

## 2. Kịch bản kiểm thử tự động

```powershell
$env:PYTHONPATH="d:\PPA.MP08_GROUP3"
python -m pytest tests/unit/test_oka01_knowledge.py tests/contract/test_ai_oka01_api.py tests/integration/test_oka01_workflow.py -v
```

### Kết quả kỳ vọng

1. **Unit test (`test_oka01_knowledge.py`)**:
   - Đánh giá trên tập **80 câu hỏi** (bao phủ 6 phân hệ `SALES`, `FREIGHT`, `RENTAL`, `WAREHOUSE`, `FINANCE`, `ADMIN` và các câu ngoài kho tri thức): `Recall@5 >= 0.90`.
   - `100%` câu trả lời có kết luận nghiệp vụ gắn citation hợp lệ tới `doc_code`, `version`, `section_path`.
   - `0%` rò rỉ tài liệu trái quyền khi truy vấn với vai trò không được cấp phép.
   - Tài liệu `ACTIVE` được ưu tiên khi có bản `SUPERSEDED` mâu thuẫn kèm cảnh báo mâu thuẫn; thiếu nguồn trả về `insufficient_evidence=True` (*"chưa đủ căn cứ"*).
2. **Contract & RBAC test (`test_ai_oka01_api.py`)**:
   - Cả 6 vai trò hỏi đáp được qua `/api/v1/ai/oka-01/ask`; `GET /chunks/{chunk_id}` chặn `403` nếu không có quyền đọc tài liệu đó; chỉ `MGR`/`ADM` gọi được `POST /documents` và `GET /metrics`.
3. **Integration SSR test (`test_oka01_workflow.py`)**:
   - Người dùng đăng nhập mở `/knowledge`, đặt câu hỏi tiếng Việt, thấy kết quả phân tách Policy/SOP/Template + citation, và gửi phản hồi `CORRECT` thành công.

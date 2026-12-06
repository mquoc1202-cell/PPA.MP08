# Data Model: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Feature**: `049-oka02-template-guidance` | **Date**: 2026-12-02

## 1. Entity: `TemplateGuidanceProfile` (`template_guidance_profiles`)

Gắn với một `KnowledgeDocument` (`TEMPLATE` hoặc `SOP`), lưu hướng dẫn tình huống và danh sách trường chuẩn bị phân loại 3 nhóm.

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `document_id` | `Integer` | FK → `knowledge_documents.id` (`ON DELETE CASCADE`), `NOT NULL`, `UNIQUE`, `INDEX` | Tài liệu/phiên bản liên kết |
| `template_code` | `String(40)` | `NOT NULL`, `INDEX` | Mã biểu mẫu (vd: `TPL-ORD-CAN-001`, `TPL-TRN-001`) |
| `situation_summary` | `String(500)` | `NOT NULL` | Mô tả tình huống áp dụng |
| `guidance_steps_json` | `Text` | `NOT NULL`, default `'[]'` | Các bước hướng dẫn chuẩn bị |
| `fields_json` | `Text` | `NOT NULL`, default `'[]'` | Danh sách trường chuẩn bị (`[{field_name, field_label, category, source_hint, required, fabricated_value: null}]`) |
| `created_at` | `DateTime` | `NOT NULL`, UTC | Thời điểm tạo |

### Phân loại trường (`category`)
- `SYSTEM`: Trường lấy từ hệ thống (mã đơn, mã chuyến, tồn kho hiện tại...).
- `USER_INPUT`: Trường người dùng nhập (lý do hủy, mô tả sự cố, số lượng thực tế...).
- `APPROVAL_REQUIRED`: Trường cần phê duyệt (xác nhận của `MGR` / `FIN` / Process Owner...).

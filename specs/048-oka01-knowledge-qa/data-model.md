# Data Model: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ — Hỏi Đáp Theo Vai Trò Có Trích Dẫn

**Feature**: `048-oka01-knowledge-qa` | **Date**: 2026-12-02

## 1. Entity: `KnowledgeDocument` (`knowledge_documents`)

Lưu metadata của từng phiên bản tài liệu trong kho `Business_Documents`.

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `doc_code` | `String(40)` | `NOT NULL`, `INDEX` | Mã tài liệu (vd: `POL-ORD-001`, `SOP-TRN-002`, `TPL-TRN-001`) |
| `title` | `String(250)` | `NOT NULL` | Tiêu đề tài liệu |
| `doc_type` | `String(20)` | `NOT NULL`, `CHECK IN ('POLICY', 'SOP', 'TEMPLATE', 'FAQ', 'PROFILE')` | Loại tài liệu |
| `version` | `String(20)` | `NOT NULL` | Phiên bản (vd: `1.0`, `2.0`) |
| `status` | `String(20)` | `NOT NULL`, `CHECK IN ('ACTIVE', 'SUPERSEDED')`, `INDEX` | Trạng thái hiệu lực |
| `effective_date` | `String(20)` | `NULLABLE` | Ngày hiệu lực (`YYYY-MM-DD`) |
| `subsystem` | `String(30)` | `NOT NULL`, `INDEX` | Phân hệ (`SALES`, `FREIGHT`, `RENTAL`, `WAREHOUSE`, `FINANCE`, `ADMIN`, `GENERAL`) |
| `classification` | `String(30)` | `NOT NULL`, default `'INTERNAL'` | Mức phân loại bảo mật |
| `allowed_roles_json` | `Text` | `NOT NULL`, default `'["SAL","DSP","WHS","FIN","MGR","ADM"]'` | Danh sách vai trò được phép đọc |
| `srs_refs` | `String(200)` | `NULLABLE` | Tham chiếu SRS liên quan |
| `created_at` | `DateTime` | `NOT NULL`, UTC | Thời điểm nạp |

## 2. Entity: `KnowledgeChunk` (`knowledge_chunks`)

Mỗi chunk thuộc duy nhất 1 `KnowledgeDocument` (không trộn hai phiên bản/tài liệu).

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `document_id` | `Integer` | FK → `knowledge_documents.id` (`ON DELETE CASCADE`), `NOT NULL`, `INDEX` | Tài liệu cha |
| `chunk_index` | `Integer` | `NOT NULL` | Thứ tự đoạn trong tài liệu |
| `section_path` | `String(250)` | `NOT NULL` | Đường dẫn heading/mục (vd: `2. Điều kiện hủy > 2.1 Trước thực hiện`) |
| `content` | `Text` | `NOT NULL` | Nội dung đoạn gốc |
| `normalized_content` | `Text` | `NOT NULL` | Nội dung tiếng Việt không dấu dùng cho tìm kiếm |
| `keywords` | `String(500)` | `NULLABLE` | Từ khóa nghiệp vụ trích xuất |

## 3. Entity: `KnowledgeQaTurn` (`knowledge_qa_turns`)

Lưu từng lượt hỏi đáp và phản hồi `Đúng / Sai / Thiếu` của người dùng.

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `ai_interaction_id` | `Integer` | FK → `ai_interaction_logs.id` (`ON DELETE SET NULL`), `NULLABLE` | Log AI tương ứng |
| `user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE`, `INDEX` | Người hỏi |
| `username` | `String(50)` | `NOT NULL` | Tên đăng nhập |
| `user_role` | `String(20)` | `NOT NULL`, `INDEX` | Vai trò tại thời điểm hỏi |
| `question` | `Text` | `NOT NULL` | Câu hỏi tiếng Việt |
| `insufficient_evidence` | `Boolean` | `NOT NULL`, default `False` | `True` nếu *"chưa đủ căn cứ"* |
| `answer_json` | `Text` | `NOT NULL`, default `'{}'` | Câu trả lời có cấu trúc (`policy_rule`, `sop_steps`, `templates`, `missing_info`, `conflict_notice`) |
| `citations_json` | `Text` | `NOT NULL`, default `'[]'` | Danh sách citation (`[{chunk_id, doc_code, title, doc_type, version, section_path, excerpt}]`) |
| `feedback_status` | `String(20)` | `NULLABLE`, `CHECK IN (NULL, 'CORRECT', 'INCORRECT', 'INCOMPLETE')`, `INDEX` | Phản hồi Đúng/Sai/Thiếu |
| `feedback_note` | `String(500)` | `NULLABLE` | Ghi chú phản hồi |
| `feedback_at` | `DateTime` | `NULLABLE` | Thời điểm gửi phản hồi |
| `created_at` | `DateTime` | `NOT NULL`, UTC, `INDEX` | Thời điểm hỏi |

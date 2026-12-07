# Data Model: IDP-01 Phân Loại Và Trích Xuất Chứng Từ Thông Minh

**Feature**: `051-idp01-document-extraction` | **Date**: 2026-12-03

## 1. Entity: `IdpDocumentJob` (`idp_document_jobs`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `job_code` | `String(40)` | `NOT NULL`, `UNIQUE`, `INDEX` | Mã job (`IDP-YYYYMMDD-XXXXXX`) |
| `ai_interaction_id` | `Integer` | FK → `ai_interaction_logs.id` (`ON DELETE SET NULL`), `NULLABLE` | Log AI tương ứng |
| `original_filename` | `String(255)` | `NOT NULL` | Tên tệp gốc |
| `storage_path` | `String(500)` | `NOT NULL` | Đường dẫn lưu tệp gốc an toàn |
| `mime_type` | `String(80)` | `NOT NULL` | `application/pdf` / `image/jpeg` / `image/png` |
| `file_size_bytes` | `Integer` | `NOT NULL`, `CHECK (file_size_bytes > 0 AND file_size_bytes <= 5242880)` | Dung lượng byte (`<= 5MB`) |
| `file_sha256` | `String(64)` | `NOT NULL` | Checksum bảo toàn tệp gốc |
| `pipeline_version` | `String(40)` | `NOT NULL` | Phiên bản pipeline |
| `status` | `String(20)` | `NOT NULL`, `CHECK IN ('PENDING', 'EXTRACTED', 'FAILED', 'CONFIRMED', 'CORRECTED', 'REJECTED')`, `INDEX` | Trạng thái job |
| `retry_count` | `Integer` | `NOT NULL`, default `0`, `CHECK (retry_count >= 0 AND retry_count <= 3)` | Số lần chạy lại |
| `doc_type` | `String(30)` | `NOT NULL`, `CHECK IN ('QUOTE_APPROVAL', 'POD_DELIVERY', 'RENTAL_HANDOVER', 'WAREHOUSE_DOC', 'PAYMENT_RECEIPT', 'INCIDENT_REPORT', 'UNKNOWN')` | Loại chứng từ nhận dạng |
| `classification_confidence` | `Float` | `NOT NULL`, default `0.0` | Độ tin cậy phân loại |
| `extracted_fields_json` | `Text` | `NOT NULL`, default `'[]'` | Bản trích xuất AI gốc (bất biến) |
| `reviewed_fields_json` | `Text` | `NULLABLE` | Bản trường sau khi người dùng sửa/xác nhận |
| `warnings_json` | `Text` | `NOT NULL`, default `'[]'` | Cảnh báo chữ viết tay / ảnh mờ / confidence thấp |
| `needs_manual_review` | `Boolean` | `NOT NULL`, default `False` | `True` nếu có trường `< 0.70` hoặc ảnh mờ |
| `error_message` | `String(500)` | `NULLABLE` | Thông báo lỗi an toàn nếu `FAILED` |
| `uploaded_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Người tải lên |
| `uploaded_by_username` | `String(50)` | `NOT NULL` | Tên người tải lên |
| `reviewed_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Người rà soát |
| `reviewed_by_username` | `String(50)` | `NULLABLE` | Tên người rà soát |
| `reviewed_at` | `DateTime` | `NULLABLE` | Thời điểm rà soát (UTC) |
| `version` | `Integer` | `NOT NULL`, default `1`, `CHECK (version >= 1)` | Optimistic locking |
| `created_at` | `DateTime` | `NOT NULL`, UTC, `INDEX` | Thời điểm tạo |

## 2. Entity: `IdpFieldEditHistory` (`idp_field_edit_histories`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `job_id` | `Integer` | FK → `idp_document_jobs.id` (`ON DELETE CASCADE`), `NOT NULL`, `INDEX` | Job chứng từ |
| `field_name` | `String(60)` | `NOT NULL` | Tên trường được sửa |
| `old_value` | `String(500)` | `NULLABLE` | Giá trị trước sửa |
| `new_value` | `String(500)` | `NULLABLE` | Giá trị sau sửa |
| `edited_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Người sửa |
| `edited_by_username` | `String(50)` | `NOT NULL` | Tên người sửa |
| `edited_at` | `DateTime` | `NOT NULL`, UTC | Thời điểm sửa |

# Data Model: SRI-04 Trích Xuất Thông Tin Nghiệp Vụ

## 1. `RequestExtractionResult` (`request_extraction_results`)

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | Integer | PK, Auto-increment | Khóa chính |
| `service_request_id` | Integer | FK -> `service_requests.id` (CASCADE), NOT NULL, INDEX | Yêu cầu dịch vụ |
| `ai_interaction_id` | Integer | FK -> `ai_interaction_logs.id` (SET NULL), NULLABLE, INDEX | Lượt gọi AI Foundation |
| `service_type` | String(20) | NOT NULL | `FREIGHT`, `RENTAL`, `WAREHOUSE` |
| `fields_json` | Text | NOT NULL, DEFAULT `'[]'` | Danh sách trường (`field_name`, `value`, `source_span`, `confidence`, `field_status`, `needs_manual_review`, `validation_warning`) |
| `warnings_json` | Text | NOT NULL, DEFAULT `'[]'` | Cảnh báo tổng hợp Stage 1 |
| `review_status` | String(20) | NOT NULL, DEFAULT `'PENDING_REVIEW'`, INDEX | `PENDING_REVIEW`, `CONFIRMED`, `CORRECTED`, `REJECTED` |
| `review_note` | String(500) | NULLABLE | Ghi chú rà soát |
| `reviewed_by_user_id` | Integer | FK -> `users.id` (SET NULL), NULLABLE | Người rà soát |
| `reviewed_by_username` | String(50) | NULLABLE | Username người rà soát |
| `reviewed_at` | DateTime | NULLABLE | Thời điểm rà soát (UTC naive) |
| `version` | Integer | NOT NULL, DEFAULT 1 | Optimistic locking version |
| `created_at` | DateTime | NOT NULL, INDEX | Thời điểm tạo (UTC naive) |

## 2. State Machine

- Trạng thái từng trường: `EXTRACTED` ➔ `CONFIRMED` (giữ nguyên giá trị trích xuất) hoặc `CORRECTED` (`SAL` sửa giá trị).
- Trạng thái bản trích xuất: `PENDING_REVIEW` ➔ `CONFIRMED` / `CORRECTED` / `REJECTED`.

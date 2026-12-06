# Data Model: SRI-03 Phân Loại Dịch Vụ, Ý Định Và Mức Ưu Tiên

## 1. `RequestClassificationResult` (`request_classification_results`)

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | Integer | PK, Auto-increment | Khóa chính |
| `service_request_id` | Integer | FK -> `service_requests.id` (CASCADE), NOT NULL, INDEX | Yêu cầu dịch vụ |
| `ai_interaction_id` | Integer | FK -> `ai_interaction_logs.id` (SET NULL), NULLABLE, INDEX | Lượt gọi AI Foundation |
| `predicted_service_type` | String(30) | NOT NULL | `FREIGHT`, `RENTAL`, `WAREHOUSE`, `INSUFFICIENT_INFO` |
| `predicted_intent` | String(30) | NOT NULL | `INQUIRY`, `QUOTE_REQUEST`, `CHANGE_REQUEST`, `COMPLAINT`, `INSUFFICIENT_INFO` |
| `predicted_priority` | String(20) | NOT NULL | `LOW`, `NORMAL`, `HIGH`, `URGENT` |
| `confidence_score` | Float | NOT NULL (`0.0 <= score <= 1.0`) | Độ tin cậy đề xuất |
| `signals_json` | Text | NOT NULL, DEFAULT `'[]'` | Danh sách dấu hiệu chính giải thích nhãn |
| `review_status` | String(20) | NOT NULL, DEFAULT `'PENDING_REVIEW'`, INDEX | `PENDING_REVIEW`, `ACCEPTED`, `EDITED`, `REJECTED` |
| `final_service_type` | String(30) | NULLABLE | Nhãn dịch vụ sau khi `SAL` xác nhận/sửa |
| `final_intent` | String(30) | NULLABLE | Nhãn ý định sau khi `SAL` xác nhận/sửa |
| `final_priority` | String(20) | NULLABLE | Nhãn ưu tiên sau khi `SAL` xác nhận/sửa |
| `review_note` | String(500) | NULLABLE | Ghi chú rà soát |
| `reviewed_by_user_id` | Integer | FK -> `users.id` (SET NULL), NULLABLE | Người rà soát |
| `reviewed_by_username` | String(50) | NULLABLE | Username người rà soát |
| `reviewed_at` | DateTime | NULLABLE | Thời điểm rà soát (UTC naive) |
| `version` | Integer | NOT NULL, DEFAULT 1 | Optimistic locking version |
| `created_at` | DateTime | NOT NULL, INDEX | Thời điểm tạo (UTC naive) |

## 2. State Machine (`review_status`)

- `PENDING_REVIEW` ➔ `ACCEPTED` (`SAL` chấp nhận nguyên nhãn đề xuất)
- `PENDING_REVIEW` ➔ `EDITED` (`SAL` sửa 1 hoặc nhiều nhãn và xác nhận)
- `PENDING_REVIEW` ➔ `REJECTED` (`SAL` từ chối gợi ý phân loại)
- Các bản ghi đã chốt không cho phép review lại (chỉ có thể chạy phân loại mới).

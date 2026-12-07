# Data Model: AI Foundation & SRI-01

## 1. `AIInteractionLog` (`ai_interaction_logs`)

Bản ghi nhật ký bất biến cho mọi lượt gọi AI qua `AIGateway` (`AI-NFR-01`).

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | Integer | PK, Auto-increment | Khóa chính |
| `interaction_code` | String(30) | NOT NULL, UNIQUE, INDEX | Mã lượt xử lý (`AI-YYYYMMDD-XXXXXX`) |
| `use_case_code` | String(20) | NOT NULL, INDEX | Ví dụ: `SRI-01` |
| `entity_type` | String(40) | NOT NULL, INDEX | Ví dụ: `SERVICE_REQUEST` |
| `entity_code` | String(40) | NOT NULL, INDEX | Ví dụ: `REQ-20261202-XXXXXX` |
| `model_name` | String(80) | NOT NULL | Tên model (`gemini-2.5-flash`) hoặc `rule-fallback` |
| `pipeline_version` | String(40) | NOT NULL | Phiên bản rule/prompt (`sri01-v1.0`) |
| `used_fallback` | Boolean | NOT NULL, DEFAULT False | `True` nếu dùng rule fallback |
| `status` | String(20) | NOT NULL | `SUCCESS`, `FALLBACK`, `FAILED`, `DISABLED` |
| `latency_ms` | Integer | NOT NULL, DEFAULT 0 | Thời gian xử lý (ms) |
| `input_summary` | String(500) | NOT NULL | Tóm tắt đầu vào (đã cắt ngắn/ẩn thông tin nhạy cảm nếu cần) |
| `error_code` | String(80) | NULLABLE | Mã lỗi kỹ thuật (không chứa secret) |
| `actor_user_id` | Integer | FK -> `users.id` (SET NULL), NULLABLE | Người kích hoạt |
| `actor_username` | String(50) | NOT NULL | Tên đăng nhập người kích hoạt |
| `feedback_status` | String(20) | NULLABLE | `ACCEPTED`, `EDITED`, `REJECTED` |
| `feedback_note` | String(500) | NULLABLE | Ghi chú rà soát của người dùng |
| `reviewed_at` | DateTime | NULLABLE | Thời điểm xác nhận feedback (UTC naive) |
| `created_at` | DateTime | NOT NULL, INDEX | Thời điểm tạo (UTC naive) |

## 2. `RequestNormalizationResult` (`request_normalization_results`)

Lưu bản xem trước chuẩn hóa gắn với `ServiceRequest` mà **không** ghi đè `notes` hay `service_details_json` gốc.

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | Integer | PK, Auto-increment | Khóa chính |
| `service_request_id` | Integer | FK -> `service_requests.id` (CASCADE), NOT NULL, INDEX | Yêu cầu dịch vụ liên kết |
| `ai_interaction_id` | Integer | FK -> `ai_interaction_logs.id` (SET NULL), NULLABLE | Lượt gọi AI sinh kết quả |
| `original_text` | Text | NOT NULL | Bản sao nguyên trạng nội dung gốc tại thời điểm chạy |
| `normalized_text` | Text | NOT NULL | Bản đã chuẩn hóa đề xuất |
| `changes_json` | Text | NOT NULL, DEFAULT `'[]'` | Danh sách đoạn thay đổi (`before`, `after`, `category`) |
| `warnings_json` | Text | NOT NULL, DEFAULT `'[]'` | Danh sách cảnh báo mơ hồ / toàn vẹn |
| `review_status` | String(20) | NOT NULL, DEFAULT `'PENDING_REVIEW'` | `PENDING_REVIEW`, `ACCEPTED`, `EDITED`, `REJECTED` |
| `final_text` | Text | NULLABLE | Nội dung cuối sau khi `SAL` chấp nhận hoặc sửa |
| `review_note` | String(500) | NULLABLE | Lý do từ chối hoặc ghi chú sửa |
| `reviewed_by_user_id` | Integer | FK -> `users.id` (SET NULL), NULLABLE | Người rà soát |
| `reviewed_by_username` | String(50) | NULLABLE | Username người rà soát |
| `reviewed_at` | DateTime | NULLABLE | Thời điểm rà soát |
| `version` | Integer | NOT NULL, DEFAULT 1 | Optimistic locking version |
| `created_at` | DateTime | NOT NULL, INDEX | Thời điểm tạo |

## 3. State Machine (`RequestNormalizationResult.review_status`)

- `PENDING_REVIEW` ➔ `ACCEPTED` (`SAL` chấp nhận nguyên trạng `normalized_text`)
- `PENDING_REVIEW` ➔ `EDITED` (`SAL` chỉnh sửa và lưu `final_text`)
- `PENDING_REVIEW` ➔ `REJECTED` (`SAL` từ chối, giữ nguyên quy trình thủ công)
- Các trạng thái sau khi chốt (`ACCEPTED`, `EDITED`, `REJECTED`) không cho phép review lại (chỉ có thể chạy lượt chuẩn hóa mới tạo bản ghi mới).

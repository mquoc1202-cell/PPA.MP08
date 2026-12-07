# Data Model: SRI-02 Phát Hiện Yêu Cầu Trùng Hoặc Liên Quan

## 1. `DuplicateCheckCandidate` (`duplicate_check_candidates`)

Lưu từng ứng viên nghi trùng được gợi ý cho một `ServiceRequest` trong một lượt kiểm tra `SRI-02`.

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | Integer | PK, Auto-increment | Khóa chính |
| `source_request_id` | Integer | FK -> `service_requests.id` (CASCADE), NOT NULL, INDEX | Yêu cầu đang được kiểm tra |
| `candidate_request_id` | Integer | FK -> `service_requests.id` (CASCADE), NOT NULL, INDEX | Yêu cầu ứng viên nghi trùng |
| `ai_interaction_id` | Integer | FK -> `ai_interaction_logs.id` (SET NULL), NULLABLE, INDEX | Lượt gọi AI Foundation sinh ứng viên |
| `similarity_score` | Float | NOT NULL (`0.0 <= score <= 1.0`) | Điểm tương đồng tổng hợp |
| `match_reasons_json` | Text | NOT NULL, DEFAULT `'[]'` | Danh sách lý do khớp bằng tiếng Việt |
| `decision_status` | String(30) | NOT NULL, DEFAULT `'PENDING'`, INDEX | `PENDING`, `CONFIRMED_DUPLICATE`, `LINKED_FOLLOWUP`, `NOT_DUPLICATE` |
| `decision_note` | String(500) | NULLABLE | Ghi chú của `SAL` khi xử lý cảnh báo |
| `decided_by_user_id` | Integer | FK -> `users.id` (SET NULL), NULLABLE | Người ra quyết định |
| `decided_by_username` | String(50) | NULLABLE | Username người ra quyết định |
| `decided_at` | DateTime | NULLABLE | Thời điểm ra quyết định (UTC naive) |
| `version` | Integer | NOT NULL, DEFAULT 1 | Optimistic locking version |
| `created_at` | DateTime | NOT NULL, INDEX | Thời điểm tạo (UTC naive) |

## 2. State Machine (`DuplicateCheckCandidate.decision_status`)

- `PENDING` ➔ `CONFIRMED_DUPLICATE` (`SAL` xác nhận trùng hoàn toàn)
- `PENDING` ➔ `LINKED_FOLLOWUP` (`SAL` liên kết là yêu cầu bổ sung)
- `PENDING` ➔ `NOT_DUPLICATE` (`SAL` đánh dấu không trùng)
- Khi đã chốt (`!= PENDING`), không cho phép ghi đè lại (trả `400`), và mọi lần kiểm tra mới tạo bộ ứng viên mới kèm `AIInteractionLog` mới (`use_case_code="SRI-02"`).

# Data Model: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Feature**: `047-sri05-clarification-handover` | **Date**: 2026-12-02

## 1. Entity: `RequestClarificationDraft` (`request_clarification_drafts`)

Lưu bản đề xuất câu hỏi làm rõ và bản tóm tắt bàn giao do AI/quy tắc sinh ra, tách biệt hoàn toàn với `service_requests` và `service_request_clarifications` (SAL-02 Stage 1).

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `service_request_id` | `Integer` | FK → `service_requests.id` (`ON DELETE CASCADE`), `NOT NULL`, `INDEX` | Yêu cầu dịch vụ liên kết |
| `ai_log_id` | `Integer` | FK → `ai_interaction_logs.id` (`ON DELETE SET NULL`), `NULLABLE` | Log lượt gọi AI/fallback tương ứng |
| `service_type` | `String(30)` | `NOT NULL` | `FREIGHT` / `RENTAL` / `WAREHOUSE` / `UNKNOWN` |
| `missing_fields_json` | `Text` | `NOT NULL`, default `'[]'` | Danh sách tên trường bắt buộc còn thiếu |
| `conflict_items_json` | `Text` | `NOT NULL`, default `'[]'` | Danh sách mâu thuẫn / cảnh báo từ dữ liệu hiện có |
| `questions_json` | `Text` | `NOT NULL`, default `'[]'` | Danh sách câu hỏi gốc do AI/fallback sinh (`[{field_name, question, reason}]`) |
| `handover_summary_json` | `Text` | `NOT NULL`, default `'{}'` | Bản tóm tắt bàn giao gốc 5 phần (`need_summary`, `confirmed_data`, `unclear_items`, `deadline`, `reference_code`, `formatted_text`) |
| `final_questions_json` | `Text` | `NULLABLE` | Danh sách câu hỏi sau khi `SAL` chỉnh sửa |
| `final_handover_summary` | `Text` | `NULLABLE` | Bản tóm tắt bàn giao cuối cùng sau khi `SAL` chỉnh sửa |
| `review_status` | `String(20)` | `NOT NULL`, default `'DRAFT'`, `CHECK IN ('DRAFT', 'ACCEPTED', 'EDITED', 'REJECTED')` | Trạng thái rà soát bởi `SAL` |
| `usefulness_rating` | `Integer` | `NULLABLE`, `CHECK (usefulness_rating IS NULL OR (usefulness_rating >= 1 AND usefulness_rating <= 5))` | Điểm hữu ích do `SAL` chấm (1–5) |
| `reviewed_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Nhân viên `SAL` đã rà soát |
| `reviewed_at` | `DateTime` | `NULLABLE` | Thời điểm rà soát (UTC) |
| `version` | `Integer` | `NOT NULL`, default `1` | Phiên bản dùng cho optimistic locking |
| `created_at` | `DateTime` | `NOT NULL`, UTC, `INDEX` | Thời điểm tạo |

## 2. Cấu trúc `HandoverSummary` (5 phần bắt buộc)

- `need_summary` (`str`): Nhu cầu chính của khách hàng.
- `confirmed_data` (`list[str]`): Các thông tin đã có/đã xác nhận hợp lệ (không bị hỏi lại).
- `unclear_items` (`list[str]`): Các trường thiếu hoặc mâu thuẫn cần làm rõ.
- `deadline` (`str | None`): Thời hạn mong muốn hoặc cần phản hồi (nếu có).
- `reference_code` (`str`): Mã yêu cầu (`REQ-...`) và liên kết nội bộ `/sales/requests/{request_code}`.
- `formatted_text` (`str`): Văn bản tổng hợp sạch sẵn sàng cho `SAL` sao chép.

## 3. Đồng bộ với `AIInteractionLog`

- Khi sinh bản đề xuất: ghi `AIInteractionLog` với `use_case_code="SRI-05"`.
- Khi `SAL` review (`ACCEPTED` / `EDITED` / `REJECTED`): cập nhật `feedback_status` tương ứng trên `AIInteractionLog` để phục vụ thống kê `get_sri05_metrics`.

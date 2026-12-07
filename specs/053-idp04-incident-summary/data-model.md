# Data Model: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Feature**: `053-idp04-incident-summary` | **Date**: 2026-12-03

## 1. Entity: `IdpIncidentSummary` (`idp_incident_summaries`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `job_id` | `Integer` | FK → `idp_document_jobs.id` (`ON DELETE CASCADE`), `NULLABLE`, `INDEX` | Job chứng từ `IDP-01` (nếu tóm tắt từ chứng từ) |
| `trip_issue_id` | `Integer` | FK → `trip_issues.id` (`ON DELETE SET NULL`), `NULLABLE`, `INDEX` | Sự cố vận tải (nếu gắn trực tiếp) |
| `ai_interaction_id` | `Integer` | FK → `ai_interaction_logs.id` (`ON DELETE SET NULL`), `NULLABLE` | Log AI tương ứng |
| `summary_json` | `Text` | `NOT NULL`, default `'{}'` | Bản tóm tắt gốc 5 phần (`event_summary`, `parties_involved`, `key_metrics`, `discrepancies`, `action_items`, `formatted_text`) |
| `final_summary_text` | `Text` | `NULLABLE` | Nội dung sau khi người dùng sửa & lưu thành ghi chú nội bộ |
| `status` | `String(20)` | `NOT NULL`, default `'DRAFT'`, `CHECK IN ('DRAFT', 'SAVED_NOTE')`, `INDEX` | Trạng thái bản tóm tắt |
| `created_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Người tạo |
| `created_by_username` | `String(50)` | `NOT NULL` | Tên người tạo |
| `saved_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Người lưu ghi chú nội bộ |
| `saved_by_username` | `String(50)` | `NULLABLE` | Tên người lưu ghi chú nội bộ |
| `saved_at` | `DateTime` | `NULLABLE` | Thời điểm lưu (UTC) |
| `version` | `Integer` | `NOT NULL`, default `1`, `CHECK (version >= 1)` | Optimistic locking |
| `created_at` | `DateTime` | `NOT NULL`, UTC, `INDEX` | Thời điểm tạo |

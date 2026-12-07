# Data Model: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán Chứng Từ

**Feature**: `052-idp02-document-validation` | **Date**: 2026-12-03

## 1. Entity: `IdpValidationResult` (`idp_validation_results`)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | `Integer` | PK, Auto-increment | Khóa chính |
| `job_id` | `Integer` | FK → `idp_document_jobs.id` (`ON DELETE CASCADE`), `NOT NULL`, `INDEX` | Job chứng từ `IDP-01` |
| `ai_interaction_id` | `Integer` | FK → `ai_interaction_logs.id` (`ON DELETE SET NULL`), `NULLABLE` | Log AI tương ứng |
| `target_entity_type` | `String(30)` | `NOT NULL`, `CHECK IN ('ORDER', 'TRIP', 'WAREHOUSE_LOT')` | Loại hồ sơ đối chiếu |
| `target_entity_code` | `String(50)` | `NOT NULL`, `INDEX` | Mã hồ sơ đối chiếu |
| `overall_status` | `String(20)` | `NOT NULL`, `CHECK IN ('PASSED', 'WARNING', 'BLOCKED')`, `INDEX` | Kết quả tổng |
| `blocking_count` | `Integer` | `NOT NULL`, default `0` | Số lỗi chặn xác nhận |
| `warning_count` | `Integer` | `NOT NULL`, default `0` | Số cảnh báo cần kiểm tra |
| `info_count` | `Integer` | `NOT NULL`, default `0` | Số thông tin tùy chọn |
| `findings_json` | `Text` | `NOT NULL`, default `'[]'` | Chi tiết phát hiện (`[{rule_code, severity, field_name, extracted_value, system_value, message}]`) |
| `validated_by_user_id` | `Integer` | FK → `users.id` (`ON DELETE SET NULL`), `NULLABLE` | Người kiểm tra |
| `validated_by_username` | `String(50)` | `NOT NULL` | Tên người kiểm tra |
| `created_at` | `DateTime` | `NOT NULL`, UTC, `INDEX` | Thời điểm kiểm tra |

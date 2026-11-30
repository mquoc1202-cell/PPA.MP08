# Data Model: Xuất danh sách báo cáo (ADM-06)

## 1. Entity: `ReportExportAuditLog` (`report_export_audit_logs`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | |
| `report_type` | String(30) | NOT NULL, CHECK IN (`ORDERS`, `VEHICLE_SCHEDULE`, `INVENTORY`, `RECEIVABLES`) | |
| `export_scope` | String(10) | NOT NULL, DEFAULT `ALL` | `ALL` hoặc `PAGE` |
| `filter_summary` | String(500) | NULL | Điều kiện lọc đã áp dụng |
| `row_count` | Integer | NOT NULL, DEFAULT 0 | Số dòng dữ liệu đã xuất |
| `actor_user_id` | Integer | FK -> `users.id`, NULL | Người xuất |
| `actor_username` | String(50) | NOT NULL | |
| `exported_at` | DateTime | NOT NULL, INDEX | UTC naive |

# Data Model: Tra cứu lịch sử thao tác (ADM-04)

## 1. Read Model: `UnifiedAuditEntry`
Không tạo bảng mới; chuẩn hóa từ các bảng audit nghiệp vụ bất biến hiện có:

| Field | Type | Description |
|---|---|---|
| `audit_category` | String | Cố định `"BUSINESS_AUDIT"` (phân biệt với log kỹ thuật) |
| `source_table` | String | Tên nguồn (`service_order_audit_logs`, `trip_events`, `account_audit_logs`, ...) |
| `entity_type` | String | `REQUEST`, `QUOTE`, `ORDER`, `TRIP`, `RENTAL`, `WAREHOUSE_LOT`, `PAYMENT`, `ACCOUNT`, `CATALOG`, `CMS` |
| `entity_code` | String | Mã định danh nghiệp vụ (`ORD-...`, `QUO-...`, `TRIP-...`, `LOT-...`, `PAY-...`, `username`, ...) |
| `action` | String | Mã hành động (`ORDER_CONFIRMED`, `ASSIGNED`, `PAYMENT_POSTED`, `ROLES_UPDATED`, ...) |
| `actor_username` | String? | Người thực hiện |
| `before_value` | String? | Trạng thái / giá trị trước (đã sanitize) |
| `after_value` | String? | Trạng thái / giá trị sau (đã sanitize) |
| `reason` | String? | Lý do / ghi chú tóm tắt (đã sanitize, không chứa secret/token) |
| `source_url` | String? | URL mở đối tượng nguồn (chỉ trả về nếu `current_user` có quyền xem) |
| `created_at_utc` | DateTime | Thời gian lưu gốc (UTC) |
| `created_at_vn` | String | Thời gian hiển thị `Asia/Ho_Chi_Minh` (`YYYY-MM-DD HH:MM:SS`) |

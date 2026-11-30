# Data Model: Quản lý danh mục dùng chung (ADM-03)

## 1. Entities

### 1.1 `SharedCatalogItem` (`shared_catalog_items`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | |
| `category` | String(30) | NOT NULL, CHECK IN (`SERVICE_TYPE`, `VEHICLE_TYPE`, `CARGO_UNIT`) | Nhóm danh mục |
| `code` | String(30) | NOT NULL, `length >= 1` | Unique `(category, code)`, bất biến sau tạo |
| `name` | String(200) | NOT NULL, `length >= 1` | Tên hiển thị |
| `description` | String(500) | NULL | Mô tả tùy chọn |
| `status` | String(20) | NOT NULL, DEFAULT `ACTIVE`, CHECK IN (`ACTIVE`, `INACTIVE`) | |
| `is_system_locked` | Boolean | NOT NULL, DEFAULT False | `True` cho 3 `SERVICE_TYPE` cố định |
| `created_at` | DateTime | NOT NULL | UTC naive |
| `updated_at` | DateTime | NOT NULL | UTC naive |

### 1.2 `SharedFacilityConfig` (`shared_facility_configs`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | |
| `facility_code` | String(30) | NOT NULL, UNIQUE | Mặc định `WH-CENTRAL` |
| `facility_name` | String(200) | NOT NULL | Tên kho / đơn vị |
| `address` | String(300) | NOT NULL | Địa chỉ kho |
| `contact_phone` | String(20) | NOT NULL | Chuẩn `+` và 8–15 chữ số |
| `contact_email` | String(120) | NULL | Email liên hệ tùy chọn |
| `notes` | String(1000) | NULL | Ghi chú vận hành |
| `updated_at` | DateTime | NOT NULL | UTC naive |

### 1.3 `CatalogAuditLog` (`catalog_audit_logs`)
| Field | Type | Constraints | Notes |
|---|---|---|---|
| `id` | Integer | PK, Autoincrement | |
| `target_type` | String(30) | NOT NULL | `CATALOG_ITEM` hoặc `FACILITY_CONFIG` |
| `target_code` | String(50) | NOT NULL, INDEX | Mã danh mục / mã kho |
| `actor_user_id` | Integer | FK -> `users.id`, NULL | Người thực hiện (`ADM`) |
| `action` | String(40) | NOT NULL | `CREATED`, `UPDATED`, `DEACTIVATED`, `REACTIVATED`, `FACILITY_UPDATED` |
| `before_value` | String(500) | NULL | Giá trị trước |
| `after_value` | String(500) | NULL | Giá trị sau |
| `reason` | String(500) | NULL | Lý do |
| `created_at` | DateTime | NOT NULL, INDEX | UTC naive |

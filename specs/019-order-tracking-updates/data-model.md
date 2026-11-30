# Data Model: Theo Dõi và Cập Nhật Đơn Dịch Vụ (SAL-07)

**Feature**: `019-order-tracking-updates`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/019-order-tracking-updates/spec.md)

## 1. Mở Rộng Thực Thể Database (SQLAlchemy ORM / SQLite)

### 1.1. Mở rộng `ServiceOrder` (`src/models/service_order.py` — Bảng `service_orders`)

Giữ nguyên toàn bộ cột đã có từ `SAL-06`, bổ sung các trường phục vụ theo dõi và cập nhật ghi chú liên hệ `SAL-07`:

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `contact_notes` | `String(2000)`, NULLABLE | Ghi chú liên hệ chăm sóc khách hàng hiện hành do `SAL` cập nhật (làm sạch theo `NFR-12`, không lộ ra `PUB-04`) |
| `contact_updated_by_username` | `String(50)`, NULLABLE | Người cập nhật ghi chú liên hệ gần nhất |
| `contact_updated_at` | `DateTime`, NULLABLE, UTC naive | Thời điểm cập nhật ghi chú liên hệ gần nhất |
| `version` | `Integer`, NOT NULL, DEFAULT `1` | Khóa lạc quan chống ghi đè âm thầm khi cập nhật ghi chú (SRS Mục 5) |

Và bổ sung vào enum `ServiceOrderAuditAction`: `CONTACT_NOTE_UPDATED = "CONTACT_NOTE_UPDATED"`.

### 1.2. Thực thể mới `ServiceOrderContactNote` (`src/models/service_order.py` — Bảng `service_order_contact_notes`)

Nhật ký trao đổi liên hệ và đề nghị phối hợp theo `TPL-SAL-002` & `BR-17` (chỉ thêm mới, không cho phép sửa/xóa):

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `service_order_id` | `Integer`, FK `service_orders.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Đơn dịch vụ tương ứng |
| `entry_type` | `String(30)`, NOT NULL, DEFAULT `'CONTACT_NOTE'`, `CHECK IN ('CONTACT_NOTE', 'CHANGE_COORDINATION')` | Cập nhật ghi chú liên hệ chuẩn hoặc ghi nhận trao đổi đề nghị đổi lịch/phạm vi theo `TPL-SAL-002` |
| `contact_channel` | `String(20)`, NOT NULL, DEFAULT `'PHONE'`, `CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'INTERNAL', 'OTHER')` | Kênh trao đổi |
| `content` | `String(2000)`, NOT NULL, length `1..2000` | Nội dung trao đổi / ghi chú liên hệ mới |
| `reason` | `String(500)`, NULLABLE | Lý do trao đổi / đề nghị điều chỉnh (`TPL-SAL-002`) |
| `impact_summary` | `String(500)`, NULLABLE | Đánh giá ảnh hưởng lịch trình/phạm vi để phối hợp sang `DSP` hoặc tạo yêu cầu mới (`POL-SAL-002`) |
| `previous_note_snapshot` | `String(2000)`, NULLABLE | Nội dung `contact_notes` trước thời điểm cập nhật (`BR-17`) |
| `actual_contact_at` | `DateTime`, NOT NULL, UTC naive | Thời điểm trao đổi thực tế (`<= now + 60s` theo SRS Mục 5) |
| `actor_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Nhân viên `SAL` thực hiện |
| `actor_username` | `String(50)`, NOT NULL | Snapshot username người thực hiện |
| `created_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm ghi vào hệ thống |

## 2. Pydantic Schemas & Mở Rộng DTO (`src/schemas/service_order.py`)

- **`ServiceOrderContactNoteUpdateRequest`** (`model_config = ConfigDict(extra="forbid")` chặn mọi trường cấm):
  - `contact_notes: str` (`min_length=1`, `max_length=2000`)
  - `contact_channel: Literal["PHONE", "EMAIL", "MEETING", "INTERNAL", "OTHER"] = "PHONE"`
  - `entry_type: Literal["CONTACT_NOTE", "CHANGE_COORDINATION"] = "CONTACT_NOTE"`
  - `actual_contact_at: Optional[str] = None`
  - `reason: Optional[str]` (`max_length=500`)
  - `impact_summary: Optional[str]` (`max_length=500`)
  - `version: int` (`ge=1`)
- **`OrderAssignmentSummary`**:
  - `operational_record_code: str`
  - `operational_status: str`
  - `assigned_vehicle_plate: Optional[str] = None`
  - `assigned_vehicle_type: Optional[str] = None`
  - `assigned_driver_code: Optional[str] = None`
  - `assigned_driver_name: Optional[str] = None`
  - `assigned_driver_phone: Optional[str] = None`
  - `schedule_summary: Optional[str] = None`
  - `has_open_issues: bool = False`
  - `is_delayed: bool = False`
  - `open_issues_count: int = 0`
  - `warehouse_lines: List[Dict[str, Any]] = Field(default_factory=list)`
- **`OrderMilestoneItem`**:
  - `stage_code: str`
  - `title: str`
  - `detail: str`
  - `actor_or_source: Optional[str] = None`
  - `occurred_at_display: str`
  - `is_issue_or_delay: bool = False`
- **`OrderFinancialSummary`** (`BR-13` & SRS Mục 4.3):
  - `locked_amount_vnd: int`
  - `approved_surcharges_vnd: int = 0`
  - `total_receivable_vnd: int`
  - `collected_amount_vnd: int = 0`
  - `remaining_amount_vnd: int`
  - `payment_status: Literal["UNPAID", "PARTIALLY_PAID", "PAID", "NOT_APPLICABLE"]`
  - `payment_due_date_display: str`
  - `is_payment_overdue: bool`
- **`ServiceOrderContactNoteItem`**:
  - `id`, `entry_type`, `contact_channel`, `content`, `reason`, `impact_summary`, `previous_note_snapshot`, `actual_contact_at_display`, `actor_username`, `created_at_display`.
- **Mở rộng `ServiceOrderSummaryItem` và `ServiceOrderDetail`**:
  - `ServiceOrderSummaryItem`: bổ sung `payment_status: str`, `total_receivable_vnd: int`, `remaining_amount_vnd: int`, `is_payment_overdue: bool`, `has_open_issues: bool`, `is_delayed: bool`, `assigned_vehicle_plate: Optional[str] = None`, `assigned_driver_name: Optional[str] = None`.
  - `ServiceOrderDetail`: bổ sung `version: int`, `contact_notes: Optional[str] = None`, `contact_updated_by_username: Optional[str] = None`, `contact_updated_at_display: Optional[str] = None`, `assignment: OrderAssignmentSummary`, `financial: OrderFinancialSummary`, `milestones: List[OrderMilestoneItem]`, `contact_history: List[ServiceOrderContactNoteItem]`, `can_update_contact_notes: bool = False`, `change_policy_notice: str`, `can_dsp_reschedule_hint: bool = False`.

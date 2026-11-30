# Data Model: Hủy Đơn Trước Thực Hiện Có Kiểm Soát (SAL-09)

**Feature**: `021-pre-execution-order-cancellation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/021-pre-execution-order-cancellation/spec.md)

## 1. Mở Rộng & Thực Thể Mới (SQLAlchemy ORM / SQLite)

### 1.1. Mở rộng `ServiceOrder` (`src/models/service_order.py` — Bảng `service_orders`)

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `cancelled_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Quản lý `MGR` chốt hủy đơn (`BR-17`) |
| `cancelled_by_username` | `String(50)`, NULLABLE | Snapshot username người hủy |
| `cancelled_at` | `DateTime`, NULLABLE, UTC naive | Thời điểm hủy đơn (dùng mốc công khai `PUB-04`, không lộ lý do) |
| `cancellation_reason` | `String(500)`, NULLABLE | Lý do hủy nội bộ bắt buộc của `MGR` (`BR-15` / `BR-17`, cấm lộ ra `PUB-04`) |

Và mở rộng `ServiceOrderAuditAction` + `ck_service_order_audit_action_valid`:
- `CANCELLATION_REQUESTED = "CANCELLATION_REQUESTED"`
- `CANCELLATION_REQUEST_REJECTED = "CANCELLATION_REQUEST_REJECTED"`
- `CANCELLED = "CANCELLED"` (đã có sẵn)

### 1.2. Thực thể mới `ServiceOrderCancellationRequest` (`src/models/order_cancellation.py` — Bảng `service_order_cancellations`)

Lưu đề nghị hủy từ `SAL` theo mẫu `TPL-SAL-002` và quyết định xử lý của `MGR` (`BR-17`):

| Trường | Kiểu & Ràng Buộc | Mô Tả |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Khóa chính |
| `cancellation_code` | `String(30)`, UNIQUE, NOT NULL, INDEX | Mã đề nghị duy nhất (`CAN-YYYYMMDD-XXXXXX`, `BR-01`) |
| `service_order_id` | `Integer`, FK `service_orders.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Đơn dịch vụ được đề nghị hủy |
| `status` | `String(30)`, NOT NULL, DEFAULT `'PENDING_REVIEW'`, `CHECK IN ('PENDING_REVIEW', 'APPROVED_CANCELLED', 'REJECTED')`, INDEX | Trạng thái xử lý đề nghị hủy |
| `reason` | `String(500)`, NOT NULL | Lý do đề nghị hủy (`3..500` ký tự) |
| `impact_summary` | `String(500)`, NULLABLE | Tóm tắt trao đổi khách hàng / ảnh hưởng nguồn lực (`TPL-SAL-002`) |
| `requested_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Nhân viên `SAL` đề nghị |
| `requested_by_username` | `String(50)`, NOT NULL | Snapshot người đề nghị |
| `requested_at` | `DateTime`, NOT NULL, UTC naive, INDEX | Thời điểm gửi đề nghị |
| `reviewed_by_user_id` | `Integer`, FK `users.id` (`ON DELETE SET NULL`), NULLABLE | Quản lý `MGR` xử lý |
| `reviewed_by_username` | `String(50)`, NULLABLE | Snapshot `MGR` xử lý |
| `review_notes` | `String(500)`, NULLABLE | Lý do quyết định / từ chối của `MGR` |
| `reviewed_at` | `DateTime`, NULLABLE, UTC naive | Thời điểm xử lý |
| `version` | `Integer`, NOT NULL, DEFAULT `1` | Khóa lạc quan |

## 2. Pydantic Schemas (`src/schemas/order_cancellation.py` & `src/schemas/service_order.py`)

- **`OrderCancellationProposalRequest`**:
  - `reason: str` (`min_length=3`, `max_length=500`)
  - `impact_summary: Optional[str]` (`max_length=500`)
- **`OrderCancellationConfirmRequest`**:
  - `reason: str` (`min_length=3`, `max_length=500`)
  - `version: int` (`ge=1`)
- **`OrderCancellationRejectRequest`**:
  - `review_notes: str` (`min_length=3`, `max_length=500`)
  - `version: int` (`ge=1`)
- **`OrderCancellationRequestItem`**:
  - `id`, `cancellation_code`, `order_code`, `reason`, `impact_summary`, `status`, `requested_by_username`, `requested_at_display`, `reviewed_by_username`, `review_notes`, `reviewed_at_display`, `version`, `can_review: bool = False`.
- **Mở rộng `ServiceOrderDetail`** (`src/schemas/service_order.py`):
  - `cancelled_by_username: Optional[str] = None`
  - `cancelled_at_display: Optional[str] = None`
  - `cancellation_reason: Optional[str] = None`
  - `cancellation_requests: List[OrderCancellationRequestItem] = Field(default_factory=list)`
  - `can_request_cancellation: bool = False` (true khi là `SAL` và đơn đủ điều kiện `BR-15` + chưa có đề nghị `PENDING_REVIEW`)
  - `can_cancel_order: bool = False` (true khi là `MGR` và đơn đủ điều kiện `BR-15`)
  - `cancellation_block_reason: Optional[str] = None` (lý do giải thích tại sao không thể hủy chuẩn `BR-15` nếu không thỏa điều kiện)

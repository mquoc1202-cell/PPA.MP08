# Research: WHS-06 — Kết thúc dịch vụ kho (Warehouse Lot Completion)

**Feature Branch**: `032-warehouse-lot-completion`  
**Researched**: 2026-11-29  
**Researcher**: speckit-plan agent

---

## 1. Trạng thái codebase hiện tại

### 1.1 `WarehouseLot` model (`src/models/warehouse_lot.py`)

**Kết luận**: Model đã có `WarehouseLotStatus.COMPLETED`, `version` (CAS), `updated_at`, nhưng **THIẾU** toàn bộ các trường lưu vết hoàn tất:

| Trường cần thêm | Kiểu | Nullable | Ghi chú |
|---|---|---|---|
| `completed_at` | `DateTime` | nullable | UTC naive, hiển thị theo HCM |
| `completed_by_user_id` | `Integer FK users.id` | nullable | SET NULL khi user bị xoá |
| `completed_by_username` | `String(50)` | nullable | Snapshot tại thời điểm đóng |
| `completion_note` | `String(1000)` | nullable | NFR-12 sanitized, max 1000 ký tự |
| `completion_idempotency_key` | `String(80)` | nullable, indexed | Chống double-submit |

**Hiện có**: `preparation_idempotency_key` (String 80) + `first_inbound_at` — làm mẫu tham chiếu.

---

### 1.2 `WarehouseLotAuditLog` / `WarehouseAuditAction` (`src/models/warehouse_lot_audit.py`)

**Kết luận**: `LOT_COMPLETED` **ĐÃ TỒN TẠI** trong enum `WarehouseAuditAction` và trong `CheckConstraint ck_warehouse_lot_audit_action_valid`.

> Không cần thêm action mới vào bảng audit lot.

---

### 1.3 `ServiceOrderAuditAction` / `ServiceOrderAuditLog` (`src/models/service_order.py`)

**Kết luận**: Enum `ServiceOrderAuditAction` **KHÔNG CÓ** `LOT_COMPLETED` hay `WAREHOUSE_LOT_COMPLETED`. Check constraint `ck_service_order_audit_action_valid` cũng không có.

**Các action hiện có**: `CREATED_CONFIRMED`, `NOTE_UPDATED`, `CONTACT_NOTE_UPDATED`, `SURCHARGE_REQUESTED`, `SURCHARGE_APPROVED`, `SURCHARGE_REJECTED`, `CANCELLATION_REQUESTED`, `CANCELLATION_REQUEST_REJECTED`, `CANCELLED`.

**Quyết định**: Thêm `WAREHOUSE_LOT_COMPLETED = "WAREHOUSE_LOT_COMPLETED"` vào enum và cập nhật check constraint SQLite (migration bằng Alembic hoặc schema rebuild tại test).

> **Decision**: Add `WAREHOUSE_LOT_COMPLETED` to `ServiceOrderAuditAction` + check constraint.  
> **Rationale**: Đảm bảo audit trail đầy đủ BR-17 trên `ServiceOrderAuditLog`, nhất quán với pattern của `WarehouseLotAuditLog`.  
> **Alternatives considered**: Dùng action `NOTE_UPDATED` để ghi tạm — bị loại vì sai ngữ nghĩa.

---

### 1.4 `WarehouseRepository` (`src/repositories/warehouse_repo.py`)

**Các method hiện có**:
- `update_lot_with_version_lock(lot_id, expected_version, values)` → bool (CAS update, **bảo vệ COMPLETED/CANCELLED**)
- `add_audit_log(warehouse_lot_id, action, previous_status, new_status, actor_*, change_summary, created_at)` → `WarehouseLotAuditLog`
- `get_linked_order(warehouse_lot_id)` → `Optional[ServiceOrder]`
- `get_by_lot_code(lot_code)` → `Optional[WarehouseLot]`

**THIẾU** (cần thêm):
- `get_completion_readiness_data(lot_id)` → aggregate: danh sách lines có stock > 0, DRAFT inbound codes, DRAFT outbound codes, PENDING adj codes, PENDING surcharge codes
- `confirm_completion_with_version_lock(lot_id, expected_version, completion_values)` → bool (CAS atomic update với `status=COMPLETED`)
- `sync_order_completed_warehouse(service_order_id)` → bool (UPDATE ServiceOrder.status → COMPLETED)
- `get_lot_by_idempotency_key(completion_idempotency_key)` → `Optional[WarehouseLot]`

**Quyết định**: Giữ pattern của `update_lot_with_version_lock` + thêm method chuyên biệt cho completion (không tái sử dụng generic update vì cần kiểm tra guard `IN_STORAGE` chứ không chỉ `notin COMPLETED/CANCELLED`).

---

### 1.5 `WarehouseService` (`src/services/warehouse_service.py`)

**Các method hiện có**:
- `get_lot_detail(lot_code, actor_role)` → `WarehouseLotDetail`
- `_to_detail(lot, order, actor_role, idempotent_replay)` → `WarehouseLotDetail`
- `_evaluate_edit_permissions(lot)` → đã block khi `COMPLETED`
- `_assert_whs_write(actor_role)` → raise `PermissionDeniedError` nếu không phải WHS
- `_assert_read_access(actor_role)` → cho phép WHS/MGR/SAL/DSP
- `_format_hcm(dt)` → hiển thị Asia/Ho_Chi_Minh

**THIẾU** (cần thêm):
- `get_completion_readiness(lot_code, actor_role)` → `WarehouseLotCompletionReadiness`
- `complete_lot(lot_code, payload, actor_user_id, actor_username, actor_role)` → `WarehouseLotDetail`

**Quyết định**: Thêm 2 method mới vào `WarehouseService` — không tạo service riêng để tránh over-engineering (Constitution Principle V: Simplicity).

---

### 1.6 Surcharge Guard (`src/services/surcharge_service.py`)

**Kết luận**: `assert_no_pending_surcharges_for_order(service_order_id, order_code)` đã tồn tại và sẽ được gọi từ `WarehouseService.complete_lot()`.

`create_surcharge()` đã có guard: nếu `live_status in {COMPLETED, CANCELLED}` → raise `BusinessRuleViolationError`. Tức là sau khi WHS-06 đóng, surcharge mới bị block tự động.

**Quyết định**: Reuse `SurchargeService.assert_no_pending_surcharges_for_order()` trong `WarehouseService.complete_lot()`. Không cần thêm guard mới.

---

### 1.7 `WarehouseAdjustmentRepository` (`src/repositories/warehouse_adjustment_repo.py`)

**Kết luận**: `count_pending_adjustments(warehouse_lot_id)` ĐÃ TỒN TẠI và trả về số PENDING adjustments.

**Quyết định**: Reuse `WarehouseAdjustmentRepository.count_pending_adjustments()` trong readiness check. Cần thêm method `list_pending_adjustment_codes(warehouse_lot_id)` để trả về danh sách mã PENDING (US2 hiển thị chi tiết).

---

### 1.8 Inbound/Outbound DRAFT count

**Kết luận**: Không có `count_draft_*` method trong `WarehouseInboundRepository` hay `WarehouseOutboundRepository`. Chỉ có `list_by_lot_id()`.

**Quyết định**: Thêm:
- `WarehouseInboundRepository.count_draft_by_lot(lot_id)` → int
- `WarehouseInboundRepository.list_draft_codes_by_lot(lot_id)` → List[str]  
- `WarehouseOutboundRepository.count_draft_by_lot(lot_id)` → int
- `WarehouseOutboundRepository.list_draft_codes_by_lot(lot_id)` → List[str]

---

### 1.9 API Layer (`src/api/v1/warehouse.py`)

**Endpoints hiện có**:
- `GET /api/v1/warehouse/orders-pending`
- `GET /api/v1/warehouse/lots`
- `GET /api/v1/warehouse/lots/{lot_code}`
- `POST /api/v1/warehouse/lots`
- `PATCH /api/v1/warehouse/lots/{lot_code}`
- `POST /api/v1/warehouse/lots/{lot_code}/lines`
- `PATCH /api/v1/warehouse/lots/{lot_code}/lines/{line_id}`

**Cần thêm**:
- `GET /api/v1/warehouse/lots/{lot_code}/completion-readiness`
- `POST /api/v1/warehouse/lots/{lot_code}/complete`

---

### 1.10 SSR Layer (`src/web/warehouse.py`)

**Routes hiện có**:
- `GET /warehouse-lots`
- `POST /warehouse-lots/create`
- `GET /warehouse-lots/{lot_code}`
- `POST /warehouse-lots/{lot_code}/update`
- `POST /warehouse-lots/{lot_code}/lines`
- `POST /warehouse-lots/{lot_code}/lines/{line_id}/update`

**Cần thêm**:
- `GET /warehouse-lots/{lot_code}/close` → readiness checklist page
- `POST /warehouse-lots/{lot_code}/close` → submit completion

---

### 1.11 Schemas (`src/schemas/warehouse.py`)

**`WarehouseLotDetail` hiện có**:
- `open_draft_receipt_count: int = 0`
- `open_draft_outbound_count: int = 0`
- `pending_adjustment_count: int = 0`
- `can_edit_lot: bool = False`
- `can_add_line: bool = False`

**THIẾU** (cần thêm vào `WarehouseLotDetail`):
- `can_close_lot: bool = False` — WHS khi IN_STORAGE, không có blocker
- `completed_at_display: Optional[str] = None` — format HCM timezone
- `completed_by_username: Optional[str] = None`
- `completion_note: Optional[str] = None`
- `pending_surcharge_count: int = 0` — để hiển thị badge trên detail page

**Cần tạo mới**:
- `WarehouseLotCompletionReadiness` — DTO readiness checklist
- `WarehouseLotCompleteRequest` — input đóng lô

---

### 1.12 Test coverage hiện tại

**Test files liên quan**:
- `tests/unit/test_warehouse_lot_service.py` — unit test WHS-01..05
- `tests/contract/test_warehouse_lot_api.py` — contract test API
- `tests/integration/test_warehouse_lot_workflow.py` — E2E workflow

**Cần extend** mỗi file với WHS-06 cases.

---

## 2. Quyết định kỹ thuật tổng hợp

| Vấn đề | Quyết định | Lý do |
|---|---|---|
| `LOT_COMPLETED` trong `WarehouseAuditAction` | Đã có, không cần thêm | Đã được định nghĩa từ WHS-01 |
| `WAREHOUSE_LOT_COMPLETED` trong `ServiceOrderAuditAction` | Thêm mới | BR-17 yêu cầu audit cả ServiceOrder |
| Completion fields trên `WarehouseLot` | Thêm 5 trường mới | Lưu vết bất biến theo spec |
| Service layer | Thêm 2 method vào `WarehouseService` | No over-engineering (Constitution V) |
| Repo layer | Thêm vào repo hiện có + add_audit_log cho ServiceOrder | ACID, pattern nhất quán |
| Surcharge guard | Reuse `assert_no_pending_surcharges_for_order` | DRY |
| Adjustment count | Reuse `count_pending_adjustments`, thêm `list_pending_adjustment_codes` | Lấy mã để hiển thị US2 |
| Inbound/Outbound draft | Thêm `count_draft_by_lot` + `list_draft_codes_by_lot` | US2 hiển thị mã DRAFT |
| Idempotency | `completion_idempotency_key` trên model + check trước khi process | NFR-05 |
| CAS | Dùng `version` trên `WarehouseLot` | Đã có sẵn, pattern WHS-01..05 |
| `ServiceOrder.add_audit_log` | Thêm trong `WarehouseRepository` với `ServiceOrderAuditLog` | Atomic cùng transaction |
| Template thừa kế | `{% extends "base.html" %}` | Constitution VI |

---

## 3. Rủi ro đã phát hiện & biện pháp

| Rủi ro | Biện pháp |
|---|---|
| Race condition: 2 WHS đóng lô cùng lúc | CAS `version` + `confirm_completion_with_version_lock` → chỉ 1 thành công |
| Double submit từ cùng phiên | `completion_idempotency_key` → replay trả `WarehouseLotDetail` cũ nhất quán |
| Adjustment PENDING vừa được tạo ngay trước khi đóng | Atomic check + lock trong cùng transaction |
| `ServiceOrderAuditLog` check constraint không có `WAREHOUSE_LOT_COMPLETED` | Phải migrate trước khi ghi audit |
| XSS trong `completion_note` | `_clean_safe_text()` validator (pattern WHS-01) + max 1000 ký tự |
| Hiển thị múi giờ | `_format_hcm()` đã có, dùng nhất quán |

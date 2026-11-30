# Data Model: WHS-06 — Kết thúc dịch vụ kho (Warehouse Lot Completion)

**Feature Branch**: `032-warehouse-lot-completion`  
**Created**: 2026-11-29

---

## 1. Thay đổi Schema

### 1.1 Bảng `warehouse_lots` — Thêm trường hoàn tất

**Migration**: Thêm 5 column nullable vào `WarehouseLot` (backward-compatible, no data loss).

```sql
ALTER TABLE warehouse_lots ADD COLUMN completed_at DATETIME;
ALTER TABLE warehouse_lots ADD COLUMN completed_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE warehouse_lots ADD COLUMN completed_by_username VARCHAR(50);
ALTER TABLE warehouse_lots ADD COLUMN completion_note VARCHAR(1000);
ALTER TABLE warehouse_lots ADD COLUMN completion_idempotency_key VARCHAR(80);
CREATE UNIQUE INDEX IF NOT EXISTS ix_warehouse_lots_completion_idempotency_key
  ON warehouse_lots (completion_idempotency_key)
  WHERE completion_idempotency_key IS NOT NULL;
```

**SQLAlchemy model additions** (`src/models/warehouse_lot.py`):

```python
completed_at = Column(DateTime, nullable=True)
completed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
completed_by_username = Column(String(50), nullable=True)
completion_note = Column(String(1000), nullable=True)
completion_idempotency_key = Column(String(80), nullable=True, index=True)
```

---

### 1.2 Bảng `service_order_audits` — Thêm action `WAREHOUSE_LOT_COMPLETED`

**Migration**: Cập nhật Check Constraint (SQLite cần recreation; test với in-memory).

**Enum addition** (`src/models/service_order.py`):

```python
class ServiceOrderAuditAction(str, enum.Enum):
    # ... existing values ...
    WAREHOUSE_LOT_COMPLETED = "WAREHOUSE_LOT_COMPLETED"  # WHS-06
```

**Check constraint updated**:

```python
CheckConstraint(
    "action IN ('CREATED_CONFIRMED', 'NOTE_UPDATED', 'CONTACT_NOTE_UPDATED', "
    "'SURCHARGE_REQUESTED', 'SURCHARGE_APPROVED', 'SURCHARGE_REJECTED', "
    "'CANCELLATION_REQUESTED', 'CANCELLATION_REQUEST_REJECTED', 'CANCELLED', "
    "'WAREHOUSE_LOT_COMPLETED')",
    name="ck_service_order_audit_action_valid",
)
```

---

## 2. Pydantic Schemas mới (`src/schemas/warehouse.py`)

### 2.1 `WarehouseLotCompletionReadiness`

Trả về từ `GET /api/v1/warehouse/lots/{lot_code}/completion-readiness`.

```python
class WarehouseLotLineStockItem(BaseModel):
    line_id: int
    item_code: str
    item_description: str
    counting_unit: str
    current_stock_quantity: int

class PendingSurchargeBlocker(BaseModel):
    surcharge_code: str
    description: str
    amount: float

class WarehouseLotCompletionReadiness(BaseModel):
    lot_code: str
    lot_status: str
    order_code: Optional[str] = None
    order_status: Optional[str] = None
    can_complete: bool
    blocker_summary: Optional[str] = None           # Tóm tắt lý do chặn
    # Chi tiết từng blocker (US2)
    lines_with_stock: List[WarehouseLotLineStockItem] = []
    open_draft_inbound_codes: List[str] = []
    open_draft_outbound_codes: List[str] = []
    pending_adjustment_codes: List[str] = []
    pending_surcharge_codes: List[str] = []
```

### 2.2 `WarehouseLotCompleteRequest`

Input body `POST /api/v1/warehouse/lots/{lot_code}/complete`.

```python
class WarehouseLotCompleteRequest(BaseModel):
    version: int = Field(..., ge=1, description="CAS version từ WarehouseLotDetail.version")
    no_more_inbound_confirmed: bool = Field(
        ...,
        description="Phải là True — xác nhận WHS không còn đợt nhận hàng tiếp theo"
    )
    completion_note: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Ghi chú kết thúc, tối đa 1.000 ký tự (NFR-12)"
    )
    idempotency_key: Optional[str] = Field(
        default=None,
        max_length=80,
        description="Khóa chống gửi lặp; nếu trùng với lần trước → replay"
    )

    @field_validator("no_more_inbound_confirmed")
    @classmethod
    def must_be_confirmed(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Bạn phải xác nhận không còn đợt nhận hàng tiếp theo để kết thúc dịch vụ kho.")
        return v

    @field_validator("completion_note")
    @classmethod
    def sanitize_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _clean_safe_text(v.strip(), field_label="Ghi chú kết thúc", min_len=0, max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if len(cleaned) > 80:
            raise ValueError("Khóa chống lặp không được vượt quá 80 ký tự.")
        return cleaned
```

### 2.3 `WarehouseLotDetail` — Thêm trường WHS-06

```python
class WarehouseLotDetail(WarehouseLotSummaryItem):
    # ... existing fields ...
    # WHS-06 additions:
    can_close_lot: bool = False                     # WHS role + IN_STORAGE + no blockers
    completed_at_display: Optional[str] = None      # Formatted Asia/Ho_Chi_Minh
    completed_by_username: Optional[str] = None
    completion_note: Optional[str] = None
    pending_surcharge_count: int = 0                # For badge display
```

---

## 3. Entity: Trạng thái máy (State Machine)

### 3.1 `WarehouseLot.status`

```
WAITING_RECEIPT ──(first GRN POSTED)──► IN_STORAGE ──(WHS-06)──► COMPLETED
                                           │
                                   (SAL-09 / BR-15)
                                           ▼
                                       CANCELLED
```

**Transition WHS-06**: `IN_STORAGE → COMPLETED`  
**Guards (tất cả phải True)**:
1. `lot.status == IN_STORAGE`
2. All `WarehouseLotLine.current_stock_quantity == 0`
3. No `WarehouseInboundReceipt` with `status == DRAFT`
4. No `WarehouseOutboundReceipt` with `status == DRAFT`
5. No `WarehouseAdjustmentReceipt` with `status == PENDING`
6. No `ServiceOrderSurcharge` with `status == PENDING` (linked order)
7. `payload.no_more_inbound_confirmed == True`

### 3.2 `ServiceOrder.status` (liên kết)

```
IN_PROGRESS ──(sync WHS-06)──► COMPLETED
```

**Điều kiện kích hoạt**: `lot.status` chuyển `COMPLETED` và `order.status == IN_PROGRESS`.  
**BR-06**: KHÔNG phụ thuộc `payment_status`.

---

## 4. Entity: `WarehouseLotAuditLog` — record WHS-06

```python
WarehouseLotAuditLog(
    warehouse_lot_id=lot.id,
    action=WarehouseAuditAction.LOT_COMPLETED.value,  # đã có
    previous_status="IN_STORAGE",
    new_status="COMPLETED",
    actor_user_id=actor_user_id,
    actor_username=actor_username,
    actor_role="WHS",
    change_summary=f"Lô kho kết thúc dịch vụ. Xác nhận không còn đợt nhận hàng tiếp theo. "
                   f"Ghi chú: {completion_note or '(không có)'}",
    created_at=now_utc,
)
```

---

## 5. Entity: `ServiceOrderAuditLog` — record WHS-06

```python
ServiceOrderAuditLog(
    service_order_id=order.id,
    action=ServiceOrderAuditAction.WAREHOUSE_LOT_COMPLETED.value,  # thêm mới
    previous_status="IN_PROGRESS",
    new_status="COMPLETED",
    actor_user_id=actor_user_id,
    actor_username=actor_username,
    actor_role="WHS",
    change_summary=f"Đơn kho hoàn tất đồng bộ khi lô {lot.lot_code} kết thúc dịch vụ (WHS-06).",
    created_at=now_utc,
)
```

---

## 6. Validation Rules

| Field | Rule |
|---|---|
| `completion_note` | max 1000 ký tự, XSS-sanitized via `_clean_safe_text()` |
| `idempotency_key` | max 80 ký tự, stripped |
| `no_more_inbound_confirmed` | PHẢI là `True`; `False` → reject |
| `version` | Phải khớp `lot.version` tại thời điểm đọc (CAS) |
| `lot.status` | Phải là `IN_STORAGE` |
| `lines.current_stock_quantity` | Tất cả phải = 0 |
| inbound DRAFT | 0 bản ghi |
| outbound DRAFT | 0 bản ghi |
| adjustment PENDING | 0 bản ghi |
| surcharge PENDING | 0 bản ghi |

---

## 7. Relationships (không thay đổi)

```
WarehouseLot (1) ──── (N) WarehouseLotLine
WarehouseLot (1) ──── (N) WarehouseInboundReceipt
WarehouseLot (1) ──── (N) WarehouseOutboundReceipt
WarehouseLot (1) ──── (N) WarehouseAdjustmentReceipt
WarehouseLot (1) ──── (N) WarehouseLotAuditLog
WarehouseLot (1) ──── (1) ServiceOrder [linked_warehouse_lot_id]
ServiceOrder  (1) ──── (N) ServiceOrderAuditLog
ServiceOrder  (1) ──── (N) ServiceOrderSurcharge
```

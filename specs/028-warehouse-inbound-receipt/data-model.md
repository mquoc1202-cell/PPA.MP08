# Phase 1 Data Model: WHS-02 — Lập và xác nhận phiếu nhập kho

**Feature**: `028-warehouse-inbound-receipt` | **Date**: 2026-11-29  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/spec.md) | **Research**: [research.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/research.md)

## 1. Enumerations

### `InboundReceiptStatus`
- `DRAFT`: Phiếu nháp; có thể chỉnh sửa thông tin, sửa dòng hàng, đính kèm bằng chứng hoặc hủy sang `CANCELLED`. Không thay đổi tồn kho hay trạng thái lô/đơn.
- `POSTED`: Đã xác nhận hạch toán; bất biến vĩnh viễn tại `WHS-02` (mọi điều chỉnh sau này đi qua `WHS-05`). Đã cộng `received_quantity` đúng 1 lần vào tồn kho và `total_received_quantity`.
- `CANCELLED`: Phiếu nháp đã hủy; bất biến, không thể xác nhận hoặc khôi phục.

### `WarehouseAuditAction` (Mở rộng `src/models/warehouse_lot_audit.py`)
Giữ nguyên 8 giá trị `WHS-01` (`LOT_CREATED`, `LOT_PREPARED`, `LOT_UPDATED`, `LINE_ADDED`, `LINE_UPDATED`, `LOT_IN_STORAGE`, `LOT_COMPLETED`, `LOT_CANCELLED`) và bổ sung 4 giá trị `WHS-02`:
- `RECEIPT_DRAFT_CREATED`
- `RECEIPT_DRAFT_UPDATED`
- `RECEIPT_CANCELLED`
- `RECEIPT_POSTED`

---

## 2. Database Entities & Constraints

### A. `WarehouseInboundReceipt` (`warehouse_inbound_receipts`) *[NEW]*
| Column | Type / Constraint | Business Rule |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Định danh nội bộ |
| `receipt_code` | `String(30)`, `UNIQUE`, `NOT NULL`, Index | `GRN-YYYYMMDD-XXXXXX` |
| `warehouse_lot_id` | `Integer`, FK -> `warehouse_lots.id` (`ON DELETE RESTRICT`), `NOT NULL`, Index | Thuộc 1 lô duy nhất |
| `service_order_id` | `Integer`, FK -> `service_orders.id` (`ON DELETE RESTRICT`), `NULLABLE`, Index | Đơn kho liên kết 1-1 |
| `status` | `String(20)`, `NOT NULL`, Default `'DRAFT'`, `CHECK IN ('DRAFT', 'POSTED', 'CANCELLED')`, Index | Máy trạng thái phiếu nhập |
| `received_at` | `DateTime`, `NOT NULL` | Thời điểm thực nhận (UTC naive, input `Asia/Ho_Chi_Minh`) |
| `handover_person` | `String(150)`, `NOT NULL` | Người giao hàng theo `TPL-WHS-001` |
| `cargo_condition` | `String(255)`, `NOT NULL` | Tình trạng hàng khi nhận (`TPL-WHS-001`) |
| `has_discrepancy` | `Boolean`, `NOT NULL`, Default `False` | Đánh dấu có sai khác/thiếu hụt/hư hỏng cần giải trình |
| `discrepancy_reason` | `String(1000)`, `NULLABLE` | Bắt buộc nếu `has_discrepancy=True` hoặc tổng lũy kế > dự kiến (`BR-12`) |
| `notes` | `String(2000)`, `NULLABLE` | Ghi chú chung phiếu nhập |
| `evidence_orig_filename` | `String(255)`, `NULLABLE` | Tên tệp gốc (`PDF`/`JPG`/`PNG`, <= 5 MB per `NFR-07`) |
| `evidence_stored_filename` | `String(255)`, `NULLABLE` | Tên tệp UUID lưu tại `storage/warehouse_evidence/` |
| `evidence_mime_type` | `String(100)`, `NULLABLE` | `application/pdf`, `image/jpeg`, `image/png` |
| `evidence_size_bytes` | `Integer`, `NULLABLE` | Dung lượng thực tế (`> 0` và `<= 5*1024*1024`) |
| `created_by_user_id` | `Integer`, FK -> `users.id` (`SET NULL`), `NULLABLE` | Người lập nháp (`WHS`) |
| `created_by_username` | `String(50)`, `NOT NULL` | Tên đăng nhập người lập |
| `confirmed_by_user_id` | `Integer`, FK -> `users.id` (`SET NULL`), `NULLABLE` | Người xác nhận `POSTED` (`WHS`) |
| `confirmed_by_username` | `String(50)`, `NULLABLE` | Tên đăng nhập người xác nhận |
| `confirmed_at` | `DateTime`, `NULLABLE` | Thời điểm xác nhận `POSTED` |
| `cancelled_by_user_id` | `Integer`, FK -> `users.id` (`SET NULL`), `NULLABLE` | Người hủy `DRAFT` |
| `cancelled_by_username` | `String(50)`, `NULLABLE` | Tên đăng nhập người hủy |
| `cancelled_at` | `DateTime`, `NULLABLE` | Thời điểm hủy `DRAFT` |
| `cancel_reason` | `String(500)`, `NULLABLE` | Lý do hủy phiếu nháp |
| `confirm_idempotency_key` | `String(80)`, `NULLABLE`, Index | Khóa lũy đẳng khi xác nhận `POSTED` (`NFR-05`) |
| `version` | `Integer`, `NOT NULL`, Default `1` | Optimistic Concurrency Control |
| `created_at` | `DateTime`, `NOT NULL` | UTC naive |
| `updated_at` | `DateTime`, `NOT NULL` | UTC naive |

### B. `WarehouseInboundReceiptLine` (`warehouse_inbound_receipt_lines`) *[NEW]*
| Column | Type / Constraint | Business Rule |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Định danh dòng phiếu |
| `inbound_receipt_id` | `Integer`, FK -> `warehouse_inbound_receipts.id` (`ON DELETE CASCADE`), `NOT NULL`, Index | Thuộc phiếu nhập cha |
| `warehouse_lot_line_id` | `Integer`, FK -> `warehouse_lot_lines.id` (`ON DELETE RESTRICT`), `NOT NULL`, Index | Bắt buộc thuộc đúng lô cha |
| `item_code_snapshot` | `String(60)`, `NOT NULL` | Snapshot mã hàng tại thời điểm lập/xác nhận |
| `item_description_snapshot` | `String(300)`, `NOT NULL` | Snapshot mô tả hàng |
| `counting_unit_snapshot` | `String(30)`, `NOT NULL` | Đơn vị đếm khớp 100% với dòng lô (`FAQ-WHS-001`) |
| `planned_quantity_snapshot` | `Integer`, `NOT NULL` | Snapshot số dự kiến trên dòng lô |
| `received_quantity` | `Integer`, `NOT NULL`, `CHECK (received_quantity > 0)` | Số lượng thực nhận đợt này (nguyên dương) |
| `line_condition` | `String(255)`, `NULLABLE` | Tình trạng riêng của dòng hàng |
| `line_notes` | `String(500)`, `NULLABLE` | Ghi chú riêng dòng hàng |

**Unique Constraint**: `UniqueConstraint("inbound_receipt_id", "warehouse_lot_line_id", name="uq_whs_receipt_lot_line")` — chặn chọn trùng cùng một dòng hàng nhiều lần trong 1 phiếu.

### C. Mở rộng Entity hiện hữu (`WHS-01`)
1. `WarehouseLot` (`warehouse_lots`):
   - `first_inbound_at`: `DateTime`, `NULLABLE` — Ghi nhận thời điểm xác nhận phiếu nhập `POSTED` đầu tiên (khi lô chuyển `WAITING_RECEIPT -> IN_STORAGE`).
   - Relationship `inbound_receipts` (`order_by="WarehouseInboundReceipt.created_at.desc(), WarehouseInboundReceipt.id.desc()"`).
2. `WarehouseLotLine` (`warehouse_lot_lines`):
   - `total_received_quantity`: `Integer`, `NOT NULL`, Default `0`, `CHECK >= 0` — Tổng số lượng thực nhận tích lũy từ các phiếu nhập `POSTED` (luôn tách biệt với `planned_quantity` và `current_stock_quantity`).

---

## 3. State Transitions & Atomicity Rules

```text
Phiếu nhập (WarehouseInboundReceipt):
  [New] ──(create_draft: WHS, lot not COMPLETED/CANCELLED, order not COMPLETED/CANCELLED)──► DRAFT
  DRAFT ──(update_draft: WHS, version lock)──► DRAFT (no stock impact)
  DRAFT ──(cancel_draft: WHS, version lock)──► CANCELLED (immutable, audit logged, no stock impact)
  DRAFT ──(confirm_receipt: WHS, atomic tx + _WAREHOUSE_LOCK + conditional update)──► POSTED (immutable for WHS-02; adjustments via WHS-05)
  POSTED ──(confirm_receipt retry / same key)──► POSTED (idempotent no-op, stock untouched!)
  POSTED / CANCELLED ──(update / cancel / confirm CANCELLED)──► ERROR (400 / 409)

Đồng bộ trạng thái Lô & Đơn khi xác nhận POSTED:
  Nếu WarehouseLot.status == 'WAITING_RECEIPT':
      WarehouseLot.status ──► IN_STORAGE (cùng first_inbound_at, version += 1, log LOT_IN_STORAGE)
  Nếu ServiceOrder liên kết ở trạng thái 'CONFIRMED':
      ServiceOrder.status ──► IN_PROGRESS (started_at = now_utc nếu chưa có)
```

---

## 4. Pydantic Contracts (`src/schemas/warehouse_inbound.py` & cập nhật `src/schemas/warehouse.py`)

- **Input Schemas**:
  - `InboundReceiptLineInput`: `warehouse_lot_line_id: int`, `received_quantity: int (gt=0)`, `line_condition: Optional[str]`, `line_notes: Optional[str]`
  - `InboundReceiptDraftRequest`: `received_at: datetime`, `handover_person: str`, `cargo_condition: str`, `has_discrepancy: bool = False`, `discrepancy_reason: Optional[str] = None`, `notes: Optional[str] = None`, `version: Optional[int] = None`, `lines: List[InboundReceiptLineInput] (min_length=1)`
  - `InboundReceiptConfirmRequest`: `version: int`, `idempotency_key: Optional[str] = None`
  - `InboundReceiptCancelRequest`: `version: int`, `cancel_reason: Optional[str] = None`
- **Output Schemas**:
  - `InboundReceiptLineOutput`: `id`, `warehouse_lot_line_id`, `item_code`, `item_description`, `counting_unit`, `planned_quantity`, `received_quantity`, `line_condition`, `line_notes`
  - `InboundReceiptSummaryItem`: `id`, `receipt_code`, `lot_code`, `order_code`, `status`, `received_at_display`, `handover_person`, `cargo_condition`, `has_discrepancy`, `discrepancy_reason`, `has_evidence`, `evidence_filename`, `total_lines`, `created_by_username`, `confirmed_by_username`, `confirmed_at_display`, `version`, `can_edit`, `can_confirm`, `can_cancel`
  - `InboundReceiptDetail`: extends `InboundReceiptSummaryItem` with `received_at_iso`, `notes`, `cancel_reason`, `cancelled_by_username`, `cancelled_at_display`, `evidence_mime_type`, `evidence_size_bytes`, `lines: List[InboundReceiptLineOutput]`, `idempotent_replay: bool = False`
- **Mở rộng `src/schemas/warehouse.py`**:
  - `WarehouseLotLineItem`: thêm `total_received_quantity: int = 0`, `variance_quantity: int = 0` (`total_received_quantity - planned_quantity`).
  - `WarehouseUnitTotalItem`: thêm `total_received_quantity: int = 0`.
  - `WarehouseLotDetail`: thêm `first_inbound_display: Optional[str]`, `open_draft_receipt_count: int = 0`, `can_create_receipt: bool = False`, `inbound_receipts: List[InboundReceiptSummaryItem] = []`.

# Phase 1 Data Model: WHS-03 — Lập và xác nhận phiếu xuất từng phần

**Feature**: `029-warehouse-outbound-release` | **Date**: 2026-11-29  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/spec.md) | **Research**: [research.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/research.md)

## 1. Enumerations

### `OutboundReceiptStatus`
- `DRAFT`: Phiếu xuất nháp; hiển thị tồn kho hiện tại, không trừ và không giữ trước tồn; cho phép chỉnh sửa hoặc hủy sang `CANCELLED`.
- `POSTED`: Đã xác nhận xuất kho; đã trừ đúng `issued_quantity` khỏi tồn hiện tại trong giao dịch nguyên tử; bất biến tại `WHS-03` (mọi điều chỉnh sau chốt đi qua `WHS-05`).
- `CANCELLED`: Phiếu nháp đã hủy; bất biến, không làm thay đổi tồn kho.

### `WarehouseAuditAction` (Mở rộng `src/models/warehouse_lot_audit.py`)
Giữ nguyên 12 giá trị hiện hữu (`WHS-01`, `WHS-02`) và bổ sung 4 giá trị `WHS-03`:
- `RELEASE_DRAFT_CREATED`
- `RELEASE_DRAFT_UPDATED`
- `RELEASE_CANCELLED`
- `RELEASE_POSTED`

---

## 2. Database Entities & Constraints

### A. `WarehouseOutboundReceipt` (`warehouse_outbound_receipts`) *[NEW]*
| Column | Type / Constraint | Business Rule |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Định danh nội bộ |
| `receipt_code` | `String(30)`, `UNIQUE`, `NOT NULL`, Index | `GIN-YYYYMMDD-XXXXXX` |
| `warehouse_lot_id` | `Integer`, FK -> `warehouse_lots.id` (`ON DELETE RESTRICT`), `NOT NULL`, Index | Thuộc 1 lô kho duy nhất |
| `service_order_id` | `Integer`, FK -> `service_orders.id` (`ON DELETE RESTRICT`), `NULLABLE`, Index | Đơn kho 1-1 liên kết |
| `linked_transport_order_id` | `Integer`, FK -> `service_orders.id` (`ON DELETE RESTRICT`), `NULLABLE`, Index | Đơn vận tải liên kết tùy chọn (tối đa 1, cùng khách hàng, chưa `CANCELLED`, lấy tại kho) |
| `linked_transport_order_code` | `String(30)`, `NULLABLE` | Mã đơn vận tải liên kết (`ORD-...`) |
| `status` | `String(20)`, `NOT NULL`, Default `'DRAFT'`, `CHECK IN ('DRAFT', 'POSTED', 'CANCELLED')`, Index | Máy trạng thái phiếu xuất |
| `issued_at` | `DateTime`, `NOT NULL` | Thời điểm xuất hàng (UTC naive, input `Asia/Ho_Chi_Minh`, <= hiện tại + 15p) |
| `recipient_name` | `String(150)`, `NOT NULL` | Người nhận hàng theo `TPL-WHS-001` |
| `destination_unit` | `String(255)`, `NOT NULL` | Điểm nhận / đơn vị nhận theo `TPL-WHS-001` |
| `notes` | `String(2000)`, `NULLABLE` | Ghi chú giao nhận |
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

### B. `WarehouseOutboundReceiptLine` (`warehouse_outbound_receipt_lines`) *[NEW]*
| Column | Type / Constraint | Business Rule |
|---|---|---|
| `id` | `Integer`, PK, AutoIncrement | Định danh dòng phiếu xuất |
| `outbound_receipt_id` | `Integer`, FK -> `warehouse_outbound_receipts.id` (`ON DELETE CASCADE`), `NOT NULL`, Index | Thuộc phiếu xuất cha |
| `warehouse_lot_line_id` | `Integer`, FK -> `warehouse_lot_lines.id` (`ON DELETE RESTRICT`), `NOT NULL`, Index | Bắt buộc thuộc đúng lô cha (`BR-10`) |
| `item_code_snapshot` | `String(60)`, `NOT NULL` | Snapshot mã hàng tại thời điểm lập/cập nhật |
| `item_description_snapshot` | `String(300)`, `NOT NULL` | Snapshot mô tả hàng |
| `counting_unit_snapshot` | `String(30)`, `NOT NULL` | Đơn vị đếm khớp 100% dòng lô (`FAQ-WHS-001`) |
| `issued_quantity` | `Integer`, `NOT NULL`, `CHECK (issued_quantity > 0)` | Số lượng xuất đợt này (nguyên dương) |
| `line_notes` | `String(500)`, `NULLABLE` | Ghi chú riêng của dòng hàng |

**Unique Constraint**: `UniqueConstraint("outbound_receipt_id", "warehouse_lot_line_id", name="uq_whs_outbound_receipt_lot_line")` — chặn chọn trùng cùng một dòng hàng trong 1 phiếu xuất.

### C. Mở rộng Entity hiện hữu (`WHS-01` / `WHS-02`)
1. `WarehouseLotLine` (`warehouse_lot_lines`):
   - `total_issued_quantity`: `Integer`, `NOT NULL`, Default `0`, `CHECK >= 0` — Tổng số lượng đã xuất kho lũy kế từ các phiếu `POSTED`.
2. `WarehouseLot` (`warehouse_lots`):
   - Relationship `outbound_receipts` (`foreign_keys="[WarehouseOutboundReceipt.warehouse_lot_id]"`, `order_by="WarehouseOutboundReceipt.created_at.desc(), WarehouseOutboundReceipt.id.desc()"`).

---

## 3. State Transitions & Atomic Stock Deduction Rules

```text
Phiếu xuất (WarehouseOutboundReceipt):
  [New] ──(create_draft: WHS, lot & order not COMPLETED/CANCELLED, valid optional FREIGHT link)──► DRAFT (stock untouched, NO reservation!)
  DRAFT ──(update_draft: WHS, version lock)──► DRAFT (stock untouched)
  DRAFT ──(cancel_draft: WHS, version lock)──► CANCELLED (immutable, audit logged, stock untouched)
  DRAFT ──(confirm_receipt: WHS, _WAREHOUSE_LOCK + atomic per-line current_stock_quantity >= issued_quantity check)──►
      ├─ Đủ tồn tất cả dòng ─► POSTED (immutable for WHS-03; adjustments via WHS-05; stock -= qty, total_issued += qty, has_transactions=True; lot stays IN_STORAGE even at stock=0!)
      └─ Thiếu tồn bất kỳ dòng nào ─► ROLLBACK toàn phần, giữ nguyên DRAFT, trả HTTP 409 + tồn hiện tại mới nhất
  POSTED ──(confirm_receipt retry / same key)──► POSTED (idempotent no-op, stock untouched!)
  POSTED / CANCELLED ──(update / edit link / cancel / confirm CANCELLED)──► ERROR (400 / 409; WHS-05 notice if POSTED)
```

---

## 4. Pydantic Contracts (`src/schemas/warehouse_outbound.py` & cập nhật `src/schemas/warehouse.py`)

- **Input Schemas**:
  - `OutboundReceiptLineInput`: `warehouse_lot_line_id: int (>0)`, `issued_quantity: int (>0)`, `line_notes: Optional[str]`
  - `OutboundReceiptDraftRequest`: `issued_at: datetime`, `recipient_name: str`, `destination_unit: str`, `linked_transport_order_code: Optional[str] = None`, `notes: Optional[str] = None`, `version: Optional[int] = None`, `lines: List[OutboundReceiptLineInput] (min_length=1)`
  - `OutboundReceiptConfirmRequest`: `version: int (>=1)`, `idempotency_key: Optional[str] = None`
  - `OutboundReceiptCancelRequest`: `version: int (>=1)`, `cancel_reason: Optional[str] = None`
- **Output Schemas**:
  - `OutboundTransportSummary`: `order_code: str`, `trip_reference_code: Optional[str]`, `order_status: str`, `trip_status: Optional[str]`, `pickup_address: Optional[str]`, `delivery_address: Optional[str]` *(strict coordination subset only — no broad customer profile leak)*
  - `OutboundReceiptLineOutput`: `id`, `warehouse_lot_line_id`, `item_code`, `item_description`, `counting_unit`, `issued_quantity`, `live_stock_quantity`, `line_notes`
  - `OutboundReceiptSummaryItem`: `id`, `receipt_code`, `lot_code`, `order_code`, `status`, `issued_at_display`, `recipient_name`, `destination_unit`, `linked_transport_order_code`, `total_lines`, `created_by_username`, `confirmed_by_username`, `confirmed_at_display`, `version`, `can_edit`, `can_confirm`, `can_cancel`
  - `OutboundReceiptDetail`: extends `OutboundReceiptSummaryItem` with `issued_at_iso`, `notes`, `cancel_reason`, `cancelled_by_username`, `cancelled_at_display`, `linked_transport: Optional[OutboundTransportSummary]`, `lines: List[OutboundReceiptLineOutput]`, `non_reserving_notice: str`, `idempotent_replay: bool = False`
- **Mở rộng `src/schemas/warehouse.py`**:
  - `WarehouseLotLineItem`: thêm `total_issued_quantity: int = 0`
  - `WarehouseUnitTotalItem`: thêm `total_issued_quantity: int = 0`
  - `WarehouseLotDetail`: thêm `open_draft_outbound_count: int = 0`, `can_create_outbound: bool = False`, `outbound_receipts: List[OutboundReceiptSummaryItem] = []`

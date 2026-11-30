# Phase 1 Data Model: WHS-05 — Điều chỉnh chứng từ kho đã xác nhận

**Feature**: `031-warehouse-document-adjustment` | **Date**: 2026-11-29  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/spec.md) | **Research**: [research.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/research.md)

## 1. Entities & Database Tables

### A. `WarehouseAdjustmentReceipt` (`warehouse_adjustment_receipts`)

| Field | Type / Constraint | Description & Rules |
|---|---|---|
| `id` | `Integer PK` | Surrogate primary key |
| `adjustment_code` | `String(30) UNIQUE NOT NULL INDEX` | Mã tự cấp `ADJ-YYYYMMDD-XXXXXX`, bất biến (`BR-01`) |
| `warehouse_lot_id` | `Integer FK -> warehouse_lots.id (RESTRICT) NOT NULL INDEX` | Lô hàng thuộc điều chỉnh |
| `service_order_id` | `Integer FK -> service_orders.id (RESTRICT) NULLABLE INDEX` | Đơn dịch vụ `WAREHOUSE` gắn 1-1 với lô (nếu có) |
| `adjustment_type` | `String(30) NOT NULL CHECK IN ('INBOUND_DECREASE', 'OUTBOUND_RETURN')` | Phân loại giảm nhập thừa hoặc hoàn nhập xuất thừa |
| `source_inbound_receipt_id` | `Integer FK -> warehouse_inbound_receipts.id (RESTRICT) NULLABLE INDEX` | Phiếu nhập `POSTED` nguồn khi `INBOUND_DECREASE` |
| `source_inbound_line_id` | `Integer FK -> warehouse_inbound_receipt_lines.id (RESTRICT) NULLABLE INDEX` | Dòng phiếu nhập nguồn |
| `source_outbound_receipt_id` | `Integer FK -> warehouse_outbound_receipts.id (RESTRICT) NULLABLE INDEX` | Phiếu xuất `POSTED` nguồn khi `OUTBOUND_RETURN` |
| `source_outbound_line_id` | `Integer FK -> warehouse_outbound_receipt_lines.id (RESTRICT) NULLABLE INDEX` | Dòng phiếu xuất nguồn |
| `warehouse_lot_line_id` | `Integer FK -> warehouse_lot_lines.id (RESTRICT) NOT NULL INDEX` | Dòng hàng thuộc lô sẽ được cập nhật tồn khi `POSTED` |
| `item_code_snapshot` | `String(60) NOT NULL` | Ảnh chụp mã hàng nguồn tại thời điểm lập |
| `item_description_snapshot` | `String(300) NOT NULL` | Ảnh chụp mô tả hàng |
| `counting_unit_snapshot` | `String(30) NOT NULL` | Ảnh chụp đơn vị đếm (`BR-10`: không cho đổi đơn vị) |
| `adjustment_quantity` | `Integer NOT NULL CHECK > 0` | Số lượng điều chỉnh nguyên dương |
| `status` | `String(20) NOT NULL DEFAULT 'PENDING' CHECK IN ('PENDING', 'POSTED', 'REJECTED') INDEX` | Vòng đời phê duyệt |
| `reason` | `String(1000) NOT NULL` | Lý do đề nghị điều chỉnh (`>= 3` ký tự, lọc XSS `NFR-12`) |
| `evidence_orig_filename` | `String(255) NULLABLE` | Tên gốc tệp bằng chứng (tùy chọn) |
| `evidence_stored_filename` | `String(255) NULLABLE` | Tên file UUID an toàn trên ổ đĩa |
| `evidence_mime_type` | `String(100) NULLABLE` | `application/pdf`, `image/jpeg`, `image/png` |
| `evidence_size_bytes` | `Integer NULLABLE CHECK IS NULL OR (> 0 AND <= 5242880)` | Dung lượng ≤ `5 MB` (`NFR-07`) |
| `requested_at` | `DateTime NOT NULL` | UTC naive (`<= now + 15m`) |
| `requested_by_user_id` | `Integer FK -> users.id (SET NULL) NULLABLE` | User `WHS` đề nghị |
| `requested_by_username` | `String(50) NOT NULL` | Username `WHS` đề nghị |
| `request_idempotency_key` | `String(80) NULLABLE INDEX` | Chống tạo đôi khi submit lặp (`NFR-05`) |
| `decided_by_user_id` | `Integer FK -> users.id (SET NULL) NULLABLE` | User `MGR` quyết định |
| `decided_by_username` | `String(50) NULLABLE` | Username `MGR` quyết định |
| `decided_at` | `DateTime NULLABLE` | UTC naive thời điểm `MGR` duyệt/từ chối |
| `decision_note` | `String(1000) NULLABLE` | Ghi chú phê duyệt hoặc lý do từ chối bắt buộc |
| `decision_idempotency_key` | `String(80) NULLABLE INDEX` | Chống duyệt lặp gây tác động tồn thứ hai (`NFR-05`) |
| `version` | `Integer NOT NULL DEFAULT 1` | Optimistic lock |
| `created_at` / `updated_at` | `DateTime NOT NULL` | UTC naive |

**Source-Consistency CheckConstraint**:
- Khi `adjustment_type = 'INBOUND_DECREASE'`: bắt buộc `source_inbound_receipt_id IS NOT NULL AND source_inbound_line_id IS NOT NULL AND source_outbound_receipt_id IS NULL AND source_outbound_line_id IS NULL`.
- Khi `adjustment_type = 'OUTBOUND_RETURN'`: bắt buộc `source_outbound_receipt_id IS NOT NULL AND source_outbound_line_id IS NOT NULL AND source_inbound_receipt_id IS NULL AND source_inbound_line_id IS NULL`.

### B. Updates to Existing Models

1. `WarehouseAuditAction` & `ck_warehouse_lot_audit_action_valid` (`src/models/warehouse_lot_audit.py`):
   - Thêm: `ADJUSTMENT_REQUESTED`, `ADJUSTMENT_APPROVED`, `ADJUSTMENT_REJECTED`.
2. `WarehouseLot` (`src/models/warehouse_lot.py`):
   - Thêm relationship `adjustment_receipts` (`order_by="WarehouseAdjustmentReceipt.created_at.desc(), WarehouseAdjustmentReceipt.id.desc()"`).
3. `WarehouseLotLine` (`src/models/warehouse_lot.py`): giữ nguyên schema; khi `MGR` phê duyệt `POSTED`:
   - `INBOUND_DECREASE`: `current_stock_quantity -= qty`, `total_received_quantity -= qty` (`WHERE current_stock_quantity >= qty AND total_received_quantity >= qty`)
   - `OUTBOUND_RETURN`: `current_stock_quantity += qty`, `total_issued_quantity -= qty` (`WHERE total_issued_quantity >= qty`)

## 2. State Machine & Domain Arithmetic (`BR-12`, `NEG-13`)

```text
WHS proposes (IN_PROGRESS order, IN_STORAGE lot, POSTED source GRN/GIN)
        │
        ▼
    [PENDING]  ── (stock unchanged, blocks WHS-06 closure)
     │     │
     │     └─ MGR Reject (mandatory reason >= 3 chars) ──► [REJECTED] (stock unchanged)
     │
     └─ MGR Approve (re-checks BR-12 + stock >= qty under lock)
           │
           ▼
       [POSTED]  ──► INBOUND_DECREASE: stock -= qty, total_received -= qty
                 └─► OUTBOUND_RETURN:  stock += qty, total_issued -= qty
```

- **Adjustable Remaining Check**:
  - `already_approved = SUM(adjustment_quantity) WHERE source_line_id == X AND status == 'POSTED'`
  - `remaining_adjustable = source_original_qty - already_approved`
  - Bắt buộc `1 <= adjustment_quantity <= remaining_adjustable` cả lúc lập lẫn lúc duyệt.
- **Negative Stock Prevention (`BR-12`)**:
  - Đối với `INBOUND_DECREASE`, bắt buộc thêm `lot_line.current_stock_quantity >= adjustment_quantity` cả lúc lập lẫn lúc duyệt.

## 3. Pydantic Validation & View Schemas (`src/schemas/warehouse_adjustment.py`)

- `AdjustmentType` (`INBOUND_DECREASE`, `OUTBOUND_RETURN`), `AdjustmentStatus` (`PENDING`, `POSTED`, `REJECTED`).
- `AdjustmentCreateRequest`: `adjustment_type`, `source_receipt_code`, `source_line_id`, `adjustment_quantity` (`> 0`), `requested_at` (`Asia/Ho_Chi_Minh`, `<= now + 15m`), `reason` (`3..1000` ký tự, XSS cleaned `NFR-12`), `idempotency_key`.
- `AdjustmentApproveRequest`: `version` (`>= 1`), `decision_note` (`Optional[str]`, max `1000`), `idempotency_key`.
- `AdjustmentRejectRequest`: `version` (`>= 1`), `decision_note` (`3..1000` ký tự bắt buộc), `idempotency_key`.
- `AdjustmentQueueFilter`: `lot_code`, `status`, `adjustment_type`, `page` (`>= 1`), `page_size` (`1..50`).
- `AdjustableSourceLineOption`: thông tin dòng nguồn (`receipt_code`, `receipt_type`, `receipt_status`, `source_line_id`, `warehouse_lot_line_id`, `item_code`, `item_description`, `counting_unit`, `original_quantity`, `already_adjusted_quantity`, `remaining_adjustable_quantity`, `current_lot_stock_quantity`, `max_allowed_decrease`).
- `AdjustmentSummaryItem` & `AdjustmentDetail`: đầy đủ thông tin chứng từ điều chỉnh, nguồn gốc, số liệu trước/sau/còn lại, bằng chứng, trạng thái khóa, quyền thao tác (`can_approve`, `can_reject`), và `idempotent_replay`.
- `WarehouseDocumentLedgerItem` (`src/schemas/warehouse_inventory.py`): mở rộng `doc_type: Literal["INBOUND", "OUTBOUND", "ADJUSTMENT"]`, kèm `stock_delta_display: Optional[str]` (`+5`, `-20`) và `source_receipt_code: Optional[str]`.

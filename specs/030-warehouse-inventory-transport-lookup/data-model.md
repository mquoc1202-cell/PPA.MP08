# Phase 1 Data Model: WHS-04 — Tra cứu tồn và liên kết vận tải

**Feature**: `030-warehouse-inventory-transport-lookup` | **Date**: 2026-11-29  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/spec.md) | **Research**: [research.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/research.md)

## 1. Persistence Strategy

`WHS-04` không tạo bảng DB mới; toàn bộ truy vấn sử dụng trực tiếp các thực thể đã có từ `WHS-01..WHS-03` (`WarehouseLot`, `WarehouseLotLine`, `WarehouseInboundReceipt`, `WarehouseOutboundReceipt`, `WarehouseLotAuditLog`, `ServiceOrder`, `Trip`, `Customer`), bảo đảm:
- Số liệu `planned_quantity`, `total_received_quantity`, `total_issued_quantity`, `current_stock_quantity`, và `first_inbound_at` đồng bộ thời gian thực.
- Tích hợp sẵn cho `WHS-05` (phiếu điều chỉnh) bổ sung loại bản ghi `ADJUSTMENT` vào `WarehouseDocumentLedgerItem` ở bước tiếp theo.

---

## 2. Read Models & Validation Contracts (`src/schemas/warehouse_inventory.py`)

### A. `WarehouseInventoryFilter` (Query & Sanitization Input)
| Field | Type / Constraint | Validation Rule |
|---|---|---|
| `lot_code` | `Optional[str]`, `max_length=30` | Trim, uppercase, `sanitize_plain_text` (`NFR-12`) |
| `customer_query` | `Optional[str]`, `max_length=120` | Trim, `sanitize_plain_text` (`NFR-12`); khớp tên hoặc mã khách trên lô |
| `inbound_from` | `Optional[date]` | Chuyển về 00:00:00 `Asia/Ho_Chi_Minh` -> UTC naive |
| `inbound_to` | `Optional[date]` | Chuyển về 23:59:59 `Asia/Ho_Chi_Minh` -> UTC naive; MUST satisfy `inbound_from <= inbound_to` |
| `status` | `Optional[str]`, `max_length=20` | Nullable hoặc thuộc `('WAITING_RECEIPT', 'IN_STORAGE', 'COMPLETED', 'CANCELLED')` |
| `transport_order_code` | `Optional[str]`, `max_length=50` | Trim, uppercase, `sanitize_plain_text` (`NFR-12`); khớp `linked_transport_order_code` hoặc `Trip.reference_code` |
| `page` | `int`, Default `1`, `ge=1` | Phân trang (`NFR-06`) |
| `page_size` | `int`, Default `15`, `ge=1`, `le=50` | Phân trang (`NFR-06`) |

### B. `WarehouseInventorySummaryItem` (Danh sách tra cứu tổng hợp)
- `id: int`
- `lot_code: str`
- `order_code: Optional[str]`
- `order_status: Optional[str]`
- `status: str` (`WAITING_RECEIPT | IN_STORAGE | COMPLETED | CANCELLED`)
- `customer_name: str` *(thuộc tính định danh lô kho hiện tại, không trả `tax_code`/`email`/`phone` danh bạ khách hàng mở rộng)*
- `customer_code: Optional[str]`
- `first_inbound_display: Optional[str]`
- `first_inbound_date_display: Optional[str]`
- `has_current_stock: bool`
- `lot_age_days: Optional[int]` *(chỉ tính khi `has_current_stock=True` và `first_inbound_at` không null)*
- `lot_age_label: str` *(VD: `"3 ngày lịch"` hoặc `"0 ngày (nhập trong ngày)"` hoặc `"Chưa nhập kho"` / `"Hết tồn (0)"`)*
- `linked_transport_codes: List[str]` *(danh sách rút gọn mã đơn vận tải gắn từ các phiếu xuất của lô)*
- `unit_totals: List[WarehouseUnitTotalItem]` *(nhóm riêng từng `counting_unit`, tuyệt đối không gộp Kiện + Pallet)*
- `inbound_count: int`
- `outbound_count: int`

### C. `WarehouseDocumentLedgerItem` (Nhật ký chứng từ hợp nhất)
- `doc_type: Literal["INBOUND", "OUTBOUND"]`
- `receipt_code: str` (`GRN-...` hoặc `GIN-...`)
- `status: str` (`DRAFT | POSTED | CANCELLED`)
- `occurred_at_display: str` (`received_at` hoặc `issued_at`)
- `counterparty_summary: str` (`handover_person` hoặc `recipient_name · destination_unit`)
- `linked_transport_order_code: Optional[str]`
- `is_transport_link_locked: bool` (`True` khi `doc_type == 'OUTBOUND'` và `status == 'POSTED'`)
- `total_lines: int`
- `created_by_username: str`
- `confirmed_by_username: Optional[str]`
- `confirmed_at_display: Optional[str]`
- `detail_url: str`

### D. `WarehouseTransportLinkageItem` (Đối chiếu liên kết vận tải – kho tối thiểu đặc quyền)
- `transport_order_code: str`
- `trip_reference_code: Optional[str]`
- `transport_order_status: str`
- `trip_status: Optional[str]`
- `dsp_independent_status_label: str`
- `pickup_address: Optional[str]`
- `delivery_address: Optional[str]`
- `expected_schedule_display: str`
- `outbound_receipts: List[WarehouseLinkedOutboundRef]` *(gồm `receipt_code`, `status`, `issued_at_display`, `total_lines`, `is_link_locked`, `detail_url` — chứng minh 1 đơn vận tải có thể gắn với nhiều phiếu xuất của cùng 1 lô)*
- `coordination_note: str` (*"WHS xác nhận xuất kho và DSP xác nhận nhận hàng bằng các bước kiểm tra độc lập; không tự phân xe hoặc đổi trạng thái chuyến."*)

### E. `WarehouseInventoryDetail` (Chi tiết đối chiếu WHS-04 của 1 lô)
Kế thừa toàn bộ thông tin `WarehouseInventorySummaryItem`, bổ sung:
- `expected_inbound_display: str`
- `expected_outbound_display: str`
- `storage_requirements: Optional[str]`
- `handling_notes: Optional[str]`
- `age_disclaimer: str` (*"Lưu ý: Số ngày lưu hiển thị là tuổi lô (lot age) tính theo ngày lịch từ lần nhập kho đầu tiên cho lô đang còn tồn; đây KHÔNG phải tuổi từng kiện hàng và KHÔNG phải cơ sở tự động tính phí theo FIFO."*)
- `lines: List[WarehouseLotLineItem]` *(có đủ `planned_quantity`, `total_received_quantity`, `total_issued_quantity`, `current_stock_quantity`, `variance_quantity`)*
- `document_ledger: List[WarehouseDocumentLedgerItem]`
- `transport_linkages: List[WarehouseTransportLinkageItem]`
- `audit_logs: List[WarehouseLotAuditItem]`

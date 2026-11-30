# Phase 0 Research: WHS-03 — Lập và xác nhận phiếu xuất từng phần

**Feature**: `029-warehouse-outbound-release` | **Date**: 2026-11-29  
**Prerequisites**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/spec.md), [constitution.md](file:///d:/PPA.MP08_GROUP3/.specify/memory/constitution.md)

## Research Summary & Technical Decisions

### 1. Kiến trúc dữ liệu Phiếu xuất kho & Tồn lũy kế (`POL-WHS-002`, `E2E-03`)
- **Decision**: Tạo hai bảng chuyên biệt `WarehouseOutboundReceipt` (`warehouse_outbound_receipts`, mã `GIN-YYYYMMDD-XXXXXX`) và `WarehouseOutboundReceiptLine` (`warehouse_outbound_receipt_lines`), đồng thời mở rộng `WarehouseLotLine` với cột `total_issued_quantity` (`Integer NOT NULL DEFAULT 0 CHECK >= 0`) và mở rộng `WarehouseAuditAction` với 4 hành động xuất (`RELEASE_DRAFT_CREATED`, `RELEASE_DRAFT_UPDATED`, `RELEASE_CANCELLED`, `RELEASE_POSTED`).
- **Rationale**:
  - Phân tách rõ `planned_quantity` (kế hoạch `WHS-01`), `total_received_quantity` (đã nhập `WHS-02`), `total_issued_quantity` (đã xuất `WHS-03`) và `current_stock_quantity` (tồn khả dụng thực tế) giúp đối chiếu nhập–xuất–tồn minh bạch (`WHS-04`) và làm cơ sở kiểm tra phần có thể điều chỉnh ở `WHS-05`.
  - Việc giữ trạng thái tường minh `DRAFT` cho phép nhiều lệnh xuất được chuẩn bị song song mà không khóa cứng tồn trước khi hàng thực sự lên xe xuất kho.
- **Alternatives considered**: Dùng chung 1 bảng giao dịch đa hình cho cả nhập/xuất — bị loại vì trường nghiệp vụ của nhập (`handover_person`, `cargo_condition`, `has_discrepancy`, `evidence_*`) khác hoàn toàn trường xuất (`recipient_name`, `destination_unit`, `linked_transport_order_id`).

### 2. Nguyên tắc không giữ tồn ở `DRAFT` & Xử lý Cạnh tranh Không Âm Tồn (`NFR-05`)
- **Decision**:
  1. Phiếu `DRAFT` luôn đọc và hiển thị `WarehouseLotLine.current_stock_quantity` mới nhất ngay trên màn hình tạo/xem/sửa, không trừ và không giữ chỗ (non-reserving). Biểu mẫu luôn hiển thị cảnh báo: *"Phiếu nháp chưa trừ tồn và không giữ trước số lượng; tồn kho sẽ được kiểm tra lại tại thời điểm xác nhận POSTED."*
  2. Khi xác nhận `POSTED`, dùng chung `_WAREHOUSE_LOCK` từ `src/services/warehouse_service.py` kết hợp giao dịch nguyên tử:
     - Conditional State Guard trên phiếu: `UPDATE warehouse_outbound_receipts SET status='POSTED', ... WHERE id=:id AND status='DRAFT' AND version=:version`.
     - Conditional Stock Guard trên **từng dòng hàng**:
       `UPDATE warehouse_lot_lines SET current_stock_quantity = current_stock_quantity - :qty, total_issued_quantity = total_issued_quantity + :qty, has_transactions = 1 WHERE id = :line_id AND warehouse_lot_id = :lot_id AND current_stock_quantity >= :qty`.
     - Nếu bất kỳ dòng nào trả `rowcount != 1`: lập tức **`db.rollback()`**, nạp lại tồn kho hiện tại mới nhất trên từng dòng, giữ nguyên phiếu ở trạng thái `DRAFT`, và ném `ConflictError` (`HTTP 409`) kèm chi tiết số tồn mới của từng dòng bị thiếu!
  3. Lũy đẳng (`Idempotent Replay`): nếu phiếu đã ở trạng thái `POSTED` (hoặc trùng `confirm_idempotency_key`), trả `200 OK` (`idempotent_replay=True` ở API, `?already_posted=1` ở SSR) và không trừ tồn lần hai.
- **Rationale**: Ngăn chặn 100% tồn âm và trừ tồn một phần khi 2 điều phối/nhân viên kho cùng bấm xác nhận song song (verified via `ThreadPoolExecutor` trên cả SQLite và RDBMS chuẩn).

### 3. Bảo vệ Quan hệ Lô–Dòng–Đơn (`BR-10`) & Không tự đóng khi tồn về `0`
- **Decision**:
  - Trước khi lưu `DRAFT` hoặc xác nhận `POSTED`, service luôn truy vấn độc lập `WarehouseLot` -> `ServiceOrder` (nếu có liên kết) và kiểm tra mọi `warehouse_lot_line_id` thuộc đúng `lot.id` (nếu thiếu/sai lô -> từ chối toàn phần `400`).
  - Lô và đơn kho ở trạng thái `COMPLETED`/`CANCELLED` bị chặn cả tạo `DRAFT`, sửa `DRAFT` và xác nhận `POSTED`.
  - Khi xác nhận `POSTED` đưa `current_stock_quantity` về `0` trên một phần hoặc toàn bộ các dòng, hệ thống tuyệt đối **không** chuyển `WarehouseLot.status` sang `COMPLETED` (vẫn giữ `IN_STORAGE` và `ServiceOrder.status == 'IN_PROGRESS'`), để `WHS-02` tiếp tục nhận đợt mới cho tới khi `WHS` chủ động kết thúc tại `WHS-06`.
- **Alternatives considered**: Tự động đóng lô khi tổng tồn về `0` — vi phạm rõ tiêu chí SRS (`WHS-03` & `WHS-06`) vì một lô trung chuyển có thể nhập nhiều đợt ngắt quãng (`E2E-03`).

### 4. Liên kết Đơn Vận Tải Tùy Chọn (`WHS-03` & Ranh giới `WHS-04` / `POL-WHS-001`)
- **Decision**:
  - `WarehouseOutboundReceipt.linked_transport_order_id` (`FK -> service_orders.id`, `ON DELETE RESTRICT`, NULLABLE) và `linked_transport_order_code` cho phép gắn tối đa `1` đơn vận tải liên kết (`FREIGHT`) khi lập hoặc cập nhật `DRAFT`.
  - Quy tắc kiểm tra khi gắn (`DRAFT` create/update và re-check lúc `POSTED`):
    1. Đơn tồn tại và có `service_type == 'FREIGHT'`.
    2. Cùng khách hàng: `transport_order.customer_id == lot.customer_id`.
    3. Chưa hủy: `transport_order.status != 'CANCELLED'` và chuyến `Trip` liên kết (nếu có) có `trip.status != 'CANCELLED'`.
    4. Điểm lấy hàng là kho: `trip.pickup_address` (hoặc snapshot địa chỉ lấy hàng của yêu cầu nguồn) chứa từ khóa kho (`"kho"` hoặc `"warehouse"` không phân biệt hoa thường).
  - Sau khi `POSTED`, khóa mọi thay đổi `linked_transport_order_id`. Một đơn vận tải hợp lệ có thể được tham chiếu bởi nhiều phiếu xuất của cùng một lô.
  - Gắn hoặc xác nhận phiếu xuất tuyệt đối **không** tạo đơn vận tải mới, không phân xe/tài xế và không thay đổi `Trip.status` hay `ServiceOrder.status` của đơn vận tải.
  - Chi tiết vận tải hiển thị trên phiếu xuất chỉ cung cấp thông tin giao nhận (`order_code`, `trip_reference_code`, trạng thái vận chuyển, `pickup_address`, `delivery_address`), không mở quyền xem hồ sơ khách hàng toàn hệ thống cho `WHS` (`NFR-01`).

### 5. Di trú SQLite tương thích ngược
- **Decision**: Trong `src/main.py` `lifespan`, tự động bổ sung `total_issued_quantity` vào `warehouse_lot_lines` nếu chưa có, đồng thời nâng cấp `ck_warehouse_lot_audit_action_valid` trên `warehouse_lot_audits` theo cùng mẫu an toàn đã dùng ở `WHS-02` nếu chưa chứa `'RELEASE_POSTED'`.

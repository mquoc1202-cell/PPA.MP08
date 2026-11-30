# Phase 0 Research: WHS-05 — Điều chỉnh chứng từ kho đã xác nhận

**Feature**: `031-warehouse-document-adjustment` | **Date**: 2026-11-29  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/spec.md)

## 1. Kiến trúc lưu trữ chứng từ điều chỉnh & Bất biến chứng từ nguồn (`BR-11`, `BR-12`)

- **Decision**: Bổ sung bảng riêng `warehouse_adjustment_receipts` (`WarehouseAdjustmentReceipt`) với mã chứng từ duy nhất `ADJ-YYYYMMDD-XXXXXX`, liên kết tường minh tới đúng một `WarehouseLot`, `ServiceOrder` (tùy chọn khi tạo standalone test, bắt buộc kiểm tra `IN_PROGRESS` nếu có đơn), `WarehouseLotLine` nguồn, và cặp khóa ngoại nguồn `source_inbound_receipt_id` + `source_inbound_line_id` (khi `adjustment_type='INBOUND_DECREASE'`) hoặc `source_outbound_receipt_id` + `source_outbound_line_id` (khi `adjustment_type='OUTBOUND_RETURN'`).
- **Rationale**:
  - Giữ nguyên 100% các bản ghi `WarehouseInboundReceipt` (`GRN-`) và `WarehouseOutboundReceipt` (`GIN-`) sau `POSTED`, tuyệt đối không sửa/xóa bản gốc (`BR-11`).
  - Ràng buộc SQL `CheckConstraint` bảo đảm một bản ghi điều chỉnh chỉ có đúng một hướng và gắn đúng một chứng từ/dòng nguồn cùng đơn vị đếm (`BR-10`).
  - Mỗi chứng từ điều chỉnh theo tỷ lệ 1-1 với một dòng nguồn giúp kiểm tra chính xác "số lượng gốc − tổng điều chỉnh `POSTED` trước đó" không cần hợp nhiều cấp phức tạp.
- **Alternatives considered**: Tạo thêm bảng dòng con `warehouse_adjustment_lines` nhiều dòng trong một phiếu điều chỉnh. Phương án 1-1 đơn dòng được chọn vì `05_Transshipment_Warehouse.pdf` định rõ `WHS` *"chọn dòng nguồn, số lượng và lý do/bằng chứng"* và giúp khóa/tái kiểm tra từng dòng nguồn đơn giản, minh bạch khi phê duyệt đồng thời.

## 2. Cơ chế tính tồn & đối chiếu số liệu (`BR-11`, `BR-12`, `NEG-13`)

- **Decision**:
  - Khi `WHS` lập đề nghị: chứng từ ở trạng thái `PENDING`, **không** thay đổi `WarehouseLotLine`.
  - Khi `MGR` chấp nhận (`PENDING -> POSTED`): thực hiện nguyên tử dưới khóa `_WAREHOUSE_LOCK` kết hợp optimistic locking (`status='PENDING' AND version=:v`) và SQL điều kiện an toàn trên `warehouse_lot_lines`:
    - `INBOUND_DECREASE`: trừ `adjustment_quantity` khỏi `current_stock_quantity` VÀ `total_received_quantity` (với `WHERE current_stock_quantity >= qty AND total_received_quantity >= qty`).
    - `OUTBOUND_RETURN`: cộng `adjustment_quantity` vào `current_stock_quantity` và trừ `adjustment_quantity` khỏi `total_issued_quantity` (với `WHERE total_issued_quantity >= qty`).
  - Tổng hợp lại bất biến `total_received_quantity - total_issued_quantity == current_stock_quantity` luôn được duy trì nhất quán cho `WHS-01..04`.
- **Rationale**:
  - Trong `WHS-02/WHS-03/WHS-04`, tồn dòng hàng tuân theo `total_received_quantity - total_issued_quantity == current_stock_quantity`, và `variance_quantity = total_received_quantity - planned_quantity`. Khi một phiếu nhập ghi thừa `100 -> giảm 20` hoặc xuất ghi thừa `80 -> hoàn nhập 5`, giá trị ròng thực nhập/thực xuất phản ánh đúng thực tế (`80` / `75`) trong khi dòng chứng từ gốc trên `GRN-` và `GIN-` vẫn giữ nguyên `100` / `80` và chứng từ `ADJ-` ghi rõ mức `(-20)` / `(+5)`.
  - Trong `WHS-04 Document Ledger`, thêm `doc_type='ADJUSTMENT'` với `source_receipt_code` và `stock_delta_display` (`-20` hoặc `+5`), giúp người xem đối chiếu hoàn chỉnh `GRN (+100) - GIN (-80) + ADJ (+5) = 25`.
- **Alternatives considered**: Lưu cột riêng `total_adjusted_in`/`total_adjusted_out` mà không cập nhật `total_received_quantity`/`total_issued_quantity`. Bị bác bỏ vì làm lệch phép tính `total_received - total_issued = current_stock` đang dùng rộng rãi ở `WHS-01..04`.

## 3. Bảo vệ đồng thời, chống duyệt lặp & phân tách vai trò (`NFR-01`, `NFR-05`, `BR-12`)

- **Decision**:
  - Chỉ `WHS` được tạo đề nghị; chỉ `MGR` được chấp nhận/từ chối (`403` cho `WHS` tự duyệt hoặc `MGR` đơn vai trò tự tạo đề nghị, đúng SRS *"MGR không thay thế WHS nếu chưa được gán vai trò đó"*).
  - Dùng chung `_WAREHOUSE_LOCK` toàn cục tiến trình kết hợp CAS `UPDATE ... WHERE id=:id AND status='PENDING' AND version=:v` và `decision_idempotency_key` (nếu `MGR` gửi lại cùng thao tác/cùng key sau khi đã `POSTED`, trả về kết quả `idempotent_replay=True` không trừ/cộng tồn lần thứ hai). Nếu `status` đã là `POSTED` hoặc `REJECTED` nhưng khác thao tác/key, trả `409 Conflict` / `400 BusinessRuleViolationError`.
  - Hai `MGR` duyệt đồng thời hai đề nghị `PENDING` cùng nhắm vào một dòng nguồn: giao dịch vào sau đọc lại tổng `SUM(adjustment_quantity) WHERE status='POSTED'` và `current_stock_quantity` mới nhất trong lock, nếu không đủ điều kiện theo `BR-12` sẽ từ chối an toàn và không chuyển `POSTED`.

## 4. Tái sử dụng kiểm tra bằng chứng `NFR-07` & chuẩn hóa UI `0px`

- **Decision**:
  - Tái sử dụng quy trình kiểm tra magic-bytes (`PDF`, `JPG`, `PNG` tối đa `5 MB`), lưu tên UUID an toàn trong `uploads/warehouse_adjustments/` và tải xuống qua endpoint kiểm tra quyền (`FileResponse` cho `WHS`, `MGR`, `SAL`, `DSP`) từ cơ chế đã kiểm chứng ở `WHS-02`.
  - Tách hoặc dùng helper dùng chung để không trùng lặp logic kiểm tra MIME/kích thước tệp giữa `WHS-02` và `WHS-05`.
  - Toàn bộ màn hình mới (`/warehouse-adjustments`, `/warehouse-lots/{lot_code}/adjustments/new`, `/warehouse-adjustments/{adjustment_code}`) kế thừa `base.html`, `rounded-0` (`0px`), `thead class="table-light"`, `bi-inbox` empty state, giữ nguyên input khi `400`, và hiệu ứng GSAP nhẹ tôn trọng `prefers-reduced-motion`.

## 5. Ràng buộc sẵn sàng cho `WHS-06` & cô lập `PUB-04` (`NEG-15`, `BR-18`)

- **Decision**:
  - Cung cấp phương thức `count_pending_adjustments(warehouse_lot_id)` trên `WarehouseAdjustmentRepository` và hiển thị `pending_adjustment_count` trên `GET /api/v1/warehouse/lots/{lot_code}/adjustments` để `WHS-06` chặn kết thúc lô khi còn đề nghị `PENDING > 0` (`NEG-15`).
  - Không thay đổi bất kỳ phản hồi công khai nào trong `ProgressLookupService` / `public_lookup.py` / `web/public.py`, đồng thời bổ sung test tích hợp khẳng định `PUB-04` không rò rỉ mã `ADJ-`, lý do hoặc quyết định `MGR`.

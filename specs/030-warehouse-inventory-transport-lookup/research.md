# Phase 0 Research: WHS-04 — Tra cứu tồn và liên kết vận tải

**Feature**: `030-warehouse-inventory-transport-lookup` | **Date**: 2026-11-29  
**Prerequisites**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/spec.md), [constitution.md](file:///d:/PPA.MP08_GROUP3/.specify/memory/constitution.md)

## Research Summary & Technical Decisions

### 1. Kiến trúc Read-Model Hợp nhất (Không sinh bảng DB thừa)
- **Decision**: Thực hiện `WHS-04` dưới dạng tầng truy vấn tổng hợp chuyên biệt (`WarehouseInventoryRepository` & `WarehouseInventoryService`) đọc trực tiếp trên các bảng đã chuẩn hóa từ `WHS-01..03` (`warehouse_lots`, `warehouse_lot_lines`, `warehouse_inbound_receipts`, `warehouse_outbound_receipts`, `warehouse_lot_audits`, `service_orders`, `trips`, `customers`).
- **Rationale**: Toàn bộ nguồn sự thật về kế hoạch, nhập kho (`GRN-`), xuất kho (`GIN-`), tồn hiện tại và khóa ngoại vận tải (`linked_transport_order_id`) đã tồn tại với các khóa ngoại và index đầy đủ. Truy vấn trực tiếp giúp số liệu `dự kiến / nhập / xuất / tồn` và `tuổi lô` luôn đồng bộ thời gian thực `100%`, không bao giờ trễ hoặc lệch dữ liệu đồng bộ sang bảng phụ (`KISS`).
- **Alternatives considered**: Tạo bảng materialized view hoặc cache bảng tổng hợp tồn — bị loại vì tăng phức tạp đồng bộ khi nhiều giao dịch cạnh tranh `WHS-02`/`WHS-03`/`WHS-05`.

### 2. Thuật toán Tuổi Lưu Kho Lô (`Lot Age`) theo Ngày Lịch Việt Nam (`POL-WHS-001`, `FAQ-WHS-001`)
- **Decision**:
  - Tuổi lô chỉ được tính khi lô thỏa mãn đồng thời 2 điều kiện: đã có `first_inbound_at` (nhập `POSTED` đầu tiên) **VÀ** có ít nhất một dòng đang còn tồn dương (`current_stock_quantity > 0`).
  - Quy đổi cả `first_inbound_at` (lưu UTC naive trong DB) và thời điểm hiện tại `now_utc` sang múi giờ `Asia/Ho_Chi_Minh`, trích xuất `.date()`, tính: `lot_age_days = max(0, (now_hcm_date - first_hcm_date).days)`.
  - Nếu lô chưa nhập (`first_inbound_at is None`) -> `lot_age_days = None`, hiển thị `"Chưa nhập kho"`. Nếu đã xuất hết tồn về `0` -> `lot_age_days = None`, hiển thị `"Hết tồn (0)"` (nhưng vẫn hiển thị `first_inbound_display` lịch sử để tra soát).
  - Mọi response API và giao diện SSR/PDF bắt buộc gắn chú thích: *"Đây là tuổi lưu kho của lô (lot age), không phải tuổi từng kiện hàng riêng lẻ và không phải cơ sở tự động tính phí FIFO."*
- **Rationale**: Tránh lỗi lệch ngày khi chuyển đổi múi giờ UTC lúc nửa đêm tại Việt Nam (ví dụ nhập 22:00 ngày 28/11 -> vẫn tính `0 ngày` vào 23:30 ngày 28/11 và `1 ngày` vào 08:00 ngày 29/11). Inject được `now_utc` tùy chọn giúp kiểm thử đơn vị tất định `100%`.

### 3. Lọc Đa Tiêu Chí Không Trùng Dòng Lô (`NFR-06`, `NFR-12`)
- **Decision**: Hỗ trợ 5 tiêu chí lọc đồng thời trên `WarehouseInventoryFilter`:
  1. `lot_code`: lọc gần đúng không phân biệt hoa thường trên `WarehouseLot.lot_code`.
  2. `customer_query`: lọc trên `Customer.name` hoặc `Customer.customer_code` của chính lô kho đó (không trả danh sách khách hàng rời).
  3. `inbound_from` / `inbound_to` (`date`): lọc theo `WarehouseLot.first_inbound_at` quy đổi từ `00:00:00` ngày `inbound_from` tới `23:59:59` ngày `inbound_to` giờ `Asia/Ho_Chi_Minh`. Từ chối (`400`) nếu `inbound_from > inbound_to` và giữ nguyên input bộ lọc trên UI.
  4. `status`: lọc trạng thái lô (`WAITING_RECEIPT`, `IN_STORAGE`, `COMPLETED`, `CANCELLED`).
  5. `transport_order_code`: lọc lô bằng truy vấn con `EXISTS` trên `WarehouseOutboundReceipt` (khớp `linked_transport_order_code` hoặc `Trip.reference_code`), bảo đảm một lô có nhiều phiếu xuất cùng trỏ 1 đơn vận tải vẫn chỉ xuất hiện **duy nhất 1 lần** trên danh sách lô phân trang.
- Mọi chuỗi tìm kiếm qua `ServiceRequestService.sanitize_plain_text()` (`NFR-12`) để chống XSS.

### 4. Đối chiếu Vận tải Đa-Phiếu-Một-Đơn & Nguyên tắc Quyền Tối Thiểu (`WHS-04`, `NFR-01`)
- **Decision**:
  - `WarehouseTransportLinkageItem` chỉ trích xuất góc nhìn **điều phối giao nhận tối thiểu** của đơn vận tải `FREIGHT` (`order_code`, `trip_reference_code`, `order_status`, `trip_status`, `pickup_address`, `delivery_address`, `expected_schedule_display`), tuyệt đối loại bỏ `locked_amount_vnd`, thông tin thanh toán, `customer.tax_code`, `customer.email`, `customer.phone`, và không mở quyền cho `WHS` truy cập `/api/v1/sales/customers` hoặc `/sales/customers`.
  - Hiển thị song song 2 trạng thái độc lập: `WHS Outbound Status` (`DRAFT`/`POSTED`/`CANCELLED` + cờ `is_link_locked=True` nếu `POSTED`) và `DSP Transport Status` (`UNASSIGNED`/`ASSIGNED`/`PICKED_UP`/`IN_TRANSIT`/`DELIVERED`/`COMPLETED`), kèm nhãn hướng dẫn `WHS` và `DSP` kiểm tra độc lập.
- **Rationale**: Tuân thủ tuyệt đối `WHS-04` ("WHS xác nhận xuất kho và DSP xác nhận nhận hàng bằng các bước kiểm tra độc lập... không mở quyền xem toàn bộ khách hàng cho WHS") và `NFR-01`.

### 5. Tích hợp UI/UX & Cô lập `PUB-04` (`BR-18`, BMW `0px`)
- **Decision**:
  - Thêm route SSR `/warehouse-lots/inventory` (trang tra cứu tổng hợp `WHS-04`) và `/warehouse-lots/{lot_code}/inventory` (trang đối chiếu dòng hàng, tuổi lô, nhật ký chứng từ & liên kết vận tải) đặt **trước** route `/warehouse-lots/{lot_code}` trong thứ tự định tuyến hoặc router riêng mount trước `web_warehouse_router` để tránh xung đột path parameter `{lot_code}` với chữ `"inventory"`!
  - *(Cực kỳ quan trọng: Trong `src/web/warehouse.py`, có `@router.get("/warehouse-lots/{lot_code}")`! Vì vậy `web_warehouse_inventory_router` MUST được mount TRƯỚC `web_warehouse_router` trong `src/main.py` và `tests/conftest.py`, hoặc dùng `/warehouse-inventory`? Wait — dùng `/warehouse-lots/inventory` rất tự nhiên nếu mount `web_warehouse_inventory_router` TRƯỚC `web_warehouse_router` trong `main.py` & `tests/conftest.py`, HOẶC dùng `/warehouse-inventory` và `/warehouse-inventory/{lot_code}` thì không bao giờ phụ thuộc thứ tự mount!)*
  - **Chọn `/warehouse-inventory` và `/warehouse-inventory/{lot_code}`** (và tương ứng API `/api/v1/warehouse/inventory` & `/api/v1/warehouse/inventory/{lot_code}`): vừa tách khỏi `/warehouse` công khai (`PUB-01`), vừa **không bao giờ xung đột** với `@router.get("/warehouse-lots/{lot_code}")` dù thứ tự router như thế nào!
  - Đồng thời giữ liên kết 2 chiều tiện lợi từ `/warehouse-lots`, `/warehouse-lots/{lot_code}`, và menu điều hướng `base.html` (`Tra Cứu Tồn Kho`).

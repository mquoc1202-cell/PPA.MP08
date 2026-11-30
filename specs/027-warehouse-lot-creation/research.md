# Research Notes: WHS-01 — Tạo lô hàng từ đơn kho (Warehouse Lot Creation & Preparation)

**Feature Branch**: `027-warehouse-lot-creation` | **Date**: 2026-11-29 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/spec.md)

## 1. Tránh xung đột đường dẫn web công khai `/warehouse` (`PUB-01`)

- **Decision**: Gắn toàn bộ giao diện SSR nội bộ cho kho trung chuyển dưới prefix `/warehouse-lots` và JSON API dưới `/api/v1/warehouse/*`, giữ nguyên `/warehouse` cho trang công khai `PUB-01` (`public_warehouse_view` tại [public.py](file:///d:/PPA.MP08_GROUP3/src/web/public.py)).
- **Rationale**: Rà soát thực tế codebase phát hiện `/warehouse` đã được mount tại `src/web/public.py:129`. Việc đặt route nội bộ `/warehouse-lots` (tương tự `/rentals` cho `RNT` và `/sales/orders` cho `SAL`) bảo đảm zero xung đột route với trang public và phản ánh chính xác đối tượng quản lý "Hồ sơ lô kho".
- **Alternatives considered**: Ghi đè `/warehouse` hoặc đẩy vào `/admin/warehouse`: Sẽ làm hỏng test public `PUB-01` hoặc lệch quy ước RESTful của `TRN`/`RNT` (`/trips`, `/rentals`).

## 2. Tương thích ngược với `SAL-06` khi `WarehouseLot` được khởi tạo sẵn vs tạo trực tiếp từ `WHS-01`

- **Decision**:
  - Giữ nguyên khả năng `SAL-06` khởi tạo bản ghi `WarehouseLot` & `WarehouseLotLine` ban đầu khi chốt báo giá ([service_order_service.py](file:///d:/PPA.MP08_GROUP3/src/services/service_order_service.py)), đồng thời bổ sung các cột mới trên `warehouse_lots` (`storage_requirements`, `handling_notes`, `prepared_by_user_id`, `prepared_by_username`, `prepared_at`, `preparation_idempotency_key`, `version`) và trên `warehouse_lot_lines` (`item_code`, `has_transactions`) theo kiểu nullable/default an toàn qua SQLite auto-migration tại `src/main.py`.
  - Khi `WHS-01` gọi `create_or_prepare_lot(...)` cho một `ServiceOrder` loại `WAREHOUSE` chưa `CANCELLED`/`COMPLETED`:
    1. Khóa nghiệp vụ kiểm tra `order_customer_id == order.customer_id` nếu caller có truyền `customer_id`; từ chối ngay nếu sai loại dịch vụ, `CANCELLED`, `COMPLETED`, hoặc cố gán khách khác (`BR-10`).
    2. Nếu đơn chưa gắn `linked_warehouse_lot_id`: tạo mới duy nhất 1 `WarehouseLot` (`WAITING_RECEIPT`) + các dòng hàng với `current_stock_quantity = 0` + ghi `WarehouseLotAuditLog(LOT_CREATED)`.
    3. Nếu đơn đã gắn `WarehouseLot` khung từ `SAL-06` (`prepared_at is None` và chưa có giao dịch): chuẩn hóa mã hàng (`item_code`), cập nhật dòng hàng/yêu cầu bảo quản trên chính lô 1-1 đó (`LOT_PREPARED`, **không tạo lô thứ hai**).
    4. Nếu lô đã `prepared_at is not None` hoặc trùng `preparation_idempotency_key`: trả về chính lô hiện hữu với `idempotent_replay = True` (`NFR-05`), tuyệt đối không phát sinh lô thứ hai kể cả dưới race đồng thời (`_WAREHOUSE_LOCK`).
- **Rationale**: Hợp nhất liền mạch hai điểm chạm `SAL-06` và `WHS-01`, đảm bảo 100% các test hiện tại của `SAL-06`, `SAL-07`, `SAL-09` tiếp tục pass nguyên vẹn mà vẫn đáp ứng đầy đủ tiêu chí tạo mới / chống trùng 1-1 của `WHS-01`.
- **Alternatives considered**: Bắt buộc xóa logic tạo `WarehouseLot` trong `SAL-06`: Gây vỡ backward-compatibility với module `SAL-06` và `SAL-09`.

## 3. Khóa mã hàng & đơn vị đếm sau giao dịch kho + Ranh giới không gộp đơn vị (`POL-WHS-001`, `POL-WHS-002`)

- **Decision**:
  - Thêm cờ `has_transactions: Boolean (default False)` và mã dòng `item_code: String(60)` trên `WarehouseLotLine` (`warehouse_lot_lines`), bảo đảm `item_code` chuẩn hóa uppercase duy nhất trong cùng `warehouse_lot_id`.
  - Khi `line.has_transactions == False` (trước khi dòng được dùng trong phiếu nhập/xuất `WHS-02`/`WHS-03`), `WHS` được phép cập nhật `item_code`, `item_description`, `counting_unit`, `planned_quantity (> 0)`.
  - Khi `line.has_transactions == True`, backend từ chối bất kỳ thay đổi nào vào `item_code` hoặc `counting_unit` (`400 BusinessRuleViolationError`) và hướng dẫn `WHS` tạo dòng hàng mới cho mặt hàng/đơn vị khác qua `POST .../lines`. Mọi dòng mới tạo luôn có `current_stock_quantity = 0`.
  - Bảng tổng hợp tồn dự kiến/thực tế luôn gom nhóm theo từng `counting_unit` riêng (`WarehouseUnitTotalItem`), tuyệt đối không cộng gộp `Kiện` + `Pallet` thành một con số tổng chung.
- **Rationale**: Cưỡng chế đúng nguyên tắc kế thừa từ `WHS-01` đến `WHS-02`..`WHS-05`, ngăn ngừa lệch tồn do đổi đơn vị đếm sau nhập kho.

## 4. Phân quyền (`NFR-01`), Kiểm toán (`BR-17`) và Cô lập `PUB-04` (`BR-18`)

- **Decision**:
  - Tạo bảng nhật ký riêng `warehouse_lot_audits` (`WarehouseLotAuditLog`) để lưu bất biến các hành động `LOT_CREATED`, `LOT_PREPARED`, `LOT_UPDATED`, `LINE_ADDED`, `LINE_UPDATED` kèm actor, vai trò và tóm tắt thay đổi.
  - Chỉ `WHS` được phép gọi API/SSR ghi (`POST /warehouse/lots`, `PATCH /warehouse/lots/{lot_code}`, `POST .../lines`, `PATCH .../lines/{line_id}`). Các vai trò `SAL`, `MGR`, `DSP` được đọc ở chế độ read-only; `FIN`, `ADM`, chưa đăng nhập nhận `401`/`403`.
  - Xác nhận `ProgressLookupService` (`PUB-04`) giữ nguyên cơ chế chỉ chiếu trạng thái tổng quát của đơn kho, không đưa `item_code`, `storage_requirements`, `handling_notes` hay bảng dòng tồn ra công khai (`BR-18`).

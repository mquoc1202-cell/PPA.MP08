# Quickstart Validation Guide: WHS-04 — Tra cứu tồn và liên kết vận tải

**Feature**: `030-warehouse-inventory-transport-lookup`  
**References**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/spec.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/data-model.md), [contracts/warehouse-inventory-api.md](file:///d:/PPA.MP08_GROUP3/specs/030-warehouse-inventory-transport-lookup/contracts/warehouse-inventory-api.md)

## Automated Verification (`pytest`)

```powershell
# Chạy riêng bộ kiểm thử WHS-04
python -m pytest tests/unit/test_warehouse_inventory_service.py tests/contract/test_warehouse_inventory_api.py tests/integration/test_warehouse_inventory_workflow.py -v

# Chạy toàn bộ test suite để bảo đảm không hồi quy WHS-01/02/03
python -m pytest
```

## End-to-End Manual Walkthrough (Uvicorn)

```powershell
python -m uvicorn src.main:app --reload
```

1. Đăng nhập tài khoản **`WHS`** hoặc **`DSP`**.
2. Truy cập **`/warehouse-inventory`** từ thanh điều hướng (*Tra Cứu Tồn Kho*):
   - Lọc kết hợp theo mã lô, từ khóa khách hàng, khoảng ngày nhập đầu, trạng thái `IN_STORAGE` và mã đơn vận tải liên kết (`ORD-...`).
   - Quan sát: các lô còn tồn hiển thị `ngày nhập đầu` và `số ngày lịch đã lưu` kèm thông báo chú thích **tuổi lô (không phải tuổi kiện / không dùng tính phí FIFO)**; bảng tổng hợp tách riêng từng đơn vị đếm (`Kiện`, `Pallet`).
3. Nhấn vào **`/warehouse-inventory/{lot_code}`**:
   - Kiểm tra 4 cột `Dự kiến / Đã nhập / Đã xuất / Tồn hiện tại` trên từng dòng hàng.
   - Kiểm tra phần **Đối Chiếu Liên Kết Vận Tải**: xem 1 đơn vận tải (`FREIGHT`) đang được nhiều phiếu xuất của lô tham chiếu; xác nhận trạng thái xuất kho (`WHS`) và trạng thái chuyến (`DSP`) độc lập nhau; phiếu `POSTED` hiển thị khóa bất biến liên kết; tài khoản `WHS` không xem được danh mục khách hàng toàn hệ thống (`/sales/customers` trả `403`).
4. Kiểm tra **Nhật Ký Chứng Từ Hợp Nhất** (`GRN-` nhập và `GIN-` xuất) và `/docs` có đầy đủ schema `/api/v1/warehouse/inventory*`.

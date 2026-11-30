# Quickstart Validation Guide: WHS-03 — Lập và xác nhận phiếu xuất từng phần

**Feature**: `029-warehouse-outbound-release`  
**References**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/spec.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/data-model.md), [contracts/warehouse-outbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/029-warehouse-outbound-release/contracts/warehouse-outbound-api.md)

## Prerequisites

1. Đã hoàn thành `WHS-01` & `WHS-02` (`WarehouseLot`, `WarehouseLotLine`, `WarehouseInboundReceipt`).
2. Python 3.11+ đã kích hoạt tại thư mục gốc `d:\PPA.MP08_GROUP3`.

## 1. Automated Verification (`pytest`)

```powershell
# Chạy riêng bộ kiểm thử WHS-03
python -m pytest tests/unit/test_warehouse_outbound_service.py tests/contract/test_warehouse_outbound_api.py tests/integration/test_warehouse_outbound_workflow.py -v

# Chạy toàn bộ test suite để đảm bảo không hồi quy WHS-01/02 & các phân hệ khác
python -m pytest
```

**Expected Outcomes**:
- **US1**: Lập `DRAFT` không trừ và không giữ tồn; xác nhận `POSTED` trừ tồn đúng 1 lần; xác nhận lặp trả idempotent; xuất về `0` vẫn giữ lô `IN_STORAGE` và đơn `IN_PROGRESS` (nhập thêm đợt `WHS-02` bình thường).
- **US2**: Hai phiếu cạnh tranh đồng thời (`ThreadPoolExecutor`) không bao giờ làm tồn âm hoặc trừ một phần (`NFR-05`), phiếu thua giữ `DRAFT` và hiển thị tồn mới; `POSTED` khóa sửa/hủy/sửa liên kết (hướng dẫn `WHS-05`); đơn vận tải liên kết chỉ chấp nhận `FREIGHT` cùng khách, chưa `CANCELLED`, điểm lấy tại kho, không tự đổi trạng thái chuyến.
- **US3**: Chặn xuất dòng hàng của lô/khách hàng khác (`BR-10`), ma trận RBAC `WHS` vs `DSP/SAL/MGR` vs `FIN/ADM`/ẩn danh (`NFR-01`), và cô lập `PUB-04` (`BR-18`).

## 2. End-to-End Manual Walkthrough (Uvicorn)

```powershell
python -m uvicorn src.main:app --reload
```

1. Đăng nhập tài khoản **`WHS`**, mở một lô `IN_STORAGE` đã có tồn từ `WHS-02` tại `/warehouse-lots/{lot_code}`.
2. Nhấn **Lập Phiếu Xuất Kho (WHS-03)**:
   - Xác nhận banner hiển thị rõ *"`DRAFT` chưa trừ tồn và không giữ trước số lượng; tồn kho sẽ kiểm tra lại lúc xác nhận `POSTED`"*.
   - Tạo 2 phiếu `DRAFT` song song cùng xuất một dòng vượt tổng tồn khi cộng lại.
   - Xác nhận phiếu 1 `POSTED` -> tồn giảm chính xác; xác nhận tiếp phiếu 2 -> hệ thống chặn (`409`), giữ phiếu 2 ở `DRAFT` và cập nhật số tồn mới trên bảng dòng.
3. Sửa phiếu 2 theo tồn còn lại và xác nhận `POSTED` đưa tồn về `0` -> kiểm tra lô vẫn `IN_STORAGE`, đơn vẫn `IN_PROGRESS`, và lập thêm được phiếu nhập mới (`WHS-02`).
4. Kiểm tra `/docs` xác nhận các endpoints `Transshipment Warehouse Outbound (WHS-03)`.

# Quickstart Validation Guide: WHS-02 — Lập và xác nhận phiếu nhập kho

**Feature**: `028-warehouse-inbound-receipt`  
**References**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/spec.md), [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/data-model.md), [contracts/warehouse-inbound-api.md](file:///d:/PPA.MP08_GROUP3/specs/028-warehouse-inbound-receipt/contracts/warehouse-inbound-api.md)

## Prerequisites

1. Môi trường Python 3.11+ đã kích hoạt cùng toàn bộ dependencies trong dự án.
2. Đã chạy `WHS-01` để sẵn sàng hạ tầng bảng `warehouse_lots`, `warehouse_lot_lines`, `warehouse_lot_audits` và route `/warehouse-lots`.
3. Chạy ứng dụng hoặc test suite từ thư mục gốc repository `d:\PPA.MP08_GROUP3`.

## 1. Automated Verification (`pytest`)

Chạy toàn bộ unit, contract và integration test cho `WHS-02` và hồi quy toàn hệ thống:

```powershell
# Chạy riêng bộ test WHS-02 (sau khi implement)
python -m pytest tests/unit/test_warehouse_inbound_service.py tests/contract/test_warehouse_inbound_api.py tests/integration/test_warehouse_inbound_workflow.py -v

# Kiểm tra không hồi quy WHS-01 & toàn hệ thống
python -m pytest
```

**Expected Outcomes**:
- Unit tests xác nhận: lập `DRAFT` không đổi tồn; xác nhận `POSTED` lần 1 tăng tồn + chuyển `WAITING_RECEIPT -> IN_STORAGE` + chuyển `ServiceOrder` `CONFIRMED -> IN_PROGRESS`; double-submit & `ThreadPoolExecutor` đồng thời chỉ tăng tồn đúng 1 lần; dữ liệu lỗi rollback không cập nhật một phần (`NFR-05`); vượt dự kiến thiếu lý do bị chặn; giữ nguyên `planned_quantity` & giá đơn (`BR-12`); `POSTED` khóa sửa/hủy.
- Contract tests xác nhận: mã trạng thái `201/200/400/401/403/404/409`, kiểm tra magic bytes `PDF/JPG/PNG <= 5 MB` (`NFR-07`), ma trận phân quyền `WHS` vs `SAL/MGR/DSP` vs `FIN/ADM`.
- Integration SSR tests xác nhận: giữ nguyên input khi lỗi HTTP 400, hiển thị đúng phiếu trên chi tiết lô, không rò rỉ thông tin phiếu nhập trên `/tra-cuu` (`BR-18`).

## 2. End-to-End Manual Walkthrough (Uvicorn)

```powershell
python -m uvicorn src.main:app --reload
```

1. Đăng nhập tài khoản vai trò **`WHS`** tại `http://127.0.0.1:8000/login`.
2. Mở **`/warehouse-lots`**, chọn một đơn `CONFIRMED` và tạo/chọn lô đang ở `WAITING_RECEIPT`.
3. Trên trang chi tiết lô `/warehouse-lots/{lot_code}`, nhấn **"Lập Phiếu Nhập Mới (WHS-02)"**:
   - Nhập `received_at`, `handover_person`, `cargo_condition`, chọn 1 dòng hàng và nhập `received_quantity` (nhỏ hơn `planned_quantity`), nhấn **Lưu Nháp (DRAFT)**.
   - Quan sát: phiếu `GRN-...` hiển thị trạng thái `DRAFT`, tồn kho dòng hàng **vẫn bằng `0`**, lô vẫn `WAITING_RECEIPT`.
4. Nhấn **Xác Nhận Phiếu (POSTED)**:
   - Quan sát: phiếu chuyển `POSTED`, nút Sửa/Hủy bị khóa kèm thông báo điều chỉnh qua `WHS-05`, tồn thực tế tăng đúng bằng số nhập, lô chuyển `IN_STORAGE` và đơn kho liên kết chuyển `IN_PROGRESS`.
5. Lập tiếp phiếu nhập đợt 2 sao cho tổng thực nhận vượt số dự kiến:
   - Thử bỏ trống lý do chênh lệch -> xác nhận hệ thống chặn (`400`) và giữ nguyên dữ liệu form.
   - Nhập lý do chênh lệch + đính kèm tệp `PDF`/`JPG`/`PNG <= 5 MB` -> xác nhận `POSTED` thành công; kiểm tra số `planned_quantity` và giá chốt đơn vẫn giữ nguyên.
6. Đăng xuất, tra cứu mã đơn trên **`/tra-cuu`** (`PUB-04`) -> xác nhận chỉ thấy trạng thái chung `Đang thực hiện (IN_PROGRESS)`, không lộ mã `GRN-`, người giao hay lý do chênh lệch.
7. Mở `http://127.0.0.1:8000/docs` -> xác nhận nhóm endpoints `Transshipment Warehouse Inbound (WHS-02)` hiển thị đầy đủ schema.

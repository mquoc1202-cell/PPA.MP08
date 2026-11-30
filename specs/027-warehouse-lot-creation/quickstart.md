# Quickstart Validation Guide: WHS-01 — Tạo lô hàng từ đơn kho

**Feature**: `027-warehouse-lot-creation` | **Date**: 2026-11-29 | **References**: [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/data-model.md), [warehouse-lots-api.md](file:///d:/PPA.MP08_GROUP3/specs/027-warehouse-lot-creation/contracts/warehouse-lots-api.md)

## Prerequisites

- Môi trường Python 3.11+ đã cài đầy đủ packages (`pytest`, `fastapi`, `sqlalchemy`, `httpx`).
- Các module tiền điều kiện `SAL-06`, `SAL-09`, `PUB-04` hoạt động bình thường (`pytest` nền pass 100%).

## End-to-End Validation Scenarios

1. **Scenario 1 — 1-1 Lot Creation, Idempotency & Customer Lock (US1 / MVP)**:
   - Chuẩn bị một đơn dịch vụ loại `WAREHOUSE` ở trạng thái `CONFIRMED`.
   - Đăng nhập `WHS`, gọi `POST /api/v1/warehouse/lots` (hoặc tạo qua `/warehouse-lots`) với `order_code`, mốc nhập/xuất dự kiến, `storage_requirements`, và danh sách dòng (`item_code`, `item_description`, `counting_unit`, `planned_quantity > 0`).
   - **Expected**: Tạo duy nhất 1 hồ sơ lô `WAITING_RECEIPT` gắn đúng khách hàng của đơn, mọi dòng đều có `current_stock_quantity == 0` (`planned_quantity` không tự tăng tồn); tạo lặp hoặc gọi đồng thời `ThreadPoolExecutor` trên cùng đơn kho không tạo lô thứ hai (`meta.idempotent_replay=true` sau khi đã chốt chuẩn bị); gán sai khách hàng hoặc dùng đơn `RENTAL`/`FREIGHT`/`CANCELLED` bị chặn `400`.

2. **Scenario 2 — Pre- vs Post-Transaction Line Management & Unit Separation (US2)**:
   - Trước khi phát sinh giao dịch (`has_transactions=False`), `WHS` cập nhật yêu cầu bảo quản/ghi chú tiếp nhận (`PATCH .../lots/{lot_code}`), sửa `item_code`/`counting_unit`/`planned_quantity` (`PATCH .../lines/{line_id}`) và thêm dòng có đơn vị khác như `Pallet` bên cạnh `Kiện` (`POST .../lines`).
   - **Expected**: Cập nhật thành công; `unit_totals` tách riêng `Kiện` và `Pallet` (không gộp tổng chung). Sau đó đánh dấu 1 dòng `has_transactions=True`: thử đổi `item_code` hoặc `counting_unit` của dòng đó bị chặn `400`, trong khi thêm dòng mới khác loại hàng vẫn thành công với `current_stock_quantity == 0`.

3. **Scenario 3 — Filter/Search List, Storage Notes Preview, RBAC & `PUB-04` Isolation (US3)**:
   - Mở `/warehouse-lots` (lọc theo `status`, `search`, phân trang `NFR-06`) và `/warehouse-lots/{lot_code}` dưới tài khoản `WHS`, `SAL`, `MGR`, `DSP`, `FIN`, `ADM`, và ẩn danh.
   - **Expected**: `WHS` thấy form thao tác + ghi chú bảo quản trước khi nhận hàng; `SAL`/`MGR`/`DSP` xem chỉ đọc (không có nút sửa/tạo, POST trái quyền -> `403`); `FIN`/`ADM` bị chặn `403`; ẩn danh -> `401`/`303`; `PUB-04` tra cứu mã đơn kho không để lộ `item_code`, yêu cầu bảo quản hay tồn dòng hàng (`BR-18`).

## Verification Commands

```powershell
pytest tests/unit/test_warehouse_lot_service.py tests/contract/test_warehouse_lot_api.py tests/integration/test_warehouse_lot_workflow.py -v
pytest
```

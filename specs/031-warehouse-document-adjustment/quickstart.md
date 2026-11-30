# Quickstart Validation Guide: WHS-05 — Điều chỉnh chứng từ kho đã xác nhận

**Feature**: `031-warehouse-document-adjustment` | **Date**: 2026-11-29  
**Plan**: [plan.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/plan.md) | **Contracts**: [warehouse-adjustment-api.md](file:///d:/PPA.MP08_GROUP3/specs/031-warehouse-document-adjustment/contracts/warehouse-adjustment-api.md)

## 1. Prerequisites

- Python 3.11+ virtual environment activated with repository dependencies installed.
- Database schema initialized via `Base.metadata.create_all` (tự động tạo bảng `warehouse_adjustment_receipts` và ràng buộc mới trong môi trường test `pytest`).

## 2. Automated Verification Scenarios (TDD Suite)

```powershell
# 1. Unit tests (BR-12, NEG-13, concurrency, idempotency, NFR-07 evidence)
python -m pytest tests/unit/test_warehouse_adjustment_service.py -v

# 2. Contract API tests (/api/v1/warehouse/adjustments*, RBAC 7 vai trò, 400/403/404/409)
python -m pytest tests/contract/test_warehouse_adjustment_api.py -v

# 3. End-to-End SSR Integration & PUB-04 isolation tests
python -m pytest tests/integration/test_warehouse_adjustment_workflow.py -v

# 4. Full regression suite + WHS-04 ledger continuity
python -m pytest
```

## 3. End-to-End Business Acceptance Walkthrough (`NEG-13`)

1. **Chuẩn bị tồn kho (`WHS`)**: Tạo lô hàng (`WHS-01`), nhập kho `100 Kiện` (`POSTED` `GRN-`, lô `IN_STORAGE`, đơn `IN_PROGRESS`), xuất kho `80 Kiện` (`POSTED` `GIN-`). Tồn hiện tại = `20 Kiện`.
2. **Kiểm tra chặn giảm nhập vượt tồn (`WHS`)**: Truy cập `/warehouse-lots/{lot_code}/adjustments/new`, chọn dòng từ `GRN-` (`100 Kiện`), nhập số lượng giảm `30 Kiện` (`INBOUND_DECREASE`) -> Hệ thống trả `400`, chặn lập đề nghị vì vượt tồn hiện tại (`20 Kiện`) theo `BR-12` và giữ nguyên giá trị nhập.
3. **Lập đề nghị hoàn nhập xuất thừa (`WHS`)**: Chọn dòng từ `GIN-` (`80 Kiện`), chọn `OUTBOUND_RETURN`, số lượng `5 Kiện`, nhập lý do và đính kèm chứng từ hợp lệ (`PDF`/`JPG`/`PNG` ≤ `5 MB`) -> Tạo thành công `ADJ-...` ở trạng thái `PENDING`. Kiểm tra tồn kho vẫn giữ nguyên `20 Kiện`.
4. **Hàng đợi & Phê duyệt (`MGR`)**: Đăng nhập tài khoản `MGR` (không phải `WHS`), vào `/warehouse-adjustments` xem hàng đợi `PENDING`, mở chi tiết `ADJ-...` và nhấn **Chấp nhận (`POSTED`)** -> Tồn tăng từ `20` lên `25 Kiện`; lượng đã điều chỉnh trên dòng xuất nguồn = `5` (còn lại `75`). Duyệt lại cùng `decision_idempotency_key` không làm tồn tăng lên `30`.
5. **Đối chiếu sổ chứng từ hợp nhất (`WHS-04`)**: Mở `/warehouse-inventory/{lot_code}` -> Sổ chứng từ hiển thị đủ `GRN (+100)`, `GIN (-80)`, `ADJ (+5)` và tồn dòng hàng khớp `25 Kiện`.
6. **Kiểm soát phân quyền & cô lập `PUB-04`**: Xác nhận `WHS` không thể gọi endpoint approve/reject (`403`), `MGR` không kiêm `WHS` không thể lập đề nghị (`403`), `FIN`/`ADM` bị chặn (`403`), và `PUB-04` công khai không rò rỉ thông tin `ADJ-`.

# Quickstart Validation Guide: Module RNT-02 — Đổi hoặc bỏ giữ xe

**Feature**: `023-rental-reservation-modification`  
**References**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/spec.md) | [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/data-model.md) | [rental-modification-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/contracts/rental-modification-contract.yaml)

## Prerequisites

1. A `RENTAL` `ServiceOrder` in `CONFIRMED` whose `RentalRecord` has already been reserved (`RESERVED`) via `RNT-01` (assigned to Truck A during `[T1_start, T1_end)`).
2. Additional `ACTIVE` / `MAINTENANCE` / conflicting `FREIGHT` or `RENTAL` candidate trucks for modification testing.

## Validation Scenarios

### Scenario 1: US1 — `DSP` đổi xe khác và dời khung giờ trên cùng xe (`RESERVED` → `RESERVED`)
1. Đăng nhập `DSP`, mở `/rentals/{rental_code}` của hồ sơ đang `RESERVED`.
2. Nhập `reason`, `customer_communication_note`, lọc danh sách xe khả dụng (`mode=modify`), chọn xe B mới và khung giờ mới -> submit đổi giữ xe (`POST .../modify-reservation`).
3. Thử dời khung giờ ngay trên cùng xe B (loại trừ giữ chỗ hiện tại của chính `rental_code`).
4. **Expected Outcome**:
   - `RentalRecord.status == 'RESERVED'`, `assigned_truck_id` và `reserved_start_time`/`reserved_end_time` cập nhật sang giá trị mới, `version` tăng +1.
   - Booking cũ trên xe A chuyển sang `CANCELLED`, có đúng `1` booking `CONFIRMED` mới trên xe B (`service_type='RENTAL'`).
   - `/schedule` hiển thị ngay lịch mới trên xe B và không còn giữ chỗ hiệu lực cũ trên xe A.
   - `RentalAuditLog` có bản ghi `RESERVE_UPDATED` lưu đủ `reason` và `customer_communication_note`.

### Scenario 2: US2 — Không mất booking cũ khi đổi thất bại & bỏ giữ về `UNASSIGNED`
1. Thử đổi hồ sơ `RESERVED` (đang giữ xe B) sang xe `MAINTENANCE`, xe `IN_PROGRESS` (`BR-09`), hoặc xe bị trùng lịch `FREIGHT`/`RENTAL` (`BR-07`), hoặc thua tranh chấp đồng thời đa luồng (`NFR-05`):
   - Trả về `400` hoặc `409 ScheduleConflictError` kèm `conflicting_bookings`.
   - **Xác minh**: xe B và booking `CONFIRMED` cũ hoàn toàn còn nguyên vẹn!
2. Thực hiện bỏ giữ xe (`POST .../release-reservation`) với `reason` & `customer_communication_note` hợp lệ:
   - `RentalRecord.status == 'UNASSIGNED'`, `assigned_truck_id is None`, booking cũ chuyển `CANCELLED`.
   - `ServiceOrder.operational_status == 'UNASSIGNED'` và **`ServiceOrder.status == 'CONFIRMED'`** (chưa bị hủy đơn).
   - Có bản ghi `RentalAuditLog(RESERVE_RELEASED)`. Có thể giữ lại xe mới ngay bằng `RNT-01` hoặc hủy đơn qua `SAL-09`.

### Scenario 3: US3 — Khóa tiền bàn giao, bắt buộc lý do/trao đổi, bất biến giá & RBAC
1. Thử đổi/bỏ giữ trên hồ sơ `UNASSIGNED`, `HANDED_OVER`, `CANCELLED` -> HTTP `400`.
2. Gửi thiếu `reason` hoặc thiếu `customer_communication_note`, hoặc kèm field thương mại (`locked_amount_vnd`, `scope_summary`) -> HTTP `400`/`422`; trên SSR giữ nguyên giá trị đã nhập.
3. Kiểm tra `SAL`, `MGR` chỉ xem lịch sử (`403` khi gọi API/SSR đổi hoặc bỏ giữ); `WHS`, `FIN`, `ADM` (`403`); anonymous (`401`/`303 /login`). `PUB-04` không rò rỉ biển số hay ghi chú trao đổi (`BR-18`).

## Automated Test Commands

```powershell
pytest tests/unit/test_rental_modification_service.py tests/contract/test_rental_modification_api.py tests/integration/test_rental_modification_workflow.py -v
pytest
```

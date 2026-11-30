# Quickstart Validation Guide: Module RNT-01 — Tra cứu và giữ xe

**Feature**: `022-rental-vehicle-reservation`  
**References**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/spec.md) | [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/data-model.md) | [rental-reservation-contract.yaml](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/contracts/rental-reservation-contract.yaml)

## Prerequisites

1. Python 3.11+ environment with dependencies installed (`fastapi`, `sqlalchemy`, `pydantic`, `pytest`).
2. Seeded or fixture users for `DSP`, `SAL`, `MGR`, `WHS`, `FIN`, `ADM`.
3. Existing confirmed `RENTAL` order (`ServiceOrder.status == 'CONFIRMED'` linked to a `RentalRecord` in `UNASSIGNED`) and active `Truck` records (`TRN-01`).

## Validation Scenarios

### Scenario 1: US1 — `DSP` lọc xe khả dụng và giữ xe (`UNASSIGNED` → `RESERVED`)
1. Đăng nhập tài khoản `DSP`, mở `GET /rentals` (hoặc `GET /api/v1/rentals`), chọn hồ sơ thuê `UNASSIGNED` (`CONFIRMED`).
2. Gửi lọc `GET /api/v1/rentals/{rental_code}/available-trucks?truck_type=...&min_capacity_kg=...&start_time=...&end_time=...`.
3. Xác nhận danh sách chỉ trả về xe `ACTIVE` đạt tải trọng và trống lịch.
4. Thực hiện giữ xe (`POST /api/v1/rentals/{rental_code}/reserve` hoặc submit form SSR `POST /rentals/{rental_code}/reserve`).
5. **Expected Outcome**:
   - `RentalRecord.status == 'RESERVED'`, `assigned_truck_id == truck.id`, `reserved_start_time`/`reserved_end_time` lưu chính xác, `version` tăng +1.
   - Có đúng `1` bản ghi `ResourceBooking(resource_type='TRUCK', service_type='RENTAL', reference_code=rental_code, status='CONFIRMED')`; **0** bản ghi `ResourceBooking` cho `DRIVER`.
   - `ServiceOrder.status == 'CONFIRMED'`, `ServiceOrder.operational_status == 'RESERVED'`, giá trị thương mại `locked_amount_vnd` không đổi.
   - Bảng lịch dùng chung `/schedule?resource_type=truck&resource_id={truck_id}` hiển thị booking `RENTAL` vừa tạo.
   - `RentalAuditLog` có bản ghi `RESERVE_CREATED` (`BR-17`).

### Scenario 2: US2 — Chống trùng lịch (`FREIGHT` & `RENTAL`), `BR-08`/`BR-09`, idempotency và cạnh tranh đồng thời (`NFR-05`)
1. Kiểm tra với xe `MAINTENANCE`/`INACTIVE`, xe tải trọng nhỏ hơn `min_capacity_kg`, xe đang giữ lịch `FREIGHT` hoặc `RENTAL` chồng `[start, end)` (`BR-07`), và xe có `ResourceBooking.status == 'IN_PROGRESS'` chưa trả dù `end_time` đã qua (`BR-09`): các xe này bị loại khỏi `available-trucks` và trả HTTP `400` hoặc `409` kèm `conflicting_bookings` nếu cố giữ trực tiếp.
2. Kiểm tra hai khoảng chạm biên `end_A == start_B`: được coi là KHÔNG trùng lịch và giữ thành công.
3. Bấm gửi lặp lại đúng payload đã giữ trên cùng `rental_code`: trả HTTP `200` với `idempotent_replay == true`, giữ nguyên đúng `1` booking.
4. Giả lập hai luồng đồng thời cùng giữ cùng 1 `truck_id` cho 2 hồ sơ thuê khác nhau (hoặc một hồ sơ thuê và một chuyến vận tải) trên khung giờ chồng lấn: duy nhất 1 luồng thành công, luồng còn lại nhận HTTP `409` (`ScheduleConflictError`) và không tạo booking một phần.

### Scenario 3: US3 — Bảo toàn nguồn gốc đơn (`BR-05`), phân quyền (`NFR-01`) & nhật ký (`BR-17`)
1. Thử giữ xe khi `ServiceOrder.status != 'CONFIRMED'` (hoặc `ServiceRequest` / `Quote` chưa xác nhận đơn, hoặc `ServiceOrder.status == 'CANCELLED'`): trả HTTP `400`, không tạo booking.
2. Thử giữ đè xe khác lên `RentalRecord` đang `RESERVED`: trả HTTP `400` yêu cầu thực hiện qua quy trình đổi/bỏ giữ `RNT-02`.
3. Kiểm tra `SAL`, `MGR` truy cập `GET /rentals` và `GET /rentals/{rental_code}` thành công (`200`), không thấy thao tác giữ xe; mọi request của `SAL`, `MGR`, `WHS`, `FIN`, `ADM` tới `available-trucks` hoặc `reserve` trả `403 Forbidden`; anonymous trả `401` (API) hoặc `303 /login` (SSR).

## Automated Test Commands

```powershell
# Dedicated RNT-01 suite (Unit + Contract + Integration)
pytest tests/unit/test_rental_reservation_service.py tests/contract/test_rentals_api.py tests/integration/test_rental_reservation_workflow.py -v

# Full repository regression + OpenAPI smoke check + print scan
pytest
```

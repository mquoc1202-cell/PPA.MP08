# Technical Research: Module RNT-01 — Tra cứu và giữ xe

**Feature Branch**: `022-rental-vehicle-reservation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/spec.md)

## 1. Existing Architecture Reuse (`RentalRecord`, `ResourceBooking`, `ServiceOrder`)

- **Decision**: Reuse `RentalRecord` (`src/models/rental_record.py` — already created automatically on `RENTAL` order confirmation in `SAL-06`), `Truck` (`src/models/truck.py`), `ServiceOrder` (`src/models/service_order.py`), and the shared `ResourceBooking` table (`src/models/booking.py` with `service_type='RENTAL'`, `resource_type='TRUCK'`, `reference_code=rental_code`). Extend `RentalRecord` with optimistic concurrency (`version`), confirmed reservation timestamps (`reserved_start_time`, `reserved_end_time`), and reservation actor metadata (`reserved_by_user_id`, `reserved_by_username`, `reserved_at`), plus a new `RentalAuditLog` (`rental_audit_logs`) table for `BR-17` auditability.
- **Rationale**:
  - Keeping commercial demand fields (`expected_start_time`, `expected_end_time`, `desired_vehicle_type`, `recipient_name`, `recipient_phone`) intact on `RentalRecord` preserves the `SAL-06` locked baseline (`BR-16`, `POL-RNT-001`), while storing actual reserved `[reserved_start_time, reserved_end_time)` enables `DSP` to fine-tune the pre-handover schedule without rewriting commercial history.
  - Because `ResourceBooking` already indexes `(resource_type, resource_id, status, end_time)` across both `ServiceType.FREIGHT` and `ServiceType.RENTAL`, writing `RENTAL` reservations into `ResourceBooking` immediately integrates `/schedule` (`TRN-02`), `DispatchService` (`BR-07`/`BR-08`), `TruckService` maintenance/soft-delete conflict guards, and `OrderCancellationService` (`SAL-09`).
- **Alternatives considered**:
  - *Separate `rental_bookings` table*: Rejected because it violates `BR-07` ("Lịch vận tải và thuê xe kiểm tra trên cùng nguồn dữ liệu") and would cause silent cross-module double-bookings between `FREIGHT` trips and `RENTAL` orders.

## 2. Shared Availability Filtering & `BR-08` / `BR-09` Eligibility Matrix

- **Decision**: Implement `RentalReservationService.search_available_trucks(...)` to evaluate every non-excluded candidate truck deterministically at query time and re-verify inside the reservation write transaction:
  1. `Truck.status == 'ACTIVE'` (`MAINTENANCE` and `INACTIVE` trucks are strictly rejected per `BR-08`).
  2. Weight requirement: if `min_capacity_kg` (> 0) is requested, `Truck.capacity_kg >= min_capacity_kg`.
  3. Optional `truck_type` filter: case-insensitive substring/trimmed match on `Truck.truck_type` so flexible commercial labels (e.g., `"Xe 3.5T"` vs `"Tải thùng 3.5T"`) match accurately when filtering, while keeping unfiltered fallback easy for `DSP`.
  4. Timeframe validation (`BR-07`, SRS Section 5): parse `start_time` / `end_time` (`Asia/Ho_Chi_Minh` local naive converted to UTC naive for storage), require `end_time > start_time`, and require `start_time >= now_utc - 5 minutes` so historical/past reservations cannot be newly created (tolerating minor browser form submission skew).
  5. Shared schedule conflict detection (`BR-07`): query `ResourceBookingRepository.get_overlapping_bookings(ResourceType.TRUCK.value, truck.id, start_utc, end_utc)` checking `start_time < end_utc AND end_time > start_utc` for `status IN ('CONFIRMED', 'IN_PROGRESS')` across **all** `FREIGHT` and `RENTAL` records.
  6. Unreleased / overdue active work detection (`BR-09`): block any truck that currently has an unreleased `IN_PROGRESS` booking (`has_in_progress_booking(ResourceType.TRUCK.value, truck.id)`) OR an active unreturned operational record (`Trip.status IN ('PICKED_UP', 'IN_TRANSIT', 'DELIVERED')` or `RentalRecord.status IN ('HANDED_OVER', 'RETURNED')`) regardless of whether its scheduled `end_time` has already passed.
- **Rationale**: Combines interval math (`BR-07`) with physical vehicle state (`BR-08`, `BR-09`), guaranteeing a truck on the road late (`IN_PROGRESS`) can never be reserved for an upcoming window.
- **Alternatives considered**:
  - *Filtering purely in SQL without `ScheduleConflictError` details*: Rejected because when a direct `POST /reserve` request fails due to concurrency or direct vehicle selection, `DSP` needs structured `conflicting_bookings` (`reference_code`, `service_type`, `start_time`, `end_time`) to select another truck cleanly.

## 3. Concurrency Control, Idempotency & Atomic Transaction (`NFR-05`)

- **Decision**: Guard `RentalReservationService.reserve_vehicle(...)` with:
  1. **Idempotent replay detection**: Before acquiring locks or failing state checks, if `rental.status == 'RESERVED'`, `rental.assigned_truck_id == req.truck_id`, and `rental.reserved_start_time == start_utc and rental.reserved_end_time == end_utc`, return the existing `RentalDetail` with `idempotent_replay=True` (HTTP `200`, zero duplicate `ResourceBooking`).
  2. **Process-level serialization + SQL optimistic lock**: Synchronize the check-and-write critical section with a module-level `threading.RLock()` (essential under SQLite single-writer / multi-thread TestClient or Uvicorn worker concurrency) combined with SQLAlchemy conditional update:
     ```sql
     UPDATE rental_records
     SET status = 'RESERVED', assigned_truck_id = :truck_id, reserved_start_time = :s, reserved_end_time = :e,
         reserved_by_user_id = :uid, reserved_by_username = :uname, reserved_at = :now, version = :v + 1, updated_at = :now
     WHERE id = :id AND version = :v AND status = 'UNASSIGNED'
     ```
  3. Inside the same single database transaction (`commit()` once at end, `rollback()` on any exception): update `rental_records`, insert 1 `ResourceBooking(resource_type='TRUCK', service_type='RENTAL', reference_code=rental.rental_code, status='CONFIRMED')`, sync `ServiceOrder.operational_status = 'RESERVED'`, and insert 1 `RentalAuditLog(action='RESERVE_CREATED')`.
- **Rationale**: Prevents both double-booking races across two `RENTAL` requests or a concurrent `FREIGHT` dispatch + `RENTAL` reserve, and double-click replay duplicates (`SC-03`, `NFR-05`).
- **Alternatives considered**:
  - *ORM-only read-then-set without conditional `WHERE version = :v AND status = 'UNASSIGNED'`*: Rejected due to TOCTOU race conditions under concurrent submissions.

## 4. Source Order Integrity & Role-Based Access (`BR-05`, `NFR-01`)

- **Decision**:
  - Every `RNT-01` operation resolves `RentalRecord` together with its parent `ServiceOrder` (`ServiceOrder.linked_rental_id == RentalRecord.id`). If no `ServiceOrder` exists (`ServiceRequest` / `Quote` only) or `ServiceOrder.status != 'CONFIRMED'`, reject with `BusinessRuleViolationError` (HTTP `400`).
  - Once `RentalRecord.status != 'UNASSIGNED'` (and not an identical idempotent replay), reject further `RNT-01` reservations with `BusinessRuleViolationError` directing `DSP` to `RNT-02` (change/release reservation) rather than overwriting or stacking a second vehicle (`"mỗi đơn thuê chỉ gắn với một xe"`).
  - Enforce backend RBAC via `require_role`: `[DSP, SAL, MGR]` for read views (`/rentals`, `/rentals/{rental_code}`); `[DSP]` strictly for vehicle search & reservation mutations (`/available-trucks`, `/reserve`). `SAL` and `MGR` views remain read-only; no commercial fields (`ServiceOrder.locked_amount_vnd`, lines, scope) can ever be edited through `RNT-01`.
- **Rationale**: Directly enforces `04_Vehicle_Rental.pdf` (`POL-RNT-001`) and `00_Overall_SRS.pdf` Mục 2 & `NFR-01`.

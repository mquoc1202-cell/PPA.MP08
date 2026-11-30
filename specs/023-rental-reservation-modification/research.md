# Technical Research: Module RNT-02 — Đổi hoặc bỏ giữ xe

**Feature Branch**: `023-rental-reservation-modification`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/spec.md)

## 1. Atomic Replacement vs Sequential Cancel-Then-Create (`NFR-05`)

- **Decision**: Execute vehicle/window modification (`RESERVED -> RESERVED`) inside a single ACID database transaction protected by the shared `threading.RLock()` (`_RESERVATION_LOCK` in `src/services/rental_reservation_service.py`), validating **all** target constraints (`BR-05`, `BR-07`, `BR-08`, `BR-09`, `NFR-12`, version check) **before** performing any DB mutation, and cancelling old `ResourceBooking` rows **inline without committing** via `ResourceBookingRepository.cancel_bookings_by_reference_inline(...)` before inserting the replacement `ResourceBooking`.
- **Rationale**: Reusing `ResourceBookingRepository.cancel_bookings_by_reference()` is unsafe for `RNT-02` because it calls `self.db.commit()` internally; if creating or validating the new reservation failed afterward, the previous `CONFIRMED` booking would already be cancelled (`RNT-02` violation: *"không mất booking cũ nếu giữ mới thất bại"*). Validating first + conditional `UPDATE rental_records WHERE id=:id AND version=:v AND status='RESERVED'` + inline booking cancel + inline booking insert + single `commit()` makes failure cleanly roll back to the untouched previous booking.
- **Alternatives considered**:
  - *Mutating the existing `ResourceBooking` row in place*: Rejected because keeping the cancelled historical `ResourceBooking` row (`status='CANCELLED'`) and inserting a new `CONFIRMED` row preserves chronological booking history on the shared resource log while updating `/schedule` identically (active views filter `status IN ('CONFIRMED', 'IN_PROGRESS')`).

## 2. Same-Truck Schedule Rescheduling & Shared Overlap Exclusion (`BR-07`)

- **Decision**: Support `mode="modify"` on `GET /api/v1/rentals/{rental_code}/available-trucks` and in `RentalReservationService.modify_reservation(...)` using `exclude_reference_code=rental.rental_code` when calling `ResourceBookingRepository.get_overlapping_bookings(...)` and `get_unreleased_blocking_bookings(...)`. Also enforce a no-op guard so submitting the exact same `(truck_id, start_time, end_time)` returns a clear validation error (`BusinessRuleViolationError`) instead of polluting audit history.
- **Rationale**: Allows `DSP` to shift or extend the reservation window on the **currently assigned truck** without conflicting against the rental's own old `CONFIRMED` booking, while still rejecting overlaps against any **other** `FREIGHT` or `RENTAL` booking on that truck (`BR-07`) and rejecting any `IN_PROGRESS` job (`BR-09`). Keep default `mode="reserve"` constrained to `UNASSIGNED` so all `RNT-01` behavior and contract tests remain 100% preserved.

## 3. Pre-Handover Release Semantics vs Order Cancellation (`RNT-02` vs `SAL-09`)

- **Decision**: Implement `release_reservation(...)` (`RESERVED -> UNASSIGNED`) to cancel active `RENTAL` bookings inline for `rental_code`, clear `assigned_truck_id`, `reserved_start_time`, `reserved_end_time`, `reserved_by_user_id`, `reserved_by_username`, and `reserved_at`, sync `ServiceOrder.operational_status = 'UNASSIGNED'`, increment `version`, and keep `ServiceOrder.status == 'CONFIRMED'` untouched.
- **Rationale**: Enforces `04_Vehicle_Rental.pdf` (`RNT-02`): *"Bỏ giữ đưa hồ sơ về `UNASSIGNED`, chưa hủy đơn; muốn hủy đơn phải theo `SAL-09`."* Once released, the freed truck immediately disappears from busy ranges in `/schedule` and `available-trucks` for both `FREIGHT` and `RENTAL`, and `DSP` can later reserve another truck via `RNT-01`, or `SAL`/`MGR` can cancel the commercial order via `SAL-09`.

## 4. Mandatory Change Reason, Customer Communication Note & Commercial Immutability (`BR-17`, `POL-RNT-001`)

- **Decision**: Extend `RentalAuditLog` (`rental_audit_logs`) with `customer_communication_note` (`String(1000)`, NULLABLE; idempotently migrated in `src/main.py`), and require both `reason` (`5..500` chars) and `customer_communication_note` (`5..1000` chars) on both modify and release request schemas (`extra="forbid"`). Reject any extra payload keys targeting pricing or scope (`POL-RNT-001`, `SAL-08`).
- **Rationale**: Satisfies `BR-17` and `RNT-02` acceptance criteria cleanly, exposing both `reason` and `customer_communication_note` on `RentalAuditItem` and the rental detail audit trail table.

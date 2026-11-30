# Data Model: Module RNT-02 — Đổi hoặc bỏ giữ xe

**Feature Branch**: `023-rental-reservation-modification`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/023-rental-reservation-modification/spec.md)

## 1. Database Schema Updates & Relationships

### 1.1. Extended `RentalAuditLog` (`src/models/rental_audit.py` — Table `rental_audit_logs`)

Reuses existing `RentalAuditLog` (`RNT-01`) with `RentalAuditAction.RESERVE_UPDATED` and `RentalAuditAction.RESERVE_RELEASED` (already in check constraint), adding one nullable column for customer communication notes (`RNT-02`):

| Field | SQLAlchemy Type | Constraints & Defaults | Description |
| --- | --- | --- | --- |
| `customer_communication_note` | `String(1000)` | NULLABLE | Notes capturing customer agreement/communication for `RNT-02` modify/release actions |

Auto-migration in `src/main.py` MUST idempotently add `customer_communication_note VARCHAR(1000)` to `rental_audit_logs` via `PRAGMA table_info(rental_audit_logs)` when missing.

### 1.2. Existing Entities Reused Without Column Changes

- **`RentalRecord` (`src/models/rental_record.py` — `rental_records`)**:
  - `status`: transitions `RESERVED -> RESERVED` (modify) or `RESERVED -> UNASSIGNED` (release).
  - `assigned_truck_id`, `reserved_start_time`, `reserved_end_time`, `reserved_by_user_id`, `reserved_by_username`, `reserved_at`: updated on modify; cleared back to `NULL` on release (while original `expected_start_time`/`expected_end_time` remain preserved per `BR-16`).
  - `version`: incremented (`version + 1`) on every modify/release for optimistic concurrency locking.
- **`ResourceBooking` (`src/models/booking.py` — `resource_bookings`)**:
  - Existing `CONFIRMED` booking row(s) for `reference_code == RentalRecord.rental_code` transition inline to `BookingStatus.CANCELLED.value` (`cancel_bookings_by_reference_inline`).
  - On modify (`RESERVED -> RESERVED`), a new `CONFIRMED` booking row (`TRUCK`, `RENTAL`, `rental_code`, `[new_start, new_end)`) is created inline in the same transaction.
- **`ServiceOrder` (`src/models/service_order.py` — `service_orders`)**:
  - `status` remains `'CONFIRMED'` on both modify and release (`SAL-09` owns order cancellation).
  - `operational_status` updates to `'UNASSIGNED'` on release (remains `'RESERVED'` on modify).

### 1.3. State Transitions Governed by `RNT-02`

```text
ServiceOrder.status == 'CONFIRMED' (Required Precondition)
   │
   ├── Modify (`modify_reservation`, DSP only):
   │     RentalRecord.status: RESERVED ──▶ RESERVED (new/same truck_id, new [start, end), version+1)
   │       ├── Old ResourceBooking(RENTAL, rental_code) ──▶ CANCELLED (inline, same TX)
   │       ├── New ResourceBooking(TRUCK, RENTAL, CONFIRMED) inserted (inline, same TX)
   │       └── RentalAuditLog(RESERVE_UPDATED, reason, customer_communication_note, before/after summary)
   │
   └── Release (`release_reservation`, DSP only):
         RentalRecord.status: RESERVED ──▶ UNASSIGNED (assigned_truck_id & reserved_* = NULL, version+1)
           ├── Active ResourceBooking(RENTAL, rental_code) ──▶ CANCELLED (inline, same TX)
           ├── ServiceOrder.operational_status ──▶ 'UNASSIGNED' (ServiceOrder.status stays 'CONFIRMED')
           └── RentalAuditLog(RESERVE_RELEASED, reason, customer_communication_note, before/after summary)
```

---

## 2. Pydantic Schemas (`src/schemas/rental.py`)

- **`RentalModifyReservationRequest`** (`extra="forbid"`):
  - `truck_id: int` (`ge=1`)
  - `start_time: datetime`
  - `end_time: datetime`
  - `reason: str` (`min_length=5`, `max_length=500`, trimmed)
  - `customer_communication_note: str` (`min_length=5`, `max_length=1000`, trimmed)
  - `version: int` (`ge=1`)
- **`RentalReleaseReservationRequest`** (`extra="forbid"`):
  - `reason: str` (`min_length=5`, `max_length=500`, trimmed)
  - `customer_communication_note: str` (`min_length=5`, `max_length=1000`, trimmed)
  - `version: int` (`ge=1`)
- **Extended `RentalAuditItem`** (`src/schemas/rental.py`):
  - Add `customer_communication_note: Optional[str] = None`
- **Extended `RentalDetail`** (`src/schemas/rental.py`):
  - Add `can_modify_reservation: bool = False` (`True` iff `order.status == CONFIRMED and rental.status == RESERVED and actor_role == 'DSP'`)
  - Add `can_release_reservation: bool = False` (`True` iff `order.status == CONFIRMED and rental.status == RESERVED and actor_role == 'DSP'`)
  - Add `modify_block_reason: Optional[str] = None` (clear guidance when not `RESERVED` or `order.status != CONFIRMED`)

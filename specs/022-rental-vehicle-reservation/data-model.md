# Data Model: Module RNT-01 — Tra cứu và giữ xe

**Feature Branch**: `022-rental-vehicle-reservation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/022-rental-vehicle-reservation/spec.md)

## 1. Database Schema Updates & New Entities

### 1.1. Extended `RentalRecord` (`src/models/rental_record.py` — Table `rental_records`)

Reuses existing `RentalRecord` created by `SAL-06` and adds reservation metadata + optimistic lock fields (preserves original `expected_start_time`, `expected_end_time`, `desired_vehicle_type` for `BR-16` audit comparison):

| Field | SQLAlchemy Type | Constraints & Defaults | Description |
| --- | --- | --- | --- |
| `id` | `Integer` | PK, autoincrement | Primary key (existing) |
| `rental_code` | `String(30)` | UNIQUE, NOT NULL, INDEX | `RNT-YYYYMMDD-XXXXXX` (`BR-01`) |
| `status` | `String(20)` | NOT NULL, DEFAULT `'UNASSIGNED'`, CHECK IN `('UNASSIGNED', 'RESERVED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')`, INDEX | Operational rental status (SRS 4.2) |
| `assigned_truck_id` | `Integer` | FK -> `trucks.id` (`ON DELETE SET NULL`), NULLABLE, INDEX | Single assigned truck for rental (`1:1` per order) |
| `reserved_start_time` | `DateTime` | NULLABLE | Confirmed reservation start timestamp (UTC naive) |
| `reserved_end_time` | `DateTime` | NULLABLE | Confirmed reservation end timestamp (UTC naive) |
| `reserved_by_user_id` | `Integer` | FK -> `users.id` (`ON DELETE SET NULL`), NULLABLE | Dispatcher user ID who reserved the truck |
| `reserved_by_username` | `String(50)` | NULLABLE | Dispatcher username snapshot |
| `reserved_at` | `DateTime` | NULLABLE | UTC naive timestamp when `UNASSIGNED -> RESERVED` succeeded |
| `version` | `Integer` | NOT NULL, DEFAULT `1` | Optimistic concurrency lock counter (`Mục 5` / `NFR-05`) |

Auto-migration in `src/main.py` MUST idempotently add `reserved_start_time`, `reserved_end_time`, `reserved_by_user_id`, `reserved_by_username`, `reserved_at`, and `version` (`INTEGER NOT NULL DEFAULT 1`) via `PRAGMA table_info(rental_records)` for existing SQLite databases.

### 1.2. New `RentalAuditLog` (`src/models/rental_audit.py` — Table `rental_audit_logs`)

Immutable `BR-17` audit trail for `RentalRecord` lifecycle (`RNT-01` through future `RNT-05`):

| Field | SQLAlchemy Type | Constraints & Defaults | Description |
| --- | --- | --- | --- |
| `id` | `Integer` | PK, autoincrement | Primary key |
| `rental_record_id` | `Integer` | FK -> `rental_records.id` (`ON DELETE CASCADE`), NOT NULL, INDEX | Target rental record |
| `action` | `String(30)` | NOT NULL, CHECK IN `('RESERVE_CREATED', 'RESERVE_UPDATED', 'RESERVE_RELEASED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')` | Lifecycle action code |
| `previous_status` | `String(20)` | NULLABLE | Rental status prior to transition (`UNASSIGNED`) |
| `new_status` | `String(20)` | NOT NULL | Rental status after transition (`RESERVED`) |
| `truck_id` | `Integer` | FK -> `trucks.id` (`ON DELETE SET NULL`), NULLABLE | Related truck ID |
| `truck_plate` | `String(20)` | NULLABLE | Plate number snapshot (`BR-17`) |
| `start_time` | `DateTime` | NULLABLE | Reserved window start (UTC naive) |
| `end_time` | `DateTime` | NULLABLE | Reserved window end (UTC naive) |
| `actor_user_id` | `Integer` | FK -> `users.id` (`ON DELETE SET NULL`), NULLABLE | Actor user ID |
| `actor_username` | `String(50)` | NOT NULL | Actor username snapshot |
| `reason` | `String(500)` | NULLABLE | Optional notes or rationale |
| `change_summary` | `String(1000)` | NULLABLE | Human-readable summary of change |
| `created_at` | `DateTime` | NOT NULL, UTC naive, INDEX | Event creation timestamp |

Enum `RentalAuditAction(str, enum.Enum)`:
`RESERVE_CREATED`, `RESERVE_UPDATED`, `RESERVE_RELEASED`, `HANDED_OVER`, `RETURNED`, `COMPLETED`, `CANCELLED`.

### 1.3. Shared `ResourceBooking` (`src/models/booking.py` — Existing Table `resource_bookings`)

Used directly without schema changes:
- `resource_type`: `'TRUCK'` (no `'DRIVER'` booking created because rental is self-drive / without driver)
- `resource_id`: `Truck.id`
- `reference_code`: `RentalRecord.rental_code` (`RNT-...`)
- `service_type`: `'RENTAL'`
- `start_time` / `end_time`: normalized UTC naive bounds for half-open interval `[start_time, end_time)` (`BR-07`)
- `status`: `'CONFIRMED'` on initial `RNT-01` reservation

### 1.4. State Transitions Governed by `RNT-01`

```text
ServiceOrder.status == 'CONFIRMED' (Source requirement lock BR-05)
   │
   └── RentalRecord.status: UNASSIGNED ──[RNT-01: DSP reserve_vehicle]──▶ RESERVED
                                                                             ├── ServiceOrder.operational_status = 'RESERVED'
                                                                             ├── ServiceOrder.status stays 'CONFIRMED' (SRS 4.2)
                                                                             ├── ResourceBooking(TRUCK, RENTAL, CONFIRMED) created
                                                                             └── RentalAuditLog(RESERVE_CREATED) appended
```

---

## 2. Pydantic Schemas (`src/schemas/rental.py`)

- **`RentalAvailabilityQuery`**:
  - `truck_type: Optional[str]` (`max_length=50`, stripped)
  - `min_capacity_kg: Optional[int]` (`ge=1` when provided)
  - `start_time: Optional[datetime]` (defaults to `RentalRecord.expected_start_time` when omitted in UI filter)
  - `end_time: Optional[datetime]` (defaults to `RentalRecord.expected_end_time` when omitted in UI filter)
- **`AvailableTruckItem`**:
  - `id: int`
  - `plate_number: str`
  - `truck_type: str`
  - `capacity_kg: int`
  - `description: Optional[str] = None`
  - `status: str` (`ACTIVE`)
- **`RentalReserveRequest`** (`extra="forbid"`):
  - `truck_id: int` (`ge=1`)
  - `start_time: datetime`
  - `end_time: datetime`
  - `notes: Optional[str]` (`max_length=500`)
  - `version: int` (`ge=1`)
- **`RentalAuditItem`**:
  - `id: int`, `action: str`, `previous_status: Optional[str]`, `new_status: str`, `truck_plate: Optional[str]`, `window_display: Optional[str]`, `actor_username: str`, `reason: Optional[str]`, `change_summary: Optional[str]`, `created_at_display: str`
- **`RentalSummaryItem`**:
  - `id: int`, `rental_code: str`, `order_code: Optional[str]`, `order_status: Optional[str]`, `status: str`, `customer_name: str`, `customer_code: Optional[str]`, `desired_vehicle_type: str`, `expected_start_display: str`, `expected_end_display: str`, `reserved_start_display: Optional[str]`, `reserved_end_display: Optional[str]`, `assigned_truck_id: Optional[int]`, `assigned_truck_plate: Optional[str]`, `assigned_truck_type: Optional[str]`, `assigned_truck_capacity_kg: Optional[int]`, `version: int`
- **`RentalDetail`** (inherits `RentalSummaryItem`):
  - `rental_purpose: str`, `recipient_name: str`, `recipient_phone: str`
  - `expected_start_iso: str`, `expected_end_iso: str`, `reserved_start_iso: Optional[str]`, `reserved_end_iso: Optional[str]`
  - `reserved_by_username: Optional[str] = None`, `reserved_at_display: Optional[str] = None`
  - `can_reserve: bool = False`, `reserve_block_reason: Optional[str] = None`
  - `audit_logs: List[RentalAuditItem]`
  - `idempotent_replay: bool = False`

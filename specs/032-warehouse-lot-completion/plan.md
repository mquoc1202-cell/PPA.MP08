# Implementation Plan: WHS-06 — Kết thúc dịch vụ kho (Warehouse Lot Completion)

**Branch**: `032-warehouse-lot-completion` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/032-warehouse-lot-completion/spec.md`

---

## Summary

WHS-06 cho phép nhân viên kho (`WHS`) chủ động kết thúc dịch vụ lưu kho (`IN_STORAGE → COMPLETED`) sau khi toàn bộ hàng đã xuất về tồn 0 và không còn chứng từ dở dang. Thao tác đóng lô phải đồng thời chuyển đơn dịch vụ kho liên kết (`IN_PROGRESS → COMPLETED`) trong một giao dịch ACID nguyên tử với CAS version-lock chống race-condition, hỗ trợ idempotency key chống double-submit, và ghi nhật ký kiểm toán BR-17 đầy đủ trên cả hai thực thể. Sau khi hoàn tất, lô và đơn được khóa bất biến; mọi thao tác ghi mới bị từ chối.

**Phương án kỹ thuật**: Thêm 5 trường completion vào `WarehouseLot`, thêm `WAREHOUSE_LOT_COMPLETED` vào `ServiceOrderAuditAction`, bổ sung phương thức readiness + complete vào `WarehouseRepository` / `WarehouseService`, thêm 2 API endpoint JSON + 2 SSR route, và 1 template `lot_close.html`.

---

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: FastAPI, SQLAlchemy (Core/ORM), Pydantic v2, Jinja2, Bootstrap 5 + Bootstrap Icons 1.11+, GSAP 3.12, bcrypt, starlette-session

**Storage**: SQLite (dev/test) — tương thích SQL Server 2022 / PostgreSQL production

**Testing**: pytest + httpx (TestClient) + pytest-asyncio

**Target Platform**: Linux server (production), Windows dev

**Project Type**: Web service — SSR (Jinja2) + JSON API (FastAPI)

**Performance Goals**: p95 < 300 ms cho endpoint `/complete` (atomic transaction + 2 audit writes)

**Constraints**: 
- Không JWT; session-based cookie authentication HTTP-Only
- Không hardcode user_id/role
- Không `print()`, dùng `logging`
- Không SQL trong router/service; toàn bộ DB qua repository
- 0px border-radius trên mọi UI component (Constitution VI)

**Scale/Scope**: Module kho hiện có ~260 tests passing; WHS-06 ước tính thêm ~30-40 test cases.

---

## Constitution Check

*GATE: Pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | Notes |
|---|---|---|
| **I. Layered Architecture** | ✅ PASS | Router gọi Service, Service gọi Repository, không có SQL trong router/service |
| **II. State Machine Integrity** | ✅ PASS | `IN_STORAGE → COMPLETED` hợp lệ; không skip; guard chặt tại service |
| **III. Strict Concurrency & ACID** | ✅ PASS | CAS `version` lock + `confirm_completion_with_version_lock`; idempotency key |
| **IV. TDD** | ✅ PASS | Test trước (TDD): viết test → RED → implement → GREEN |
| **V. Security & Simplicity** | ✅ PASS | Không over-engineer; `logging`; session auth; XSS-sanitize note |
| **VI. UI/UX Design System** | ✅ PASS | `base.html` inheritance, 0px radius, Bootstrap Icons, GSAP micro-interactions, `#1c69d4` brand |

**Post-design Re-check**:
- `ServiceOrderAuditAction.WAREHOUSE_LOT_COMPLETED` cần thêm → check constraint phải migrate trước khi ghi. Đây là schema evolution hợp lệ, không vi phạm.
- 5 trường nullable thêm vào `warehouse_lots` backward-compatible, không ảnh hưởng existing data.

---

## Project Structure

### Documentation (this feature)

```text
specs/032-warehouse-lot-completion/
├── plan.md              ✅ This file
├── research.md          ✅ Phase 0 — codebase research
├── data-model.md        ✅ Phase 1 — schema + schemas
├── quickstart.md        ✅ Phase 1 — validation scenarios
├── contracts/
│   └── warehouse-completion-api.md  ✅ Phase 1 — API contracts
└── tasks.md             🔜 Phase 2 (/speckit-tasks — not yet created)
```

### Source Code (files to create/modify)

```text
src/
├── models/
│   ├── warehouse_lot.py          MODIFY — add 5 completion fields
│   └── service_order.py          MODIFY — add WAREHOUSE_LOT_COMPLETED to enum + check constraint
│
├── repositories/
│   ├── warehouse_repo.py         MODIFY — add 4 new methods
│   ├── warehouse_inbound_repo.py MODIFY — add count_draft_by_lot + list_draft_codes_by_lot
│   └── warehouse_outbound_repo.py MODIFY — add count_draft_by_lot + list_draft_codes_by_lot
│   (warehouse_adjustment_repo.py has count_pending_adjustments — REUSE, add list_pending_adjustment_codes)
│
├── schemas/
│   └── warehouse.py              MODIFY — add 2 new schemas + extend WarehouseLotDetail
│
├── services/
│   └── warehouse_service.py      MODIFY — add get_completion_readiness + complete_lot
│
├── api/v1/
│   └── warehouse.py              MODIFY — add 2 new endpoints
│
├── web/
│   └── warehouse.py              MODIFY — add 2 new SSR routes
│
└── templates/warehouse/
    ├── lot_close.html            CREATE — readiness checklist + form
    └── detail.html               MODIFY — add "Kết thúc dịch vụ kho" button for WHS/IN_STORAGE

tests/
├── unit/
│   └── test_warehouse_lot_service.py     MODIFY — extend with WHS-06 cases
├── contract/
│   └── test_warehouse_lot_api.py         MODIFY — extend with WHS-06 cases
└── integration/
    └── test_warehouse_lot_workflow.py    MODIFY — extend with WHS-06 E2E workflow
```

**Structure Decision**: Single-project layout (Option 1). Backend FastAPI + Jinja2 SSR trong `src/`, tests trong `tests/`. Nhất quán với WHS-01..WHS-05.

---

## Implementation Phases

### Phase 0 ✅ — Research

> Output: `research.md`

**Kết quả chính**:
- `LOT_COMPLETED` **đã có** trong `WarehouseAuditAction` + check constraint → không cần thêm
- `WAREHOUSE_LOT_COMPLETED` **CHƯA có** trong `ServiceOrderAuditAction` → phải thêm
- 5 trường completion (`completed_at`, `completed_by_user_id`, `completed_by_username`, `completion_note`, `completion_idempotency_key`) chưa có trên `WarehouseLot` → phải thêm
- `SurchargeService.assert_no_pending_surcharges_for_order()` đã có → reuse
- `WarehouseAdjustmentRepository.count_pending_adjustments()` đã có → reuse
- Inbound/Outbound repos không có `count_draft_*` → phải thêm
- `WarehouseRepository.update_lot_with_version_lock()` block COMPLETED/CANCELLED nhưng không phù hợp cho completion (cần guard `== IN_STORAGE`) → thêm method chuyên biệt

**Quyết định**: Xem chi tiết tại [`research.md`](./research.md)

---

### Phase 1 ✅ — Design & Contracts

> Output: `data-model.md`, `contracts/`, `quickstart.md`

#### Thay đổi Data Model

**`WarehouseLot`** — 5 trường mới (nullable, backward-compatible):
```
completed_at:               DateTime, nullable
completed_by_user_id:       Integer FK users.id ON DELETE SET NULL, nullable
completed_by_username:      String(50), nullable
completion_note:            String(1000), nullable — XSS-sanitized
completion_idempotency_key: String(80), nullable, indexed
```

**`ServiceOrderAuditAction`** — 1 value mới:
```
WAREHOUSE_LOT_COMPLETED = "WAREHOUSE_LOT_COMPLETED"
```
Kèm cập nhật `CheckConstraint ck_service_order_audit_action_valid`.

#### Schemas mới

| Schema | Dùng cho |
|---|---|
| `WarehouseLotCompletionReadiness` | GET `/completion-readiness` response |
| `WarehouseLotCompleteRequest` | POST `/complete` request body |
| `WarehouseLotDetail` (mở rộng) | Thêm `can_close_lot`, `completed_at_display`, `completed_by_username`, `completion_note`, `pending_surcharge_count` |

#### API Contracts

Xem chi tiết tại [`contracts/warehouse-completion-api.md`](./contracts/warehouse-completion-api.md)

| Endpoint | Method | Phân quyền | Mô tả |
|---|---|---|---|
| `/api/v1/warehouse/lots/{lot_code}/completion-readiness` | GET | WHS/MGR/SAL/DSP | Readiness checklist |
| `/api/v1/warehouse/lots/{lot_code}/complete` | POST | WHS only | Thực hiện đóng lô |
| `/warehouse-lots/{lot_code}/close` | GET | WHS only | Trang SSR checklist + form |
| `/warehouse-lots/{lot_code}/close` | POST | WHS only | Submit đóng lô (SSR) |

#### Validation Rules

| Điều kiện | Guard | Error response |
|---|---|---|
| `lot.status != IN_STORAGE` | Service | 400 |
| Còn lines `stock > 0` | Service | 400 |
| Còn GRN DRAFT | Service | 400 |
| Còn GIN DRAFT | Service | 400 |
| Còn adjustment PENDING | Service | 400 |
| Còn surcharge PENDING | Service | 400 |
| `no_more_inbound_confirmed == False` | Pydantic | 422 |
| `version` không khớp | Repo CAS | 409 |
| Role không phải WHS | Service | 403 |

#### Idempotency Flow

```
Request với idempotency_key K
  ├── lot = repo.get_lot_by_idempotency_key(K)
  │   ├── lot found AND lot.status == COMPLETED
  │   │   └── return _to_detail(lot, ..., idempotent_replay=True)  [200]
  │   └── lot not found → proceed với normal completion flow
  └── After commit: lot.completion_idempotency_key = K saved
```

#### Atomic Transaction Pattern

```python
try:
    with db.begin():
        # 1. Lock & validate readiness (atomic check)
        validate_all_guards(lot, order, inbound_repo, outbound_repo, adj_repo, surcharge_svc)
        # 2. CAS update lot → COMPLETED
        ok = repo.confirm_completion_with_version_lock(lot_id, version, completion_values)
        if not ok:
            raise VersionConflictError(...)
        # 3. Sync order → COMPLETED
        repo.sync_order_completed_warehouse(order.id)
        # 4. Write WarehouseLotAuditLog (LOT_COMPLETED)
        repo.add_audit_log(action=LOT_COMPLETED, ...)
        # 5. Write ServiceOrderAuditLog (WAREHOUSE_LOT_COMPLETED)
        repo.add_service_order_audit_log(action=WAREHOUSE_LOT_COMPLETED, ...)
        # commit auto
except VersionConflictError:
    raise  # → 409
except BusinessRuleViolationError:
    raise  # → 400
```

#### UI/UX (Constitution VI compliance)

- Template `lot_close.html` kế thừa `base.html`
- 0px border-radius trên tất cả cards, buttons, inputs
- Màu `#1c69d4` cho primary button, `#dc2626` cho blockers, `#22c55e` cho điều kiện đạt
- Bootstrap Icons: `bi-check-circle-fill` (đạt), `bi-x-circle-fill` (chưa đạt), `bi-lock-fill` (locked)
- GSAP entrance animation: stagger reveal cho checklist items
- Nút submit disabled khi `can_complete == False`
- Empty state: `bi-inbox` khi không có tồn đọng

---

## Complexity Tracking

> Không có vi phạm Constitution cần justify.

| Item | Quyết định | Lý do |
|---|---|---|
| Tách `confirm_completion_with_version_lock` khỏi `update_lot_with_version_lock` | Thêm method mới | Generic update block COMPLETED; completion *cần* `IN_STORAGE` guard riêng |
| `WAREHOUSE_LOT_COMPLETED` trong `ServiceOrderAuditAction` | Schema migration | BR-17 audit trail đầy đủ trên cả 2 entity |
| Reuse `SurchargeService.assert_no_pending_surcharges_for_order` | Không duplicate | DRY; đã có guard cả 2 chiều |

---

## References

- [spec.md](./spec.md) — Feature specification
- [research.md](./research.md) — Phase 0 research findings
- [data-model.md](./data-model.md) — Schema & Pydantic design
- [contracts/warehouse-completion-api.md](./contracts/warehouse-completion-api.md) — API contracts
- [quickstart.md](./quickstart.md) — Validation scenarios
- [.specify/memory/constitution.md](../../.specify/memory/constitution.md) — Project constitution

# Implementation Plan: PAY-04 — Tra cứu công nợ và lịch sử (Receivables & Payment History Lookup)

**Branch**: `036-payment-debt-history-lookup` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/036-payment-debt-history-lookup/spec.md`

---

## Summary

PAY-04 hoàn thiện toàn bộ phân hệ tra cứu công nợ và lịch sử bằng cách mở rộng `ReceivableRepository` / `ReceivableService` và màn hình `/finance/receivables` hiện có: bổ sung lọc đa chiều theo khách hàng (`customer_id`), khoảng ngày đến hạn (`due_date_from`..`due_date_to`), cờ quá hạn (`overdue_only` / `overdue_status` theo chuẩn `NEG-20`), tổng hợp số đơn/số dư quá hạn trên toàn bộ tập đơn thỏa bộ lọc kèm mốc snapshot (`POL-ADM-002`, `ADM-05`), bảng lịch sử đổi ngày đến hạn bất biến (`PaymentDueDateAuditLog`), và chức năng cập nhật ngày đến hạn dành riêng cho `SAL` / `FIN` (không gồm `MGR`, không chạm lịch vận hành, không che dấu vết từng quá hạn trước đó).

---

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM/Core, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+, GSAP 3.12, pytest, httpx

**Storage**: SQLite (`payment_due_date_logs` mới + `service_orders` + `service_order_audit_logs`)

**Testing**: pytest + `TestClient`

**Target Platform**: Linux / Windows Server (Web SSR + REST JSON API)

**Project Type**: Single web service project (`src/` + `tests/`)

**Performance Goals**: p95 < 250 ms cho `GET /api/v1/finance/receivables` và `PATCH .../due-date`

**Constraints**:
- Kiến trúc phân tầng Router → Service → Repository → Model (`AGENTS.md`, Constitution I)
- Kiểm soát đồng thời phiên bản `ServiceOrder.version` (`NFR-05`) & bất biến lịch sử (`BR-17`)
- Không sửa lịch vận hành (`Trip`, `RentalRecord`, `WarehouseLot`); không cộng nhầm `REVERSAL` (`BR-06`, `POL-ADM-002`)
- Kiểm tra vai trò (`FIN`/`SAL`/`MGR` đọc; chỉ `SAL`/`FIN` cập nhật ngày đến hạn) trước khi truy vấn DB (`NFR-01`)
- Không `print()`, dùng `logging`; giao diện `rounded-0` chuẩn Constitution VI

---

## Constitution Check

| Principle | Status | Notes |
|---|---|---|
| **I. Layered Architecture** | ✅ PASS | Routers chỉ validate & gọi `ReceivableService`; truy vấn/CAS ở `ReceivableRepository` |
| **II. State Machine Integrity** | ✅ PASS | Chỉ cho cập nhật ngày đến hạn khi đơn chưa `CANCELLED`; không sửa trạng thái đơn/vận hành |
| **III. Strict Concurrency & ACID** | ✅ PASS | CAS `ServiceOrder.version` + `_RECEIVABLE_LOCK` + atomic log `PaymentDueDateAuditLog` & `ServiceOrderAuditLog` |
| **IV. TDD** | ✅ PASS | Unit, contract, SSR E2E tests viết trước → RED → implement → GREEN |
| **V. Security & Simplicity** | ✅ PASS | Mở rộng trực tiếp `ReceivableService` & `/finance/receivables` thay vì tách song song |
| **VI. UI/UX Design System** | ✅ PASS | Cập nhật `finance/receivables/list.html` và `detail.html` chuẩn `rounded-0`, Bootstrap Icons |

---

## Project Structure

### Documentation (this feature)

```text
specs/036-payment-debt-history-lookup/
├── plan.md              ✅ This file
├── research.md          ✅ Phase 0
├── data-model.md        ✅ Phase 1
├── quickstart.md        ✅ Phase 1
├── contracts/
│   └── receivable-lookup-api.md  ✅ Phase 1
└── tasks.md             🔜 Phase 2 (/speckit-tasks)
```

### Source Code (files to create/modify)

```text
src/
├── models/
│   ├── payment_due_date_log.py     CREATE — PaymentDueDateAuditLog
│   ├── service_order.py            MODIFY — add PAYMENT_DUE_DATE_UPDATED audit action & due_date_logs relationship
│   └── __init__.py                 MODIFY — export PaymentDueDateAuditLog
│
├── schemas/
│   └── payment_receivable.py       MODIFY — add UpdatePaymentDueDateRequest, DueDateChangeItem; extend totals/summary/detail
│
├── repositories/
│   └── receivable_repo.py          MODIFY — filter customer_id, due_date_from..due_date_to; list_filter_customers(); eager-load due_date_logs; due-date CAS update
│
├── services/
│   └── receivable_service.py       MODIFY — multi-filter + overdue_only + overdue totals + update_payment_due_date() (SAL/FIN only)
│
├── api/v1/
│   └── finance_receivables.py      MODIFY — expand GET /receivables query params + add PATCH /receivables/{order_code}/due-date
│
├── web/
│   └── finance_receivables.py      MODIFY — expand /finance/receivables filters + POST /finance/receivables/{order_code}/due-date
│
├── templates/finance/receivables/
│   ├── list.html                   MODIFY — add customer, due_date_from/to, overdue filters; snapshot badge; overdue KPI card; preserve pagination params
│   └── detail.html                 MODIFY — add Lịch Sử Thay Đổi Ngày Đến Hạn table + Form cập nhật ngày đến hạn (SAL/FIN)
│
└── main.py                         MODIFY — SQLite auto-migration for PAYMENT_DUE_DATE_UPDATED audit constraint

tests/
├── unit/
│   └── test_payment_debt_lookup_service.py    CREATE — PAY-04 unit tests (NEG-20, filters, totals, due date CAS & history)
├── contract/
│   └── test_payment_debt_lookup_api.py        CREATE — PAY-04 API filters, PATCH due-date, RBAC (SAL/FIN vs MGR/DSP/WHS/ADM)
└── integration/
    └── test_payment_debt_lookup_workflow.py   CREATE — PAY-04 E2E SSR lookup, pagination, due date extension & PUB-04 isolation
```

---

## Implementation Phases

### Phase 0 ✅ — Research ([research.md](./research.md))
- Phân tích `ServiceOrderService._compute_financial_summary()`, thiết kế bộ lọc đa chiều toàn tập, và cấu trúc `PaymentDueDateAuditLog` giữ dấu vết quá hạn trước đó.

### Phase 1 ✅ — Design & Contracts
- [data-model.md](./data-model.md), [contracts/receivable-lookup-api.md](./contracts/receivable-lookup-api.md), [quickstart.md](./quickstart.md).

### Phase 2 🔜 — Tasks & Implementation (`/speckit-tasks` → `/speckit-implement`)
1. Model `PaymentDueDateAuditLog`, audit action `PAYMENT_DUE_DATE_UPDATED`, migration, Pydantic schemas.
2. Mở rộng `ReceivableRepository` & `ReceivableService` (lọc đa chiều, tổng quá hạn, `update_payment_due_date`).
3. Mở rộng API & SSR routers + `list.html` / `detail.html`.
4. TDD tests + full `pytest` + `graphify update .`.

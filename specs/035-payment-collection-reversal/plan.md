# Implementation Plan: PAY-03 — Đảo khoản thu nhập sai (Payment Collection Reversal)

**Branch**: `035-payment-collection-reversal` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/035-payment-collection-reversal/spec.md`

---

## Summary

PAY-03 cho phép duy nhất nhân viên Tài chính (`FIN`) đảo toàn bộ một giao dịch thu tiền gốc (`COLLECTION`) đang ở trạng thái `POSTED` kèm lý do đính chính bắt buộc (`3..500` ký tự, `NFR-12`). Hệ thống bảo toàn nguyên vẹn bản ghi thu gốc và bằng chứng đính kèm, chuyển bản gốc sang `REVERSED` một cách nguyên tử, sinh bản ghi đảo đối ứng `REV-...` (`REVERSAL`, bất biến) liên kết hai chiều (`reversed_transaction_id` có `UNIQUE` constraint), giảm `ServiceOrder.collected_amount_vnd` via CAS lock mà tuyệt đối không sửa/mở lại trạng thái vận hành (`BR-06`, `NEG-18`), hỗ trợ idempotency key (`NFR-05`), chặn đảo một phần/đảo bản ghi đảo/đảo lần 2 đồng thời, và ghi audit `PAYMENT_REVERSED` (`BR-17`).

---

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI, SQLAlchemy ORM/Core, Pydantic v2 (`ConfigDict(extra="forbid")`), Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+, pytest, httpx

**Storage**: SQLite (`payment_transactions` mở rộng liên kết đảo thu + `service_order_audit_logs`)

**Testing**: pytest + `TestClient` + `ThreadPoolExecutor` concurrency test

**Target Platform**: Linux / Windows Server (Web SSR + REST JSON API)

**Project Type**: Single web service project (`src/` + `tests/`)

**Performance Goals**: p95 < 200 ms cho `POST /reverse` (2 CAS updates + 1 insert + 1 audit)

**Constraints**:
- Kiến trúc phân tầng Router → Service → Repository → Model (`AGENTS.md`, Constitution I)
- Kiểm soát đồng thời 3 lớp: `_PAYMENT_LOCK` + CAS `PaymentTransaction` (`POSTED -> REVERSED`) + CAS `ServiceOrder` (`collected_amount_vnd >= delta, version + 1`) + DB `UNIQUE(reversed_transaction_id)` (`NFR-05`, `NEG-18`)
- Không sửa/xóa bản ghi gốc hoặc bản ghi đảo (`BR-14`); không mở lại trạng thái vận hành (`BR-06`)
- Kiểm tra vai trò `FIN` trước khi chạm DB để không rò rỉ dữ liệu đơn qua thông báo lỗi (`NFR-01`)
- Không `print()`, dùng `logging`; giao diện `rounded-0` chuẩn Constitution VI

---

## Constitution Check

| Principle | Status | Notes |
|---|---|---|
| **I. Layered Architecture** | ✅ PASS | Routers chỉ validate `ReversePaymentRequest` và gọi `PaymentService.reverse_collection()`; SQL qua `PaymentRepository` |
| **II. State Machine Integrity** | ✅ PASS | `COLLECTION: POSTED -> REVERSED` 1 chiều duy nhất; không đổi `ServiceOrder.status` / `operational_status` (`BR-06`) |
| **III. Strict Concurrency & ACID** | ✅ PASS | CAS 2 bảng + DB unique constraint trên `reversed_transaction_id` + `_PAYMENT_LOCK` |
| **IV. TDD** | ✅ PASS | Viết unit, contract, concurrency, SSR E2E tests trước → RED → implement → GREEN |
| **V. Security & Simplicity** | ✅ PASS | Tái sử dụng `PaymentTransaction`, `PaymentService`, `finance/receivables/detail.html`; `extra="forbid"` chặn partial fields |
| **VI. UI/UX Design System** | ✅ PASS | Mở rộng trực tiếp bảng sổ cái & modal/form đảo trên `finance/receivables/detail.html` chuẩn `rounded-0`, Bootstrap Icons |

---

## Project Structure

### Documentation (this feature)

```text
specs/035-payment-collection-reversal/
├── plan.md              ✅ This file
├── research.md          ✅ Phase 0
├── data-model.md        ✅ Phase 1
├── quickstart.md        ✅ Phase 1
├── contracts/
│   └── payment-reversal-api.md  ✅ Phase 1
└── tasks.md             🔜 Phase 2 (/speckit-tasks)
```

### Source Code (files to modify/create)

```text
src/
├── models/
│   ├── payment_transaction.py      MODIFY — add reversed_transaction_id (UNIQUE), reversed_transaction_code, reversed_by_transaction_code, reversal_reason + constraint
│   └── service_order.py            MODIFY — add PAYMENT_REVERSED audit enum + constraint
│
├── schemas/
│   └── payment_transaction.py      MODIFY — add ReversePaymentRequest (extra="forbid") + reversal display/can_reverse fields on PaymentTransactionItem
│
├── repositories/
│   └── payment_repo.py             MODIFY — add mark_transaction_reversed_with_lock(), decrement_order_collection_with_version_lock(), get_reversal_by_idempotency_key(), update BANK_TRANSFER dup ref filter
│
├── services/
│   ├── payment_service.py          MODIFY — add reverse_collection(), update to_item(..., actor_role=...)
│   └── receivable_service.py       MODIFY — pass actor_role into PaymentTransactionItem mapping for can_reverse rendering
│
├── api/v1/
│   └── finance_payments.py         MODIFY — add POST /payments/{transaction_code}/reverse
│
├── web/
│   ├── finance_payments.py         MODIFY — add POST /finance/payments/{transaction_code}/reverse
│   └── finance_receivables.py      MODIFY — handle payment_reversed flash + pass reversal_form_data
│
├── templates/finance/receivables/
│   └── detail.html                 MODIFY — show REVERSED/REVERSAL badges, link/reason, bank-notice, & FIN reversal modal/form
│
└── main.py                         MODIFY — SQLite auto-migration for reversal columns + PAYMENT_REVERSED audit check

tests/
├── unit/
│   └── test_payment_reversal_service.py      CREATE — PAY-03 unit & concurrency tests
├── contract/
│   └── test_payment_reversal_api.py          CREATE — PAY-03 API, validation, RBAC & immutability tests
└── integration/
    └── test_payment_reversal_workflow.py     CREATE — PAY-03 E2E SSR, SAL-09 BR-15 & PUB-04 isolation tests
```

---

## Implementation Phases

### Phase 0 ✅ — Research ([research.md](./research.md))
- Chốt thiết kế liên kết hai chiều trên `PaymentTransaction` với `UNIQUE(reversed_transaction_id)`, CAS hai bảng + `_PAYMENT_LOCK`, và bảo toàn khả năng hủy đơn `BR-15`.

### Phase 1 ✅ — Design & Contracts
- [data-model.md](./data-model.md), [contracts/payment-reversal-api.md](./contracts/payment-reversal-api.md), [quickstart.md](./quickstart.md).

### Phase 2 🔜 — Tasks & Implementation (`/speckit-tasks` → `/speckit-implement`)
1. Cập nhật `PaymentTransaction`, `ServiceOrderAuditAction`, SQLite migration, `ReversePaymentRequest` & `PaymentTransactionItem`.
2. Bổ sung CAS reversal methods trong `PaymentRepository` & `PaymentService.reverse_collection()`.
3. Bổ sung API + SSR `/reverse` endpoints và giao diện sổ cái + modal đảo trên `detail.html`.
4. TDD tests (unit, concurrency, contract, SSR E2E, `BR-06`, `BR-15`, `BR-18`) + full `pytest` + `graphify update .`.

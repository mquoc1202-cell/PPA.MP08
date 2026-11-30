# Implementation Plan: PAY-02 — Ghi nhận thu tiền (Payment Collection Recording)

**Branch**: `034-payment-collection-recording` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/034-payment-collection-recording/spec.md`

---

## Summary

PAY-02 cho phép duy nhất nhân viên Tài chính (`FIN`) ghi nhận từng lần thu tiền mặt (`CASH`) hoặc chuyển khoản (`BANK_TRANSFER`, bắt buộc tham chiếu chứng từ) gắn với đơn dịch vụ còn số phải thu (`CONFIRMED` / `IN_PROGRESS` / `COMPLETED`). Mỗi giao dịch tạo bản ghi bất biến `POSTED` (`PaymentTransaction`), cộng dồn nguyên tử vào `ServiceOrder.collected_amount_vnd` với khóa chống thu vượt khi đồng thời (`NEG-17`, `NFR-05`), hỗ trợ idempotency key, chống trùng tham chiếu chuyển khoản trên cùng đơn, tùy chọn đính kèm bằng chứng `NFR-07`, ghi audit `PAYMENT_RECORDED` (`BR-17`) và tuyệt đối không làm đổi trạng thái vận hành (`BR-06`).

---

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)

**Primary Dependencies**: FastAPI (`UploadFile`, `Form`), SQLAlchemy ORM/Core, Pydantic v2, Jinja2, Bootstrap 5.3 + Bootstrap Icons 1.11+, GSAP 3.12, pytest, httpx

**Storage**: SQLite (`payment_transactions` + file bằng chứng trong `storage/payment_evidence/`)

**Testing**: pytest + `TestClient` + `ThreadPoolExecutor` concurrency test

**Target Platform**: Linux / Windows Server (Web SSR + REST JSON API)

**Project Type**: Single web service project (`src/` + `tests/`)

**Performance Goals**: p95 < 250 ms cho `POST /payments` (atomic CAS + 1 audit row)

**Constraints**:
- Kiến trúc phân tầng Router → Service → Repository → Model (`AGENTS.md`, Constitution I)
- Kiểm soát đồng thời CAS + `_PAYMENT_LOCK` chống thu vượt khi 2 phiên `FIN` cùng ghi (`NFR-05`, Constitution III)
- Không sửa/xóa bản ghi `POSTED` (`BR-14`, Constitution II)
- Kiểm tra vai trò trước khi đụng dữ liệu đơn để không lộ thông tin đơn ngoài quyền qua thông báo lỗi (`NFR-01`)
- Không `print()`, dùng `logging`; 0px `rounded-0` UI (Constitution V, VI)

---

## Constitution Check

| Principle | Status | Notes |
|---|---|---|
| **I. Layered Architecture** | ✅ PASS | `finance_payments.py` routers chỉ validate & gọi `PaymentService`; SQL qua `PaymentRepository` |
| **II. State Machine Integrity** | ✅ PASS | Giao dịch `POSTED` bất biến (`BR-14`); không thay đổi trạng thái vận hành khi thu đủ (`BR-06`) |
| **III. Strict Concurrency & ACID** | ✅ PASS | `_PAYMENT_LOCK` + CAS `UPDATE` có điều kiện `(collected_amount_vnd == expected, version == expected)` |
| **IV. TDD** | ✅ PASS | Viết tests trước → RED → implement → GREEN |
| **V. Security & Simplicity** | ✅ PASS | Tái sử dụng `QuoteService._validate_evidence_payload()` (`NFR-07`) & `ReceivableDetail` view |
| **VI. UI/UX Design System** | ✅ PASS | Tích hợp trực tiếp trên `finance/receivables/detail.html` chuẩn `rounded-0`, Bootstrap Icons |

---

## Project Structure

### Documentation (this feature)

```text
specs/034-payment-collection-recording/
├── plan.md              ✅ This file
├── research.md          ✅ Phase 0
├── data-model.md        ✅ Phase 1
├── quickstart.md        ✅ Phase 1
├── contracts/
│   └── payment-collection-api.md  ✅ Phase 1
└── tasks.md             🔜 Phase 2 (/speckit-tasks)
```

### Source Code (files to create/modify)

```text
src/
├── core/
│   └── config.py                   MODIFY — add PAYMENT_EVIDENCE_UPLOAD_DIR
│
├── models/
│   ├── payment_transaction.py      CREATE — PaymentTransaction, PaymentMethod, PaymentTransactionStatus, PaymentTransactionType
│   ├── service_order.py            MODIFY — add PAYMENT_RECORDED audit enum + constraint + payment_transactions relationship
│   └── __init__.py                 MODIFY — export payment transaction models/enums
│
├── schemas/
│   ├── payment_transaction.py      CREATE — RecordPaymentRequest, PaymentTransactionItem
│   └── payment_receivable.py       MODIFY — extend ReceivableDetail with payment_transactions + can_record_payment
│
├── repositories/
│   ├── payment_repo.py             CREATE — PaymentRepository (CRUD-free POSTED recording + CAS collection increment + dup ref check)
│   └── receivable_repo.py          MODIFY — eager-load payment_transactions
│
├── services/
│   ├── payment_service.py          CREATE — PaymentService (record_collection, list_order_payments, get_payment_detail, get_evidence_file)
│   └── receivable_service.py       MODIFY — populate payment_transactions & can_record_payment in ReceivableDetail
│
├── api/v1/
│   ├── finance_payments.py         CREATE — GET/POST payments + GET evidence
│   └── api_router.py               MODIFY — include finance_payments_router
│
├── web/
│   ├── finance_payments.py         CREATE — POST /finance/receivables/{order_code}/payments + GET evidence
│   └── finance_receivables.py      MODIFY — pass payment_form_data default to detail.html
│
├── templates/finance/receivables/
│   └── detail.html                 MODIFY — add Lịch sử thu tiền (POSTED) + Form Ghi nhận thu tiền (FIN)
│
└── main.py                         MODIFY — register web_finance_payments_router + SQLite PAYMENT_RECORDED audit migration

tests/
├── conftest.py                     MODIFY — register web_finance_payments_router
├── unit/
│   └── test_payment_collection_service.py     CREATE — PAY-02 unit tests
├── contract/
│   └── test_payment_collection_api.py         CREATE — PAY-02 contract, RBAC & NFR-07 tests
└── integration/
    └── test_payment_collection_workflow.py    CREATE — PAY-02 E2E SSR, concurrency & PUB-04 tests
```

---

## Implementation Phases

### Phase 0 ✅ — Research ([research.md](./research.md))
- Tái sử dụng `QuoteService._validate_evidence_payload()` cho NFR-07 và `ServiceOrderService._compute_financial_summary()` cho số dư.
- Thiết kế CAS atomic update trên `ServiceOrder.collected_amount_vnd` + `_PAYMENT_LOCK`.

### Phase 1 ✅ — Design & Contracts
- [data-model.md](./data-model.md), [contracts/payment-collection-api.md](./contracts/payment-collection-api.md), [quickstart.md](./quickstart.md).

### Phase 2 🔜 — Tasks & Implementation (`/speckit-tasks` → `/speckit-implement`)
1. Model `PaymentTransaction` + `PAYMENT_RECORDED` audit enum + config + schemas.
2. `PaymentRepository` + `PaymentService` + tích hợp `ReceivableService`.
3. API/Web routers + `detail.html` UI section.
4. TDD tests (unit, contract, integration, concurrency) + full `pytest` + `graphify update .`.

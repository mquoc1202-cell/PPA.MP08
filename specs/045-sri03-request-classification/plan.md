# Implementation Plan: SRI-03 Phân Loại Dịch Vụ, Ý Định Và Mức Ưu Tiên

**Branch**: `045-sri03-request-classification` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/045-sri03-request-classification/spec.md)

**Input**: Feature specification from `specs/045-sri03-request-classification/spec.md`

## Summary

Triển khai module **SRI-03 (Phân loại dịch vụ, ý định và mức ưu tiên)** kế thừa trực tiếp **AI Foundation** (`AIGateway`, `AIRepository`, `AIInteractionLog`) và tận dụng văn bản chuẩn hóa từ `SRI-01` (nếu có). Mô hình sử dụng **Hybrid (Deterministic Vietnamese Classifier + Transparent Priority Rules + Optional Gemini Structured Classification)**:
- Đề xuất `predicted_service_type` (`FREIGHT`, `RENTAL`, `WAREHOUSE`, hoặc `INSUFFICIENT_INFO`), `predicted_intent` (`INQUIRY`, `QUOTE_REQUEST`, `CHANGE_REQUEST`, `COMPLAINT`, hoặc `INSUFFICIENT_INFO`), `predicted_priority` (`LOW`, `NORMAL`, `HIGH`, `URGENT`), `confidence_score` (`0.0`–`1.0`) và `signals`.
- Mức ưu tiên luôn tính bằng bộ quy tắc minh bạch (thời điểm dự kiến, từ khóa khẩn cấp/sự cố/khiếu nại), tuyệt đối không suy diễn giá trị khách hàng từ dữ liệu nhạy cảm.
- `SAL` xác nhận `A1` (`ACCEPTED` / `EDITED` / `REJECTED`) trước khi áp dụng, đồng bộ feedback về `AIInteractionLog` và thống kê `Macro F1` / `false alarm` cho `MGR`/`ADM`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + `theme.css`, `AIGateway` (`httpx`)  
**Storage**: SQLite (`freight_dev.db` / in-memory SQLite cho test) với bảng `request_classification_results` và tái sử dụng `ai_interaction_logs`  
**Testing**: `pytest` + `httpx` (`TestClient` offline với tập test đánh giá `Macro F1` + confusion matrix)  
**Target Platform**: Web Application (SSR Jinja2 + REST API `/api/v1/ai/sri-03/...`)  
**Project Type**: Layered Monolith Web Application  
**Performance Goals**: `< 1s` cho deterministic fallback; `<= 8s` p95 với Gemini  
**Constraints**: Không tự động đổi `ServiceRequest.service_type` khi `SAL` chưa xác nhận; optimistic lock `version`; `0px` border-radius UI  
**Scale/Scope**: Trang chi tiết yêu cầu `SAL` (`/sales/requests/{request_code}`), API `/api/v1/ai/sri-03/*`, và API thống kê chất lượng

## Constitution Check

| Nguyên tắc | Đánh giá | Ghi chú tuân thủ |
| :--- | :--- | :--- |
| **I. Layered Architecture** | **PASS** | Router (`api/v1/ai_sri03.py`, `web/sales_requests_intake.py`) chỉ validate & render; logic phân loại, rule ưu tiên và review nằm ở `src/services/sri03_classification_service.py`; DB qua `src/repositories/ai_repo.py`. |
| **II. State Machine & Immutable Audit** | **PASS** | `RequestClassificationResult.review_status` đi từ `PENDING_REVIEW` ➔ `ACCEPTED` / `EDITED` / `REJECTED`; đồng bộ feedback bất biến vào `AIInteractionLog`. |
| **III. Strict Concurrency & ACID** | **PASS** | Review dùng optimistic lock `version` (`409 Conflict` khi xung đột). |
| **IV. Test-Driven Verification** | **PASS** | Unit test kiểm tra `Macro F1 >= 0.85` + confusion matrix trên tập test độc lập, priority rules, `INSUFFICIENT_INFO`, review `A1`; contract test RBAC; integration test SSR. |
| **V. Security, Observability & Simplicity** | **PASS** | Tái sử dụng `AIGateway`, cờ `SRI03_ENABLED`, chuẩn `logging`, không lộ secret. |
| **VI. Unified Precision UI/UX (0px Radius)** | **PASS** | Thẻ `SRI-03` trên `sales/requests/detail.html` dùng `0px` border-radius, Bootstrap Icons, badge màu chuẩn. |

## Project Structure

### Documentation (this feature)

```text
specs/045-sri03-request-classification/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
└── contracts/
    └── sri03_api.md
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Bổ sung SRI03_ENABLED (mặc định true)
├── models/
│   ├── request_classification.py        # NEW: RequestClassificationResult
│   └── __init__.py                      # Export RequestClassificationResult
├── schemas/
│   └── ai_sri03.py                      # NEW: Schemas cho SRI-03 classify, review, metrics
├── repositories/
│   └── ai_repo.py                       # Mở rộng CRUD cho RequestClassificationResult & metrics SRI-03
├── services/
│   ├── ai_gateway.py                    # Hỗ trợ cờ SRI03_ENABLED
│   └── sri03_classification_service.py  # NEW: Deterministic classifier + priority rules + optional Gemini + review & Macro F1
├── api/v1/
│   ├── ai_sri03.py                      # NEW: /api/v1/ai/sri-03/*
│   └── api_router.py                    # Đăng ký ai_sri03 router
├── web/
│   └── sales_requests_intake.py         # Tích hợp SSR classify & review trên detail yêu cầu
└── templates/
    └── sales/
        └── requests/
            └── detail.html              # Khối UI Phân loại dịch vụ, ý định, ưu tiên & xác nhận A1

tests/
├── unit/
│   └── test_sri03_classification.py     # NEW: Macro F1 >= 0.85, confusion matrix, priority rules, INSUFFICIENT_INFO, review
├── contract/
│   └── test_ai_sri03_api.py             # NEW: Contract & RBAC test cho /api/v1/ai/sri-03/*
└── integration/
    └── test_sri03_workflow.py           # NEW: Luồng SSR SAL phân loại -> xác nhận A1 -> MGR xem metrics
```

**Structure Decision**: Kế thừa kiến trúc monolith phân tầng của `043`/`044`, dùng chung `AIRepository` và `AIGateway`.

## Complexity Tracking

Không có vi phạm Constitution nào cần giải trình.

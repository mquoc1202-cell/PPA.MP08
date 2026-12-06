# Implementation Plan: SRI-04 Trích Xuất Thông Tin Nghiệp Vụ

**Branch**: `046-sri04-info-extraction` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/046-sri04-info-extraction/spec.md)

**Input**: Feature specification from `specs/046-sri04-info-extraction/spec.md`

## Summary

Triển khai module **SRI-04 (Trích xuất thông tin nghiệp vụ)** kế thừa **AI Foundation** (`AIGateway`, `AIRepository`, `AIInteractionLog`) và tận dụng văn bản chuẩn hóa từ `SRI-01` (nếu có). Hệ thống trích xuất bộ trường theo từng loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`), mỗi trường lưu kèm `source_span`, `confidence`, `field_status` (`EXTRACTED` / `CONFIRMED` / `CORRECTED`) và kết quả kiểm tra bằng rule Stage 1. Các trường có `confidence < 0.65` bị gắn cờ cần kiểm tra thủ công và không tự lưu. `SAL` rà soát/chỉnh sửa từng trường với optimistic lock `version`, đồng bộ feedback về `AIInteractionLog`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + `theme.css`, `AIGateway` (`httpx`)  
**Storage**: SQLite (`freight_dev.db` / in-memory SQLite cho test) với bảng `request_extraction_results` và tái sử dụng `ai_interaction_logs`  
**Testing**: `pytest` + `httpx` (`TestClient` offline với tập test field-level `F1 >= 0.90` / `>= 0.80`)  
**Target Platform**: Web Application (SSR Jinja2 + REST API `/api/v1/ai/sri-04/...`)  
**Project Type**: Layered Monolith Web Application  
**Performance Goals**: `< 1s` cho deterministic regex/rule fallback; `<= 8s` p95 với Gemini  
**Constraints**: Không tự lưu trường `confidence < 0.65`; mọi giá trị trích xuất kiểm tra qua rule Stage 1; `0px` border-radius UI  
**Scale/Scope**: Trang chi tiết yêu cầu `SAL` (`/sales/requests/{request_code}`), API `/api/v1/ai/sri-04/*`, và API thống kê `MGR`/`ADM`

## Constitution Check

| Nguyên tắc | Đánh giá | Ghi chú tuân thủ |
| :--- | :--- | :--- |
| **I. Layered Architecture** | **PASS** | Router (`api/v1/ai_sri04.py`, `web/sales_requests_intake.py`) chỉ validate & render; logic trích xuất, Stage 1 validation và review nằm ở `src/services/sri04_extraction_service.py`; DB qua `src/repositories/ai_repo.py`. |
| **II. State Machine & Immutable Audit** | **PASS** | Trường đi từ `EXTRACTED` ➔ `CONFIRMED` / `CORRECTED`; bản trích xuất đi từ `PENDING_REVIEW` ➔ `CONFIRMED` / `CORRECTED` / `REJECTED`; đồng bộ feedback bất biến vào `AIInteractionLog`. |
| **III. Strict Concurrency & ACID** | **PASS** | Review dùng optimistic lock `version` (`409 Conflict` khi xung đột). |
| **IV. Test-Driven Verification** | **PASS** | Unit test kiểm tra field-level `F1 >= 0.90` (SĐT/ngày giờ/khối lượng) & `>= 0.80` (địa chỉ), kiểm tra rule Stage 1, ngưỡng confidence, review `A1`; contract test RBAC; integration test SSR. |
| **V. Security, Observability & Simplicity** | **PASS** | Tái sử dụng `AIGateway`, cờ `SRI04_ENABLED`, chuẩn `logging`, không lộ secret. |
| **VI. Unified Precision UI/UX (0px Radius)** | **PASS** | Thẻ `SRI-04` trên `sales/requests/detail.html` dùng `0px` border-radius, bảng 1 cột giá trị chỉnh sửa + `source_span` + badge `confidence` & cảnh báo Stage 1. |

## Project Structure

### Documentation (this feature)

```text
specs/046-sri04-info-extraction/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
└── contracts/
    └── sri04_api.md
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Bổ sung SRI04_ENABLED (mặc định true)
├── models/
│   ├── request_extraction.py            # NEW: RequestExtractionResult
│   └── __init__.py                      # Export RequestExtractionResult
├── schemas/
│   └── ai_sri04.py                      # NEW: Schemas cho SRI-04 extract, field item, review, metrics
├── repositories/
│   └── ai_repo.py                       # Mở rộng CRUD cho RequestExtractionResult & metrics SRI-04
├── services/
│   ├── ai_gateway.py                    # Hỗ trợ cờ SRI04_ENABLED
│   └── sri04_extraction_service.py      # NEW: Deterministic regex/rule extractor + Stage 1 validator + optional Gemini + field review
├── api/v1/
│   ├── ai_sri04.py                      # NEW: /api/v1/ai/sri-04/*
│   └── api_router.py                    # Đăng ký ai_sri04 router
├── web/
│   └── sales_requests_intake.py         # Tích hợp SSR extract & review trên detail yêu cầu
└── templates/
    └── sales/
        └── requests/
            └── detail.html              # Khối UI Trích xuất trường nghiệp vụ & xác nhận từng trường

tests/
├── unit/
│   └── test_sri04_extraction.py         # NEW: Field-level F1 >= 0.90/0.80, Stage 1 conflict checks, low-confidence guard, review
├── contract/
│   └── test_ai_sri04_api.py             # NEW: Contract & RBAC test cho /api/v1/ai/sri-04/*
└── integration/
    └── test_sri04_workflow.py           # NEW: Luồng SSR SAL trích xuất -> sửa/xác nhận trường -> MGR xem metrics
```

**Structure Decision**: Kế thừa kiến trúc monolith phân tầng của `043`/`044`/`045`, dùng chung `AIRepository` và `AIGateway`.

## Complexity Tracking

Không có vi phạm Constitution nào cần giải trình.

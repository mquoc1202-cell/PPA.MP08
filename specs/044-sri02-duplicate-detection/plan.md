# Implementation Plan: SRI-02 Phát Hiện Yêu Cầu Trùng Hoặc Liên Quan

**Branch**: `044-sri02-duplicate-detection` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/044-sri02-duplicate-detection/spec.md)

**Input**: Feature specification from `specs/044-sri02-duplicate-detection/spec.md`

## Summary

Triển khai module **SRI-02 (Phát hiện yêu cầu trùng hoặc liên quan)** tái sử dụng trực tiếp lớp nền **AI Foundation** (`AIGateway`, `AIRepository`, `AIInteractionLog`) đã xây dựng ở `043`. Hệ thống chấm điểm ứng viên trong cửa sổ gần đây (mặc định 30 ngày) dựa trên bộ tiêu chí xác định đa chiều (**SĐT chuẩn hóa, email, loại dịch vụ, khoảng thời gian, địa điểm, độ trùng nội dung**, ưu tiên dùng bản chuẩn hóa đã `ACCEPTED`/`EDITED` của `SRI-01` nếu có), trả về **tối đa 5 ứng viên** kèm lý do khớp rõ ràng, hỗ trợ tăng cường giải thích ngữ nghĩa tùy chọn qua Gemini (`AIGateway`) và luôn fallback sạch về deterministic scoring. `SAL` giữ quyền quyết định `A1` (`CONFIRMED_DUPLICATE` / `LINKED_FOLLOWUP` / `NOT_DUPLICATE`), tuyệt đối không tự gộp hồ sơ, và đồng bộ feedback để `MGR`/`ADM` theo dõi tỷ lệ cảnh báo bị bỏ qua.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + `theme.css`, `AIGateway` (`httpx`)  
**Storage**: SQLite (`freight_dev.db` / in-memory SQLite cho test) với bảng mới `duplicate_check_candidates` và tái sử dụng `ai_interaction_logs`  
**Testing**: `pytest` + `httpx` (`TestClient` offline với deterministic fallback & mock provider)  
**Target Platform**: Web Application (SSR Jinja2 + REST API `/api/v1/ai/sri-02/...`)  
**Project Type**: Layered Monolith Web Application  
**Performance Goals**: `< 2s` cho deterministic scoring; `<= 8s` p95 khi bật tăng cường ngữ nghĩa  
**Constraints**: Tối đa 5 ứng viên; không tự gộp `ServiceRequest` hoặc `Customer`; optimistic lock `version` khi lưu quyết định; `0px` border-radius UI  
**Scale/Scope**: Gắn vào trang chi tiết yêu cầu `SAL` (`/sales/requests/{request_code}`), API `SRI-02`, và API thống kê cảnh báo bỏ qua cho `MGR`/`ADM`

## Constitution Check

| Nguyên tắc | Đánh giá | Ghi chú tuân thủ |
| :--- | :--- | :--- |
| **I. Layered Architecture** | **PASS** | Router (`api/v1/ai_sri01.py` hoặc `ai_sri02.py`, `web/sales_requests_intake.py`) chỉ validate Pydantic & render SSR; logic chấm điểm & quyết định nằm trong `src/services/sri02_duplicate_service.py`; truy vấn DB nằm trong `src/repositories/ai_repo.py`. |
| **II. State Machine & Immutable Audit** | **PASS** | `DuplicateCheckCandidate.decision_status` đi từ `PENDING` ➔ `CONFIRMED_DUPLICATE` / `LINKED_FOLLOWUP` / `NOT_DUPLICATE`; đồng bộ bất biến vào `AIInteractionLog`. |
| **III. Strict Concurrency & ACID** | **PASS** | Cập nhật quyết định dùng optimistic lock `version` (`409 Conflict` khi xung đột). |
| **IV. Test-Driven Verification** | **PASS** | Có unit test chấm điểm/top-5/không tự gộp/tính `precision@5`, contract test API & RBAC, integration test SSR. |
| **V. Security, Observability & Simplicity** | **PASS** | Tái sử dụng `AIGateway`, cờ `SRI02_ENABLED`, chuẩn `logging`, không lộ secret. |
| **VI. Unified Precision UI/UX (0px Radius)** | **PASS** | Thẻ `SRI-02` trên `sales/requests/detail.html` dùng `0px` border-radius, Bootstrap Icons, bảng/danh sách rõ ràng. |

## Project Structure

### Documentation (this feature)

```text
specs/044-sri02-duplicate-detection/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
└── contracts/
    └── sri02_api.md
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Bổ sung SRI02_ENABLED (mặc định true)
├── models/
│   ├── duplicate_check_candidate.py     # NEW: DuplicateCheckCandidate
│   └── __init__.py                      # Export DuplicateCheckCandidate
├── schemas/
│   └── ai_sri02.py                      # NEW: Schemas cho SRI-02 check, decision, metrics
├── repositories/
│   └── ai_repo.py                       # Mở rộng CRUD cho DuplicateCheckCandidate & metrics bỏ qua
├── services/
│   ├── ai_gateway.py                    # Hỗ trợ cờ SRI02_ENABLED
│   └── sri02_duplicate_service.py       # NEW: Candidate scoring, lý do khớp, optional Gemini rerank/explain, decision & metrics
├── api/v1/
│   ├── ai_sri02.py                      # NEW: /api/v1/ai/sri-02/*
│   └── api_router.py                    # Đăng ký ai_sri02 router
├── web/
│   └── sales_requests_intake.py         # Tích hợp SSR check trùng & lưu quyết định trên detail yêu cầu
└── templates/
    └── sales/
        └── requests/
            └── detail.html              # Khối UI Top 5 ứng viên nghi trùng & 3 nút quyết định

tests/
├── unit/
│   └── test_sri02_duplicate.py          # NEW: Unit test scoring, top-5, no-merge, decision, metrics
├── contract/
│   └── test_ai_sri02_api.py             # NEW: Contract & RBAC test cho /api/v1/ai/sri-02/*
└── integration/
    └── test_sri02_workflow.py           # NEW: Luồng SSR SAL check trùng -> chọn quyết định -> MGR xem metrics
```

**Structure Decision**: Kế thừa trực tiếp kiến trúc của `043-ai-foundation-sri01`, đặt phần mở rộng `SRI-02` trong `src/services/sri02_duplicate_service.py` và `src/api/v1/ai_sri02.py` để tách biệt rõ ràng nhưng dùng chung `AIRepository` và `AIGateway`.

## Complexity Tracking

Không có vi phạm Constitution nào cần giải trình.

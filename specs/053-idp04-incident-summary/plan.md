# Implementation Plan: IDP-04 Tóm Tắt Chứng Từ Và Sự Cố

**Branch**: `053-idp04-incident-summary` | **Date**: 2026-12-03 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/053-idp04-incident-summary/spec.md)

**Input**: Feature specification from `specs/053-idp04-incident-summary/spec.md`

## Summary

Triển khai module **IDP-04 (Tóm tắt chứng từ và sự cố)** ở mức tự động hóa **A1**. Từ một chứng từ `IDP-01` (kèm kết quả đối chiếu `IDP-02` hoặc hồ sơ `TripIssue`), hệ thống tạo bản tóm tắt 5 phần (sự kiện, bên liên quan, số liệu gắn vùng nguồn, sai lệch, việc cần xử lý), hậu kiểm chặn 100% suy luận trách nhiệm pháp lý/bồi thường/duyệt phụ phí, cho phép người dùng chỉnh sửa trước khi lưu thành ghi chú nội bộ (`SAVED_NOTE`) với optimistic lock `version`, hỗ trợ kill switch `IDP04_ENABLED`, và API metrics cho `MGR`/`ADM`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+, `AIGateway`  
**Storage**: SQLite (`idp_incident_summaries`, `idp_document_jobs`, `idp_validation_results`, `trip_issues`, `ai_interaction_logs`)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 50ms` fallback xác định; `< 8s` khi gọi Gemini API  
**Constraints**: `>= 90%` không bỏ sót dữ kiện trên 50+ case; `100%` số liệu khớp nguồn; `0%` kết luận trách nhiệm/bồi thường/duyệt phụ phí; `border-radius: 0 !important;` theo Constitution Principle VI

## Constitution Check

- **I. Layered Architecture & Separation of Concerns**: PASS — Router chỉ validate/render; logic đặt trong `src/services/idp04_summary_service.py`; DB đặt trong `src/repositories/ai_repo.py`.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Lưu tách bản đề xuất gốc và ghi chú nội bộ cuối cùng; không tự phê duyệt phụ phí hay đổi trạng thái đơn/chuyến.
- **III. Strict Concurrency & ACID Booking**: PASS — Optimistic locking `version` khi lưu ghi chú nội bộ.
- **IV. Test-Driven Verification (TDD)**: PASS — Unit test >= 50 case, contract/RBAC test, SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Kill switch `IDP04_ENABLED`, `logging` chuẩn.
- **VI. Unified Precision UI/UX Design System**: PASS — Thẻ `IDP-04` trên `src/templates/idp/index.html` dùng `0px` border-radius và Bootstrap Icons.

## Project Structure

```text
specs/053-idp04-incident-summary/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── idp04_api.md

src/
├── core/config.py                        # IDP04_ENABLED
├── models/
│   ├── __init__.py                       # Export IdpIncidentSummary
│   └── idp_document.py                   # Thêm model idp_incident_summaries
├── schemas/ai_idp04.py                   # Pydantic schemas cho IDP-04
├── repositories/ai_repo.py               # CRUD, lock, metrics cho IDP-04
├── services/
│   ├── ai_gateway.py                     # Hỗ trợ IDP-04
│   └── idp04_summary_service.py          # Tạo tóm tắt 5 phần, neo nguồn, guardrail, lưu ghi chú, metrics
├── api/v1/
│   ├── api_router.py                     # Đăng ký ai_idp04_router
│   └── ai_idp04.py                       # Endpoints /api/v1/ai/idp-04/*
├── web/idp.py                            # Thêm SSR POST /idp/jobs/{job_id}/summarize & /summaries/{summary_id}/save
└── templates/idp/index.html              # Thêm thẻ Tóm tắt chứng từ & sự cố (IDP-04)

tests/
├── unit/test_idp04_summary.py
├── contract/test_ai_idp04_api.py
└── integration/test_idp04_workflow.py
```

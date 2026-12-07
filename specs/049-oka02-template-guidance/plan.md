# Implementation Plan: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Branch**: `049-oka02-template-guidance` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/049-oka02-template-guidance/spec.md)

**Input**: Feature specification from `specs/049-oka02-template-guidance/spec.md`

## Summary

Triển khai module **OKA-02 (Tìm biểu mẫu và hướng dẫn theo tình huống)** ở mức tự động hóa **A0** trên nền tảng `OKA-01`. Từ mô tả tình huống tiếng Việt, hệ thống truy xuất tối đa **top-3** biểu mẫu/SOP ở trạng thái `ACTIVE` theo đúng quyền đọc của vai trò; phân loại các trường cần chuẩn bị thành 3 nhóm (`SYSTEM`, `USER_INPUT`, `APPROVAL_REQUIRED`) mà không điền giả dữ liệu; liên kết tới phiên bản `ACTIVE` và cảnh báo rõ khi người dùng mở tài liệu `SUPERSEDED`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+, `AIGateway`, `OKA01KnowledgeService` helpers  
**Storage**: SQLite (`template_guidance_profiles`, `knowledge_documents`, `knowledge_chunks`, `ai_interaction_logs`)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 50ms` cho truy xuất top-3 & fallback xác định; `< 8s` khi gọi Gemini API  
**Constraints**: `>= 95%` top-3 accuracy trên tình huống chuẩn; `0%` đề xuất `SUPERSEDED` làm hiện hành; `0%` điền giả dữ liệu; `border-radius: 0 !important;` theo Constitution Principle VI  
**Scale/Scope**: 6 vai trò (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), 3 endpoints `/api/v1/ai/oka-02/*`, trang SSR `/knowledge/templates`

## Constitution Check

- **I. Layered Architecture & Separation of Concerns**: PASS — Router chỉ validate/render; nghiệp vụ đặt trong `src/services/oka02_template_service.py`; DB queries đặt trong `src/repositories/ai_repo.py`.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Mức `A0` chỉ đọc tham khảo, không tự tạo hay sửa chứng từ.
- **III. Strict Concurrency & ACID Booking**: PASS — Nạp profile và seed thực hiện trong transaction chuẩn.
- **IV. Test-Driven Verification (TDD)**: PASS — Unit test kiểm tra >= 20 tình huống chuẩn đạt `>= 95%` top-3, phân nhóm 3 loại trường, không điền giả dữ liệu, cảnh báo `SUPERSEDED`, contract/RBAC test, và SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Kill switch `OKA02_ENABLED`, pre-filter `allowed_roles`, `logging` chuẩn.
- **VI. Unified Precision UI/UX Design System**: PASS — Trang `/knowledge/templates` kế thừa `base.html`, `border-radius: 0 !important;`, Bootstrap Icons.

## Project Structure

```text
specs/049-oka02-template-guidance/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── oka02_api.md

src/
├── core/config.py                        # OKA02_ENABLED
├── models/
│   ├── __init__.py                       # Export TemplateGuidanceProfile
│   └── template_guidance.py              # Model template_guidance_profiles
├── schemas/ai_oka02.py                   # Pydantic schemas cho OKA-02
├── repositories/ai_repo.py               # Mở rộng truy xuất profile ACTIVE & tìm bản thay thế
├── services/
│   ├── ai_gateway.py                     # Hỗ trợ OKA-02
│   └── oka02_template_service.py         # Nghiệp vụ tìm top-3, phân nhóm 3 loại trường, cảnh báo SUPERSEDED
├── api/v1/
│   ├── api_router.py                     # Đăng ký ai_oka02_router
│   └── ai_oka02.py                       # Endpoints /api/v1/ai/oka-02/*
├── web/knowledge.py                      # Thêm SSR /knowledge/templates & /knowledge/templates/{doc_id}
└── templates/knowledge/
    ├── index.html                        # Liên kết sang Tìm biểu mẫu (OKA-02)
    └── templates.html                    # Giao diện OKA-02

tests/
├── unit/test_oka02_template.py
├── contract/test_ai_oka02_api.py
└── integration/test_oka02_workflow.py
```

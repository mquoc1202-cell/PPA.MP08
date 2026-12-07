# Implementation Plan: IDP-01 Phân Loại Và Trích Xuất Chứng Từ Thông Minh

**Branch**: `051-idp01-document-extraction` | **Date**: 2026-12-03 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/051-idp01-document-extraction/spec.md)

**Input**: Feature specification from `specs/051-idp01-document-extraction/spec.md`

## Summary

Triển khai module **IDP-01 (Phân loại và trích xuất chứng từ thông minh)** ở mức tự động hóa **A1**. Hỗ trợ `SAL`, `DSP`, `WHS`, `FIN` (và `MGR`/`ADM`) tải lên `PDF/JPG/PNG` (`<= 5 MB`, kiểm tra magic bytes), bảo toàn tệp gốc tại `storage/idp_documents/`, phân loại 6 loại chứng từ, trích xuất trường nghiệp vụ kèm `confidence`, vùng nguồn, cảnh báo ảnh mờ/chữ viết tay (không điền đoán ô `< 0.70`), giao diện xem ảnh/file gốc song song với trường để sửa & xác nhận (lưu lịch sử sửa riêng với optimistic lock `version`), retry có giới hạn cho job lỗi, và API metrics cho `MGR`/`ADM`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+, `AIGateway` (Gemini Multimodal `inlineData` + deterministic fallback)  
**Storage**: SQLite (`idp_document_jobs`, `idp_field_edit_histories`, `ai_interaction_logs`) + Local File Storage (`storage/idp_documents/`)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 100ms` với deterministic fallback; `< 8s` với Gemini Multimodal  
**Constraints**: `F1 >= 0.95` phân loại 6 nhóm chứng từ; `>= 0.95` exact/normalized match cho mã/ngày/số tiền/số lượng; `0%` tạo chứng từ `POSTED`; `border-radius: 0 !important;` theo Constitution Principle VI

## Constitution Check

- **I. Layered Architecture & Separation of Concerns**: PASS — Router (`src/api/v1/ai_idp01.py`, `src/web/idp.py`) chỉ validate/render; nghiệp vụ đặt trong `src/services/idp01_service.py`; DB đặt trong `src/repositories/ai_repo.py`.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Lưu tách tệp gốc, bản trích xuất gốc và lịch sử sửa; không tự tạo `POSTED` warehouse/payment/evidence.
- **III. Strict Concurrency & ACID Booking**: PASS — Optimistic locking (`version`) khi rà soát chỉnh sửa chứng từ.
- **IV. Test-Driven Verification (TDD)**: PASS — Unit test (30+ tài liệu mỗi loại / độ chính xác phân loại & trích xuất `>= 0.95`, low-confidence không điền đoán, retry giới hạn), contract/RBAC test, và SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Magic-byte check, `IDP01_ENABLED` kill switch, `logging` chuẩn.
- **VI. Unified Precision UI/UX Design System**: PASS — Trang `/idp` kế thừa `base.html`, `0px` border-radius, Bootstrap Icons.

## Project Structure

```text
specs/051-idp01-document-extraction/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── idp01_api.md

src/
├── core/config.py                        # IDP01_ENABLED, IDP_UPLOAD_DIR
├── models/
│   ├── __init__.py                       # Export IdpDocumentJob, IdpFieldEditHistory
│   └── idp_document.py                   # Models idp_document_jobs, idp_field_edit_histories
├── schemas/ai_idp01.py                   # Pydantic schemas cho IDP-01
├── repositories/ai_repo.py               # CRUD, lock, edit history, metrics cho IDP-01
├── services/
│   ├── ai_gateway.py                     # Hỗ trợ OKA/IDP01 flag & multimodal generateContent
│   └── idp01_service.py                  # Validate file, classify, extract, retry, review, metrics
├── api/v1/
│   ├── api_router.py                     # Đăng ký ai_idp01_router
│   └── ai_idp01.py                       # Endpoints /api/v1/ai/idp-01/*
├── web/idp.py                            # SSR /idp (upload, xem song song, sửa/xác nhận, retry)
├── main.py                               # Đăng ký web_idp_router
└── templates/idp/
    └── index.html                        # Giao diện IDP-01 xem file nguồn cạnh trường trích xuất

tests/
├── unit/test_idp01_extraction.py
├── contract/test_ai_idp01_api.py
└── integration/test_idp01_workflow.py
```

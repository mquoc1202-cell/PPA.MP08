# Implementation Plan: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán Chứng Từ

**Branch**: `052-idp02-document-validation` | **Date**: 2026-12-03 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/052-idp02-document-validation/spec.md)

**Input**: Feature specification from `specs/052-idp02-document-validation/spec.md`

## Summary

Triển khai module **IDP-02 (Kiểm tra tính đầy đủ và nhất quán chứng từ)** nối tiếp `IDP-01`. Hệ thống đối chiếu trường bắt buộc theo loại chứng từ `ACTIVE` và so sánh mã đơn/hồ sơ, khách hàng, biển số, dòng hàng, số lượng, tổng tiền với dữ liệu thật của `ServiceOrder`, `Trip`, `WarehouseLot`; áp dụng bảng tolerance xác định (không dùng LLM tự quyết sai lệch); phân loại phát hiện thành `BLOCKING`, `WARNING`, `INFO` kèm mã rule và giá trị hai phía; tích hợp nút kiểm tra & bảng đối chiếu hai phía trên `/idp`, kill switch `IDP02_ENABLED`, và API metrics cho `MGR`/`ADM`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+  
**Storage**: SQLite (`idp_validation_results`, `idp_document_jobs`, `service_orders`, `trips`, `warehouse_lots`, `ai_interaction_logs`)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 50ms` đối chiếu xác định  
**Constraints**: `Recall >= 0.95` lỗi chặn; `False-positive <= 0.10`; `100%` cảnh báo chỉ rõ rule + giá trị hai phía; `border-radius: 0 !important;` theo Constitution Principle VI

## Constitution Check

- **I. Layered Architecture & Separation of Concerns**: PASS — Router chỉ validate/render; logic đối chiếu đặt trong `src/services/idp02_validation_service.py`; DB đặt trong `src/repositories/ai_repo.py`.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Chỉ đọc hồ sơ gốc và lưu kết quả đối chiếu `IdpValidationResult`, không tự ghi sổ `POSTED`.
- **IV. Test-Driven Verification (TDD)**: PASS — Unit test (bộ case đủ thiếu trường, sai mã, sai số lượng, sai tiền, file đúng đo `Recall >= 0.95` & `FP <= 0.10`), contract/RBAC test, và SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Kill switch `IDP02_ENABLED`, `logging` chuẩn.
- **VI. Unified Precision UI/UX Design System**: PASS — Bảng đối chiếu hai phía trên `src/templates/idp/index.html` dùng `0px` border-radius và Bootstrap Icons.

## Project Structure

```text
specs/052-idp02-document-validation/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── idp02_api.md

src/
├── core/config.py                        # IDP02_ENABLED
├── models/
│   ├── __init__.py                       # Export IdpValidationResult
│   └── idp_document.py                   # Thêm model idp_validation_results
├── schemas/ai_idp02.py                   # Pydantic schemas cho IDP-02
├── repositories/ai_repo.py               # CRUD & metrics cho IDP-02
├── services/
│   ├── ai_gateway.py                     # Hỗ trợ IDP-02
│   └── idp02_validation_service.py       # Rule đối chiếu bắt buộc, so sánh 2 phía, tolerance, metrics
├── api/v1/
│   ├── api_router.py                     # Đăng ký ai_idp02_router
│   └── ai_idp02.py                       # Endpoints /api/v1/ai/idp-02/*
├── web/idp.py                            # Thêm SSR POST /idp/jobs/{job_id}/validate
└── templates/idp/index.html              # Thêm bảng đối chiếu hai phía IDP-02

tests/
├── unit/test_idp02_validation.py
├── contract/test_ai_idp02_api.py
└── integration/test_idp02_workflow.py
```

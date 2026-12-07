# Implementation Plan: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Branch**: `047-sri05-clarification-handover` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/047-sri05-clarification-handover/spec.md)

**Input**: Feature specification from `specs/047-sri05-clarification-handover/spec.md`

## Summary

Triển khai module **SRI-05 (Sinh câu hỏi làm rõ và bản tóm tắt bàn giao)** ở mức tự động hóa **A1** (AI đề xuất, `SAL` sửa/sao chép/xác nhận, hệ thống không tự gửi ra ngoài). Hệ thống tổng hợp dữ liệu hiện có từ `ServiceRequest`, `SRI-03`, `SRI-04` và `ServiceRequestClarification`, đối chiếu bộ trường bắt buộc theo dịch vụ (`FREIGHT`/`RENTAL`/`WAREHOUSE`) để chỉ sinh câu hỏi cho phần thiếu/mâu thuẫn, tạo bản tóm tắt bàn giao 5 phần, hậu kiểm chặn cam kết giá/lịch xe, lưu tách biệt bản gốc và bản `SAL` chỉnh sửa với optimistic lock `version`, ghi nhận điểm hữu ích (1–5) + feedback vào `AIInteractionLog`, và cung cấp API metrics cho `MGR`/`ADM`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+, `AIGateway` (Gemini `generateContent` REST + deterministic fallback)  
**Storage**: SQLite (`request_clarification_drafts`, `ai_interaction_logs`, `service_requests`, `request_extraction_results`)  
**Testing**: pytest + pytest-asyncio + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 50ms` với deterministic fallback; `< 8s` (theo `AI_TIMEOUT_SECONDS`) khi gọi Gemini API  
**Constraints**: Không tự gửi tin nhắn ra ngoài; không hỏi lại trường đã xác nhận; 100% chặn cam kết giá/lịch xe vô căn cứ; tuân thủ `border-radius: 0 !important;` theo Constitution Principle VI  
**Scale/Scope**: Tích hợp trên trang chi tiết yêu cầu của `SAL` (`/sales/requests/{request_code}`), 3 endpoints `/api/v1/ai/sri-05/*`, 2 SSR POST routes

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture & Separation of Concerns**: PASS — Router/Web (`src/api/v1/ai_sri05.py`, `src/web/sales_requests_intake.py`) chỉ validate/render; nghiệp vụ đặt trong `src/services/sri05_clarification_service.py`; truy vấn DB đặt trong `src/repositories/ai_repo.py`.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Không làm thay đổi state machine đơn hàng hay ghi đè `ServiceRequest` / `ServiceRequestClarification`; lưu tách bản AI đề xuất và bản `SAL` chỉnh sửa.
- **III. Strict Concurrency & ACID Booking**: PASS — Dùng optimistic locking (`version`) trong `AIRepository.update_clarification_review_with_lock` để chặn ghi đè đồng thời.
- **IV. Test-Driven Verification (TDD)**: PASS — Đầy đủ unit test (`>= 50` case kiểm tra độ phủ trường thiếu, không hỏi lại trường đã xác nhận, chặn cam kết), contract/RBAC test, và SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Kill switch `SRI05_ENABLED`, dùng `logging` chuẩn (không `print()`), không rò rỉ API key hay stack trace.
- **VI. Unified Precision UI/UX Design System**: PASS — Thẻ SRI-05 trên `src/templates/sales/requests/detail.html` dùng `border-radius: 0 !important;`, hairline border `#e2e8f0`, Bootstrap Icons, và hiển thị nút thao tác chỉ cho `SAL`.

## Project Structure

### Documentation (this feature)

```text
specs/047-sri05-clarification-handover/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── sri05_api.md
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Bổ sung SRI05_ENABLED
├── models/
│   ├── __init__.py                      # Export RequestClarificationDraft
│   └── request_clarification_draft.py   # Model request_clarification_drafts
├── schemas/
│   └── ai_sri05.py                      # Pydantic schemas cho SRI-05
├── repositories/
│   └── ai_repo.py                       # Mở rộng CRUD + lock + metrics cho SRI-05
├── services/
│   ├── ai_gateway.py                    # Hỗ trợ cờ sri05_enabled / SRI-05
│   └── sri05_clarification_service.py   # Nghiệp vụ sinh câu hỏi, tóm tắt, guardrail, review, metrics
├── api/v1/
│   ├── api_router.py                    # Đăng ký router ai_sri05
│   └── ai_sri05.py                      # Endpoints /api/v1/ai/sri-05/*
├── web/
│   └── sales_requests_intake.py         # SSR context & POST handlers cho SRI-05
└── templates/sales/requests/
    └── detail.html                      # Thẻ AI SRI-05 (câu hỏi làm rõ, tóm tắt 5 phần, copy, sửa/lưu, rating)

tests/
├── unit/test_sri05_clarification.py
├── contract/test_ai_sri05_api.py
└── integration/test_sri05_workflow.py
```

**Post-Design Constitution Re-Check**: Toàn bộ thiết kế giữ nguyên ranh giới phân tầng, bảo toàn dữ liệu gốc, hỗ trợ kill switch + fallback và tuân thủ Design System. Không có ngoại lệ cần giải trình.

# Implementation Plan: AI Foundation & SRI-01 Chuẩn Hóa Yêu Cầu Tiếng Việt

**Branch**: `043-ai-foundation-sri01` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/043-ai-foundation-sri01/spec.md)

**Input**: Feature specification from `specs/043-ai-foundation-sri01/spec.md`

## Summary

Xây dựng lớp nền **AI Foundation** (AI Gateway tập trung, cấu hình kill-switch, timeout/retry/fallback tự động, nhật ký kiểm toán `AIInteractionLog`) và tính năng đầu tiên **SRI-01 (Chuẩn hóa nội dung yêu cầu tiếng Việt)** gắn vào màn hình tiếp nhận yêu cầu của `SAL`. Kiến trúc sử dụng mô hình **Hybrid (Deterministic Vietnamese Rules + Gemini API tùy chọn qua `httpx`)**: khi có `GEMINI_API_KEY` và `AI_ENABLED=true`, hệ thống kết hợp rule chuẩn hóa định dạng với Gemini Structured Output + bộ hậu kiểm toàn vẹn định danh; khi thiếu key, tắt cờ, hoặc timeout/lỗi, hệ thống tự động fallback về bộ rule deterministic không gián đoạn luồng làm việc Stage 1.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy ORM, Pydantic v2, Jinja2, Bootstrap 5 + `theme.css` + GSAP 3.12, `httpx` (có sẵn cho Gemini REST API & TestClient)  
**Storage**: SQLite (`freight_dev.db` / in-memory SQLite cho test) với bảng mới `ai_interaction_logs` và `request_normalization_results`  
**Testing**: `pytest` + `pytest-asyncio` + `httpx` (`TestClient` & `MockAIProvider` offline)  
**Target Platform**: Web Application (SSR Jinja2 + REST API `/api/v1/ai/...`)  
**Project Type**: Layered Monolith Web Application (`src/core`, `src/models`, `src/schemas`, `src/repositories`, `src/services`, `src/api/v1`, `src/web`, `src/templates`)  
**Performance Goals**: Độ trễ p95 <= 8 giây cho tác vụ chuẩn hóa tương tác (`AI-NFR-03`); chế độ rule fallback < 50ms  
**Constraints**: Không ghi đè dữ liệu gốc của `ServiceRequest`; bắt buộc review `A1` (`ACCEPTED`/`EDITED`/`REJECTED`); không log secret/API key; 0px border-radius UI theo Constitution Principle VI  
**Scale/Scope**: Lớp nền dùng chung cho Stage 2 AI + luồng `SRI-01` trên màn hình chi tiết yêu cầu `SAL` và nhật ký AI cho `MGR`/`ADM`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Nguyên tắc | Đánh giá | Ghi chú tuân thủ |
| :--- | :--- | :--- |
| **I. Layered Architecture** | **PASS** | Router (`api/v1/ai_sri01.py`, `web/sales_requests_intake.py`) chỉ validate Pydantic & render Jinja2; toàn bộ logic AI Gateway, Rule Normalizer, Integrity Validator nằm ở `src/services/`; truy vấn DB đi qua `src/repositories/ai_repo.py`. |
| **II. State Machine & Immutable Audit** | **PASS** | `AIInteractionLog` bất biến; `RequestNormalizationResult` chuyển trạng thái hợp lệ `PENDING_REVIEW` → `ACCEPTED` / `EDITED` / `REJECTED`; `ServiceRequest` gốc không bị ghi đè. |
| **III. Strict Concurrency & ACID** | **PASS** | Lưu `AIInteractionLog` và `RequestNormalizationResult` trong transaction nguyên tử; dùng `version` optimistic lock khi review `ACCEPTED`/`EDITED`/`REJECTED`. |
| **IV. Test-Driven Verification** | **PASS** | Có unit test cho Rule Normalizer, Integrity Validator, AI Gateway fallback/kill-switch, contract test API, và integration test UI/RBAC. |
| **V. Security, Observability & Simplicity** | **PASS** | Đọc `GEMINI_API_KEY` từ `settings` (`.env`), không log secret; dùng `logging` chuẩn; gọi Gemini REST qua `httpx` sẵn có không thêm SDK cồng kềnh. |
| **VI. Unified Precision UI/UX (0px Radius)** | **PASS** | UI xem song song trước/sau, highlight diff, cảnh báo mơ hồ, nút Chấp nhận/Sửa/Từ chối tuân thủ `0px` border-radius, Bootstrap Icons, và màu chuẩn `theme.css`. |

## Project Structure

### Documentation (this feature)

```text
specs/043-ai-foundation-sri01/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/
│   └── requirements.md
└── contracts/
    └── ai_sri01_api.md
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Đã có GEMINI_API_KEY, GEMINI_MODEL, AI_ENABLED, AI_TIMEOUT_SECONDS
├── models/
│   ├── ai_interaction_log.py            # NEW: AIInteractionLog
│   ├── request_normalization.py         # NEW: RequestNormalizationResult
│   └── __init__.py                      # Export model mới
├── schemas/
│   └── ai_sri01.py                      # NEW: Pydantic schemas cho Gateway, SRI-01 normalize & review, AI logs
├── repositories/
│   └── ai_repo.py                       # NEW: AIRepository (logs & normalization results)
├── services/
│   ├── ai_gateway.py                    # NEW: AIGateway, GeminiProvider (httpx), Mock/Fallback handling, PII minimization
│   └── sri01_normalization_service.py   # NEW: Vietnamese rule normalizer, diff highlighter, ambiguity detector, integrity validator, review workflow
├── api/v1/
│   ├── ai_sri01.py                      # NEW: /api/v1/ai/sri-01/* & /api/v1/ai/logs
│   └── api_router.py                    # Đăng ký ai_sri01 router
├── web/
│   └── sales_requests_intake.py         # Bổ sung SSR endpoint & context hiển thị SRI-01 trên chi tiết yêu cầu SAL
└── templates/
    └── sales/
        └── request_detail.html          # Khối UI song song Trước/Sau, cảnh báo, nút Chấp nhận/Sửa/Từ chối

tests/
├── unit/
│   ├── test_ai_gateway.py               # NEW: Test timeout, fallback, kill-switch, privacy mask
│   └── test_sri01_normalization.py      # NEW: Test 100% integrity rules, units, dates, phones, ambiguity, review
├── contract/
│   └── test_ai_sri01_api.py             # NEW: Contract & RBAC test cho API /api/v1/ai/*
└── integration/
    └── test_sri01_workflow.py           # NEW: Luồng SSR SAL normalize -> review -> audit log MGR/ADM
```

**Structure Decision**: Giữ nguyên kiến trúc phân tầng monolith hiện tại của repo (`src/core`, `models`, `schemas`, `repositories`, `services`, `api/v1`, `web`, `templates`). Không tách microservice riêng để đảm bảo đơn giản và nhất quán với Stage 1.

## Complexity Tracking

Không có vi phạm Constitution nào cần giải trình.

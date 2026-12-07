# Implementation Plan: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Branch**: `050-oka04-context-assistant` | **Date**: 2026-12-03 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/050-oka04-context-assistant/spec.md)

**Input**: Feature specification from `specs/050-oka04-context-assistant/spec.md`

## Summary

Triển khai module **OKA-04 (Trợ lý theo ngữ cảnh hồ sơ)** ở mức tự động hóa **A0** (read-only, không thay đổi dữ liệu). Cho phép nhân viên từ màn hình `ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE` hỏi *"bước tiếp theo hợp lệ là gì?"*; kết hợp trạng thái thực tế từ DB với tài liệu `ACTIVE`, tách rõ **Rule cứng hệ thống** và **Hướng dẫn vận hành**, phát hiện `stale_context` khi dữ liệu đã đổi sau lúc mở màn hình, và chỉ hiển thị liên kết thao tác theo quyền của vai trò.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+, `AIGateway`, `OKA01KnowledgeService`  
**Storage**: SQLite (`service_orders`, `trips`, `warehouse_lots`, `knowledge_documents`, `ai_interaction_logs`)  
**Testing**: pytest + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 50ms` kiểm tra trạng thái + rule SRS + fallback; `< 8s` khi gọi Gemini diễn giải  
**Constraints**: `0%` đề xuất chuyển trạng thái trái SRS; `100%` phát hiện `stale_context`; `0%` thay đổi dữ liệu hay lộ action URL trái quyền; `border-radius: 0 !important;` theo Constitution Principle VI

## Constitution Check

- **I. Layered Architecture & Separation of Concerns**: PASS — Router chỉ validate/render; logic đặt trong `src/services/oka04_context_service.py`; truy vấn đặt trong service/repo chuẩn.
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Bảo vệ nghiêm ngặt máy trạng thái SRS, không tự ghi DB nghiệp vụ.
- **III. Strict Concurrency & ACID Booking**: PASS — Kiểm tra `expected_status` và `expected_version` chống tư vấn trên context cũ.
- **IV. Test-Driven Verification (TDD)**: PASS — Unit test bao phủ toàn bộ trạng thái chính & ngoại lệ của 4 đối tượng, stale context, RBAC filtering, contract test và SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Kill switch `OKA04_ENABLED`, truyền dữ liệu tối thiểu, `logging` chuẩn.
- **VI. Unified Precision UI/UX Design System**: PASS — Giao diện `/knowledge/context` kế thừa `base.html`, `0px` border-radius, Bootstrap Icons.

## Project Structure

```text
specs/050-oka04-context-assistant/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── oka04_api.md

src/
├── core/config.py                        # OKA04_ENABLED
├── schemas/ai_oka04.py                   # Pydantic schemas cho OKA-04
├── services/
│   ├── ai_gateway.py                     # Hỗ trợ OKA-04
│   └── oka04_context_service.py          # Kiểm tra trạng thái DB, stale context, SRS rules, tài liệu ACTIVE, checklist theo quyền
├── api/v1/
│   ├── api_router.py                     # Đăng ký ai_oka04_router
│   └── ai_oka04.py                       # Endpoint POST /api/v1/ai/oka-04/next-step
├── web/knowledge.py                      # Thêm SSR /knowledge/context
└── templates/knowledge/
    ├── index.html                        # Liên kết sang Trợ lý ngữ cảnh (OKA-04)
    └── context.html                      # Giao diện OKA-04

tests/
├── unit/test_oka04_context.py
├── contract/test_ai_oka04_api.py
└── integration/test_oka04_workflow.py
```

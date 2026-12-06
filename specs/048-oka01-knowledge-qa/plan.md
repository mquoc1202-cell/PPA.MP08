# Implementation Plan: OKA-01 Trợ Lý Tri Thức Nghiệp Vụ — Hỏi Đáp Theo Vai Trò Có Trích Dẫn

**Branch**: `048-oka01-knowledge-qa` | **Date**: 2026-12-02 | **Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/048-oka01-knowledge-qa/spec.md)

**Input**: Feature specification from `specs/048-oka01-knowledge-qa/spec.md`

## Summary

Triển khai module **OKA-01 (Trợ lý tri thức nghiệp vụ — Hỏi đáp theo vai trò có trích dẫn)** ở mức tự động hóa **A0** (tham khảo, con người quyết định). Hệ thống quản lý kho tài liệu tri thức (`KnowledgeDocument`, `KnowledgeChunk`) theo cấu trúc heading, phiên bản và trạng thái `ACTIVE` / `SUPERSEDED`; lọc quyền đọc theo vai trò trước khi truy xuất; xếp hạng đoạn nguồn bằng bộ tìm kiếm tiếng Việt chuẩn hóa; sinh câu trả lời theo cấu trúc **Policy/Rule → SOP → Template** qua `AIGateway` (Gemini + fallback xác định) kèm **citation** mở xem đúng đoạn nguồn; xử lý nguồn mâu thuẫn / *"chưa đủ căn cứ"*; hỗ trợ phản hồi **Đúng/Sai/Thiếu** và thống kê chất lượng cho `MGR`/`ADM`.

## Technical Context

**Language/Version**: Python 3.11+ (FastAPI)  
**Primary Dependencies**: FastAPI, SQLAlchemy 2.x, Pydantic v2, Jinja2, Bootstrap 5, Bootstrap Icons 1.11+, `AIGateway`  
**Storage**: SQLite (`knowledge_documents`, `knowledge_chunks`, `knowledge_qa_turns`, `ai_interaction_logs`)  
**Testing**: pytest + pytest-asyncio + httpx (`TestClient`)  
**Target Platform**: Windows/Linux Web Server (Uvicorn)  
**Project Type**: Layered Web Application (SSR Jinja2 + REST API `/api/v1`)  
**Performance Goals**: `< 100ms` cho truy xuất & fallback xác định; `< 8s` khi gọi Gemini API  
**Constraints**: `0%` lộ tài liệu trái quyền; `100%` kết luận có citation hợp lệ; `100%` thiếu nguồn trả *"chưa đủ căn cứ"*; giao diện `border-radius: 0 !important;` theo Constitution Principle VI  
**Scale/Scope**: 6 vai trò (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), 4 endpoints `/api/v1/ai/oka-01/*`, trang web SSR `/knowledge`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Layered Architecture & Separation of Concerns**: PASS — Router (`src/api/v1/ai_oka01.py`, `src/web/knowledge.py`) không chứa business logic hay SQL; nghiệp vụ đặt trong `src/services/oka01_knowledge_service.py`; truy vấn đặt trong `src/repositories/ai_repo.py` (hoặc `knowledge_repo.py`).
- **II. State Machine Integrity & Immutable Audit Trail**: PASS — Mức `A0` chỉ đọc tham khảo, không tác động state machine đơn/chuyến/lô/khoản thu; không trộn chunk giữa phiên bản `ACTIVE` và `SUPERSEDED`.
- **III. Strict Concurrency & ACID Booking**: PASS — Nạp tài liệu và lưu lượt hỏi đáp/feedback thực hiện trong transaction rõ ràng.
- **IV. Test-Driven Verification (TDD)**: PASS — Đầy đủ unit test (tập >= 80 câu hỏi kiểm tra `Recall@5 >= 0.90`, không lộ tài liệu trái quyền, *"chưa đủ căn cứ"*, xử lý mâu thuẫn), contract/RBAC test, và SSR integration test.
- **V. Security, Observability & Simplicity**: PASS — Kill switch `OKA01_ENABLED`, lọc quyền đọc trước khi rank, dùng `logging` chuẩn, không lưu toàn bộ tài liệu nội bộ vào `AIInteractionLog`.
- **VI. Unified Precision UI/UX Design System**: PASS — Trang `/knowledge` kế thừa `layout/base.html`, `border-radius: 0 !important;`, hairline border `#e2e8f0`, Bootstrap Icons.

## Project Structure

### Documentation (this feature)

```text
specs/048-oka01-knowledge-qa/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── oka01_api.md
```

### Source Code (repository root)

```text
src/
├── core/
│   └── config.py                        # Bổ sung OKA01_ENABLED
├── models/
│   ├── __init__.py                      # Export KnowledgeDocument, KnowledgeChunk, KnowledgeQaTurn
│   └── knowledge_base.py                # Models knowledge_documents, knowledge_chunks, knowledge_qa_turns
├── schemas/
│   └── ai_oka01.py                      # Pydantic schemas cho OKA-01
├── repositories/
│   └── ai_repo.py                       # Mở rộng truy xuất chunk theo role, QA turn, feedback, metrics
├── services/
│   ├── ai_gateway.py                    # Hỗ trợ cờ oka01_enabled / OKA-01
│   └── oka01_knowledge_service.py       # Parser/chunker, role-filtered retriever, QA generator, feedback, metrics
├── api/v1/
│   ├── api_router.py                    # Đăng ký router ai_oka01
│   └── ai_oka01.py                      # Endpoints /api/v1/ai/oka-01/*
├── web/
│   └── knowledge.py                     # SSR trang hỏi đáp /knowledge & xem đoạn nguồn
├── main.py                              # Đăng ký router web knowledge
└── templates/knowledge/
    └── index.html                       # Giao diện hỏi đáp tri thức + modal/panel xem đoạn nguồn + feedback

tests/
├── unit/test_oka01_knowledge.py
├── contract/test_ai_oka01_api.py
└── integration/test_oka01_workflow.py
```

**Post-Design Constitution Re-Check**: Thiết kế đảm bảo ranh giới phân tầng, lọc quyền ở tầng truy xuất, không rò rỉ tài liệu trái quyền và tuân thủ Design System.

# API & SSR Contracts: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Feature**: `050-oka04-context-assistant` | **Date**: 2026-12-03

## 1. REST API (`/api/v1/ai/oka-04`)

### `POST /api/v1/ai/oka-04/next-step`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM` (401 nếu chưa đăng nhập)
- **Request Body**:
  ```json
  {
    "entity_type": "TRIP",
    "entity_code": "TRP-20261203-001",
    "expected_status": "UNASSIGNED",
    "expected_version": null,
    "question": "Bước tiếp theo hợp lệ là gì?"
  }
  ```
- **Response `200 OK`**: Trả về `ContextNextStepResponse` trong `ApiResponse` envelope.
  - Nếu dữ liệu thực tế đã đổi so với `expected_status` / `expected_version`: `stale_context = true`, `reload_message = "Dữ liệu hồ sơ đã thay đổi sau lúc mở màn hình. Vui lòng tải lại trang trước khi thao tác."`, `checklist = []`.
  - Nếu `current_user.role` không có quyền thực thi một bước trong checklist: `can_execute = false`, `action_url = null`.

## 2. SSR Routes (`src/web/knowledge.py`)

- `GET /knowledge/context`: Giao diện hỏi *"Bước tiếp theo hợp lệ là gì?"* cho `ORDER`, `TRIP`, `WAREHOUSE_LOT`, `RECEIVABLE`.
- `POST /knowledge/context`: Thực thi truy vấn ngữ cảnh và hiển thị Rule cứng SRS, Hướng dẫn vận hành, Checklist theo quyền, hoặc cảnh báo tải lại nếu `stale_context`.

# Data Model: OKA-04 Trợ Lý Theo Ngữ Cảnh Hồ Sơ

**Feature**: `050-oka04-context-assistant` | **Date**: 2026-12-03

## 1. Dữ liệu đọc từ các Entity hiện có (Read-Only)

- `ORDER` (`service_orders`): `order_code`, `status` (`CONFIRMED` | `IN_PROGRESS` | `COMPLETED` | `CANCELLED`), `service_type`, `version`.
- `TRIP` (`trips`): `trip_code` (hoặc `id`), `status` (`UNASSIGNED` | `ASSIGNED` | `PICKED_UP` | `IN_TRANSIT` | `DELIVERED` | `COMPLETED` | `CANCELLED`), `evidence` (kiểm tra có POD chưa), `issues` (kiểm tra sự cố mở).
- `WAREHOUSE_LOT` (`warehouse_lots`): `lot_code`, `status` (`WAITING_RECEIPT` | `IN_STORAGE` | `COMPLETED` | `CANCELLED`), `version`.
- `RECEIVABLE` (`service_orders`): `order_code`, `locked_amount_vnd`, `collected_amount_vnd`, `payment_due_date`, `status`, `version`.

## 2. Hợp đồng dữ liệu đầu vào / đầu ra (`ContextNextStepRequest` & `ContextNextStepResponse`)

- **Input**: `entity_type`, `entity_code`, `expected_status` (tùy chọn), `expected_version` (tùy chọn), `question` (mặc định *"Bước tiếp theo hợp lệ là gì?"*).
- **Output**:
  - `stale_context` (`bool`), `reload_message` (`str | null`)
  - `current_status` (`str`), `current_version` (`int | null`)
  - `hard_rules` (`list[str]`): Rule cứng của hệ thống (SRS/state machine)
  - `operational_guidance` (`list[str]`): Hướng dẫn vận hành từ tài liệu `ACTIVE`
  - `checklist` (`list[ChecklistStepItem]`): gồm `step_title`, `target_status`, `is_allowed_by_srs`, `can_execute`, `action_url` (`null` nếu thiếu quyền), `required_roles`
  - `citations` (`list[str]`): Mã tài liệu `ACTIVE` làm căn cứ

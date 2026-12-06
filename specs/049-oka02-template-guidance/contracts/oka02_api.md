# API & SSR Contracts: OKA-02 Tìm Biểu Mẫu Và Hướng Dẫn Theo Tình Huống

**Feature**: `049-oka02-template-guidance` | **Date**: 2026-12-02

## 1. REST API (`/api/v1/ai/oka-02`)

### 1.1 Đề xuất Top-3 biểu mẫu & trường cần chuẩn bị theo tình huống

- **Endpoint**: `POST /api/v1/ai/oka-02/recommend`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Request Body** (`TemplateRecommendInput`): `{"situation": "...", "top_k": 3}`
- **Response `200 OK`**:
  - `recommendations`: tối đa 3 phần tử (`doc_id`, `doc_code`, `template_code`, `title`, `version`, `status="ACTIVE"`, `subsystem`, `situation_summary`, `guidance_steps`, `system_fields`, `user_input_fields`, `approval_required_fields`, `score`).
  - Không bao giờ chứa tài liệu `SUPERSEDED` hoặc tài liệu trái quyền.
  - Không điền giả dữ liệu vào trường thiếu.

### 1.2 Mở chi tiết biểu mẫu / tài liệu (kèm cảnh báo `SUPERSEDED`)

- **Endpoint**: `GET /api/v1/ai/oka-02/templates/{doc_id}`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM` (403 nếu `user_role` không nằm trong `allowed_roles`)
- **Response `200 OK`**:
  - Trả về chi tiết biểu mẫu, 3 nhóm trường chuẩn bị, `is_superseded` (`bool`), `superseded_warning` (`str | null`), `active_replacement` (`{doc_id, doc_code, version} | null`).

## 2. SSR Routes (`src/web/knowledge.py`)

- `GET /knowledge/templates`: Giao diện tìm biểu mẫu theo tình huống.
- `POST /knowledge/templates`: Thực hiện gợi ý top-3 biểu mẫu `ACTIVE`.
- `GET /knowledge/templates/{doc_id}`: Mở chi tiết biểu mẫu (hiển thị banner cảnh báo đỏ/vàng nếu là bản `SUPERSEDED` + nút chuyển sang bản `ACTIVE`).

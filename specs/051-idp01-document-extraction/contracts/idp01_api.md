# API & SSR Contracts: IDP-01 Phân Loại Và Trích Xuất Chứng Từ

**Feature**: `051-idp01-document-extraction` | **Date**: 2026-12-03

## 1. REST API (`/api/v1/ai/idp-01`)

### 1.1 Upload & Trích xuất chứng từ (`PDF/JPG/PNG`)
- **Endpoint**: `POST /api/v1/ai/idp-01/extract` (multipart form: `file`, optional `hint_text`)
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Response `200 OK`**: `IdpJobResponse` (kèm `doc_type`, `extracted_fields`, `warnings`, `needs_manual_review`, `version`).

### 1.2 Xem tệp chứng từ gốc song song
- **Endpoint**: `GET /api/v1/ai/idp-01/jobs/{job_id}/file`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Response**: FileResponse trả tệp gốc (`Content-Type` theo MIME gốc).

### 1.3 Chạy lại job lỗi (`retry` giới hạn <= 3)
- **Endpoint**: `POST /api/v1/ai/idp-01/jobs/{job_id}/retry`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`

### 1.4 Rà soát, chỉnh sửa & xác nhận (`CONFIRMED` / `CORRECTED` / `REJECTED`)
- **Endpoint**: `POST /api/v1/ai/idp-01/jobs/{job_id}/review`
- **Body**: `IdpReviewInput` (`decision`, `field_updates`, `review_note`, `version`)
- **Guard**: Kiểm tra `version` (409 nếu xung đột), ghi `IdpFieldEditHistory` riêng, giữ nguyên `extracted_fields_json`, không tự tạo chứng từ `POSTED`.

### 1.5 Thống kê chất lượng IDP-01
- **Endpoint**: `GET /api/v1/ai/idp-01/metrics`
- **Role**: `MGR`, `ADM` (403 với các vai trò khác)

## 2. SSR Routes (`src/web/idp.py`)
- `GET /idp`: Danh sách job gần đây + form upload + màn hình rà soát song song ảnh/PDF nguồn cạnh trường.
- `POST /idp/upload`: Upload tệp PDF/JPG/PNG và trích xuất.
- `POST /idp/jobs/{job_id}/review`: Lưu chỉnh sửa & xác nhận trường.
- `POST /idp/jobs/{job_id}/retry`: Chạy lại job lỗi.

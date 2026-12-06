# API & SSR Contracts: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán

**Feature**: `052-idp02-document-validation` | **Date**: 2026-12-03

## 1. REST API (`/api/v1/ai/idp-02`)

### 1.1 Chạy kiểm tra đầy đủ & nhất quán
- **Endpoint**: `POST /api/v1/ai/idp-02/jobs/{job_id}/validate`
- **Role**: `SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`
- **Request Body**: `{"target_entity_type": "ORDER" | "TRIP" | "WAREHOUSE_LOT", "target_entity_code": "ORD-..."}`
- **Response `200 OK`**: `IdpValidationResponse` (`overall_status`, `blocking_count`, `warning_count`, `info_count`, `findings` gồm `rule_code`, `severity`, `field_name`, `extracted_value`, `system_value`, `message`).

### 1.2 Thống kê chất lượng IDP-02
- **Endpoint**: `GET /api/v1/ai/idp-02/metrics`
- **Role**: `MGR`, `ADM` (403 với các vai trò khác)

## 2. SSR Route (`src/web/idp.py`)
- `POST /idp/jobs/{job_id}/validate`: Chạy đối chiếu `IDP-02` và redirect `303` về `/idp?job_id={job_id}&validated=1` hiển thị bảng so sánh hai phía.

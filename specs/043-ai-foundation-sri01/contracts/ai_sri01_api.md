# API & UI Contracts: AI Foundation & SRI-01

## 1. REST API (`/api/v1/ai/...`)

Tất cả response bọc trong `ApiResponse` chuẩn (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

### 1.1 Kích hoạt chuẩn hóa SRI-01
- **Endpoint**: `POST /api/v1/ai/sri-01/requests/{request_code}/normalize`
- **Auth / RBAC**: Bắt buộc đăng nhập với vai trò `SAL` (`401` nếu chưa đăng nhập, `403` nếu sai vai trò).
- **Request Body** (JSON, optional override text):
  ```json
  {
    "source_text": "can chuyen 1.5tan hang tu kho tb ve bd, sdt 0909 123 456"
  }
  ```
  *(Nếu bỏ trống `source_text`, hệ thống tự tổng hợp từ `notes` + `service_details_json` của `ServiceRequest`.)*
- **Response `200 OK`**: Trả về `NormalizationResultItem` gồm `id`, `request_code`, `original_text`, `normalized_text`, `changes`, `warnings`, `review_status` (`PENDING_REVIEW`), `used_fallback`, `model_name`, `pipeline_version`, `latency_ms`, `interaction_code`, `version`.
- **Errors**: `400` nếu văn bản rỗng; `404` nếu không tìm thấy `request_code`.

### 1.2 Gửi quyết định rà soát `A1` (`ACCEPTED` / `EDITED` / `REJECTED`)
- **Endpoint**: `POST /api/v1/ai/sri-01/normalizations/{normalization_id}/review`
- **Auth / RBAC**: Chỉ `SAL`.
- **Request Body**:
  ```json
  {
    "decision": "ACCEPTED",
    "final_text": null,
    "review_note": "Chuẩn hóa chính xác",
    "version": 1
  }
  ```
  - Khi `decision == "EDITED"`: bắt buộc có `final_text` (không rỗng).
- **Response `200 OK`**: Trả về `NormalizationResultItem` đã cập nhật `review_status`, `final_text`, `reviewed_by_username`, `reviewed_at`.
- **Errors**: `400` nếu thiếu `final_text` khi `EDITED` hoặc đã review rồi; `409` nếu xung đột `version`.

### 1.3 Tra cứu nhật ký AI Foundation
- **Endpoint**: `GET /api/v1/ai/logs`
- **Auth / RBAC**: Chỉ `MGR` hoặc `ADM`.
- **Query Params**: `use_case_code`, `status`, `entity_code`, `page`, `page_size`.
- **Response `200 OK`**: Danh sách `AIInteractionLogItem` (không bao gồm API key hay dữ liệu nhạy cảm) + tổng số bản ghi.

## 2. SSR Web Integration (`/sales/requests/{request_code}`)

- Trên trang chi tiết yêu cầu của `SAL`, bổ sung thẻ **Chuẩn hóa nội dung tiếng Việt (AI SRI-01)** (chỉ hiển thị cho `SAL`, `MGR` xem ở chế độ chỉ đọc nếu có lịch sử).
- Có nút **Chuẩn hóa nội dung (AI)** gọi endpoint SSR/API, hiển thị **2 cột song song** (`Nội dung gốc` vs `Bản chuẩn hóa đề xuất`), badge đánh dấu `Fallback Rule` hoặc `Gemini`, danh sách thay đổi & cảnh báo mơ hồ, cùng 3 nút hành động: **Chấp nhận**, **Sửa & Lưu**, **Từ chối**.

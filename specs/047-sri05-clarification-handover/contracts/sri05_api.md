# API & SSR Contracts: SRI-05 Sinh Câu Hỏi Làm Rõ Và Bản Tóm Tắt Bàn Giao

**Feature**: `047-sri05-clarification-handover` | **Date**: 2026-12-02

## 1. REST API (`/api/v1/ai/sri-05`)

Tất cả JSON response tuân thủ envelope chuẩn `ApiResponse` (`{"success": bool, "data": ..., "error": ..., "meta": ...}`).

### 1.1 Sinh câu hỏi làm rõ & tóm tắt bàn giao

- **Endpoint**: `POST /api/v1/ai/sri-05/requests/{request_code}/generate`
- **Role**: `SAL` (403 với các vai trò khác)
- **Request Body** (`GenerateClarificationInput`, optional):
  ```json
  {
    "override_notes": null
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "success": true,
    "data": {
      "draft_id": 12,
      "request_code": "REQ-20261202-0001",
      "service_type": "FREIGHT",
      "missing_fields": ["dropoff_location", "estimated_weight_kg"],
      "conflict_items": [],
      "questions": [
        {
          "field_name": "dropoff_location",
          "question": "Quý khách vui lòng cho biết địa chỉ giao hàng cụ thể?",
          "reason": "Thiếu thông tin bắt buộc cho dịch vụ vận tải"
        }
      ],
      "handover_summary": {
        "need_summary": "Yêu cầu vận chuyển hàng hóa (FREIGHT)",
        "confirmed_data": ["Số điện thoại: 0909123456", "Điểm lấy hàng: Kho Tân Bình"],
        "unclear_items": ["Thiếu: Điểm giao hàng", "Thiếu: Khối lượng ước tính (kg)"],
        "deadline": "05/12/2026 08:30",
        "reference_code": "REQ-20261202-0001",
        "formatted_text": "..."
      },
      "final_questions": null,
      "final_handover_summary": null,
      "review_status": "DRAFT",
      "usefulness_rating": null,
      "version": 1,
      "provider_source": "FALLBACK"
    },
    "error": null,
    "meta": {}
  }
  ```
- **Error Cases**:
  - `404`: Không tìm thấy `request_code`
  - `403`: Không phải vai trò `SAL`
  - `503` / `400`: `SRI05_ENABLED=false` (kill switch đang tắt)

### 1.2 Lưu xác nhận / chỉnh sửa & chấm điểm hữu ích

- **Endpoint**: `POST /api/v1/ai/sri-05/drafts/{draft_id}/review`
- **Role**: `SAL`
- **Request Body** (`ClarificationReviewInput`):
  ```json
  {
    "action": "EDITED",
    "final_questions": ["Quý khách cho biết địa chỉ giao hàng và số kg dự kiến?"],
    "final_handover_summary": "Tóm tắt đã chỉnh sửa...",
    "usefulness_rating": 5,
    "version": 1
  }
  ```
- **Validation**:
  - `action` thuộc `ACCEPTED | EDITED | REJECTED`
  - `usefulness_rating` (nếu gửi): số nguyên `1..5`
  - Kiểm tra `version` khớp; nếu lệch trả `409 Conflict`
  - Kiểm tra hậu kiểm không cho lưu cam kết giá/lịch xe vô căn cứ (hoặc cảnh báo/chặn theo rule)

### 1.3 Thống kê chất lượng SRI-05

- **Endpoint**: `GET /api/v1/ai/sri-05/metrics`
- **Role**: `MGR`, `ADM` (403 với `SAL`, `DSP`, `FIN`, `WHS`)
- **Response `200 OK`**:
  ```json
  {
    "success": true,
    "data": {
      "total_drafts": 10,
      "accepted_count": 6,
      "edited_count": 3,
      "rejected_count": 1,
      "draft_pending_count": 0,
      "acceptance_rate": 0.9,
      "avg_usefulness_rating": 4.5,
      "rated_count": 8
    },
    "error": null,
    "meta": {}
  }
  ```

## 2. SSR Routes (`src/web/sales_requests_intake.py`)

- `POST /sales/requests/{request_code}/ai-clarify`: Sinh câu hỏi làm rõ & bản tóm tắt bàn giao, redirect `303` về `/sales/requests/{request_code}?clarify_generated=1`.
- `POST /sales/requests/{request_code}/ai-clarify/{draft_id}/review`: Lưu chỉnh sửa/xác nhận + điểm hữu ích (1–5), redirect `303` về `/sales/requests/{request_code}?clarify_reviewed=1`.

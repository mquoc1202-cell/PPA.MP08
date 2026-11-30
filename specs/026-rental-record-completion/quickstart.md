# Quickstart Validation Guide: RNT-05 — Hoàn tất hồ sơ thuê xe

**Feature**: `026-rental-record-completion` | **Date**: 2026-11-28 | **References**: [data-model.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/data-model.md), [rentals-completion-api.md](file:///d:/PPA.MP08_GROUP3/specs/026-rental-record-completion/contracts/rentals-completion-api.md)

## Prerequisites

- Hệ thống đã cài đặt Python 3.11+ và dependencies trong môi trường dev/test (`pytest`, `fastapi`, `sqlalchemy`, `httpx`).
- Các module tiền điều kiện `RNT-01`, `RNT-03`, `RNT-04`, `SAL-08`, `PUB-04` hoạt động bình thường (`pytest` nền pass 100%).

## End-to-End Validation Scenarios

1. **Scenario 1 — Điều kiện chốt & giữ nguyên số dư thanh toán (US1 / MVP)**:
   - Chuẩn bị đơn thuê `RENTAL` ở trạng thái thanh toán `UNPAID` hoặc `PARTIALLY_PAID`, hồ sơ thuê ở trạng thái `RETURNED` đã có đủ bằng chứng `HANDOVER` + `RETURN` và `0` phụ phí `PENDING`.
   - Thử chốt hoàn tất khi còn phụ phí `PENDING` hoặc khi hồ sơ đang `HANDED_OVER` -> hệ thống chặn `400 BusinessRuleViolationError`.
   - Duyệt/từ chối hết phụ phí `PENDING`, sau đó đăng nhập `DSP` gọi `POST /api/v1/rentals/{rental_code}/complete` (hoặc submit trên `/rentals/{rental_code}`).
   - **Expected**: Hồ sơ thuê -> `COMPLETED`, `ServiceOrder.status == "COMPLETED"`, `collected_amount_vnd` & `payment_status` (`UNPAID`/`PARTIALLY_PAID`) giữ nguyên 100%, nhật ký kiểm toán `BR-17` ghi `COMPLETED`, và gửi lặp với cùng `idempotency_key` trả `200` `meta.idempotent_replay=true`.

2. **Scenario 2 — Đối soát phụ phí `SAL-08` & thanh toán chỉ đọc (US2)**:
   - Trên một đơn thuê có giá báo giá chốt, 1 phụ phí `APPROVED`, 1 phụ phí `REJECTED` và số tiền đã thu một phần:
   - Mở `/rentals/{rental_code}` hoặc `GET /api/v1/rentals/{rental_code}`.
   - **Expected**: Hiển thị đủ các khoản phụ phí với người duyệt/thời điểm/ghi chú; `payment_summary.total_receivable_vnd == base_locked_amount_vnd + approved_surcharge_vnd` (`REJECTED` không cộng thêm); giao diện không chứa form thu tiền hay quản lý đặt cọc.

3. **Scenario 3 — Bất biến sau chốt, chứng từ bổ sung ngoại lệ, RBAC & `PUB-04` (US3)**:
   - Sau khi hồ sơ đã `COMPLETED`, thử `return-notes`, `handover-notes`, `return`, `modify` -> tất cả bị từ chối.
   - Đăng nhập `DSP` hoặc `SAL`, gửi `POST /api/v1/rentals/{rental_code}/completion-exceptions` kèm bằng chứng `PNG <= 5 MB` -> tạo chứng từ `PENDING`, trạng thái hồ sơ vẫn `COMPLETED`.
   - Thử để `DSP`/`SAL` gọi `.../decision` -> `403 Forbidden`.
   - Đăng nhập `MGR`, gọi `POST /api/v1/rentals/{rental_code}/completion-exceptions/{exception_code}/decision` (`APPROVED`) -> chứng từ chuyển `APPROVED`, nhật ký ngoại lệ lưu đủ người duyệt/thời điểm/ghi chú, tài được file bằng chứng; thử duyệt lần 2 -> bị chặn.
   - Tra cứu công khai `/api/v1/public/lookup` -> thấy trạng thái `COMPLETED` + milestone `RENTAL_COMPLETED`, không rò rỉ dữ liệu nội bộ (`BR-18`).

## Verification Commands

```powershell
pytest tests/unit/test_rental_completion_service.py tests/contract/test_rental_completion_api.py tests/integration/test_rental_completion_workflow.py -v
pytest
```

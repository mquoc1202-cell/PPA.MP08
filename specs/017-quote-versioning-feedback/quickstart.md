# Quickstart Validation Guide: Quản Lý Phiên Bản và Phản Hồi Báo Giá (SAL-05)

**Feature**: `017-quote-versioning-feedback`  
**Prerequisites**: Module `SAL-04` đang hoạt động (`quotes`, `quote_lines`, `quote_audit_logs`).

## 1. Chạy Kiểm Thử Tự Động

Chạy bộ test đơn vị, hợp đồng API và tích hợp SSR cho `SAL-05`:

```powershell
pytest tests/unit/test_quote_versioning_feedback.py tests/contract/test_sales_quote_feedback_api.py tests/integration/test_sales_quote_feedback_workflow.py -v
```

Chạy kiểm tra hồi quy toàn bộ dự án:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh End-to-End

1. **Từ chối sửa trực tiếp & Tạo bản nháp kế thừa (`US1`)**:
   - Đảm bảo có báo giá `v1` đang `SENT` còn hiệu lực.
   - Mở `/sales/quotes/{v1_code}` -> thử gửi `PUT /api/v1/sales/quotes/{v1_code}` -> nhận `400`.
   - Nhấn **Tạo Phiên Bản Điều Chỉnh (Nháp Mới)** (`POST /revise`) -> tạo bản `v2` trạng thái `DRAFT`, có `parent_quote_code == v1_code`, sao chép nguyên các dòng phí; `v1` vẫn đang `SENT`.
   - Phát hành `v2` (`POST /issue`) -> `v1` tự động chuyển `SUPERSEDED`, `v2` thành `SENT`; cả `v1` và `v2` đều đọc được trong bảng **Lịch Sử Phiên Bản**.

2. **Chặn phản hồi sai `BR-04` & Ghi nhận `REJECTED` → `v3` → `ACCEPTED` (`US2`)**:
   - Thử gọi `POST /api/v1/sales/quotes/{v1_code}/feedback` với `outcome=ACCEPTED` lên bản `v1` đang `SUPERSEDED` -> nhận `400` (`BR-04`).
   - Thử chấp thuận trên bản `DRAFT` hoặc bản `SENT` có `valid_until < hôm nay` (`EXPIRED`) -> nhận `400`.
   - Ghi nhận `REJECTED` trên bản `v2` còn hiệu lực với nội dung từ chối -> `v2` chuyển `REJECTED`.
   - Nhấn **Tạo Phiên Bản Điều Chỉnh** từ `v2` (`REJECTED`) -> tạo `v3` (`DRAFT`), sửa giá rồi phát hành -> `v3` chuyển `SENT`.
   - Ghi nhận `ACCEPTED` trên `v3` kèm tệp bằng chứng PNG/PDF hợp lệ -> `v3` chuyển `ACCEPTED`.
   - Thử tạo bản điều chỉnh `v4` hoặc phát hành thêm trên cùng yêu cầu sau khi `v3` đã `ACCEPTED` -> bị từ chối `400`.

3. **An toàn tệp bằng chứng (`NFR-07`), RBAC (`NFR-01`) & Cách ly `PUB-04` (`BR-18`) (`US3`)**:
   - Upload tệp giả `.pdf` chứa HTML `<script>` hoặc file > 5 MB -> bị chặn `400`.
   - Tải `/sales/quotes/{v3_code}/feedback/evidence` dưới vai trò `SAL` hoặc `MGR` -> thành công `200`, header `X-Content-Type-Options: nosniff`; dưới vai trò `DSP`/`ADM` hoặc chưa login -> bị chặn `403`/`303`.
   - Tra cứu `POST /lookup` trên `PUB-04`: không lộ lịch sử phiên bản, nội dung phản hồi hay tên tệp bằng chứng.

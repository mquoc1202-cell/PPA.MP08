# Quickstart Validation Guide: Lập và Kiểm Tra Báo Giá Dịch Vụ (SAL-04)

**Feature**: `016-service-quotation`  
**Prerequisites**: Python 3.11+, `pymupdf` đã cài đặt trong môi trường Python, module `SAL-01` & `SAL-02` đang hoạt động.

## 1. Chạy Kiểm Thử Tự Động

Chạy bộ test đơn vị, hợp đồng API và tích hợp SSR cho `SAL-04`:

```powershell
pytest tests/unit/test_quote_service.py tests/contract/test_sales_quotes_api.py tests/integration/test_sales_quotes_workflow.py -v
```

Chạy kiểm tra hồi quy toàn bộ dự án:

```powershell
pytest tests/ -q
```

## 2. Kịch Bản Xác Minh End-to-End

1. **Khởi tạo & Sửa bản nháp `DRAFT` (`US1` / `BR-03`)**:
   - Đảm bảo có 1 `ServiceRequest` ở trạng thái `CLARIFYING` (hoặc `QUOTING`) đã gắn hồ sơ `Customer` `ACTIVE`.
   - Đăng nhập `SAL`, mở `/sales/requests/{request_code}` -> nhấn **Lập Báo Giá Nháp** (mở `/sales/quotes/create?request_code={request_code}`).
   - Nhập 2 dòng phí (ví dụ dòng 1: `1.5` chuyến × `1,250,001` VND -> thành tiền `1,875,002` VND; dòng 2 miễn phí: `1` kiện × `0` VND) -> lưu nháp -> kiểm tra tổng cộng chính xác `1,875,002` VND.
   - Thử sửa trên nháp thành số lượng `0` hoặc đơn giá `-1000` -> nhận HTTP `400`, dữ liệu đã nhập được giữ nguyên.

2. **Kiểm tra điều kiện & Phát hành `DRAFT` → `SENT` (`US2` / `BR-04`)**:
   - Thử phát hành báo giá có ngày hết hiệu lực hôm qua -> hệ thống chặn (`400`).
   - Sửa `valid_until` thành ngày hợp lệ từ hôm nay trở đi, sau đó nhấn **Phát Hành Báo Giá (SENT)** -> báo giá chuyển `SENT`, yêu cầu dịch vụ chuyển `QUOTING`, và bản nháp không còn nút chỉnh sửa (cố `PUT` API cũng bị từ chối `400`).
   - Nếu lập thêm 1 nháp `v2` cho cùng yêu cầu rồi phát hành -> `v1` tự động chuyển `SUPERSEDED` và `v2` là bản `SENT` duy nhất.

3. **Xem/In & Tải PDF `TPL-SAL-001` (`US3`)**:
   - Trên `/sales/quotes/{quote_code}` nhấn **Tải PDF Báo Giá** (`/sales/quotes/{quote_code}/pdf`) -> nhận tệp `application/pdf` hợp lệ chứa mã báo giá, phiên bản, khách hàng, dòng phí, tổng tiền VND, ghi chú thuế ngoài hệ thống và ngày hết hiệu lực.

4. **RBAC `NFR-01` & Cách ly `PUB-04` (`BR-18`) (`US4`)**:
   - Đăng nhập `MGR`: xem `/sales/quotes`, xem chi tiết và tải PDF thành công (`200`); không có nút tạo/sửa/phát hành và `POST`/`PUT` bị chặn `403`.
   - Đăng nhập `DSP`/`ADM`: trả `403` trên `/sales/quotes*` và `/api/v1/sales/quotes*`.
   - Tra cứu `POST /lookup` trên `PUB-04`: không lộ giá báo giá, dòng phí hay điều kiện thương mại.

# Technical Research: Lập và Kiểm Tra Báo Giá Dịch Vụ (SAL-04)

**Feature**: `016-service-quotation`  
**Date**: 2026-11-28  
**Spec**: [spec.md](file:///d:/PPA.MP08_GROUP3/specs/016-service-quotation/spec.md)

## 1. Tính Toán Tiền Tệ Chính Xác & Làm Tròn Đồng (`BR-03`, SRS Mục 5)

- **Decision**: Sử dụng hoàn toàn `decimal.Decimal` với `ROUND_HALF_UP` (cấm kiểu `float`) cho phép nhân `quantity * Decimal(unit_price_vnd)` rồi làm tròn về số nguyên đồng (`int`), và lưu cột `line_amount_vnd`, `total_amount_vnd` bằng kiểu `Integer` (`BigInteger`/`Integer`) trong SQLite, riêng `quantity` lưu bằng `Numeric(14, 4, asdecimal=True)`.
- **Rationale**:
  - `SRS Mục 5` cấm dùng số thực (`float`) để tránh sai lệch tổng khi nhân số lượng thập phân (ví dụ `1.5 tấn`, `2.75 giờ`) với đơn giá VND.
  - `BR-03` yêu cầu: thành tiền từng dòng làm tròn đến đồng, tổng báo giá bằng tổng các thành tiền dòng đã làm tròn, đơn giá `>= 0`, số lượng `> 0`, và ít nhất một dòng có thành tiền dương (`total_amount_vnd > 0`, hỗ trợ dòng phụ trợ miễn phí `unit_price_vnd == 0`).
- **Alternatives Considered**:
  - Dùng `float` hoặc `Numeric` ở phía frontend JavaScript chỉ tính hiển thị: bị từ chối vì `SAL-04` yêu cầu tính toán và chặn dữ liệu sai hoàn toàn tại tầng backend (`Service`), còn tổng lưu DB phải là tổng của các dòng đã làm tròn.

## 2. Cơ Chế Sinh Tệp PDF Bản Báo Giá (`TPL-SAL-001`)

- **Decision**: Dùng thư viện `pymupdf` (`import pymupdf`, đã cài sẵn trong môi trường Python của dự án) kết hợp `insert_htmlbox` để render HTML cấu trúc bảng báo giá UTF-8 có dấu tiếng Việt đầy đủ thành luồng bytes PDF chuẩn (`%PDF-1.x`), phục vụ tải trực tiếp qua endpoint HTTP với header `Content-Disposition: attachment; filename="BaoGia_{quote_code}_v{version_number}.pdf"` và `apply_no_cache_headers`.
- **Rationale**:
  - Đã kiểm chứng thực tế trên môi trường hiện tại: `pymupdf` tạo được PDF hỗ trợ đầy đủ Unicode tiếng Việt (không lỗi font dấu) trong bộ nhớ RAM mà không cần cài thêm thư viện ngoài hay phụ thuộc GTK/Cairo (như `weasyprint`) trên Windows.
  - Nội dung sinh bởi `QuotePdfService` (hoặc helper chuyên trách) dùng hàm render thuần không truy vấn DB và có thể được trích xuất lại văn bản trực tiếp trong unit/integration tests bằng `pymupdf` để kiểm chứng nội dung (`quote_code`, `v{n}`, khách hàng, dòng phí, tổng VND, hạn hiệu lực, ghi chú thuế ngoài hệ thống).
- **Alternatives Considered**:
  - `reportlab` hoặc `weasyprint`: hiện chưa cài đặt trong `requirements.txt` / virtualenv và `weasyprint` cần thư viện hệ thống GTK trên Windows.

## 3. Liên Kết Vòng Đời Yêu Cầu (`SAL-02` ↔ `SAL-04`) & Quy Tắc `BR-04`

- **Decision**:
  - Khởi tạo bản nháp (`DRAFT`): yêu cầu nguồn (`ServiceRequest`) phải ở trạng thái `CLARIFYING` hoặc `QUOTING` (chặn `NEW`, `CONFIRMED`, `CLOSED_LOST`), đã đối chiếu gắn một `Customer` ở trạng thái `ACTIVE`, chưa có `ServiceOrder`/`Quote` đã `ACCEPTED` (`SAL-05`), và khóa `service_type` khớp nguyên bản yêu cầu (`BR-02`).
  - Phát hành (`DRAFT` → `SENT`): tái sử dụng bộ kiểm tra đầy đủ trường dịch vụ `_validate_effective_completeness` và `_compute_effective_details` từ `ServiceRequestIntakeService` (kết hợp gốc + làm rõ `TPL-SAL-002`), kiểm tra lại `Customer.status == 'ACTIVE'`, kiểm tra `valid_until >= today(Asia/Ho_Chi_Minh)` (`BR-04`), tự động chuyển mọi bản `SENT` trước đó của cùng `service_request_id` sang `SUPERSEDED`, cập nhật `Quote` hiện tại sang `SENT` và chuyển `ServiceRequest.status` từ `CLARIFYING` → `QUOTING` trong cùng 1 transaction nguyên tử (`NFR-05`).
  - Tính trạng thái hiển thị khi đọc (`EXPIRED`): nếu `Quote.status == 'SENT'` và thời điểm hiện tại `now(Asia/Ho_Chi_Minh) > datetime.combine(valid_until, time(23, 59, 59), tzinfo=HCM_TZ)` thì DTO trả `effective_status = 'EXPIRED'`, đồng thời giữ bản ghi DB là `'SENT'` (có thể làm cơ sở nhân bản sang bản mới ở `SAL-05`).
- **Rationale**:
  - Đáp ứng trọn vẹn cả SRS Mục 4.1, `BR-02`, `BR-04` và `SAL-04` AC3 ("Chỉ cho phát hành khi có đủ thông tin và hạn hiệu lực chưa qua; phát hành chuyển SENT và yêu cầu sang QUOTING").

## 4. Khóa Lạc Quan (Optimistic Locking) & Bất Biến Phiên Bản Đã Phát Hành

- **Decision**: Bổ sung cột `version` (mặc định `1`) trên `Quote`; mọi thao tác sửa `DRAFT` hoặc phát hành `DRAFT → SENT` dùng `update_with_version_lock` (`WHERE id = :id AND version = :expected_version AND status = 'DRAFT'`). Mọi thao tác sửa trực tiếp khi `status != 'DRAFT'` hoặc sai `version` đều bị từ chối (`400 Bad Request` / `409 Conflict`).
- **Rationale**:
  - Ngăn hai `SAL` ghi đè nhầm khi cùng chỉnh một bản nháp `DRAFT` (SRS Mục 5) và đảm bảo bất biến bản `SENT`/`SUPERSEDED` ngay cả khi gọi API trực tiếp (`TPL-SAL-001`).

## 5. Phân Quyền (`NFR-01`) & Cách Ly Công Khai (`BR-18`)

- **Decision**: Router API `/api/v1/sales/quotes*` và Web `/sales/quotes*` áp dụng `require_role([UserRole.SAL.value])` cho mọi thao tác tạo/sửa nháp/phát hành và `require_role([UserRole.SAL.value, UserRole.MGR.value])` cho xem danh sách, chi tiết/in và tải PDF. Không thay đổi projection công khai trong `ProgressLookupService` (`PUB-04`), bổ sung test khẳng định giá báo giá, dòng phí và điều kiện không lộ trên `/lookup`.
- **Rationale**: Tuân thủ nghiêm ngặt `NFR-01` và `BR-18`.

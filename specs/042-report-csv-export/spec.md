# Feature Specification: Xuất danh sách báo cáo (ADM-06)

**Feature Branch**: `042-report-csv-export`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "tạo module cho ADM-06" (from `docs/07_Administration_and_Reporting.pdf`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Xuất CSV danh sách đơn, lịch xe, tồn kho và công nợ đúng bộ lọc (Priority: P1)

Là quản lý (`MGR`) hoặc nhân viên được cấp quyền (`SAL`, `DSP`, `WHS`, `FIN`), tôi muốn xuất tệp CSV danh sách đơn dịch vụ, lịch xe, tồn kho hoặc công nợ theo đúng bộ lọc hiện tại (và toàn bộ kết quả thay vì chỉ trang đang mở) để đối chiếu số liệu ngoài hệ thống.

**Why this priority**: Đây là nhu cầu cốt lõi của `ADM-06` giúp nhân sự đối chiếu báo cáo định kỳ bằng bảng tính mà vẫn giữ nguyên tính chính xác so với dữ liệu gốc (`POL-ADM-002`).

**Independent Test**: Đăng nhập bằng `MGR`, mở trang Xuất báo cáo, chọn từng loại báo cáo (`ORDERS`, `VEHICLE_SCHEDULE`, `INVENTORY`, `RECEIVABLES`), áp dụng bộ lọc và xuất toàn bộ kết quả, kiểm tra tệp CSV có header metadata (loại báo cáo, điều kiện lọc, thời điểm xuất `Asia/Ho_Chi_Minh`), cột rõ nghĩa, số lượng dòng và tổng đối chiếu khớp danh sách nguồn.

**Acceptance Scenarios**:

1. **Given** `MGR` hoặc nhân viên có quyền mở chức năng Xuất báo cáo, **When** chọn loại báo cáo (`ORDERS`, `VEHICLE_SCHEDULE`, `INVENTORY`, hoặc `RECEIVABLES`), bộ lọc trạng thái/tìm kiếm/khoảng ngày và phạm vi xuất toàn bộ kết quả, **Then** hệ thống trả về tệp CSV (`UTF-8 BOM`) có tên tệp phản ánh loại báo cáo + thời điểm xuất (`Asia/Ho_Chi_Minh`), phần thông tin đầu tệp ghi rõ loại báo cáo, điều kiện lọc, thời điểm xuất, và dữ liệu đầy đủ toàn bộ kết quả khớp bộ lọc (không bị cắt bởi phân trang).
2. **Given** báo cáo `ORDERS` hoặc `RECEIVABLES`, **When** kiểm tra cột mã, trạng thái, ngày, đơn vị, số tiền (VND) và dòng tổng đối chiếu, **Then** tổng số dòng và tổng giá trị tiền khớp chính xác với danh sách nguồn, đơn `CANCELLED` được xử lý đúng theo `BR-13` (phải thu hiệu lực = 0).
3. **Given** thao tác xuất báo cáo thành công, **When** kiểm tra nhật ký kiểm toán, **Then** hệ thống ghi nhận bản ghi audit xuất báo cáo (`BR-17`) gồm người xuất, loại báo cáo, điều kiện lọc và thời điểm xuất.

---

### User Story 2 - Phân quyền chặt chẽ, chống CSV Injection và bảo mật dữ liệu (Priority: P1)

Là quản trị an toàn và kiểm toán, tôi muốn đảm bảo mỗi vai trò chỉ xuất được đúng loại báo cáo thuộc quyền mình, tuyệt đối không xuất mật khẩu/token/trường nội bộ ngoài quyền, và vô hiệu hóa mọi chuỗi có thể bị phần mềm bảng tính thực thi như công thức (`=`, `+`, `-`, `@`).

**Why this priority**: Chống lỗ hổng CSV/Formula Injection và ngăn rò rỉ dữ liệu tài chính/token ra tệp tải xuống là yêu cầu an toàn bắt buộc của `ADM-06` và `NFR-01`/`NFR-08`.

**Independent Test**: Thử xuất báo cáo `RECEIVABLES` bằng `DSP` và `WHS` (phải bị `403`), thử xuất bất kỳ báo cáo nào bằng `ADM`-only (`403`) và `GST` (`401`), đồng thời seed một bản ghi chứa `=CMD|...` hoặc `+1+1` và kiểm tra CSV đầu ra đã được trung hòa an toàn.

**Acceptance Scenarios**:

1. **Given** tài khoản `DSP`, `WHS`, `FIN`, `SAL`, `ADM`-only hoặc chưa đăng nhập (`GST`), **When** gửi yêu cầu xuất báo cáo ngoài phạm vi quyền (ví dụ: `DSP`/`WHS` xuất `RECEIVABLES`, `FIN` xuất `INVENTORY`/`VEHICLE_SCHEDULE`, `ADM`-only xuất báo cáo nghiệp vụ, `GST` gọi API), **Then** hệ thống từ chối với mã `403` (hoặc `401` cho `GST`).
2. **Given** dữ liệu nguồn chứa văn bản bắt đầu bằng ký tự công thức bảng tính (`=`, `+`, `-`, `@`, `\t`, `\r`), **When** xuất ra CSV, **Then** hệ thống làm an toàn giá trị ô đó (ví dụ thêm tiền tố `'`) để phần mềm bảng tính không thực thi công thức.
3. **Given** bất kỳ loại báo cáo CSV nào, **When** kiểm tra các cột đầu ra, **Then** không bao giờ chứa mật khẩu, chuỗi băm mật khẩu, token tra cứu công khai hay trường nội bộ ngoài quyền; nếu xảy ra lỗi trong quá trình xuất, không làm thay đổi bất kỳ dữ liệu nghiệp vụ nào.

---

### Edge Cases

- Khi không có bản ghi nào khớp bộ lọc, hệ thống vẫn xuất tệp CSV hợp lệ gồm metadata loại báo cáo, điều kiện lọc, thời điểm xuất và dòng tiêu đề cột (0 dòng dữ liệu).
- Dữ liệu chứa tiếng Việt có dấu cần dùng `UTF-8 with BOM` (`utf-8-sig`) để mở trực tiếp trên Excel không bị lỗi font.
- Khi số âm hợp lệ là số tiền/chênh lệch (nếu có) thì cột số tiền vẫn hiển thị đúng giá trị số, còn các trường văn bản bắt đầu bằng `=`, `+`, `-`, `@` phải được làm an toàn chống công thức.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp giao diện (`/reports/export`) và API (`/api/v1/reports/export`) hỗ trợ xuất CSV cho 4 loại báo cáo: `ORDERS` (Đơn dịch vụ), `VEHICLE_SCHEDULE` (Lịch xe), `INVENTORY` (Tồn kho), và `RECEIVABLES` (Công nợ phải thu).
- **FR-002**: Hệ thống PHẢI kiểm soát quyền xuất theo vai trò ở backend (`NFR-01`):
  - `ORDERS`: `MGR`, `SAL`;
  - `VEHICLE_SCHEDULE`: `MGR`, `SAL`, `DSP`;
  - `INVENTORY`: `MGR`, `SAL`, `WHS`, `DSP`;
  - `RECEIVABLES`: `MGR`, `SAL`, `FIN`.
  - Mọi vai trò ngoài phạm vi trên (kể cả `ADM`-only) nhận `403`; chưa đăng nhập (`GST`) nhận `401`.
- **FR-003**: Báo cáo CSV PHẢI hỗ trợ áp dụng bộ lọc hiện tại (trạng thái, từ khóa tìm kiếm, khoảng ngày theo `Asia/Ho_Chi_Minh`) và tùy chọn xuất toàn bộ kết quả khớp bộ lọc (`ALL`) hoặc trang hiện tại (`PAGE`).
- **FR-004**: Tệp CSV xuất ra PHẢI ghi rõ loại báo cáo, điều kiện lọc và thời điểm xuất (`Asia/Ho_Chi_Minh`) trong tên tệp và phần đầu nội dung; các cột mã, trạng thái, ngày, đơn vị, số tiền (VND) rõ nghĩa và có dòng tổng đối chiếu khớp danh sách nguồn.
- **FR-005**: Hệ thống PHẢI làm an toàn mọi trường văn bản bắt đầu bằng `=`, `+`, `-`, `@`, `\t`, `\r` để chống CSV/Formula Injection, và TUYỆT ĐỐI KHÔNG xuất mật khẩu, chuỗi băm mật khẩu, token tra cứu hay trường nội bộ ngoài quyền.
- **FR-006**: Mọi thao tác xuất báo cáo thành công PHẢI được ghi nhận vào nhật ký kiểm toán (`BR-17`) và tích hợp tra cứu được trong `ADM-04`; lỗi khi xuất KHÔNG được làm thay đổi bất kỳ dữ liệu nghiệp vụ nào.

### Key Entities *(include if feature involves data)*

- **Nhật ký xuất báo cáo (`ReportExportAuditLog`)**: Lưu vết bất biến mỗi lần xuất báo cáo gồm người xuất, loại báo cáo, phạm vi (`ALL`/`PAGE`), điều kiện lọc, số dòng đã xuất và thời điểm thực hiện.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Người dùng có quyền xuất được tệp CSV (UTF-8 BOM) đúng bộ lọc với 100% số dòng và tổng đối chiếu khớp danh sách nguồn.
- **SC-002**: 100% chuỗi payload công thức (`=`, `+`, `-`, `@`) trong trường văn bản được làm an toàn trước khi ghi ra CSV.
- **SC-003**: 100% yêu cầu xuất báo cáo ngoài quyền vai trò bị chặn `403`/`401` ở backend, và 100% lượt xuất thành công có audit `BR-17`.

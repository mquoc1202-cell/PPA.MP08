# Feature Specification: IDP-01 Phân Loại Và Trích Xuất Chứng Từ Thông Minh

**Feature Branch**: `[051-idp01-document-extraction]`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module IDP-01"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Upload chứng từ PDF/JPG/PNG, phân loại và trích xuất kèm nguồn & độ tin cậy (Priority: P1)

Nhân viên thuộc các vai trò (`SAL`, `DSP`, `WHS`, `FIN`) tải lên một tệp chứng từ (`PDF`, `JPG`, `PNG`) thuộc nhóm chứng từ vận hành: báo giá/chấp thuận, biên bản giao nhận (`POD`), biên bản thuê xe, phiếu kho, chứng từ thu, hoặc phiếu sự cố. Hệ thống kiểm tra an toàn tệp trước khi xử lý, giữ nguyên tệp gốc, tự động phân loại loại chứng từ và trích xuất các trường thông tin chính (mã hồ sơ, ngày, bên giao/nhận, dòng hàng, số lượng, đơn vị, kilomet, số tiền, phương thức thanh toán) kèm **độ tin cậy (`confidence`)**, **đoạn/ảnh nguồn** và cảnh báo nếu ảnh mờ hoặc có chữ viết tay.

**Why this priority**: Giảm thao tác nhập tay lặp lại từ chứng từ giấy/ảnh chụp và tạo dữ liệu trích xuất có căn cứ minh bạch để nhân viên kiểm tra.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tải lên tệp PDF/JPG/PNG hợp lệ chứa thông tin biên bản giao nhận hoặc chứng từ thu, kiểm tra hệ thống nhận dạng đúng loại tài liệu và trích xuất chính xác mã hồ sơ, ngày, số lượng, số tiền kèm `confidence`.

**Acceptance Scenarios**:

1. **Given** một tệp chứng từ `PDF`/`JPG`/`PNG` hợp lệ trong giới hạn dung lượng, **When** nhân viên (`SAL`/`DSP`/`WHS`/`FIN`) tải lên xử lý `IDP-01`, **Then** hệ thống lưu nguyên vẹn tệp gốc, phân loại đúng loại chứng từ và trích xuất các trường tương ứng kèm `confidence` và đoạn nguồn tham chiếu.
2. **Given** tệp tải lên có định dạng không hợp lệ hoặc vượt quá giới hạn dung lượng, **When** hệ thống kiểm tra an toàn trước xử lý, **Then** hệ thống từ chối tệp với thông báo lỗi rõ ràng và không lưu tệp rác.
3. **Given** ảnh mờ, chất lượng kém hoặc ô chữ viết tay không đọc được, **When** `IDP-01` trích xuất, **Then** hệ thống không "điền đoán" giá trị vào ô không đọc được, gắn cảnh báo ảnh mờ/chữ viết tay và đánh dấu bắt buộc chuyển sang nhân viên rà soát (`needs_manual_review = true`).

---

### User Story 2 - Rà soát, chỉnh sửa, lưu lịch sử sửa riêng & không tự tạo chứng từ POSTED (Priority: P1)

Trên giao diện rà soát `A1`, nhân viên xem tệp chứng từ gốc song song với các trường trích xuất, độ tin cậy và cảnh báo. Nhân viên có thể sửa giá trị các trường sai/thiếu và xác nhận (`CONFIRMED` / `CORRECTED` / `REJECTED`). Hệ thống lưu **bản gốc**, **bản trích xuất AI**, và **lịch sử chỉnh sửa** tách biệt nhau; tuyệt đối **không tự động tạo hoặc ghi sổ chứng từ `POSTED`** (phiếu kho `POSTED`, giao dịch thu tiền `POSTED`, hoặc bằng chứng hoàn thành chuyến).

**Why this priority**: Đảm bảo nguyên tắc kiểm soát con người (`A1`), bảo toàn tính bất biến của chứng từ kế toán/kho/vận tải và lưu vết lịch sử chỉnh sửa để đánh giá chất lượng.

**Independent Test**: Có thể kiểm thử độc lập bằng cách chỉnh sửa giá trị một trường trích xuất, lưu xác nhận và kiểm tra bản trích xuất gốc vẫn giữ nguyên trong khi giá trị mới + lịch sử sửa được lưu tách biệt và không có bản ghi `POSTED` nào được tự động sinh ra.

**Acceptance Scenarios**:

1. **Given** một kết quả trích xuất `IDP-01` đang chờ rà soát, **When** nhân viên chỉnh sửa một trường và bấm xác nhận, **Then** hệ thống lưu bản trích xuất gốc không bị ghi đè, lưu giá trị sau chỉnh sửa cùng lịch sử sửa (`field_name`, `old_value`, `new_value`, người sửa, thời điểm) và không tạo chứng từ `POSTED` tự động.
2. **Given** hai phiên làm việc cùng rà soát một chứng từ `IDP-01`, **When** một người đã lưu trước và người thứ hai lưu bằng phiên bản cũ, **Then** hệ thống chặn ghi đè đồng thời và yêu cầu tải lại dữ liệu mới nhất.

---

### User Story 3 - Xử lý lỗi không mất bản gốc, Kill Switch & Thống kê chất lượng (Priority: P2)

Khi bộ trích xuất AI gặp lỗi hoặc vượt quá thời gian chờ, tệp chứng từ gốc đã tải lên vẫn được bảo toàn nguyên vẹn và bản ghi job ghi nhận trạng thái lỗi kèm khả năng chạy lại (`retry`) có giới hạn. Khi công tắc `IDP01` đang tắt, hệ thống từ chối thực thi AI một cách an toàn. Đồng thời, `MGR` và `ADM` có thể xem thống kê tỷ lệ chấp nhận/chỉnh sửa và số trường cần rà soát thủ công.

**Why this priority**: Đảm bảo vận hành an toàn, không mất chứng từ gốc khi AI lỗi và cung cấp số liệu đo lường chất lượng sau triển khai.

**Independent Test**: Có thể kiểm thử độc lập bằng cách giả lập lỗi AI khi upload chứng từ và xác nhận file gốc vẫn còn nguyên vẹn, job lưu trạng thái lỗi có thể retry, và `MGR` xem được metrics trong khi các vai trò khác nhận `403`.

**Acceptance Scenarios**:

1. **Given** dịch vụ AI gặp lỗi hoặc quá thời gian chờ, **When** nhân viên tải lên chứng từ, **Then** tệp gốc vẫn được lưu an toàn, kết quả job ghi nhận trạng thái phù hợp hoặc fallback xác định mà không mất dữ liệu gốc.
2. **Given** dữ liệu trích xuất và rà soát của `IDP-01`, **When** `MGR` hoặc `ADM` truy cập API thống kê chất lượng `IDP-01`, **Then** hệ thống trả về tổng số chứng từ đã xử lý, tỷ lệ trường giữ nguyên vs phải sửa, và tỷ lệ cảnh báo độ tin cậy thấp.

---

### Edge Cases

- Khi **tệp tải lên giả mạo đuôi file** (ví dụ: đổi tên `.exe` hoặc văn bản thường thành `.png`/`.pdf`): kiểm tra phần mở rộng và chữ ký nội dung cơ bản (magic bytes) để từ chối an toàn trước khi xử lý.
- Khi **dịch vụ AI bị tắt (`IDP01 = false`)**: từ chối gọi AI sạch sẽ, không làm hỏng luồng upload chứng từ thủ công hiện hành.
- Khi **nhân viên bấm chạy lại (`retry`) nhiều lần vượt giới hạn** trên một job lỗi: chặn vượt quá số lần retry tối đa cấu hình sẵn.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép `SAL`, `DSP`, `WHS`, `FIN` (và `MGR`/`ADM` kiểm tra) tải lên chứng từ định dạng `PDF`, `JPG`, `PNG` trong giới hạn dung lượng (tối đa 5 MB) và kiểm tra an toàn trước xử lý.
- **FR-002**: Hệ thống PHẢI phân loại được 6 nhóm chứng từ: `QUOTE_APPROVAL` (báo giá/chấp thuận), `POD_DELIVERY` (biên bản giao nhận), `RENTAL_HANDOVER` (biên bản thuê xe), `WAREHOUSE_DOC` (phiếu kho), `PAYMENT_RECEIPT` (chứng từ thu), `INCIDENT_REPORT` (phiếu sự cố).
- **FR-003**: Hệ thống PHẢI trích xuất các trường nghiệp vụ tương ứng (mã hồ sơ, ngày, bên giao/nhận, dòng hàng, số lượng, đơn vị, kilomet, số tiền, phương thức) kèm **`confidence`**, **đoạn/vùng nguồn**, và **cảnh báo ảnh mờ/chữ viết tay**.
- **FR-004**: Với ô không đọc được hoặc `confidence` dưới ngưỡng (`0.70`), hệ thống TUYỆT ĐỐI KHÔNG tự "điền đoán" giá trị mà phải gắn cờ chuyển nhân viên rà soát.
- **FR-005**: Hệ thống PHẢI bảo toàn tệp chứng từ gốc (lỗi OCR/AI không làm mất bản gốc), lưu tách biệt bản trích xuất gốc và lịch sử chỉnh sửa của người dùng, có kiểm soát phiên bản chống ghi đè đồng thời.
- **FR-006**: Hệ thống TUYỆT ĐỐI KHÔNG tự tạo chứng từ `POSTED` (phiếu kho `POSTED`, giao dịch thu tiền `POSTED`) hay tự đánh dấu hoàn thành bằng chứng từ bản trích xuất `IDP-01`.
- **FR-007**: Hệ thống PHẢI hỗ trợ công tắc `IDP01`, cơ chế retry giới hạn cho job lỗi, ghi `AIInteractionLog`, và API thống kê chất lượng dành riêng cho `MGR`/`ADM`.

### Key Entities *(include if feature involves data)*

- **IDP Document Job (Hồ sơ xử lý chứng từ)**: Lưu thông tin tệp gốc (tên file, đường dẫn lưu trữ an toàn, MIME type, dung lượng, SHA-256 checksum), trạng thái xử lý (`PENDING` / `EXTRACTED` / `FAILED` / `CONFIRMED` / `CORRECTED` / `REJECTED`), số lần retry, loại chứng từ nhận dạng, danh sách trường trích xuất gốc, giá trị sau chỉnh sửa, cảnh báo ảnh mờ/chữ viết tay, và `version`.
- **IDP Field Edit History (Lịch sử sửa trường chứng từ)**: Ghi nhận từng thay đổi của nhân viên (`field_name`, `old_value`, `new_value`, người sửa, thời điểm) tách biệt khỏi bản trích xuất AI gốc.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Phân loại đúng loại chứng từ đạt `F1 >= 0.95` trên tập mẫu đại diện của các loại chứng từ được hỗ trợ.
- **SC-002**: Độ chính xác `exact/normalized match >= 0.95` cho các trường mã hồ sơ, ngày, số tiền và số lượng trên chứng từ đạt chuẩn.
- **SC-003**: `100%` trường có `confidence < 0.70` hoặc cảnh báo mờ/không đọc được được chuyển sang rà soát thủ công mà không điền đoán giá trị; `0%` chứng từ `POSTED` bị tạo tự động.
- **SC-004**: `100%` trường hợp lỗi trích xuất vẫn giữ nguyên vẹn tệp chứng từ gốc.

## Assumptions

- Trong môi trường không có `GEMINI_API_KEY` hoặc chạy kiểm thử tự động, `IDP-01` sử dụng trích xuất từ nội dung văn bản PDF/metadata hoặc bộ mô phỏng deterministic fallback để đảm bảo kiểm thử 100% không phụ thuộc mạng ngoài; khi có `GEMINI_API_KEY`, `AIGateway` hỗ trợ gửi dữ liệu ảnh/PDF đa phương thức tới Gemini.
- Thư mục lưu tệp chứng từ gốc nằm tách biệt trong `storage/idp_documents/` và không thực thi trực tiếp file tải lên.

# Feature Specification: IDP-02 Kiểm Tra Tính Đầy Đủ Và Nhất Quán Chứng Từ

**Feature Branch**: `[052-idp02-document-validation]`

**Created**: 2026-12-03

**Status**: Draft

**Input**: User description: "/speckit-specify tạo module IDP-02"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đối chiếu trường bắt buộc theo template ACTIVE & so sánh với hồ sơ gốc (Priority: P1)

Sau khi chứng từ được trích xuất từ `IDP-01` (hoặc truyền cùng mã hồ sơ gốc như đơn dịch vụ, chuyến vận tải, lô kho), nhân viên (`SAL`, `DSP`, `WHS`, `FIN`) chạy kiểm tra `IDP-02`. Hệ thống đối chiếu danh sách trường đã trích xuất/rà soát với bộ trường bắt buộc theo loại chứng từ (`ACTIVE`), đồng thời so sánh các trường trọng yếu (**mã đơn/hồ sơ, khách hàng, biển số xe, dòng hàng, số lượng, tổng tiền**) với dữ liệu gốc trong hệ thống. Mọi sai lệch hoặc thiếu sót đều phải chỉ rõ tên rule, giá trị trích xuất trên chứng từ và giá trị trên hồ sơ hệ thống.

**Why this priority**: Ngăn ngừa việc đính kèm chứng từ sai mã đơn, sai số lượng hoặc sai số tiền vào hồ sơ vận hành/kế toán trước khi chuyển sang bước `POSTED` hoặc `COMPLETED`.

**Independent Test**: Có thể kiểm thử độc lập bằng cách chạy `IDP-02` cho một chứng từ `IDP-01` có `amount_vnd` hoặc `quantity` khác với `ServiceOrder`/`Trip` gốc và kiểm tra hệ thống trả về cảnh báo chỉ rõ rule và giá trị hai phía.

**Acceptance Scenarios**:

1. **Given** một chứng từ `IDP-01` đã trích xuất được gắn với hồ sơ hệ thống (`ORDER`, `TRIP`, hoặc `WAREHOUSE_LOT`), **When** nhân viên chạy kiểm tra `IDP-02`, **Then** hệ thống kiểm tra đủ trường bắt buộc của loại chứng từ đó và đối chiếu mã hồ sơ, khách hàng, biển số, số lượng, tổng tiền với dữ liệu hệ thống.
2. **Given** chứng từ trích xuất khớp hoàn toàn mã hồ sơ, trường bắt buộc và các giá trị số nằm trong ngưỡng cho phép, **When** `IDP-02` chạy xong, **Then** hệ thống đánh dấu đạt kiểm tra nhất quán (`PASSED`) và không phát sinh lỗi chặn giả (`false positive`).

---

### User Story 2 - Áp dụng Tolerance xác định & phân biệt lỗi chặn / cảnh báo / thông tin (Priority: P1)

Hệ thống áp dụng bảng ngưỡng sai số (**tolerance**) do Process Owner cấu hình sẵn cho số tiền và số lượng (tuyệt đối không để AI/LLM tự quyết định sai lệch nào được phép). Mọi phát hiện được phân thành 3 mức rõ ràng: **Lỗi chặn xác nhận (`BLOCKING`)** (ví dụ: thiếu trường bắt buộc, sai mã hồ sơ, sai lệch số lượng/tiền vượt tolerance), **Cảnh báo cần kiểm tra (`WARNING`)** (ví dụ: chênh lệch nhỏ nằm trong ngưỡng cảnh báo hoặc khác biệt chính tả tên bên giao/nhận), và **Thông tin tùy chọn (`INFO`)**. Tất cả cảnh báo đều phải hiển thị **rule áp dụng và giá trị hai phía**.

**Why this priority**: Đảm bảo tính nhất quán, minh bạch khi chặn xác nhận chứng từ lỗi và giúp nhân viên biết rõ lỗi nào bắt buộc sửa trước khi tiếp tục.

**Independent Test**: Có thể kiểm thử độc lập bằng cách kiểm tra một sai lệch số tiền vượt tolerance trả về `BLOCKING` kèm giá trị chứng từ vs giá trị hệ thống, trong khi sai lệch nhỏ trong ngưỡng tolerance trả về `WARNING` hoặc `PASSED` theo đúng bảng cấu hình.

**Acceptance Scenarios**:

1. **Given** sai lệch số lượng hoặc tổng tiền vượt ngưỡng tolerance đã cấu hình, **When** `IDP-02` đối chiếu, **Then** kết quả trả về phát hiện mức `BLOCKING`, nêu rõ rule vi phạm, giá trị trên chứng từ và giá trị trên hệ thống.
2. **Given** chứng từ thiếu một trường bắt buộc theo loại chứng từ `ACTIVE`, **When** `IDP-02` đối chiếu, **Then** phát hiện mức `BLOCKING` chỉ rõ trường thiếu và ngăn đánh dấu xác nhận hoàn tất chứng từ trên quy trình rà soát.
3. **Given** sai lệch nhỏ trong ngưỡng cho phép hoặc khác biệt không trọng yếu (ví dụ: thiếu trường tùy chọn), **When** `IDP-02` đối chiếu, **Then** chỉ gắn mức `WARNING` hoặc `INFO`, không chặn sai (`false positive`).

---

### User Story 3 - Giao diện kết quả đối chiếu hai phía, Kill Switch & Thống kê chất lượng (Priority: P2)

Trên màn hình rà soát chứng từ `IDP`, nhân viên xem được bảng đối chiếu hai phía (**Giá trị chứng từ** vs **Giá trị hệ thống**), mức độ (`BLOCKING` / `WARNING` / `INFO`) và rule tương ứng ngay cạnh kết quả trích xuất `IDP-01`. Khi công tắc `IDP02` tắt, hệ thống từ chối thực thi một cách an toàn. `MGR` và `ADM` xem được thống kê tỷ lệ đạt/chặn và số lỗi phát hiện.

**Why this priority**: Giúp nhân viên phát hiện và xử lý sai lệch ngay tại màn hình chứng từ trước khi ghi sổ, đồng thời đo lường hiệu quả kiểm soát lỗi.

**Independent Test**: Có thể kiểm thử độc lập bằng cách mở màn hình `/idp`, bấm chạy kiểm tra nhất quán `IDP-02` và kiểm tra bảng đối chiếu hai phía hiển thị rõ; kiểm tra `MGR` gọi được API metrics `IDP-02` còn các vai trò khác nhận `403`.

**Acceptance Scenarios**:

1. **Given** một chứng từ `IDP-01` trên giao diện `/idp`, **When** nhân viên chọn mã hồ sơ đối chiếu và bấm kiểm tra `IDP-02`, **Then** giao diện hiển thị trạng thái tổng (`PASSED` / `BLOCKED` / `WARNING`) cùng bảng chi tiết rule và giá trị hai phía.
2. **Given** dữ liệu kiểm tra `IDP-02` đã lưu, **When** `MGR` hoặc `ADM` xem thống kê `IDP-02`, **Then** hệ thống trả về tổng số lượt kiểm tra, số ca `BLOCKED`, `WARNING`, `PASSED` và số lỗi chặn theo loại.

---

### Edge Cases

- Khi **chứng từ chưa gắn mã hồ sơ hệ thống** hoặc mã hồ sơ trích xuất không tồn tại trong hệ thống: trả về lỗi mức `BLOCKING` rõ ràng (*"Không tìm thấy hồ sơ đối chiếu"*), không bỏ qua âm thầm.
- Khi **nhân viên đã chỉnh sửa lại trường sai ở bước rà soát `IDP-01`**: hệ thống sử dụng giá trị sau chỉnh sửa (`reviewed_fields`) mới nhất để chạy lại đối chiếu `IDP-02`.
- Khi **công tắc `IDP02` đang tắt**: thông báo an toàn mà không làm gián đoạn việc lưu/tải chứng từ thủ công.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép `SAL`, `DSP`, `WHS`, `FIN` (và `MGR`/`ADM`) chạy kiểm tra tính đầy đủ và nhất quán (`IDP-02`) cho một chứng từ `IDP-01` đối chiếu với hồ sơ hệ thống (`ORDER`, `TRIP`, `WAREHOUSE_LOT`).
- **FR-002**: Hệ thống PHẢI kiểm tra đầy đủ trường bắt buộc theo loại chứng từ `ACTIVE` và so sánh các trường trọng yếu: mã hồ sơ, khách hàng, biển số xe, dòng hàng, số lượng, tổng tiền với dữ liệu hệ thống.
- **FR-003**: Hệ thống PHẢI áp dụng ngưỡng sai số (**tolerance**) xác định do Process Owner cấu hình trong hệ thống; TUYỆT ĐỐI KHÔNG để LLM tự quyết định sai lệch được phép.
- **FR-004**: Mọi phát hiện PHẢI được phân loại thành `BLOCKING` (lỗi chặn), `WARNING` (cảnh báo kiểm tra), hoặc `INFO` (thông tin tùy chọn), và BẮT BUỘC chỉ rõ **mã rule**, **giá trị trích xuất trên chứng từ** và **giá trị trên hệ thống**.
- **FR-005**: Hệ thống PHẢI lưu kết quả kiểm tra `IDP-02` (kèm danh sách phát hiện và trạng thái tổng `PASSED` / `WARNING` / `BLOCKED`), ghi `AIInteractionLog`, hỗ trợ kill switch `IDP02` và cung cấp API metrics cho `MGR`/`ADM`.

### Key Entities *(include if feature involves data)*

- **IDP Validation Result (Kết quả đối chiếu chứng từ)**: Gắn với một `IdpDocumentJob`, lưu mã hồ sơ đối chiếu (`target_entity_type`, `target_entity_code`), trạng thái tổng (`PASSED` / `WARNING` / `BLOCKED`), danh sách phát hiện (`rule_code`, `severity`, `field_name`, `extracted_value`, `system_value`, `message`), bảng tolerance áp dụng, và người kiểm tra.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Trên bộ case kiểm thử gồm đủ các tình huống thiếu trường, sai mã, sai số lượng, sai số tiền và file đúng: **`Recall >= 0.95` đối với lỗi chặn (`BLOCKING`)**.
- **SC-002**: Tỷ lệ báo động giả (**`False-positive <= 0.10`**) trên các chứng từ hợp lệ và trong ngưỡng tolerance.
- **SC-003**: **100%** cảnh báo và lỗi chặn hiển thị đầy đủ mã rule và giá trị hai phía (chứng từ vs hệ thống).

## Assumptions

- `IDP-02` đọc trực tiếp kết quả trích xuất/rà soát mới nhất từ `IdpDocumentJob` (`IDP-01`) và đối chiếu với các bảng hồ sơ gốc (`ServiceOrder`, `Trip`, `WarehouseLot`).
- Bảng tolerance mặc định (ví dụ: sai số tiền `<= 1%` hoặc `<= 10.000 VNĐ`, sai số lượng `0` cho đơn vị đếm nguyên) được cấu hình bằng hằng số/quy tắc xác định trong service để Process Owner kiểm soát tập trung.

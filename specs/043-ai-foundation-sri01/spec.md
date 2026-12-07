# Đặc Tả Tính Năng: AI Foundation & SRI-01 Chuẩn Hóa Yêu Cầu Tiếng Việt

**Feature Branch**: `043-ai-foundation-sri01`  
**Created**: 2026-12-02  
**Status**: Draft  
**Input**: User description: "tạo module AI Foundation + SRI-01 docs/01_AI_Requirements.pdf"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chuẩn hóa nội dung yêu cầu dịch vụ tiếng Việt song song trước/sau (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), khi tiếp nhận yêu cầu dịch vụ từ website, điện thoại hoặc email có chứa từ viết tắt, thiếu dấu tiếng Việt, sai định dạng ngày/giờ hoặc lẫn đơn vị (`kg`/`tấn`), tôi muốn kích hoạt bản xem trước chuẩn hóa do AI hỗ trợ để xem song song nội dung gốc và nội dung đã chuẩn hóa (có đánh dấu phần thay đổi), giúp kiểm tra nhanh thông tin mà **không ghi đè** bằng chứng gốc của khách hàng.

**Why this priority**: `SRI-01` trực tiếp giảm thời gian làm sạch dữ liệu thủ công cho `SAL` và tạo đầu vào ổn định cho các bước phân loại, trích xuất và báo giá, đồng thời đảm bảo an toàn dữ liệu gốc.

**Independent Test**: Tạo một yêu cầu dịch vụ có nội dung tiếng Việt thô (ví dụ: `"can chuyen 1.5tan hang tu kho tb ve bd luc 8h30 ngay 05/12, sdt 0909 123 456"`), kích hoạt chuẩn hóa bằng tài khoản `SAL`, kiểm tra hệ thống sinh bản chuẩn hóa riêng có đánh dấu phần thay đổi trong khi nội dung gốc trên yêu cầu không hề bị thay đổi.

**Acceptance Scenarios**:

1. **Given** một yêu cầu dịch vụ có nội dung tiếng Việt thô/thiếu dấu/viết tắt, **When** `SAL` bấm chuẩn hóa, **Then** hệ thống tạo bản xem trước chuẩn hóa riêng, giữ nguyên nội dung gốc không đổi và đánh dấu rõ từng đoạn đã thay đổi để đối chiếu song song.
2. **Given** nội dung có các thành phần chuẩn hóa được (khoảng trắng, khoảng cách số điện thoại, đơn vị `kg`/`tấn`, biểu thức ngày/giờ), **When** chạy chuẩn hóa, **Then** hệ thống chuẩn hóa các thành phần này nhưng giữ nguyên số tiền, địa chỉ tự do, mã chứng từ và biển số xe nếu không chắc chắn.
3. **Given** nội dung mơ hồ có nhiều cách hiểu (ví dụ: `"khoảng 2-3 tấn"` hoặc `"chiều mai"` không rõ giờ), **When** chạy chuẩn hóa, **Then** hệ thống giữ nguyên đoạn gốc và hiển thị cảnh báo mơ hồ thay vì tự suy đoán ngầm.

---

### User Story 2 - Rà soát, chấp nhận/chỉnh sửa/từ chối và lưu phản hồi (Priority: P1)

Là nhân viên Kinh doanh (`SAL`), sau khi xem bản chuẩn hóa song song trước/sau, tôi muốn chọn **Chấp nhận**, **Sửa**, hoặc **Từ chối** kết quả đề xuất (mức tự động hóa `A1`) để luôn giữ quyền kiểm soát cuối cùng và lưu lại quyết định làm dữ liệu phản hồi đánh giá chất lượng.

**Why this priority**: Kiểm soát bởi con người và lưu feedback (`AI-NFR-04`) là ràng buộc bắt buộc của Giai đoạn 2 nhằm đảm bảo kết quả AI chưa duyệt không bao giờ trở thành hồ sơ giao dịch chính thức.

**Independent Test**: Tạo một gợi ý chuẩn hóa cho yêu cầu dịch vụ, lần lượt thực hiện cả 3 thao tác (`ACCEPTED`, `EDITED`, `REJECTED`) và xác minh quyết định, nội dung chỉnh sửa, người thực hiện và phiên bản pipeline được lưu đầy đủ mà không làm hỏng dữ liệu gốc của khách hàng.

**Acceptance Scenarios**:

1. **Given** một gợi ý chuẩn hóa đang chờ rà soát, **When** `SAL` chọn **Chấp nhận** (hoặc **Sửa** kèm nội dung chỉnh sửa), **Then** bản chuẩn hóa được xác nhận lưu thành bản tóm tắt chuẩn hóa làm việc bên cạnh bản gốc, đồng thời ghi nhận trạng thái phản hồi.
2. **Given** một gợi ý chuẩn hóa đang chờ rà soát, **When** `SAL` chọn **Từ chối** (kèm lý do tùy chọn), **Then** gợi ý được đánh dấu từ chối, yêu cầu dịch vụ giữ nguyên không đổi và `SAL` tiếp tục xử lý thủ công bình thường.
3. **Given** người dùng không có quyền thao tác `SAL` (như `DSP`, `WHS`, `FIN`, `MGR`, `ADM` đơn vai trò hoặc khách chưa đăng nhập), **When** truy cập chức năng chuẩn hóa hoặc gửi phản hồi, **Then** hệ thống từ chối truy cập.

---

### User Story 3 - Lớp nền AI Foundation: Khả năng chịu lỗi, nhật ký kiểm toán và công tắc tắt khẩn cấp (Priority: P2)

Là Quản trị viên hệ thống (`ADM`) hoặc Quản lý (`MGR`), tôi muốn mọi tác vụ AI đi qua một lớp nền AI Foundation tập trung có giới hạn thời gian/thử lại, cơ chế fallback về quy trình thủ công, công tắc bật/tắt theo cấu hình (kill switch) và nhật ký kiểm toán đầy đủ (không lộ secret hoặc dữ liệu nhạy cảm không cần thiết), để sự cố từ nhà cung cấp AI không bao giờ làm gián đoạn nghiệp vụ Stage 1.

**Why this priority**: Tài liệu [00_Overall_Proposal.pdf](file:///d:/PPA.MP08_GROUP3/docs/00_Overall_Proposal.pdf) yêu cầu phải có hạ tầng quản trị, giám sát (`AI-NFR-01` đến `AI-NFR-07`) và phương án dự phòng an toàn trước khi vận hành bất kỳ tính năng AI nào.

**Independent Test**: Tắt cờ cấu hình AI hoặc giả lập lỗi/timeout từ nhà cung cấp AI bên ngoài, kích hoạt chuẩn hóa bằng `SAL`, xác minh hệ thống chuyển sang chế độ fallback (chuẩn hóa bằng rule hoặc thông báo tiếp tục thủ công không lỗi 500) và vẫn ghi nhận đầy đủ log thực thi, độ trễ và trạng thái fallback.

**Acceptance Scenarios**:

1. **Given** nhà cung cấp AI bên ngoài bị timeout, trả lỗi hoặc chưa cấu hình API key, **When** `SAL` kích hoạt chuẩn hóa, **Then** hệ thống tự động fallback an toàn (dùng bộ quy tắc chuẩn hóa tiếng Việt hoặc thông báo tiếp tục thủ công), không gây lỗi hệ thống và không chặn luồng tiếp nhận.
2. **Given** cờ cấu hình của `SRI-01` hoặc công tắc AI tổng đang tắt, **When** `SAL` mở hoặc kích hoạt chuẩn hóa, **Then** hệ thống thông báo tính năng AI đang tạm tắt và cho phép thao tác thủ công bình thường.
3. **Given** bất kỳ lượt chạy chuẩn hóa và thao tác rà soát nào, **When** `MGR` hoặc `ADM` tra cứu nhật ký AI, **Then** mỗi bản ghi có đủ thời điểm, người dùng, mã use case, phiên bản pipeline/prompt/model, cờ fallback, độ trễ và trạng thái feedback — tuyệt đối không chứa secret hay thông tin xác thực.

---

### Edge Cases

- Khi `SAL` gửi nội dung rỗng hoặc chỉ toàn khoảng trắng để chuẩn hóa: hệ thống từ chối với thông báo kiểm tra hợp lệ và không tạo bản ghi nhật ký AI.
- Khi `SAL` bấm chuẩn hóa lặp lại nhiều lần liên tiếp trên cùng một yêu cầu: hệ thống xử lý an toàn, không làm hỏng dữ liệu gốc và không gây xung đột trạng thái phản hồi.
- Khi phản hồi từ model bên ngoài vô tình làm thay đổi sai các trường định danh quan trọng (SĐT, số tiền, mã đơn/yêu cầu, biển số xe): lớp kiểm tra hậu kiểm phát hiện sai lệch, giữ nguyên giá trị gốc và gắn cảnh báo.
- Khi nội dung đầu vào quá dài hoặc chứa chỉ dẫn giả mạo (prompt injection): hệ thống giới hạn độ dài, làm sạch và xử lý nội dung người dùng hoàn toàn như dữ liệu thuần túy, không bao giờ coi là chỉ dẫn hệ thống.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 (Cổng AI Foundation & Cấu hình)**: Hệ thống PHẢI cung cấp cổng điều phối AI tập trung hỗ trợ công tắc bật/tắt theo cấu hình (tổng thể và riêng `SRI-01`), giới hạn timeout, giới hạn số lần thử lại và fallback tự động về xử lý rule hoặc quy trình thủ công (`AI-NFR-02`, `AI-NFR-07`).
- **FR-002 (Nhật ký kiểm toán AI & Quản lý phiên bản)**: Hệ thống PHẢI ghi nhận nhật ký bất biến cho mỗi lượt thực thi AI gồm mã use case (`SRI-01`), phiên bản pipeline/rule/prompt, tên model (hoặc chế độ fallback), thời điểm thực thi, độ trễ, người dùng, tham chiếu đầu vào và tóm tắt kết quả đã làm sạch; tuyệt đối không ghi secret hoặc credential vào log (`AI-NFR-01`).
- **FR-003 (Bảo vệ dữ liệu & Chống Prompt Injection)**: Hệ thống PHẢI giảm thiểu dữ liệu nhạy cảm không cần thiết trước khi gửi ra model bên ngoài và coi toàn bộ văn bản từ người dùng là dữ liệu, không phải chỉ dẫn thực thi (`00_Overall_Proposal.pdf` Mục 5).
- **FR-004 (Bản xem trước không ghi đè gốc)**: `SRI-01` PHẢI giữ nguyên văn bản gốc do khách hàng cung cấp và tạo một bản chuẩn hóa tách biệt (`raw_text` vs `normalized_text`) để `SAL` đối chiếu.
- **FR-005 (Quy tắc chuẩn hóa tiếng Việt)**: `SRI-01` PHẢI chuẩn hóa khoảng trắng, biểu thức ngày/giờ tiếng Việt, đơn vị khối lượng (`kg`/`tấn`), và định dạng số điện thoại; không tự ý thay đổi số tiền, địa chỉ tự do, mã nghiệp vụ và biển số xe khi không chắc chắn.
- **FR-006 (Đánh dấu thay đổi & Cảnh báo mơ hồ)**: `SRI-01` PHẢI trả về danh sách các đoạn đã thay đổi (trước/sau) để hiển thị song song và tạo cảnh báo rõ ràng khi có nhiều cách hiểu thay vì tự chọn ngầm.
- **FR-007 (Kiểm tra tính toàn vẹn sau chuẩn hóa)**: Hệ thống PHẢI đối chiếu kết quả chuẩn hóa với các định danh quan trọng của bản gốc (mã, số lượng, số tiền, ngày giờ, biển số) trước khi hiển thị cho `SAL`, chặn hoặc cảnh báo nếu có sai lệch trái phép.
- **FR-008 (Rà soát bởi con người & Lưu Feedback)**: `SRI-01` PHẢI yêu cầu `SAL` xác nhận rõ ràng (`ACCEPTED`, `EDITED`, hoặc `REJECTED`) trước khi lưu/áp dụng bản tóm tắt chuẩn hóa và gắn phản hồi đó với đúng phiên bản kết quả AI (`AI-NFR-04`).
- **FR-009 (Phân quyền truy cập)**: Chỉ `SAL` mới được kích hoạt chuẩn hóa `SRI-01` và gửi phản hồi rà soát; `MGR` và `ADM` được xem nhật ký tương tác AI và thống kê chất lượng theo đúng phân quyền hiện hành (`AI-NFR-05`).

### Key Entities

- **AIInteractionLog**: Bản ghi nhật ký bất biến cho mỗi lượt gọi AI, gồm `use_case_code`, `entity_type`, `entity_code`, `model_name`, `prompt_or_rule_version`, `used_fallback`, `latency_ms`, `status`, `actor_user_id`, `actor_username`, `created_at` và thông tin phản hồi (`feedback_status`, `feedback_note`, `reviewed_at`).
- **RequestNormalizationResult**: Kết quả chuẩn hóa gắn với yêu cầu dịch vụ (không ghi đè nội dung gốc), gồm `original_text`, `normalized_text`, `changes` (danh sách đoạn trước/sau), `warnings` (cảnh báo mơ hồ/toàn vẹn), `version` và trạng thái rà soát (`PENDING_REVIEW`, `ACCEPTED`, `EDITED`, `REJECTED`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 (Không làm sai định danh quan trọng)**: Trên tập tối thiểu 100 yêu cầu dịch vụ tiếng Việt đại diện, 100% trường định danh/số lượng quan trọng (SĐT, số tiền, mã yêu cầu/đơn, khối lượng, biển số xe) giữ chính xác, không bị sửa sai trái phép.
- **SC-002 (Tỷ lệ chấp nhận bởi SAL)**: Ít nhất 90% bản chuẩn hóa trên tập đánh giá đại diện được `SAL` chấp nhận nguyên trạng hoặc chỉ sửa nhỏ.
- **SC-003 (Độ trễ tương tác)**: Tác vụ chuẩn hóa tương tác hoàn thành trong tối đa 8 giây ở mức p95 trong điều kiện vận hành bình thường (`AI-NFR-03`).
- **SC-004 (Fallback không gián đoạn)**: 100% tình huống timeout, lỗi nhà cung cấp AI hoặc thiếu API key được fallback an toàn, không trả lỗi 500 và không cản trở `SAL` tiếp nhận thủ công.
- **SC-005 (Truy vết & Phân quyền đầy đủ)**: 100% lượt chạy AI và quyết định phản hồi truy vết được theo phiên bản, và 100% truy cập trái vai trò bị từ chối.

## Assumptions

- Hệ thống xác thực, phiên đăng nhập và phân quyền (`SAL`, `MGR`, `ADM`...) của Stage 1 tiếp tục là nguồn kiểm soát quyền duy nhất.
- Khi chưa cấu hình khóa API bên ngoài (như khi chạy bộ test tự động `pytest` hoặc môi trường offline), AI Foundation chạy xác định bằng bộ quy tắc chuẩn hóa tiếng Việt tích hợp sẵn và adapter giả lập (mock) phục vụ kiểm thử.
- `SRI-01` vận hành ở mức tự động hóa `A1` (AI đề xuất, `SAL` xác nhận); không tự động thay đổi dữ liệu đơn hàng, báo giá hay hồ sơ khách hàng chính thức nếu chưa có xác nhận của nhân viên.

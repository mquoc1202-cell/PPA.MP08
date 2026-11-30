# Feature Specification: Public Service & Order Progress Lookup (PUB-04)

**Feature Branch**: `[011-public-progress-lookup]`  
**Created**: 2026-11-27  
**Status**: Draft  
**Input**: User description: "Tạo module cho PUB04" (`docs/01_Public_Website.pdf` - `PUB-04`, `docs/00_Overall_SRS.pdf` - `BR-05`, `BR-17`, `BR-18`, `NFR-03`, `NFR-06`, `NFR-08`, `NFR-12`, `POL-PUB-002`, `POL-COM-001`, `FAQ-PUB-001`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tra cứu tiến độ công khai bằng mã yêu cầu hoặc mã đơn và token hợp lệ (Priority: P1)

Là khách hàng (`GST`), tôi muốn nhập **Mã yêu cầu** hoặc **Mã đơn dịch vụ** cùng **Token tra cứu** đã được cấp trên màn hình tra cứu công khai để biết yêu cầu hoặc dịch vụ của mình đang được xử lý đến đâu theo đúng các mốc thực tế đã ghi nhận, mà không cần tạo hay đăng nhập tài khoản.

**Why this priority**: Đây là giá trị cốt lõi của PUB-04, giúp khách hàng chủ động theo dõi tiến độ xử lý yêu cầu và vận hành đơn hàng bằng cặp định danh an toàn đã cấp ở PUB-03.

**Independent Test**: Có thể kiểm thử độc lập bằng cách tạo một yêu cầu dịch vụ có token hợp lệ (cả trường hợp chưa phát sinh đơn và trường hợp đã liên kết đơn và có các mốc thực tế do nhân viên ghi nhận), thực hiện tra cứu bằng `mã yêu cầu + token` hoặc `mã đơn + token` và kiểm tra hiển thị đầy đủ trạng thái yêu cầu, mã đơn (nếu có), trạng thái công khai và chuỗi mốc thời gian thực tế theo múi giờ `Asia/Ho_Chi_Minh`.

**Acceptance Scenarios**:

1. **Given** khách hàng sở hữu một mã yêu cầu hợp lệ chưa phát sinh đơn dịch vụ và token đang hoạt động tương ứng, **When** khách nhập đúng mã yêu cầu và token trên màn hình tra cứu, **Then** hệ thống hiển thị mã yêu cầu, loại dịch vụ, trạng thái hiện tại của yêu cầu, thông báo rõ chưa phát sinh đơn dịch vụ, các mốc tiến độ công khai đã có và thông tin kênh liên hệ hỗ trợ.
2. **Given** một yêu cầu dịch vụ đã sinh tối đa một đơn dịch vụ duy nhất (`BR-05`) và nhân viên vận hành đã ghi nhận các mốc thực tế (ví dụ: xác nhận phân công, đã nhận hàng, đang vận chuyển, giao hàng, hoặc ghi nhận sự cố công khai), **When** khách hàng tra cứu bằng **mã yêu cầu** kèm **token của yêu cầu**, **Then** hệ thống dùng cùng token đó để hiển thị cả trạng thái yêu cầu, **mã đơn dịch vụ**, trạng thái công khai hiện hành và danh sách các mốc thực tế đã ghi nhận theo đúng thứ tự thời gian (`Asia/Ho_Chi_Minh`), không tự bịa đặt vị trí GPS giả.
3. **Given** một đơn dịch vụ đã liên kết với yêu cầu nguồn (`BR-05`), **When** khách hàng nhập trực tiếp **mã đơn dịch vụ** cùng **token của yêu cầu nguồn**, **Then** hệ thống xác thực thành công bằng token dùng chung đó và hiển thị kết quả tiến độ đồng nhất như khi tra cứu theo mã yêu cầu.
4. **Given** nhân viên vận hành vừa ghi nhận một mốc thực tế mới cho hồ sơ đang thực hiện, **When** khách hàng thực hiện tra cứu lại ngay sau đó với cặp mã và token hợp lệ, **Then** mốc vận hành mới nhất phải xuất hiện trong kết quả tra cứu tiếp theo.

---

### User Story 2 - Khoanh vùng dữ liệu công khai nghiêm ngặt và an toàn đầu vào (Priority: P1)

Là tổ chức vận hành, chúng tôi yêu cầu hệ thống chỉ trả về đúng tập thông tin công khai được phép theo `BR-18`, `POL-PUB-002` và `POL-COM-001` cả trên giao diện hiển thị lẫn trong toàn bộ dữ liệu phản hồi trao đổi của kênh tra cứu, tuyệt đối không để rò rỉ dữ liệu nội bộ, tài chính hay thông tin riêng tư của tài xế và khách hàng khác.

**Why this priority**: Rò rỉ thông tin nội bộ (giá vốn, số dư công nợ, ghi chú nội bộ, thông tin cá nhân tài xế, dữ liệu khách khác) dù chỉ nằm trong gói dữ liệu nền mà không vẽ ra màn hình vẫn vi phạm nghiêm trọng chính sách bảo mật dữ liệu `BR-18` và `POL-PUB-002`.

**Independent Test**: Thực hiện tra cứu thành công cho một hồ sơ có đầy đủ dữ liệu nhạy cảm ở hậu trường (ghi chú nội bộ, báo giá/giá vốn/số dư thanh toán, thông tin tài xế như số điện thoại/bằng lái, biển số/tài liệu bàn giao nội bộ, địa chỉ mạng khách gửi) và kiểm tra toàn bộ nội dung hiển thị cũng như toàn bộ payload phản hồi thô đều hoàn toàn không chứa bất kỳ trường nhạy cảm nào ngoài danh mục cho phép của `BR-18`.

**Acceptance Scenarios**:

1. **Given** một hồ sơ có đính kèm ghi chú nội bộ nhân viên, thông tin tài chính (đơn giá, giá vốn, số dư công nợ), thông tin tài xế riêng tư (số điện thoại, số giấy phép lái xe) hoặc tài liệu bàn giao nội bộ, **When** khách hàng tra cứu thành công hồ sơ đó, **Then** kết quả và toàn bộ dữ liệu phản hồi chỉ bao gồm thông tin công khai được phép (mã yêu cầu, mã đơn nếu có, loại dịch vụ, trạng thái công khai, các mốc thời gian thực tế, tên viết tắt/khái quát dịch vụ của chính hồ sơ và thông tin liên hệ hỗ trợ của công ty), không tồn tại bất kỳ trường nội bộ nào ngay cả ở tầng dữ liệu trả về.
2. **Given** hai khách hàng khác nhau có hồ sơ độc lập, **When** khách hàng A tra cứu thành công hồ sơ của mình, **Then** dữ liệu trả về chỉ thuộc về hồ sơ tương ứng với mã đã tra cứu, tuyệt đối không chứa danh sách hay dữ liệu liên kết sang hồ sơ của khách hàng B.
3. **Given** khách truy cập nhập chuỗi chứa mã kịch bản hoặc thẻ HTML nguy hiểm vào ô mã hồ sơ hoặc token (`NFR-12`), **When** gửi yêu cầu tra cứu, **Then** hệ thống làm sạch hoặc từ chối an toàn, không thực thi bất kỳ đoạn mã kịch bản nào trên trình duyệt.

---

### User Story 3 - Chống dò mã bằng thông báo chung & Chặn tạm khi vượt ngưỡng thử sai (Priority: P1)

Là khách hàng và đơn vị bảo mật hệ thống, tôi muốn mọi trường hợp tra cứu thất bại (sai mã, không tồn tại mã, sai token, token đã bị thu hồi hoặc hết hiệu lực) đều trả về một thông báo chung thống nhất và tự động khóa tạm thao tác tra cứu khi thử sai quá nhiều lần, đồng thời vẫn cho phép truy cập bình thường các trang giới thiệu công khai khác.

**Why this priority**: Ngăn chặn kẻ xấu thăm dò mã yêu cầu/mã đơn hợp lệ (enumeration attack) hoặc vét cạn token theo yêu cầu bắt buộc của `NFR-03` và giữ nguyên khả năng truy cập thông tin dịch vụ của website công khai.

**Independent Test**: Thử tra cứu với 4 tình huống: (a) mã không tồn tại, (b) mã đúng nhưng sai token, (c) mã đúng nhưng token đã thu hồi bởi `SAL`, (d) mã đúng nhưng token hết hiệu lực; xác nhận thông báo và phản hồi giống hệt nhau. Sau đó lặp lại 10 lần thất bại liên tiếp từ cùng một nguồn IP trong 15 phút để xác nhận lần thứ 11 bị chặn tạm tra cứu trong khi các trang công khai khác vẫn mở bình thường.

**Acceptance Scenarios**:

1. **Given** khách nhập mã không tồn tại trong hệ thống, hoặc nhập mã có tồn tại nhưng sai token, hoặc nhập token đã bị thu hồi / hết hiệu lực, **When** thực hiện tra cứu, **Then** hệ thống trả về **cùng một thông báo lỗi chung thống nhất**, tuyệt đối không tiết lộ mã có tồn tại hay không, token từng tồn tại/bị thu hồi hay thuộc về khách hàng nào.
2. **Given** từ cùng một địa chỉ nguồn đã có liên tiếp **10 lần tra cứu thất bại trong vòng 15 phút** (`NFR-03`), **When** tiếp tục gửi yêu cầu tra cứu thứ 11 (kể cả khi nhập đúng mã/token hay sai mã/token), **Then** hệ thống từ chối xử lý tra cứu bằng thông báo chặn tạm thời chung và yêu cầu thử lại sau khi hết thời gian chờ, không tiết lộ thêm thông tin trạng thái của mã hồ sơ.
3. **Given** một địa chỉ nguồn đang bị chặn tạm chức năng tra cứu do vượt ngưỡng thử sai của `NFR-03`, **When** người dùng tại địa chỉ đó truy cập Trang chủ, Giới thiệu, Dịch vụ, Đội xe, Kho, Quy trình, FAQ hoặc Liên hệ, **Then** toàn bộ các trang giới thiệu công khai vẫn hoạt động bình thường không bị chặn.
4. **Given** hết cửa sổ chặn tạm 15 phút, **When** khách hàng thử lại với cặp mã và token hợp lệ, **Then** chức năng tra cứu hoạt động lại bình thường và trả về tiến độ hồ sơ.

---

### User Story 4 - Trải nghiệm tra cứu rõ ràng, nhất quán FAQ/Policy, Bộ dữ liệu UAT và Tương thích thiết bị (Priority: P2)

Là khách hàng sử dụng điện thoại hoặc máy tính và đội kiểm thử UAT, tôi muốn truy cập màn hình tra cứu thuận tiện từ thanh điều hướng công khai, đọc được hướng dẫn phân biệt mã hồ sơ với token theo đúng `FAQ-PUB-001` & `POL-PUB-002`, không lộ token lên đường dẫn hay nhật ký hệ thống, và có sẵn các hồ sơ đại diện phục vụ kiểm thử nghiệm thu đầy đủ các kịch bản.

**Why this priority**: Đảm bảo tính khả dụng thực tế trên di động (`390 px`) và máy tính (`1366×768`) theo `NFR-06`, giữ bí mật token theo `NFR-03`/`NFR-08`, và đáp ứng trọn vẹn điều kiện bàn giao UAT trong tài liệu `01_Public_Website.pdf`.

**Independent Test**: Mở trang tra cứu ở độ phân giải `390 px` và `1366×768` để kiểm tra bố cục không tràn ngang và không che nút thao tác; thực hiện gửi tra cứu hợp lệ để xác minh mã/token không xuất hiện trong đường dẫn trang hay nhật ký hệ thống; kiểm tra bộ dữ liệu khởi tạo/UAT có đủ đại diện cho trạng thái tra cứu thành công (đang xử lý / có đơn), không tìm thấy và hết hiệu lực/thu hồi.

**Acceptance Scenarios**:

1. **Given** khách truy cập đang ở bất kỳ trang công khai nào trên máy tính (`1366×768`) hoặc điện thoại (`390 px`), **When** mở trang tra cứu tiến độ từ thanh điều hướng hoặc từ trang xác nhận sau gửi yêu cầu, **Then** trang tra cứu hiển thị đầy đủ ô nhập mã hồ sơ (mã yêu cầu hoặc mã đơn), ô nhập token, hướng dẫn giải thích quy định bảo mật và nút tra cứu mà không bị che khuất hay tràn ngang (`NFR-06`).
2. **Given** khách hàng thực hiện tra cứu qua biểu mẫu web, **When** nộp thông tin tra cứu, **Then** token tra cứu không được gắn lên địa chỉ trang (URL), trình duyệt không lưu cache nhạy cảm cho kết quả tra cứu và nhật ký kỹ thuật hệ thống tuyệt đối không ghi nhận giá trị token hay thông tin cá nhân không cần thiết (`NFR-03`, `NFR-08`).
3. **Given** môi trường kiểm thử nghiệm thu UAT được chuẩn bị dữ liệu mẫu, **When** đối chiếu danh mục hồ sơ đại diện theo `01_Public_Website.pdf`, **Then** có sẵn đầy đủ hồ sơ đại diện cho 3 kịch bản: tra cứu thành công (bao gồm mốc vận hành thực tế), trường hợp mã không tìm thấy, và trường hợp token đã hết hiệu lực/thu hồi.

---

### Edge Cases

- **Dữ liệu có khoảng trắng thừa hoặc chữ thường ở mã hồ sơ:** Khi khách hàng sao chép/dán mã yêu cầu hoặc mã đơn có khoảng trắng đầu/cuối hoặc chữ thường (ví dụ ` req-20261127-abc123 `), hệ thống tự chuẩn hóa (loại bỏ khoảng trắng đầu/cuối, chuẩn hóa chữ hoa đối với mã hồ sơ) nhưng giữ nguyên phân biệt chữ hoa/thường đối với token bí mật trước khi băm đối chiếu.
- **Một yêu cầu đã liên kết đơn nhưng yêu cầu bị đóng/hủy hoặc đơn bị hủy (`CANCELLED`):** Nếu token của yêu cầu nguồn vẫn ở trạng thái hoạt động, khách hàng tra cứu vẫn xem được trạng thái công khai đã cập nhật (ví dụ: Đã hủy / Đóng hồ sơ) và mốc thời gian cập nhật gần nhất theo `BR-18`, mà không hiển thị lý do nội bộ nhạy cảm hay chi tiết công nợ/hoàn hủy tài chính.
- **Gửi tra cứu khi thiếu mã hoặc thiếu token:** Hệ thống không tính lỗi rỗng thuần túy ở phía người dùng vào ngưỡng sai hay làm sập trang; chỉ rõ trường cần nhập bổ sung, giữ nguyên mã hồ sơ đã nhập hợp lệ (nhưng không tự điền lại chuỗi token nếu không cần thiết hoặc giữ an toàn trên biểu mẫu).
- **Truy cập thẳng vào kết quả tra cứu mà không gửi biểu mẫu hợp lệ hoặc tải lại sau khi hết phiên/cache:** Không hiển thị kết quả cũ của người khác; trang tra cứu chỉ hiển thị biểu mẫu tra cứu sạch.
- **Độ chính xác so khớp token:** So sánh chuỗi băm của token phải thực hiện theo cơ chế đối chiếu thời gian hằng số (constant-time) để tránh rò rỉ thông tin qua sai lệch thời gian phản hồi.
- **Nhân viên `SAL` cấp lại token ở PUB-03 rồi khách tra cứu ngay bằng token cũ và token mới:** Token cũ phải thất bại ngay lập tức với thông báo chung, chỉ token mới vừa cấp mới cho phép xem tiến độ.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp chức năng tra cứu tiến độ công khai dành cho khách truy cập chưa đăng nhập (`GST`), nhận đầu vào gồm: **Mã hồ sơ** (chấp nhận cả Mã yêu cầu dịch vụ hoặc Mã đơn dịch vụ) và **Token tra cứu** tương ứng.
- **FR-002**: Hệ thống PHẢI hỗ trợ dùng chung một token của yêu cầu nguồn cho cả trường hợp tra cứu bằng **Mã yêu cầu** và **Mã đơn dịch vụ** khi yêu cầu đó đã phát sinh tối đa một đơn dịch vụ theo `BR-05`.
- **FR-003**: Khi xác thực đúng cặp Mã hồ sơ và Token đang hoạt động (`ACTIVE`), hệ thống PHẢI trả về thông tin tiến độ bao gồm: mã yêu cầu, loại dịch vụ, trạng thái yêu cầu hiện tại, mã đơn dịch vụ (nếu đã phát sinh), trạng thái công khai tổng thể, thông tin liên hệ hỗ trợ của công ty và danh sách các **mốc tiến độ thực tế đã ghi nhận** theo thứ tự thời gian tại múi giờ `Asia/Ho_Chi_Minh`.
- **FR-004**: Các mốc vận hành hiển thị cho khách PHẢI lấy từ các mốc thực tế đã được nhân viên ghi nhận trong hệ thống (bao gồm các mốc yêu cầu và mốc thực hiện vận hành liên kết); hệ thống TUYỆT ĐỐI KHÔNG tự sinh hoặc suy đoán vị trí GPS giả.
- **FR-005**: Hệ thống PHẢI thi hành nghiêm ngặt quy tắc lọc dữ liệu `BR-18` và `POL-PUB-002` tại tầng xử lý dữ liệu trước khi gửi phản hồi (cả giao diện web lẫn kênh trao đổi dữ liệu): chỉ xuất các trường công khai được phép; TUYỆT ĐỐI KHÔNG trả về trong phản hồi bất kỳ trường nội bộ nào dù giao diện có ẩn đi (gồm: ghi chú nội bộ, giá báo giá/giá vốn/số dư/lịch sử thu chi, thông tin khách hàng khác, thông tin riêng tư của tài xế, biển số/tài liệu bàn giao nội bộ, địa chỉ IP gửi yêu cầu, mã băm token hoặc tên tài khoản nhân viên xử lý).
- **FR-006**: Với mọi trường hợp tra cứu không hợp lệ (mã không tồn tại, sai token, token thuộc hồ sơ khác, token đã bị thu hồi hoặc hết hiệu lực), hệ thống PHẢI trả về một **thông báo lỗi chung đồng nhất**, tuyệt đối không phân biệt lý do để tránh tiết lộ sự tồn tại hay quyền sở hữu của mã hồ sơ (`NFR-03`).
- **FR-007**: Hệ thống PHẢI áp dụng cơ chế giới hạn thử sai theo `NFR-03`: khi ghi nhận vượt quá **10 lần tra cứu thất bại từ cùng một nguồn IP trong vòng 15 phút**, mọi yêu cầu tra cứu tiếp theo từ nguồn IP đó PHẢI bị chặn tạm thời cho đến khi hết cửa sổ 15 phút và chỉ trả về thông báo chặn tạm thời chung; giới hạn này CHỈ áp dụng cho thao tác gửi tra cứu, TUYỆT ĐỐI KHÔNG chặn quyền truy cập các trang thông tin công khai khác.
- **FR-008**: Token tra cứu TUYỆT ĐỐI KHÔNG được truyền qua đường dẫn URL hay ghi vào nhật ký ứng dụng (`NFR-03`, `NFR-08`); việc xác thực token PHẢI đối chiếu thông qua giá trị băm đã lưu một chiều và so sánh an toàn chống dò thời gian.
- **FR-009**: Toàn bộ dữ liệu người dùng nhập vào công cụ tra cứu PHẢI được kiểm tra độ dài và làm sạch khỏi mã kịch bản/HTML nguy hiểm (`NFR-12`); thông báo lỗi nghiệp vụ hay hệ thống không được để lộ chi tiết kỹ thuật nội bộ hoặc dấu vết lỗi.
- **FR-010**: Giao diện tra cứu công khai PHẢI hiển thị hướng dẫn sử dụng rõ ràng (giải thích cách dùng mã yêu cầu/mã đơn + token và hướng dẫn liên hệ `SAL` khi mất/thu hồi token theo `FAQ-PUB-001`, `POL-PUB-002`) và hoạt động đầy đủ không bị tràn ngang hay che khuất thao tác ở cả kích thước desktop (`1366×768`) và mobile (`390 px`) theo `NFR-06`.
- **FR-011**: Mọi cập nhật mốc vận hành hợp lệ do nhân viên ghi nhận trên hồ sơ (ví dụ cập nhật nhận hàng, đang vận chuyển, đã giao hàng, hoàn thành hoặc ghi nhận sự cố công khai) PHẢI được phản ánh ngay ở lần tra cứu công khai tiếp theo của khách hàng.
- **FR-012**: Dữ liệu kiểm thử nghiệm thu UAT cho phân hệ website công khai PHẢI bao gồm đầy đủ hồ sơ đại diện có thể tái lập cho cả 3 kịch bản: tra cứu thành công (có trạng thái và mốc thực tế), không tìm thấy mã, và token đã hết hiệu lực/thu hồi.

### Key Entities *(include if feature involves data)*

- **Hồ sơ Yêu cầu Dịch vụ (`ServiceRequest`)**: Chứa mã yêu cầu duy nhất (`REQ-...`), loại dịch vụ (`FREIGHT` / `RENTAL` / `WAREHOUSE`), trạng thái xử lý yêu cầu (`NEW` / `CLARIFYING` / `QUOTING` / `CONFIRMED` / `CLOSED_LOST`), mốc thời gian tiếp nhận và liên kết tới đơn dịch vụ nếu đã phát sinh.
- **Đơn Dịch vụ & Tiến độ Vận hành liên kết (`ServiceOrder` / `TransportTrip`)**: Đại diện cho đơn dịch vụ tối đa 1-1 phát sinh từ yêu cầu (`BR-05`), mang mã đơn duy nhất, trạng thái công khai tổng quan và tập các sự kiện/mốc thực hiện thực tế đã ghi nhận (`TripEvent` / mốc vận hành), tách biệt hoàn toàn dữ liệu nội bộ (`BR-18`).
- **Token Tra cứu & Nhật ký Bảo mật (`RequestLookupToken` / `LookupTokenAuditLog`)**: Lưu bản băm một chiều của token gắn với yêu cầu gốc, trạng thái hiệu lực (`ACTIVE` / `REVOKED` / hết hiệu lực) dùng để xác thực cả tra cứu theo mã yêu cầu lẫn tra cứu theo mã đơn dịch vụ liên kết.
- **Bản ghi Giới hạn Thử sai Tra cứu (`LookupAttemptThrottle`)**: Theo dõi số lần và thời điểm tra cứu thất bại theo nguồn IP trong cửa sổ 15 phút để kích hoạt chặn tạm sau 10 lần sai (`NFR-03`) mà không ảnh hưởng tới các luồng công khai khác.
- **Khung Dữ liệu Tiến độ Công khai (`PublicProgressView`)**: Khung thông tin đầu ra đã qua sàng lọc bắt buộc theo `BR-18` và `POL-PUB-002` gồm trạng thái công khai, mã yêu cầu, mã đơn (nếu có), loại dịch vụ, danh sách mốc thời gian thực tế và thông tin liên hệ hỗ trợ.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% lượt tra cứu với cặp Mã yêu cầu (hoặc Mã đơn dịch vụ liên kết) và Token `ACTIVE` đúng đều trả về chính xác trạng thái yêu cầu, mã đơn (nếu có) và toàn bộ các mốc thời gian thực tế đã ghi nhận trong thời gian phản hồi dưới 2 giây.
- **SC-002**: 100% lượt tra cứu sai mã, không tồn tại mã, sai token, token đã bị thu hồi hoặc hết hiệu lực trả về cùng một nội dung thông báo chung duy nhất (0% khác biệt giúp suy đoán sự tồn tại hoặc trạng thái bảo mật của mã).
- **SC-003**: 0 trường dữ liệu nội bộ/nhạy cảm bị cấm theo `BR-18` (ghi chú nội bộ, giá vốn, số dư, tài liệu bàn giao nội bộ, thông tin tài xế riêng tư, dữ liệu khách khác, IP khách hàng, token hash) xuất hiện trong cả giao diện lẫn dữ liệu phản hồi thô của kênh tra cứu.
- **SC-004**: Chức năng chặn tạm được kích hoạt chính xác từ lần thử thứ 11 sau 10 lần tra cứu thất bại liên tiếp trong cửa sổ 15 phút từ cùng một địa chỉ IP, trong khi 100% các trang giới thiệu công khai khác từ IP đó vẫn truy cập thành công bình thường.
- **SC-005**: Mọi mốc vận hành mới do nhân viên cập nhật trên hồ sơ đều xuất hiện ngay ở lần tra cứu kế tiếp (độ trễ cập nhật tức thời theo dữ liệu hệ thống, 0 mốc giả lập/GPS giả).
- **SC-006**: Trang tra cứu vận hành trọn vẹn không cần đăng nhập trên desktop (`1366×768`) và mobile (`390 px`) với 0 lỗi tràn ngang, 0 thành phần che nút thao tác, và 0 token rò rỉ trong URL hay nhật ký hệ thống (`NFR-03`, `NFR-06`, `NFR-08`).

## Assumptions

- **Chuyển đổi Yêu cầu sang Đơn dịch vụ (`BR-05`)**: Tại thời điểm hiện tại hệ thống đã có thực thể Yêu cầu dịch vụ (`ServiceRequest`) và thực thể Vận hành chuyến hàng (`Trip`, `TripEvent`, `TripIssue`), trong khi phân hệ Báo giá/Đơn dịch vụ tổng hợp có thể được bổ sung đầy đủ ở các sprint nghiệp vụ nội bộ sau. Do đó PUB-04 sẽ thiết kế cơ chế liên kết rõ ràng giữa `ServiceRequest` với thông tin đơn/chuyến hiện có (bao gồm mã đơn khi đã phát sinh hoặc chuyển tiếp sang mô hình đơn dịch vụ tương ứng theo `BR-05`) để khi tra cứu bằng mã đơn vẫn xác thực trực tiếp qua token của `ServiceRequest` gốc.
- **Thông điệp Mốc tiến độ công khai theo `BR-18`**: Tên các trạng thái công khai và nhãn mô tả các mốc thực hiện được chuẩn hóa thành nhãn tiếng Việt thân thiện, trung lập, không chứa tên nhân viên nội bộ, thông tin tài xế hay ghi chú sự cố nội bộ; chỉ sự cố/trạng thái trễ ở mức độ thông báo tiến độ công khai mới được phản ánh ngắn gọn theo `POL-PUB-002`.
- **Token hết hiệu lực / bị thu hồi**: Trong phiên bản hiện tại, token do PUB-03 phát hành có thể ở trạng thái hoạt động hoặc bị `SAL` thu hồi/cấp lại (`REVOKED`), và thiết kế cho phép hỗ trợ thêm điều kiện hết hạn theo thời gian nếu cấu hình chính sách sau này mà vẫn trả chung một thông báo từ chối khi không còn hợp lệ.
- **Không phụ thuộc dịch vụ ngoài**: Quá trình tra cứu công khai chỉ dùng mã hồ sơ và token bí mật theo `NFR-03`, không yêu cầu OTP qua SMS hay tích hợp bên thứ ba.

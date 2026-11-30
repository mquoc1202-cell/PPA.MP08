# Feature Specification: ADM-01 — Đăng nhập và quản lý phiên (Login & Session Management)

**Feature Branch**: `037-login-and-session-management`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module cho ADM-01" (`docs/07_Administration_and_Reporting.pdf` — `ADM-01`, `POL-ADM-001`; `docs/00_Overall_SRS.pdf` — §2, `BR-16`, `BR-17`, `NFR-01`, `NFR-02`, `NFR-08`, `NFR-12`; `docs/08_Acceptance_and_Traceability.pdf` — `NEG-21`, `NEG-22`, `NEG-23`, `NEG-24`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đăng nhập cổng nội bộ an toàn, chống dò mật khẩu 5 lần/15 phút và phản hồi lỗi chung (Priority: P1)

Là nhân viên nội bộ (`DSP`, `SAL`, `MGR`, `ADM`, `WHS`, `FIN`), tôi muốn đăng nhập vào cổng nội bộ bằng tài khoản đang hoạt động (`ACTIVE`) và mật khẩu hợp lệ để làm việc theo đúng vai trò được giao, trong khi hệ thống bảo vệ tài khoản khỏi hành vi đoán mật khẩu liên tiếp và không tiết lộ sự tồn tại của tên tài khoản khi đăng nhập thất bại.

**Why this priority**: Đây là cổng kiểm soát truy cập đầu tiên của toàn hệ thống (Priority Must). Nếu cơ chế đăng nhập để lộ tài khoản tồn tại hay không có khóa tạm chống dò mật khẩu, toàn bộ phân hệ điều hành và tài chính sẽ đối mặt nguy cơ bị xâm nhập.

**Independent Test**: Tạo một tài khoản `ACTIVE`, một tài khoản bị khóa (`LOCKED`) và một tên tài khoản không tồn tại → thử đăng nhập sai mật khẩu / tài khoản khóa / tài khoản không tồn tại đều trả cùng thông báo lỗi chung; thử nhập sai 5 lần trong 15 phút trên tài khoản `ACTIVE` → lần thử thứ 6 trong vòng 15 phút tiếp theo (kể cả nhập đúng mật khẩu) bị chặn tạm thời và nhận hướng dẫn chờ hết 15 phút hoặc liên hệ quản trị viên; sau 15 phút được phép đăng nhập lại bình thường.

**Acceptance Scenarios**:

1. **Given** nhân viên có tài khoản ở trạng thái `ACTIVE` với tên đăng nhập và mật khẩu hợp lệ, **When** gửi yêu cầu đăng nhập, **Then** hệ thống xác thực thành công, cấp phiên làm việc nội bộ gắn với đúng vai trò hiện tại của tài khoản và đưa người dùng vào màn hình làm việc phù hợp với vai trò đó.
2. **Given** người dùng nhập sai mật khẩu của tài khoản `ACTIVE`, nhập tên tài khoản không tồn tại, hoặc nhập đúng thông tin của tài khoản đang bị khóa (`LOCKED`), **When** gửi yêu cầu đăng nhập trước khi đạt ngưỡng khóa tạm do sai nhiều lần, **Then** tất cả các trường hợp đều nhận cùng một thông báo từ chối chung ("Tên đăng nhập hoặc mật khẩu không chính xác..."), tuyệt đối không chỉ ra tên tài khoản có tồn tại hay đang bị khóa.
3. **Given** tài khoản có thật đang hoạt động (`ACTIVE`) đã có **5 lần đăng nhập sai liên tiếp trong vòng 15 phút**, **When** có yêu cầu đăng nhập tiếp theo trên tài khoản đó trong thời gian khóa tạm **15 phút** (dù nhập sai hay đúng mật khẩu), **Then** hệ thống tạm chặn đăng nhập tài khoản đó trong đủ 15 phút, hiển thị thông báo hướng dẫn thử lại sau khi hết thời gian tạm khóa hoặc liên hệ quản trị hệ thống, và bộ đếm không chấp nhận vượt qua bằng cách làm mới trang.
4. **Given** tài khoản đã bị chặn tạm 15 phút sau 5 lần sai và thời gian 15 phút đã trôi qua, hoặc tài khoản mới chỉ sai dưới 5 lần trong 15 phút rồi đăng nhập đúng, **When** gửi yêu cầu đăng nhập đúng mật khẩu, **Then** người dùng đăng nhập thành công và bộ đếm số lần thất bại trước đó được đặt lại về `0`.

---

### User Story 2 - Hết hạn phiên sau 30 phút không hoạt động, đăng xuất vô hiệu phiên và khóa/thu hồi quyền tức thì (Priority: P2)

Là nhân viên hoặc quản trị an toàn hệ thống, tôi muốn phiên đăng nhập tự động hết hạn nếu không hoạt động quá 30 phút, khi người dùng nhấn đăng xuất thì phiên bị hủy hoàn toàn cả trên máy chủ chứ không thể dùng lại thông tin phiên cũ, và khi tài khoản bị khóa hoặc bị thu hồi/thay đổi vai trò thì có hiệu lực ngay ở yêu cầu tiếp theo mà không phải chờ người dùng tự đăng xuất.

**Why this priority**: Đáp ứng trực tiếp yêu cầu bảo mật cốt lõi `NFR-02` và tình huống kiểm thử bắt buộc `NEG-22`: ngăn chiếm dụng phiên bỏ quên hoặc phiên cũ còn hiệu lực sau khi nhân sự đã bị khóa tài khoản hay hạ quyền.

**Independent Test**: Đăng nhập thành công → sao lưu thông tin phiên đang dùng → kiểm chứng 3 kịch bản độc lập: (a) giả lập không có tương tác quá 30 phút rồi gửi yêu cầu kế tiếp → phiên bị từ chối và yêu cầu đăng nhập lại; (b) thực hiện đăng xuất rồi dùng lại thông tin phiên đã sao lưu gửi yêu cầu mới → bị từ chối; (c) khi người dùng đang có phiên hợp lệ, khóa tài khoản hoặc thu hồi/đổi vai trò của người dùng đó → ngay ở yêu cầu tiếp theo dùng phiên đó, hệ thống chặn truy cập (nếu bị khóa) hoặc áp dụng đúng quyền/từ chối quyền cũ (nếu đổi vai trò).

**Acceptance Scenarios**:

1. **Given** người dùng đang có phiên đăng nhập hợp lệ với lần tương tác gần nhất đã quá **30 phút** không có hoạt động nào, **When** người dùng gửi bất kỳ yêu cầu nào vào hệ thống nội bộ, **Then** phiên được xác định là đã hết hạn, bị vô hiệu ở phía máy chủ và hệ thống từ chối truy cập, yêu cầu đăng nhập lại (`NFR-02`).
2. **Given** người dùng có phiên đang hoạt động và hoạt động lại trong thời gian dưới 30 phút (ví dụ phút thứ 15), **When** gửi yêu cầu hợp lệ, **Then** yêu cầu thành công và mốc hoạt động cuối của phiên được gia hạn thêm 30 phút tính từ thời điểm tương tác mới nhất.
3. **Given** người dùng đang đăng nhập và thực hiện thao tác **Đăng xuất**, **When** có bất kỳ yêu cầu nào sử dụng lại thông tin phiên trước khi đăng xuất, **Then** phiên đã bị thu hồi hoàn toàn trên máy chủ nên mọi yêu cầu sử dụng lại phiên cũ đều bị từ chối (`NFR-02`), và trình duyệt không được phép dùng bộ nhớ đệm để xem lại trang nội bộ sau khi đăng xuất.
4. **Given** người dùng đang có phiên hợp lệ trên một vai trò (ví dụ `FIN` hoặc `DSP`), **When** trạng thái tài khoản chuyển sang không hoạt động/khóa (`LOCKED`), hoặc vai trò được thay đổi/thu hồi, hoặc phiên bị buộc thu hồi do đặt lại mật khẩu, **Then** ngay ở yêu cầu tiếp theo của người dùng đó (không chờ đăng xuất hay hết 30 phút), yêu cầu bị chặn nếu tài khoản bị khóa/thu hồi phiên, hoặc bị từ chối quyền truy cập cũ nếu vai trò mới không còn quyền tương ứng (`NEG-22`).

---

### User Story 3 - Cấm tự đăng ký tài khoản công khai, ẩn mật khẩu mặc định khi triển khai và ghi log an toàn (Priority: P3)

Là quản trị viên hệ thống (`ADM`), tôi cần đảm bảo không ai có thể tự tạo tài khoản nội bộ từ website công khai, màn hình đăng nhập ở môi trường triển khai không được hiển thị mật khẩu mặc định hay nút chọn sẵn tài khoản kèm mật khẩu công khai, và mọi sự kiện đăng nhập/đăng xuất/khóa tạm đều ghi dấu vết an toàn mà không làm lộ mật khẩu hay mã phiên.

**Why this priority**: Ngăn ngừa lỗ hổng leo thang đặc quyền từ internet, loại bỏ rủi ro mật khẩu mặc định công khai trên môi trường triển khai thực tế (`ADM-01`, `POL-ADM-001`), và giữ log sạch theo `NFR-08`.

**Independent Test**: Truy cập trang chủ công khai và trang đăng nhập (ở cấu hình triển khai thực tế) → không tồn tại trang/biểu mẫu tự đăng ký tài khoản nội bộ, không hiển thị chuỗi mật khẩu mặc định hay nút đăng nhập nhanh chứa mật khẩu trong mã nguồn giao diện trả về; kiểm tra nhật ký đăng nhập sai/đăng xuất không chứa mật khẩu bản rõ hay mã phiên bí mật.

**Acceptance Scenarios**:

1. **Given** khách truy cập ẩn danh mở cổng công khai hoặc trang đăng nhập, **When** kiểm tra giao diện và các đường dẫn đăng ký tài khoản nội bộ, **Then** không có chức năng tự đăng ký tài khoản nội bộ cho nhân viên; mọi yêu cầu truy cập tài nguyên quản trị/tạo tài khoản khi chưa đăng nhập đều bị chặn.
2. **Given** hệ thống chạy ở cấu hình triển khai chuẩn (không bật cờ hiển thị thông tin dùng thử công khai), **When** tải trang đăng nhập, **Then** trang đăng nhập không hiển thị dòng chữ gợi ý mật khẩu mặc định và không chứa nút điền sẵn tài khoản + mật khẩu trong nội dung trang trả về.
3. **Given** người dùng đăng nhập thành công, nhập sai mật khẩu, bị chặn tạm 15 phút, hết hạn 30 phút hoặc đăng xuất, **When** kiểm tra log/audit hệ thống (`NFR-08`), **Then** các sự kiện được ghi nhận đầy đủ tên tài khoản, thời điểm và lý do kết quả nhưng tuyệt đối không chứa mật khẩu bản rõ, chuỗi băm mật khẩu hay định danh phiên bí mật.

---

### Edge Cases

- Khi người dùng gửi đường dẫn chuyển hướng sau đăng nhập trỏ tới tên miền bên ngoài (ví dụ đường dẫn tuyệt đối ra ngoài hoặc chứa ký tự chuyển hướng ra ngoài hệ thống), hệ thống từ chối chuyển hướng ra ngoài và đưa về trang mặc định an toàn trong cổng nội bộ.
- Khi người dùng cố tình nhập tên đăng nhập khác chữ hoa/chữ thường hoặc có khoảng trắng đầu/cuối, việc đối chiếu và đếm số lần sai trong 15 phút phải chuẩn hóa nhất quán để không thể lách ngưỡng 5 lần sai bằng cách đổi chữ hoa/thường hay thêm khoảng trắng.
- Khi có 2 lần gửi yêu cầu đăng nhập sai đồng thời ở lần thử thứ 5 và thứ 6 trên cùng tài khoản, bộ đếm và trạng thái chặn tạm 15 phút vẫn đảm bảo không bị lọt đăng nhập thành công ở lần thứ 6 khi đã đạt ngưỡng 5 lần thất bại.
- Khi người dùng nhập tên đăng nhập hoặc giá trị chuyển hướng chứa mã kịch bản độc hại (`NFR-12`), giao diện không thực thi kịch bản và giữ biểu mẫu an toàn.
- Khi phiên đã quá 30 phút không hoạt động: truy cập giao diện web sẽ chuyển hướng an toàn về màn hình đăng nhập kèm thông báo phiên hết hạn, còn truy cập qua kênh trao đổi dữ liệu sẽ bị từ chối với lỗi yêu cầu xác thực lại mà không rò rỉ dữ liệu nghiệp vụ.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép đăng nhập cổng nội bộ chỉ khi tài khoản đang ở trạng thái hoạt động (`ACTIVE`) và mật khẩu khớp với giá trị băm an toàn đã lưu; mọi trường hợp sai tên đăng nhập, sai mật khẩu hoặc tài khoản không hoạt động trước ngưỡng khóa tạm PHẢI trả về cùng một thông báo lỗi chung đồng nhất, không để lộ tài khoản có tồn tại hay không (`ADM-01`, `NFR-01`).
- **FR-002**: Hệ thống PHẢI theo dõi số lần đăng nhập thất bại theo từng tài khoản (chuẩn hóa khoảng trắng và chữ hoa/thường): khi có đủ **5 lần đăng nhập sai trong vòng 15 phút**, hệ thống PHẢI tạm chặn mọi lượt đăng nhập vào tài khoản đó trong **15 phút** kế tiếp và hiển thị hướng dẫn chờ thử lại sau hoặc liên hệ quản trị viên (`ADM-01`, `POL-ADM-001`).
- **FR-003**: Sau khi hết thời gian tạm chặn 15 phút hoặc khi đăng nhập thành công trước khi chạm ngưỡng khóa, hệ thống PHẢI đặt lại trạng thái/bộ đếm thất bại của tài khoản đó; với tài khoản không tồn tại, hệ thống vẫn phản hồi an toàn mà không để kẻ tấn công suy đoán sự tồn tại tài khoản thông qua hành vi khóa tạm bất thường trước ngưỡng.
- **FR-004**: Hệ thống PHẢI quản lý định danh phiên làm việc được phát hành từ máy chủ có lưu mốc thời gian hoạt động cuối và trạng thái thu hồi:
  - Phiên PHẢI tự động hết hạn nếu khoảng thời gian không hoạt động vượt quá **30 phút**; mọi tương tác hợp lệ trong vòng 30 phút gia hạn lại cửa sổ 30 phút kể từ thời điểm tương tác mới nhất.
  - Khi hết 30 phút không hoạt động, yêu cầu kế tiếp PHẢI bị từ chối (thu hồi phiên và yêu cầu đăng nhập lại).
- **FR-005**: Thao tác **Đăng xuất** PHẢI vô hiệu hóa phiên ngay lập tức ở phía máy chủ và xóa trạng thái phiên phía trình duyệt, đồng thời ngăn trình duyệt lưu bộ nhớ đệm trang nội bộ để xem lại sau khi đăng xuất; mọi yêu cầu sử dụng lại thông tin phiên cũ sau khi đã đăng xuất PHẢI bị từ chối (`NFR-02`).
- **FR-006**: Trên mỗi yêu cầu xác thực ở phía máy chủ, hệ thống PHẢI đối chiếu với trạng thái tài khoản và phiên hiện hành: ngay khi tài khoản bị chuyển sang khóa/ngừng hoạt động, bị thay đổi/thu hồi vai trò, hoặc phiên bị vô hiệu tập trung (ví dụ khi đặt lại mật khẩu), yêu cầu kế tiếp PHẢI lập tức mất quyền truy cập tương ứng (hoặc áp dụng quyền mới nhất nếu chỉ đổi vai trò sang một vai trò hợp lệ khác) mà không chờ người dùng tự đăng xuất (`ADM-01`, `NEG-22`).
- **FR-007**: Hệ thống PHẢI cấm hoàn toàn chức năng tự đăng ký tài khoản nội bộ trên website công khai hay cổng đăng nhập; không cung cấp bất kỳ đường dẫn hay chức năng tạo tài khoản tự do nào cho khách truy cập (`ADM-01`).
- **FR-008**: Trên bản triển khai tiêu chuẩn (khi không bật chế độ hiển thị mẫu phát triển/UAT), giao diện đăng nhập tuyệt đối KHÔNG được hiển thị mật khẩu mặc định hay nút chọn sẵn tài khoản kèm mật khẩu công khai cho trình duyệt người dùng (`ADM-01`), và việc khởi tạo tài khoản mẫu mặc định khi bật phải qua cấu hình an toàn chứ không lộ công khai trên bản triển khai thực tế.
- **FR-009**: Đường dẫn chuyển hướng sau đăng nhập PHẢI chỉ chấp nhận đích đến nội bộ hợp lệ trong cổng hệ thống (không cho phép chuyển hướng ra tên miền bên ngoài), mặc định điều hướng đúng cổng theo vai trò sau đăng nhập.
- **FR-010**: Mọi sự kiện xác thực (thành công, thất bại, tạm khóa 15 phút, hết hạn 30 phút, đăng xuất, thu hồi phiên do khóa/đổi quyền) PHẢI được ghi nhận vào nhật ký kiểm toán phục vụ điều tra sự cố (`NFR-08`) nhưng tuyệt đối KHÔNG ghi mật khẩu bản rõ, mật khẩu băm hoặc mã phiên bí mật, và mọi dữ liệu hiển thị lại từ người dùng (như tên tài khoản) PHẢI được bảo vệ chống chèn mã độc (`NFR-12`).

### Key Entities *(include if feature involves data)*

- **Tài khoản người dùng nội bộ (User Account)**: Lưu thông tin định danh (tên đăng nhập, tên hiển thị), thông tin xác thực mật khẩu an toàn một chiều, vai trò hiện tại (`DSP`, `SAL`, `MGR`, `ADM`, `WHS`, `FIN`), trạng thái hoạt động (`ACTIVE` / `LOCKED`), chỉ dấu hiệu lực phiên (dùng để vô hiệu đồng loạt toàn bộ phiên cũ khi khóa tài khoản, đổi vai trò hoặc đặt lại mật khẩu), cùng thông tin khóa tạm do đăng nhập sai (thời điểm bắt đầu cửa sổ thất bại, số lần sai, mốc mở khóa tạm thời).
- **Phiên làm việc máy chủ (User Auth Session)**: Đại diện cho một phiên đăng nhập được cấp ở máy chủ (trình duyệt chỉ giữ mã tham chiếu phiên an toàn), lưu người dùng sở hữu, mốc thời gian tạo phiên, mốc hoạt động gần nhất (để thực thi timeout 30 phút), chỉ dấu hiệu lực tài khoản tại thời điểm cấp và thời điểm bị thu hồi (khi đăng xuất, hết hạn hoặc bị vô hiệu tức thì).
- **Nhật ký sự kiện xác thực (Authentication Event Log)**: Bản ghi kiểm toán các lần thử đăng nhập (thành công, sai thông tin, bị chặn tạm 15 phút), đăng xuất, hết hạn phiên và thu hồi quyền do quản trị thay đổi tài khoản — tuyệt đối không lưu mật khẩu hay giá trị bí mật (`NFR-08`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` lần đăng nhập thất bại trước ngưỡng khóa tạm (sai mật khẩu, tài khoản không tồn tại, hoặc tài khoản bị khóa) trả về cùng một thông báo chung, không để lộ trạng thái tồn tại của tài khoản (`ADM-01`).
- **SC-002**: `100%` tài khoản chạm **5 lần đăng nhập sai liên tiếp trong 15 phút** đều bị tạm chặn đăng nhập đủ **15 phút** kế tiếp (từ chối ngay cả khi nhập đúng mật khẩu trong thời gian khóa tạm) và tự khôi phục bình thường sau khi hết 15 phút (`ADM-01`, `POL-ADM-001`).
- **SC-003**: `100%` phiên không hoạt động quá **30 phút** hoặc đã thực hiện đăng xuất đều bị vô hiệu ngay trên máy chủ ở yêu cầu kế tiếp (kể cả khi gửi lại thông tin phiên đã sao lưu trước đó) (`NFR-02`).
- **SC-004**: `100%` thay đổi khóa tài khoản, thu hồi/thay đổi vai trò hoặc thu hồi phiên trên máy chủ có hiệu lực ngay ở yêu cầu tiếp theo (`< 1` yêu cầu trễ, tức thì) mà không cần chờ người dùng tự đăng xuất (`NEG-22`).
- **SC-005**: Khi chế độ bảo mật triển khai kích hoạt, `0` mật khẩu mặc định hoặc nút đăng nhập nhanh chứa mật khẩu xuất hiện trong giao diện đăng nhập công khai, và `0` mật khẩu hay mã phiên bị ghi vào nhật ký hệ thống (`NFR-08`).

## Assumptions

- ADM-01 tập trung vào cơ chế xác thực, chống dò mật khẩu, quản lý vòng đời phiên máy chủ (30 phút không hoạt động, đăng xuất vô hiệu tức thì, cập nhật hiệu lực khóa/đổi vai trò ở yêu cầu kế tiếp) và an toàn trang đăng nhập bản triển khai; giao diện & nghiệp vụ quản trị tạo/sửa/khóa tài khoản bởi `ADM` (tạo tài khoản mới, khóa/mở tài khoản, gán/thu hồi vai trò, đặt lại mật khẩu, buộc đổi mật khẩu lần đầu và bảo vệ tài khoản `ADM` cuối cùng) thuộc phạm vi `ADM-02`.
- Cơ chế kiểm tra hiệu lực tức thì ở tầng phiên (`NEG-22`) trong ADM-01 được thiết kế sẵn chỉ dấu thu hồi tập trung kết hợp đối chiếu trạng thái hoạt động và vai trò hiện hành của tài khoản trên mỗi yêu cầu để cả ADM-01 lẫn ADM-02 sau này kế thừa liền mạch.
- Đối với thông tin tài khoản dùng thử trên trang đăng nhập: sử dụng cờ cấu hình môi trường (mặc định TẮT hiển thị mật khẩu công khai ở bản triển khai thực tế; chỉ hiển thị thông tin gợi ý ở môi trường phát triển/kiểm thử nội bộ khi được bật tường minh).
- Cơ chế phiên sử dụng phiên làm việc được quản lý trạng thái tại máy chủ kết hợp mã phiên an toàn phía trình duyệt (không dùng cơ chế chứng chỉ không trạng thái không thể thu hồi tức thì).

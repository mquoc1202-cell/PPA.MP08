# Feature Specification: Website Công Khai - Thông Tin Công Ty và Dịch Vụ (PUB-01)

**Feature Branch**: `008-public-website-info`

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description: "Đọc SRS tổng thể (00_Overall_SRS.pdf) để hiểu tổng quát rồi tiến hành bổ sung PUB-01 (01_Public_Website.pdf) - Xem thông tin công ty và dịch vụ"

## User Scenarios & Testing *(mandatory)*

<!--
  Phạm vi chỉ định của tính năng này tập trung vào PUB-01 trong tài liệu 01_Public_Website.pdf,
  đặt trong bối cảnh tổng thể của hệ thống (3 nhóm dịch vụ cốt lõi: Vận tải nội địa, Thuê xe không kèm tài xế,
  Kho lưu ngắn hạn; phân biệt khách truy cập GST với vai trò nội bộ và tuân thủ các quy tắc bảo mật thông tin BR-18, NFR-06, NFR-12).
-->

### User Story 1 - Khám phá thông tin công ty và ba nhóm dịch vụ công khai (Priority: P1)

Là khách truy cập (`GST`) chưa đăng nhập, tôi muốn xem trang chủ, phần giới thiệu công ty, danh sách và trang chi tiết của ba nhóm dịch vụ (vận tải nội địa, thuê xe không kèm tài xế, kho lưu ngắn hạn), thông tin loại xe/tải trọng tham khảo, thông tin kho trung chuyển, quy trình làm việc, câu hỏi thường gặp (FAQ) và thông tin liên hệ để hiểu rõ công ty cung cấp gì và chọn đúng dịch vụ phù hợp nhu cầu.

**Why this priority**: Đây là giá trị cốt lõi của PUB-01 (ưu tiên Must) và là cổng tiếp xúc đầu tiên giúp khách hàng tìm hiểu năng lực doanh nghiệp trước khi gửi yêu cầu dịch vụ.

**Independent Test**: Truy cập website công khai ở trạng thái chưa đăng nhập; kiểm tra đầy đủ nội dung đã xuất bản cho trang chủ, giới thiệu, 3 nhóm dịch vụ, xe/tải trọng tham khảo, kho, quy trình, FAQ và liên hệ mà không yêu cầu tạo tài khoản hay cài đặt plugin.

**Acceptance Scenarios**:

1. **Given** các trang và mục nội dung công khai đang ở trạng thái đã xuất bản (`PUBLISHED`), **When** khách truy cập mở website công khai mà không đăng nhập, **Then** khách xem được đầy đủ thông tin công ty, danh mục và chi tiết 3 dịch vụ, loại xe/tải trọng tham khảo, thông tin kho, quy trình phục vụ, FAQ và kênh liên hệ.
2. **Given** nội dung dịch vụ hoặc trang có hiển thị mức giá, **When** khách xem trên website, **Then** mức giá luôn kèm chú thích rõ ràng đây chỉ là giá tham khảo và không phải báo giá cam kết (giá chốt chỉ phát sinh qua quy trình báo giá chính thức).
3. **Given** website được truy cập từ màn hình máy tính để bàn (`1366×768`) hoặc điện thoại di động (`390 px`), **When** khách cuộn và thao tác trên các trang công khai, **Then** toàn bộ nội dung hiển thị rõ ràng, không bị tràn ngang toàn trang, không che khuất nút thao tác và không đòi hỏi plugin hay tài khoản.

---

### User Story 2 - Điều hướng sang hành động liên hệ và gửi yêu cầu theo đúng dịch vụ (Priority: P1)

Là khách truy cập (`GST`) đang xem thông tin một dịch vụ cụ thể hoặc mục liên hệ, tôi muốn chọn nhanh số điện thoại/email liên hệ hoặc đi đến biểu mẫu gửi yêu cầu dịch vụ với loại dịch vụ được chọn sẵn để tiết kiệm thời gian và tránh chọn nhầm dịch vụ.

**Why this priority**: Kết nối trực tiếp nhu cầu tìm hiểu thông tin ở PUB-01 sang bước chuyển đổi khách hàng (liên hệ tư vấn hoặc gửi yêu cầu tại PUB-02).

**Independent Test**: Mở trang chi tiết của từng dịch vụ trong 3 dịch vụ chính, bấm vào kênh liên hệ (điện thoại/email) và bấm nút chuyển sang gửi yêu cầu; xác nhận thông tin liên hệ hiển thị chính xác và ngữ cảnh loại dịch vụ tương ứng được truyền sang bước tiếp theo.

**Acceptance Scenarios**:

1. **Given** khách đang xem trang chi tiết của một dịch vụ cụ thể (ví dụ: Vận tải nội địa, Thuê xe, hoặc Kho lưu ngắn hạn), **When** khách chọn nút gửi yêu cầu từ trang dịch vụ đó, **Then** hệ thống điều hướng sang trang tiếp nhận yêu cầu với loại dịch vụ tương ứng được chọn sẵn; trong giai đoạn trước khi biểu mẫu PUB-02 hoàn thiện đầy đủ, trang đích hiển thị đúng loại dịch vụ đã chọn kèm hướng dẫn liên hệ tư vấn trực tiếp qua hotline/email.
2. **Given** khách chọn liên hệ qua điện thoại hoặc email trên trang liên hệ hoặc trang dịch vụ, **When** kích hoạt liên kết điện thoại/email, **Then** thông tin liên hệ hiển thị chính xác theo nội dung công khai đã xuất bản của công ty và cho phép thiết bị kích hoạt cuộc gọi hoặc soạn thư.

---

### User Story 3 - Kiểm soát hiển thị nội dung theo trạng thái xuất bản và bảo vệ dữ liệu nội bộ (Priority: P1)

Là quản trị viên hoặc bên vận hành hệ thống, tôi muốn đảm bảo khách truy cập chỉ xem được những nội dung đã công bố (`PUBLISHED`), mọi nội dung đang ở trạng thái nháp (`DRAFT`) hoặc đã ẩn (`HIDDEN`) không thể xem kể cả khi truy cập trực tiếp đường dẫn, và tuyệt đối không lộ thông tin nội bộ hoặc dữ liệu vận hành thời gian thực.

**Why this priority**: Đảm bảo tuân thủ chính sách quản trị nội dung công khai (PUB-01, PUB-05), bảo vệ dữ liệu nội bộ (`BR-18`, `ORG-COM-001`) và an toàn nội dung hiển thị (`NFR-12`).

**Independent Test**: Tạo hoặc đặt sẵn một trang/mục nội dung ở trạng thái nháp (`DRAFT`) và một mục ở trạng thái ẩn (`HIDDEN`), sau đó truy cập trực tiếp đường dẫn của chúng khi chưa đăng nhập; xác nhận hệ thống từ chối hiển thị nội dung chưa công bố và không rò rỉ dữ liệu nội bộ.

**Acceptance Scenarios**:

1. **Given** một trang hoặc mục nội dung đang ở trạng thái nháp (`DRAFT`) hoặc đã ẩn (`HIDDEN`), **When** khách truy cập nhập trực tiếp đường dẫn của nội dung đó khi chưa đăng nhập, **Then** hệ thống không hiển thị nội dung chưa công bố và trả về thông báo trang không tồn tại hoặc không khả dụng.
2. **Given** hệ thống lưu trữ dữ liệu vận hành nội bộ (trạng thái xe thực tế, lịch giữ xe, tồn kho thực tế, giá vốn, số dư công nợ, thông tin tài xế riêng tư, ghi chú nội bộ), **When** khách truy cập xem bất kỳ trang công khai nào của PUB-01, **Then** không có bất kỳ dữ liệu nội bộ nào bị hiển thị hoặc trả về trong nội dung trang; các thông số xe và kho chỉ mang tính giới thiệu/tham khảo theo hồ sơ công ty (`ORG-COM-001`).

---

### User Story 4 - Tách biệt rõ ràng cổng công khai và cổng đăng nhập nội bộ (Priority: P2)

Là khách truy cập (`GST`) hoặc nhân viên nội bộ (`SAL`, `DSP`, `WHS`, `FIN`, `MGR`, `ADM`), tôi muốn truy cập đúng không gian phù hợp (website công khai cho khách và cổng đăng nhập/bảng điều khiển cho nhân viên) với điểm vào thống nhất và nhất quán.

**Why this priority**: Hiện tại hệ thống đã có luồng định tuyến mặc định tại đường dẫn gốc `/` chuyển hướng về cổng đăng nhập (`/login`), nên cần làm rõ hành vi điều hướng giữa website công khai (PUB-01) và cổng đăng nhập nội bộ (`007-default-login-routing`).

**Independent Test**: Truy cập đường dẫn gốc và đường dẫn website công khai ở hai trạng thái: chưa đăng nhập và đã đăng nhập tài khoản nội bộ; xác nhận điều hướng hoạt động đúng quy tắc đã thống nhất và có lối chuyển sang đăng nhập nhân viên.

**Acceptance Scenarios**:

1. **Given** người dùng chưa đăng nhập, **When** truy cập vào đường dẫn gốc (`/`), **Then** hệ thống hiển thị Trang chủ Website Công Khai của PUB-01 kèm liên kết rõ ràng **"Đăng nhập nội bộ"** dẫn tới trang đăng nhập (`/login`) cho nhân viên công ty.
2. **Given** nhân viên nội bộ đã đăng nhập vào hệ thống và đang ở Website Công Khai (`/`), **When** nhân viên chọn nút truy cập khu vực nội bộ hoặc điều hướng tới bảng điều khiển (`/dashboard`), **Then** hệ thống đưa nhân viên vào không gian làm việc nội bộ phù hợp với vai trò của mình.

---

### Edge Cases

- **Truy cập trực tiếp nội dung bị ẩn hoặc nháp qua đường dẫn cũ/bookmark:** Khi nội dung chuyển từ `PUBLISHED` sang `HIDDEN` hoặc còn ở `DRAFT`, mọi truy cập công khai trực tiếp phải bị chặn hiển thị, không dùng bản lưu đệm cũ để lộ nội dung.
- **Không có nội dung dịch vụ hoặc FAQ nào được xuất bản tại thời điểm truy cập:** Trang vẫn hiển thị được khung giới thiệu công ty, kênh liên hệ và thông báo trạng thái trống rõ ràng, không gây lỗi hệ thống.
- **Nội dung công khai chứa ký tự đặc biệt hoặc mã script do nhập liệu:** Trước khi hiển thị cho khách truy cập, nội dung phải được làm sạch để không thực thi script hoặc HTML nguy hiểm (`NFR-12`).
- **Thông số xe và kho trong hồ sơ công khai vs thực tế vận hành:** Dữ liệu loại xe, tải trọng tham khảo và mô tả kho trên website chỉ phản ánh năng lực tham khảo từ nội dung đã xuất bản, tuyệt đối không suy diễn thành khả năng trống lịch hoặc còn chỗ tại thời điểm giao dịch (`ORG-COM-001`).
- **Màn hình hẹp `390 px` (mobile) và màn hình `1366×768` (desktop):** Bảng giá tham khảo, thông số loại xe/tải trọng, thanh điều hướng và nút gọi/gửi yêu cầu phải tự co giãn hợp lý, không bị cắt chữ hoặc tràn ngang toàn trang (`NFR-06`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cho phép khách truy cập (`GST`) chưa đăng nhập xem toàn bộ các khu vực nội dung công khai đã xuất bản (`PUBLISHED`) của PUB-01, bao gồm: Trang chủ, Giới thiệu công ty, Danh sách 3 dịch vụ (Vận tải nội địa một điểm lấy/giao, Thuê xe không kèm tài xế, Kho lưu ngắn hạn), Trang chi tiết từng dịch vụ, Loại xe/tải trọng tham khảo, Thông tin kho trung chuyển, Quy trình làm việc, Câu hỏi thường gặp (FAQ) và Thông tin liên hệ.
- **FR-002**: Hệ thống PHẢI lưu trữ và đọc nội dung các trang công khai từ nguồn dữ liệu nội dung được quản lý theo trạng thái xuất bản (`DRAFT`, `PUBLISHED`, `HIDDEN`) thay vì mã hóa cứng hoàn toàn vào giao diện (tuân thủ `GUIDE-PUB-001`).
- **FR-003**: Hệ thống PHẢI chỉ hiển thị các trang/mục nội dung có trạng thái `PUBLISHED` cho người dùng chưa đăng nhập; mọi truy cập trực tiếp đến nội dung ở trạng thái `DRAFT` hoặc `HIDDEN` PHẢI bị từ chối hiển thị.
- **FR-004**: Khi hiển thị mức giá hoặc bảng giá trên website công khai (nếu có), hệ thống PHẢI gắn nhãn giải thích rõ ràng là **giá tham khảo**, không phải báo giá cam kết.
- **FR-005**: Thông tin về loại xe, tải trọng và năng lực kho trên các trang công khai PHẢI chỉ đóng vai trò thông tin giới thiệu tham khảo theo hồ sơ công ty (`ORG-COM-001`), không kết nối để tiết lộ lịch giữ xe thực tế, tồn kho thực tế hay khả năng phục vụ tức thời.
- **FR-006**: Trên trang chi tiết dịch vụ và trang danh mục dịch vụ, hệ thống PHẢI cung cấp liên kết/nút hành động dẫn đến trang tiếp nhận yêu cầu với tham số loại dịch vụ tương ứng được chọn sẵn; trước khi PUB-02 hoàn thiện biểu mẫu chính thức, trang đích PHẢI hiển thị loại dịch vụ đã được chọn sẵn cùng thông báo biểu mẫu trực tuyến đang chờ hoàn thiện và thông tin hotline/email liên hệ trực tiếp.
- **FR-007**: Trên trang liên hệ và các trang dịch vụ, hệ thống PHẢI hiển thị đúng thông tin liên hệ (số điện thoại, email, địa chỉ) theo cấu hình nội dung đã xuất bản và hỗ trợ kích hoạt liên hệ trực tiếp (liên kết gọi điện/gửi email).
- **FR-008**: Hệ thống PHẢI tuân thủ quy tắc bảo vệ dữ liệu (`BR-18`): không trả về ghi chú nội bộ, giá vốn, số dư công nợ, dữ liệu khách hàng khác, thông tin tài xế riêng tư hoặc tài liệu bàn giao nội bộ trong bất kỳ trang hay phản hồi công khai nào.
- **FR-009**: Hệ thống PHẢI làm sạch nội dung văn bản/HTML từ kho nội dung trước khi hiển thị ra trình duyệt nhằm ngăn ngừa thực thi script hoặc HTML nguy hiểm (`NFR-12`).
- **FR-010**: Giao diện website công khai PHẢI hiển thị đầy đủ, không che khuất nút thao tác và không tràn ngang toàn trang ở cả độ phân giải máy tính (`1366×768`) lẫn điện thoại di động (`390 px`), không yêu cầu plugin hay tài khoản (`NFR-06`).
- **FR-011**: Hệ thống PHẢI thiết lập đường dẫn gốc (`/`) làm Trang chủ Website Công Khai cho khách truy cập chưa đăng nhập (cập nhật lại hành vi chuyển hướng mặc định từ `/` về `/login` của tính năng `007-default-login-routing`), đồng thời cung cấp liên kết rõ ràng **"Đăng nhập nội bộ"** dẫn tới cổng đăng nhập (`/login`) và bảo toàn cơ chế bảo vệ xác thực cho toàn bộ các trang/chức năng nội bộ (`/dashboard` và các phân hệ nghiệp vụ).
- **FR-012**: Hệ thống PHẢI khởi tạo sẵn bộ dữ liệu mẫu công khai hợp lệ bao gồm: thông tin công ty, nội dung đủ 3 dịch vụ (Vận tải, Thuê xe, Kho), thông số loại xe/tải trọng tham khảo, thông tin kho, quy trình, FAQ, liên hệ ở trạng thái `PUBLISHED`, cùng ít nhất một nội dung ở trạng thái `DRAFT` (hoặc `HIDDEN`) để phục vụ kiểm thử hiển thị.

### Key Entities *(include if feature involves data)*

- **Nội dung công khai (Public Content Page / Item)**: Đại diện cho một trang hoặc mục thông tin trên website công khai (trang chủ, giới thiệu, dịch vụ vận tải/thuê xe/kho, quy trình, FAQ, liên hệ), gồm mã định danh đường dẫn, loại trang/nhóm nội dung, tiêu đề, nội dung đã làm sạch, thông tin giá tham khảo (nếu có), trạng thái xuất bản (`DRAFT`, `PUBLISHED`, `HIDDEN`) và dấu thời gian/người cập nhật.
- **Thông tin tham khảo năng lực & dịch vụ (Service & Reference Catalog Info)**: Gắn với 3 loại dịch vụ cốt lõi (`Vận tải`, `Thuê xe`, `Kho`), mô tả phạm vi dịch vụ, loại xe/tải trọng tham khảo, thông số kho tham khảo và các bước quy trình phục vụ khách hàng theo `ORG-COM-001` và `GUIDE-PUB-001`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% khách truy cập chưa đăng nhập có thể mở và đọc đầy đủ Trang chủ, Giới thiệu, danh sách & chi tiết 3 dịch vụ, loại xe/tải trọng tham khảo, kho, quy trình, FAQ và thông tin liên hệ mà không gặp lỗi hoặc yêu cầu đăng nhập.
- **SC-002**: 100% các nội dung ở trạng thái `DRAFT` hoặc `HIDDEN` bị chặn hiển thị khi khách truy cập mở trực tiếp đường dẫn của chúng.
- **SC-003**: 100% các trang có hiển thị giá đều kèm chỉ dẫn rõ ràng "giá tham khảo / không phải báo giá cam kết", và 0% trường dữ liệu nội bộ (`BR-18`) xuất hiện trong phản hồi công khai.
- **SC-004**: 100% các trang công khai hiển thị đúng bố cục, không tràn ngang toàn trang và thao tác được đầy đủ ở cả hai kích thước `1366×768` (desktop) và `390 px` (mobile) theo `NFR-06`.
- **SC-005**: Khách truy cập có thể đi từ Trang chủ đến trang chi tiết một dịch vụ và kích hoạt thao tác liên hệ hoặc đi tới bước gửi yêu cầu với loại dịch vụ được chọn sẵn trong tối đa 3 lần nhấp chuột.

## Assumptions

- Phạm vi của đặc tả này chỉ bổ sung **PUB-01 (Xem thông tin công ty và dịch vụ)**; các chức năng gửi yêu cầu dịch vụ (`PUB-02`), cấp token xác nhận (`PUB-03`), tra cứu tiến độ (`PUB-04`) và màn hình CMS nội bộ cho vai trò `ADM` (`PUB-05`) sẽ được tách thành các đặc tả nối tiếp sau khi PUB-01 hoàn tất.
- Vì `PUB-05` chưa được triển khai trong đợt này, dữ liệu nội dung công khai (`PUBLISHED` cho 3 dịch vụ, công ty, xe/kho tham khảo, quy trình, FAQ, liên hệ và tối thiểu 1 mục `DRAFT`/`HIDDEN`) được khởi tạo sẵn trong dữ liệu mẫu/seed của hệ thống theo cấu trúc tách biệt khỏi template giao diện để sẵn sàng cho `PUB-05` quản lý sau này.
- Các tài liệu gốc `GUIDE-PUB-001`, `FAQ-PUB-001` và `ORG-COM-001` chưa có file riêng trong thư mục `docs/`, nên nội dung khởi tạo mẫu sẽ bám sát các định nghĩa chính thức trong `00_Overall_SRS.pdf` và `01_Public_Website.pdf` (3 dịch vụ: Vận tải nội địa một điểm lấy/giao, Thuê xe không kèm tài xế, Kho lưu ngắn hạn; giao dịch bằng VND; múi giờ `Asia/Ho_Chi_Minh`).
- Giao diện website công khai vẫn tuân thủ hệ thống thiết kế trực quan chung và các chuẩn mực trải nghiệm người dùng được quy định trong Hiến pháp dự án (`.specify/memory/constitution.md`).

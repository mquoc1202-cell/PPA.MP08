# Feature Specification: Quản Lý Phiên Bản và Phản Hồi Báo Giá (SAL-05)

**Feature Branch**: `017-quote-versioning-feedback`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module SAL-05" (tham chiếu `docs/02_Sales_and_Service_Orders.pdf` — Mục `SAL-05`, `POL-SAL-001`, `SOP-SAL-001`, `TPL-SAL-001` và `docs/00_Overall_SRS.pdf` — `BR-01`, `BR-03`, `BR-04`, `BR-16`, `BR-17`, `BR-18`, Mục 4.1, Mục 5, `NFR-01`, `NFR-06`, `NFR-07`, `NFR-08`, `NFR-12`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tạo phiên bản nháp kế thừa từ báo giá trước và xem lịch sử phiên bản (Priority: P1)

Là nhân viên kinh doanh (SAL), khi cần điều chỉnh phương án giá hoặc gia hạn cho một báo giá đã phát hành (`SENT`), đã bị từ chối (`REJECTED`) hoặc đã quá hạn (`EXPIRED`), tôi muốn khởi tạo một bản nháp (`DRAFT`) phiên bản mới kế thừa dữ liệu và liên kết trực tiếp tới phiên bản trước đó, đồng thời giữ nguyên toàn bộ các phiên bản cũ ở chế độ chỉ đọc để đối chiếu lịch sử thương lượng.

**Why this priority**: Bảo đảm nguyên tắc bất biến của mọi phiên bản báo giá đã rời trạng thái nháp (`SENT`, `ACCEPTED`, `REJECTED`, `SUPERSEDED`, `EXPIRED`) và hình thành chuỗi phả hệ phiên bản (`v1 → v2 → v3`) phục vụ đối chiếu phương án giá chốt cuối cùng.

**Independent Test**: Có thể kiểm thử độc lập từ một báo giá `SENT` (hoặc `REJECTED`/`EXPIRED`): thử sửa trực tiếp để xác nhận bị từ chối; bấm tạo phiên bản mới kế thừa từ bản đó -> hệ thống sinh bản `DRAFT` mới với số phiên bản tăng thêm 1, mang liên kết tới phiên bản gốc và sao chép sẵn phạm vi/điều kiện/dòng phí; khi phát hành bản mới, bản `SENT` cũ chuyển `SUPERSEDED` và toàn bộ các phiên bản trước vẫn đọc được đầy đủ.

**Acceptance Scenarios**:

1. **Given** một báo giá đang ở trạng thái `SENT`, `REJECTED` hoặc đã quá hạn (`EXPIRED`) thuộc một yêu cầu chưa có báo giá `ACCEPTED` hay đơn hàng chốt, **When** nhân viên `SAL` chọn tạo phiên bản điều chỉnh mới từ bản báo giá này, **Then** hệ thống tạo một bản nháp `DRAFT` mới có mã báo giá riêng (`BR-01`), số phiên bản kế tiếp trên yêu cầu, liên kết tham chiếu tới phiên bản nguồn và sao chép toàn bộ phạm vi, lịch dự kiến, điều kiện và các dòng phí từ bản nguồn để `SAL` chỉnh sửa tiếp.
2. **Given** nhân viên `SAL` đang xem một bản nháp được nhân bản (`DRAFT`), **When** chỉnh sửa lại đơn giá, số lượng hoặc gia hạn hiệu lực rồi phát hành (`SENT`), **Then** bản `SENT` trước đó (nếu còn đang chờ phản hồi) tự động chuyển sang `SUPERSEDED` (`BR-04`), còn bảng lịch sử phiên bản trên chi tiết yêu cầu và báo giá vẫn hiển thị đầy đủ tất cả các phiên bản cũ để đọc và tải PDF.
3. **Given** bất kỳ báo giá nào không ở trạng thái `DRAFT` (`SENT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED` hoặc `EXPIRED`), **When** người dùng cố tình gửi thao tác chỉnh sửa nội dung hoặc dòng phí trực tiếp, **Then** hệ thống từ chối tuyệt đối mọi thay đổi lên bản đó (`TPL-SAL-001`, SRS Mục 4.1).
4. **Given** một yêu cầu dịch vụ đã tồn tại một phiên bản báo giá được khách chấp thuận (`ACCEPTED`) hoặc đã tạo đơn xác nhận, **When** nhân viên gửi thao tác tạo bản nháp mới hoặc phát hành thêm phiên bản báo giá khác trên cùng yêu cầu để thay đổi giá chốt, **Then** hệ thống từ chối hoàn toàn và hướng dẫn xử lý phát sinh chi phí theo quy trình phụ phí (`SAL-08`).

---

### User Story 2 - Ghi nhận phản hồi khách hàng (ACCEPTED / REJECTED) kèm bằng chứng và chặn sai phạm BR-04 (Priority: P1)

Là nhân viên kinh doanh, tôi muốn ghi nhận chính xác phản hồi của khách hàng đối với phiên bản báo giá đang hiệu lực gồm kết quả (`ACCEPTED` hoặc `REJECTED`), thời điểm phản hồi thực tế, người ghi, kênh liên hệ và nội dung hoặc tệp bằng chứng, đồng thời hệ thống phải tự động chặn mọi thao tác ghi nhận phản hồi lên bản cũ, bản nháp hoặc bản đã quá hiệu lực.

**Why this priority**: Xác định chính xác phiên bản báo giá nào được khách hàng chấp thuận hợp lệ làm căn cứ duy nhất tạo đơn dịch vụ (`SAL-06`), ngăn ngừa rủi ro chốt nhầm đơn từ bản báo giá cũ đã bị thay thế (`SUPERSEDED`) hoặc đã hết hạn (`BR-04`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách thử ghi nhận `ACCEPTED` / `REJECTED` lên bản `DRAFT`, bản `SUPERSEDED` và bản `SENT` quá hạn (`ngày hết hiệu lực < hôm nay`) kể cả khi gửi yêu cầu trực tiếp mà không qua giao diện để xác nhận đều bị từ chối; sau đó ghi nhận `REJECTED` lên bản `SENT` còn hạn kèm nội dung lý do, rồi tạo bản mới phát hành và ghi nhận `ACCEPTED` kèm tệp bằng chứng `PDF`/`PNG` hợp lệ.

**Acceptance Scenarios**:

1. **Given** một báo giá đang ở trạng thái `SENT`, chưa bị thay thế (`SUPERSEDED`), và còn trong thời hạn hiệu lực (tính đến `23:59:59` ngày hết hiệu lực theo múi giờ `Asia/Ho_Chi_Minh`), **When** nhân viên `SAL` ghi nhận phản hồi `ACCEPTED` hoặc `REJECTED` kèm thời điểm phản hồi thực tế (không ở tương lai), kênh liên hệ (`PHONE` / `EMAIL` / `MEETING` / `OTHER`) và ít nhất một trong hai: nội dung phản hồi hoặc tệp bằng chứng hợp lệ (`PDF`/`JPG`/`PNG`, tối đa 5 MB), **Then** hệ thống lưu bản ghi phản hồi bất biến, chuyển trạng thái báo giá thành `ACCEPTED` hoặc `REJECTED` và ghi kiểm toán `BR-17`.
2. **Given** một báo giá đang ở trạng thái `DRAFT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED`, hoặc bản `SENT` đã quá `23:59:59` ngày hết hiệu lực (`EXPIRED`), **When** người dùng gửi thao tác chấp thuận (`ACCEPTED`) hoặc từ chối (`REJECTED`) trên giao diện hoặc qua kênh gọi trực tiếp, **Then** hệ thống từ chối thao tác theo quy tắc `BR-04`, không làm thay đổi trạng thái báo giá.
3. **Given** nhân viên gửi phản hồi thiếu đồng thời cả nội dung tóm tắt lẫn tệp bằng chứng đính kèm, hoặc tải tệp sai định dạng (không phải `PDF`/`JPG`/`PNG`) / vượt quá 5 MB / hoặc nhập thời điểm phản hồi ở tương lai, **When** gửi biểu mẫu ghi nhận phản hồi, **Then** hệ thống từ chối lưu tại tầng xử lý nghiệp vụ (`NFR-07`, SRS Mục 5) và giữ nguyên dữ liệu hợp lệ đã nhập.
4. **Given** báo giá vừa được ghi nhận `ACCEPTED` trên một yêu cầu dịch vụ, **When** kiểm tra các bản nháp khác (nếu còn tồn tại trên cùng yêu cầu) hoặc thử tạo phiên bản mới/phát hành bản khác, **Then** hệ thống khóa toàn bộ thao tác phát hành hay chấp thuận thêm báo giá trên yêu cầu đó (`BR-04`, `BR-05`).

---

### User Story 3 - Kiểm soát lưu trữ, tải tệp bằng chứng an toàn (NFR-07), phân quyền (NFR-01) và cách ly PUB-04 (BR-18) (Priority: P1)

Là quản lý hoặc nhân viên kiểm soát tuân thủ, tôi muốn bảo đảm mọi tệp bằng chứng phản hồi khách hàng chỉ chấp nhận định dạng an toàn, lưu tên tệp an toàn chống thực thi và chỉ cho phép `SAL`/`MGR` tải về theo đúng quyền hạn, đồng thời thông tin phản hồi và lịch sử thương lượng không bao giờ rò rỉ ra cổng tra cứu công khai `PUB-04`.

**Why this priority**: Tuân thủ bắt buộc tiêu chuẩn an toàn tệp tin `NFR-07`, kiểm soát truy cập `NFR-01` và giữ bí mật giao dịch nội bộ theo `BR-18`.

**Independent Test**: Có thể kiểm thử độc lập bằng cách đính kèm tệp sai định dạng (`.exe`/`.html`) hoặc kích thước > 5 MB để xác nhận bị chặn; tải tệp bằng chứng hợp lệ dưới vai trò `SAL` và `MGR` thành công nhưng bị từ chối truy cập dưới vai trò `DSP`/`ADM` hoặc người dùng chưa đăng nhập; kiểm tra `PUB-04` không lộ phản hồi hay lịch sử phiên bản báo giá.

**Acceptance Scenarios**:

1. **Given** tệp bằng chứng đã được lưu kèm bản ghi phản hồi báo giá, **When** nhân viên `SAL` hoặc quản lý `MGR` mở chi tiết báo giá và yêu cầu tải tệp bằng chứng, **Then** hệ thống trả tệp đúng định dạng kèm cơ chế bảo vệ chống thực thi trực tiếp trên trình duyệt.
2. **Given** tài khoản `MGR` (không đồng thời giữ vai trò `SAL`), `DSP`, `WHS`, `FIN`, `ADM` hoặc khách chưa đăng nhập, **When** `MGR` gửi thao tác tạo bản nháp kế thừa hoặc ghi nhận phản hồi, hoặc khi `DSP`/`WHS`/`FIN`/`ADM`/chưa đăng nhập gửi yêu cầu xem lịch sử phiên bản hay tải tệp bằng chứng, **Then** hệ thống từ chối truy cập ngay tại tầng xử lý nghiệp vụ (`NFR-01`, `NFR-07`).
3. **Given** một yêu cầu dịch vụ đã có nhiều phiên bản báo giá (`v1 SUPERSEDED`, `v2 ACCEPTED`) kèm phản hồi khách hàng và tệp bằng chứng, **When** khách hàng tra cứu yêu cầu đó trên cổng công khai `PUB-04`, **Then** trang công khai tuyệt đối không hiển thị danh sách phiên bản báo giá, lý do từ chối, nội dung chấp thuận hay liên kết tệp bằng chứng (`BR-18`).

---

### Edge Cases

- Hai nhân viên `SAL` đồng thời bấm ghi nhận phản hồi (`ACCEPTED` / `REJECTED`) trên cùng một bản báo giá `SENT` hoặc cùng bấm phát hành 2 bản nháp song song: hệ thống áp dụng khóa cập nhật đồng thời (optimistic locking), chỉ giao dịch đầu tiên thành công; giao dịch sau thất bại với thông báo xung đột và không tạo hai bản ghi phản hồi mâu thuẫn (`NFR-05`, SRS Mục 5).
- Bản báo giá `SENT` đúng vào lúc `23:59:59` ngày hết hiệu lực vẫn được chấp thuận nếu ngày hôm đó chưa qua theo `Asia/Ho_Chi_Minh`; ngay sang `00:00:00` ngày kế tiếp, hệ thống từ chối chấp thuận và hiển thị trạng thái hiệu lực `EXPIRED` (`BR-04`).
- Tạo bản nháp kế thừa từ phiên bản `REJECTED` (hoặc `EXPIRED` hoặc `SENT`): hệ thống sao chép phạm vi công việc, lịch thực hiện dự kiến, điều kiện áp dụng, ghi chú nội bộ và toàn bộ các dòng phí, tự động đặt ngày hết hiệu lực mặc định hợp lệ mới nếu ngày hết hiệu lực của bản nguồn đã nằm trong quá khứ để người dùng dễ chỉnh sửa mà không vướng lỗi cũ.
- Tệp bằng chứng khách gửi qua email/ảnh chụp có chữ ký byte không khớp phần mở rộng (ví dụ đổi tên `.exe` hoặc `.html` thành `.pdf`/`.jpg`), hoặc chứa đường dẫn vượt thư mục: tầng xử lý kiểm tra chữ ký định dạng tệp thực tế và lưu bằng tên tệp ngẫu nhiên an toàn không thực thi (`NFR-07`).
- Nhân viên thử gán phản hồi `ACCEPTED` khi hồ sơ khách hàng (`Customer`) gắn trên yêu cầu vừa bị chuyển sang `INACTIVE` sau thời điểm phát hành báo giá: hệ thống kiểm tra lại trạng thái `ACTIVE` của khách hàng và từ chối chấp thuận nếu khách hàng đã ngừng hoạt động.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cấm hoàn toàn mọi thao tác chỉnh sửa trực tiếp đối với các báo giá ở trạng thái `SENT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED` hoặc đã quá hạn (`EXPIRED`), kể cả khi gửi yêu cầu trực tiếp mà không qua giao diện.
- **FR-002**: Hệ thống PHẢI cho phép nhân viên `SAL` khởi tạo một phiên bản nháp `DRAFT` mới liên kết tham chiếu tới phiên bản nguồn (`SENT`, `REJECTED` hoặc `EXPIRED`) trên cùng yêu cầu dịch vụ (sao chép phạm vi, lịch dự kiến, điều kiện, ghi chú nội bộ và toàn bộ dòng phí, tự động tăng số phiên bản tiếp theo và đặt ngày hết hiệu lực mặc định hợp lệ nếu bản nguồn đã quá hạn).
- **FR-003**: Giao diện chi tiết báo giá và chi tiết yêu cầu dịch vụ PHẢI hiển thị đầy đủ bảng/dòng lịch sử tất cả các phiên bản báo giá theo thứ tự phiên bản (`v1`, `v2`, ...), thể hiện rõ liên kết kế thừa từ phiên bản nào, trạng thái hiệu lực hiện tại, tổng tiền VND, và cho phép đọc/tải PDF mọi phiên bản trước (`SAL` và `MGR`).
- **FR-004**: Khi phát hành một bản nháp kế thừa (`DRAFT` → `SENT`), hệ thống PHẢI tự động chuyển phiên bản `SENT` trước đó của cùng yêu cầu sang `SUPERSEDED` (`BR-04`), giữ nguyên bản `DRAFT` khác chưa phát hành không ảnh hưởng sai luồng, và ghi nhận kiểm toán `BR-17`.
- **FR-005**: Hệ thống PHẢI cho phép nhân viên `SAL` ghi nhận phản hồi của khách hàng (`ACCEPTED` hoặc `REJECTED`) đối với báo giá kèm các trường bắt buộc: kết quả (`ACCEPTED`/`REJECTED`), kênh liên hệ (`PHONE`, `EMAIL`, `MEETING`, `OTHER`), thời điểm nhận phản hồi thực tế (không được ở tương lai theo `Asia/Ho_Chi_Minh`, lưu tách biệt thời điểm nhập hệ thống theo SRS Mục 5), tên người ghi nhận, và ít nhất một trong hai: nội dung phản hồi hoặc tệp bằng chứng đính kèm.
- **FR-006**: Hệ thống PHẢI thực thi nghiêm ngặt quy tắc `BR-04` khi ghi nhận phản hồi (`ACCEPTED` hoặc `REJECTED`): từ chối mọi báo giá ở trạng thái `DRAFT`, `SUPERSEDED`, `ACCEPTED`, `REJECTED` hoặc bản `SENT` đã vượt quá `23:59:59` ngày hết hiệu lực theo múi giờ `Asia/Ho_Chi_Minh`; đồng thời kiểm tra hồ sơ khách hàng vẫn đang `ACTIVE` trước khi cho phép `ACCEPTED` và áp dụng kiểm soát xung đột cập nhật đồng thời.
- **FR-007**: Khi một báo giá đã chuyển sang `ACCEPTED` (hoặc yêu cầu đã sinh đơn hàng), hệ thống PHẢI khóa chặt không cho phép tạo thêm bản nháp điều chỉnh, không cho phép phát hành thêm bản báo giá nào khác trên cùng yêu cầu dịch vụ để thay đổi giá chốt, và chặn mọi thao tác ghi nhận phản hồi lặp lại (`BR-04`, `BR-05`, tiêu chí `SAL-05`).
- **FR-008**: Đối với tệp bằng chứng đính kèm phản hồi, tầng xử lý nghiệp vụ PHẢI kiểm tra định dạng chỉ nhận `PDF`, `JPG`, `PNG` (đối chiếu cả phần mở rộng và nội dung tệp thực tế), dung lượng tối đa 5 MB (`NFR-07`), lưu trữ bằng tên tệp an toàn không thực thi và chỉ cho phép tải xuống đúng quyền (`SAL` và `MGR`).
- **FR-009**: Hệ thống PHẢI làm sạch dữ liệu đầu vào (`NFR-12`), lưu nhật ký kiểm toán `BR-17` đầy đủ cho mọi thao tác tạo phiên bản kế thừa và ghi nhận phản hồi, thực thi phân quyền `NFR-01` (`SAL` đọc+ghi; `MGR` chỉ đọc & tải bằng chứng; các vai trò khác bị từ chối), và không lộ lịch sử phiên bản/phản hồi/bằng chứng qua `PUB-04` (`BR-18`).

### Key Entities *(include if feature involves data)*

- **Quote (Phiên bản báo giá mở rộng)**: Tái sử dụng thực thể `Quote` từ `SAL-04` có liên kết tham chiếu phiên bản nguồn, bổ sung quan hệ tới các phiên bản kế thừa và bản ghi phản hồi khách hàng.
- **QuoteFeedback (Phản hồi báo giá & bằng chứng)**: Thực thể bất biến gắn với một `Quote` cụ thể, lưu kết quả (`ACCEPTED`/`REJECTED`), kênh liên hệ, thời điểm phản hồi thực tế, thời điểm ghi nhận hệ thống, nội dung phản hồi, người ghi nhận, tên tệp bằng chứng gốc đã làm sạch, định danh lưu trữ an toàn, kích thước và loại nội dung tệp (`NFR-07`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% thao tác cố sửa trực tiếp báo giá ngoài `DRAFT` hoặc gửi `ACCEPTED`/`REJECTED` lên bản nháp, bản `SUPERSEDED` hay bản đã quá `23:59:59` ngày hiệu lực bị tầng xử lý nghiệp vụ từ chối và không làm biến đổi trạng thái dữ liệu.
- **SC-002**: 100% yêu cầu sau khi đã có một báo giá `ACCEPTED` ngăn chặn hoàn toàn việc tạo phiên bản điều chỉnh mới hoặc phát hành bản giá thay thế khác trên cùng yêu cầu đó.
- **SC-003**: Nhân viên `SAL` tạo bản nháp kế thừa từ báo giá cũ hoặc ghi nhận phản hồi `ACCEPTED`/`REJECTED` kèm tệp bằng chứng `PDF`/`JPG`/`PNG` (`<= 5 MB`) trong dưới 1 phút trên màn hình chi tiết báo giá (`NFR-06` không tràn ngang tại 1366×768).
- **SC-004**: 100% tệp sai định dạng/giả mạo/vượt quá 5 MB bị từ chối (`NFR-07`), 100% truy cập tải tệp hoặc ghi trái quyền (`DSP`/`ADM`/`MGR` ghi) bị chặn (`NFR-01`), và 0% thông tin phiên bản/phản hồi rò rỉ ra cổng tra cứu `PUB-04` (`BR-18`).

## Assumptions

- `SAL-05` tập trung vào **tạo phiên bản `DRAFT` kế thừa từ phiên bản trước (`SENT`/`REJECTED`/`EXPIRED`), tra cứu toàn bộ lịch sử phiên bản, và ghi nhận phản hồi `ACCEPTED`/`REJECTED` kèm bằng chứng `PDF`/`JPG`/`PNG`** theo quy tắc `BR-04` và `NFR-07`.
- Việc chuyển đổi một báo giá đã `ACCEPTED` thành `ServiceOrder` (`CONFIRMED`) cùng bản ghi vận hành ban đầu (`TransportTrip`/`RentalRecord`/`WarehouseLot`) sẽ được thực hiện ở module tiếp theo **`SAL-06`**, tận dụng trực tiếp trạng thái `ACCEPTED` và `QuoteFeedback` đã lưu tại `SAL-05`.
- Cho phép nhân viên tạo bản `DRAFT` kế thừa từ bản `SENT` còn hạn (trong trường hợp khách yêu cầu thương lượng điều chỉnh giá trước khi chính thức từ chối bản cũ), nhưng bản `SENT` cũ chỉ chuyển `SUPERSEDED` tại thời điểm bản mới thực sự được phát hành (`SENT`) theo `BR-04`.
- Giới hạn phản hồi mỗi bản `SENT` tối đa một lần: một khi đã được ghi nhận `ACCEPTED` hoặc `REJECTED`, bản báo giá đó kết thúc vai trò phản hồi và mọi thương lượng tiếp theo (nếu bị `REJECTED`) phải thông qua một phiên bản mới.

# Feature Specification: Ghi Nhận Trả Xe (RNT-04)

**Feature Branch**: `025-rental-vehicle-return`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "/speckit-specify tạo module cho RNT-04" (`docs/04_Vehicle_Rental.pdf`, mục RNT-04 & tài liệu liên quan `POL-RNT-001`, `SOP-RNT-001`, `TPL-RNT-001`, `FAQ-RNT-001`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Đối chiếu tình trạng trả xe và giải phóng phương tiện (Priority: P1)

Là nhân viên nhận xe / điều phối (`DSP`), khi khách hàng mang xe thuê về bãi để kết thúc sử dụng thực tế trên một hồ sơ thuê đang ở trạng thái `HANDED_OVER`, tôi muốn đối chiếu các chỉ số lúc trả với biên bản bàn giao lúc giao xe (`RNT-03`), ghi nhận đầy đủ tình trạng nhận lại kèm bằng chứng và giải phóng xe tại thời điểm trả thực tế để xe sẵn sàng phục vụ các công việc kế tiếp hoặc kiểm tra kỹ thuật.

**Why this priority**: Đây là bước vận hành cốt lõi khép lại thời gian chiếm dụng thực tế của phương tiện (`HANDED_OVER -> RETURNED`). Nếu chưa ghi nhận trả xe với số kilomet, tình trạng thân xe, nhiên liệu, phụ kiện và bằng chứng `NFR-07`, xe vẫn bị khóa theo `BR-09` không thể điều phối cho bất kỳ chuyến vận tải hoặc đơn thuê tiếp theo nào và không thể tiến tới bước hoàn tất hồ sơ (`RNT-05`).

**Independent Test**: Có thể kiểm thử độc lập từ một hồ sơ thuê đang ở trạng thái `HANDED_OVER` (đã có thời điểm bàn giao và số kilomet giao từ `RNT-03`). Nhân viên `DSP` xem đối chiếu trực tiếp thông tin lúc giao, nhập thông tin trả xe hợp lệ theo mẫu `TPL-RNT-001` (thời điểm trả thực tế nằm trong khoảng `[thời điểm giao, hiện tại]`, người trả xe, `kilomet trả >= kilomet giao`, tình trạng thân xe, nhiên liệu, phụ kiện) và đính kèm ít nhất 1 tệp bằng chứng hợp lệ (`PDF`/`JPG`/`PNG`, tối đa `5 MB/tệp`). Kết quả: hồ sơ chuyển `RETURNED`, lưu nguyên vẹn cả biên bản bàn giao gốc lẫn biên bản nhận lại mà không ghi đè dữ liệu bàn giao, lịch sử dụng xe dùng chung được giải phóng/kết thúc tại thời điểm trả thực tế, đơn thuê vẫn giữ trạng thái `IN_PROGRESS` (chờ xử lý phát sinh/hoàn tất ở `RNT-05`), và nhật ký kiểm toán (`BR-17`) ghi sự kiện `RETURNED`.

**Acceptance Scenarios**:

1. **Given** một hồ sơ thuê đang ở trạng thái `HANDED_OVER` gắn với đơn dịch vụ `IN_PROGRESS`, có biên bản bàn giao gốc ghi nhận `kilomet giao` và `thời điểm bàn giao thực tế`, **When** nhân viên `DSP` mở hồ sơ thuê để đối chiếu và xác nhận ghi nhận trả xe với đầy đủ `thời điểm trả thực tế` (không trước thời điểm bàn giao và không ở tương lai), `người trả xe`, `kilomet trả >= kilomet giao`, `tình trạng thân xe lúc trả`, `mức nhiên liệu lúc trả`, `tình trạng phụ kiện lúc trả` và ít nhất 1 tệp bằng chứng hợp lệ (`PDF`/`JPG`/`PNG <= 5 MB`), **Then** hệ thống chuyển hồ sơ thuê sang `RETURNED`, tính và hiển thị chênh lệch kilomet sử dụng (`ODO trả - ODO giao`), giải phóng lịch xe dùng chung tại `thời điểm trả thực tế`, lưu đầy đủ dữ liệu & bằng chứng phần nhận lại **mà không ghi đè bất kỳ thông tin nào của phần bàn giao**, giữ nguyên trạng thái chung của đơn ở `IN_PROGRESS` cho bước hoàn tất (`RNT-05`), và ghi nhận nhật ký kiểm toán (`BR-17`).
2. **Given** nhân viên `DSP` nhập `kilomet trả < kilomet giao`, hoặc nhập `thời điểm trả thực tế` sớm hơn `thời điểm bàn giao thực tế` hay nằm ở tương lai, hoặc thiếu trường bắt buộc/tệp bằng chứng không hợp lệ (`NFR-07`: sai định dạng ngoài `PDF`/`JPG`/`PNG`, tệp rỗng, hoặc vượt `5 MB/tệp`), **When** gửi xác nhận trả xe, **Then** hệ thống từ chối thao tác, chỉ rõ lỗi cần sửa, giữ nguyên các dữ liệu hợp lệ đã nhập trên biểu mẫu và giữ hồ sơ ở trạng thái `HANDED_OVER` (xe chưa bị giải phóng).
3. **Given** hồ sơ thuê đang ở trạng thái khác `HANDED_OVER` (`UNASSIGNED`, `RESERVED`, `RETURNED`, `COMPLETED`, hoặc đơn đã `CANCELLED`), **When** bất kỳ người dùng nào gửi yêu cầu ghi nhận trả xe, **Then** hệ thống từ chối thao tác và bảo toàn nguyên trạng dữ liệu hiện có.

---

### User Story 2 - Cờ quá hạn khi chưa trả xe, tính thời gian vượt hạn và đề nghị phụ phí `SAL-08` (Priority: P2)

Là nhân viên điều phối (`DSP`), khi một xe đang `HANDED_OVER` đã vượt quá giờ hẹn trả dự kiến mà vẫn chưa trả, hệ thống phải bật cờ quá hạn và khóa không cho giao xe cho công việc tiếp theo đồng thời hỗ trợ tôi nhận biết các lịch tương lai bị ảnh hưởng theo `BR-09`; khi nhận lại xe bị trả muộn, hệ thống phải hiển thị rõ khoảng thời gian vượt nhưng không tự động tính tiền phạt, để tôi chủ động tạo đề nghị phụ phí theo `SAL-08` nếu phát sinh.

**Why this priority**: Xe trả trễ là rủi ro xung đột lịch trực tiếp giữa mảng thuê xe tự lái và vận tải dùng chung một đội xe. Cờ quá hạn kết hợp khóa `BR-09` ngăn chặn điều phối nhầm xe chưa về bãi, còn việc hiển thị số giờ/phút vượt và kết nối luồng `SAL-08` bảo đảm doanh nghiệp không bỏ sót khoản thu phát sinh mà vẫn tuân thủ nguyên tắc không tự động định giá hay tự phát sinh tiền phạt.

**Independent Test**: Có thể kiểm thử độc lập bằng hai tình huống: (a) Hồ sơ `HANDED_OVER` có giờ kết thúc đặt giữ đã qua ở thời điểm hiện tại -> cờ quá hạn bật rõ ràng khi xem danh sách/chi tiết và hiển thị các lịch đặt giữ/phân công tương lai đang xung đột của xe đó theo `BR-09`, đồng thời mọi nỗ lực điều phối hoặc bàn giao xe đó cho công việc khác đều bị chặn; (b) Khi xác nhận trả xe tại thời điểm sau giờ kết thúc giữ xe -> hồ sơ chuyển `RETURNED` kèm hiển thị số thời gian vượt (`giờ/phút vượt`), số tiền phạt tự động bằng `0` (không tự cộng tiền phạt vào đơn), và nhân viên `DSP` có thể gửi ngay đề nghị phụ phí trả muộn/hư hỏng theo quy trình `SAL-08` (tạo khoản phụ phí `PENDING` chờ `MGR` duyệt).

**Acceptance Scenarios**:

1. **Given** một hồ sơ thuê đang ở trạng thái `HANDED_OVER` có `thời điểm kết thúc đặt giữ` đã qua so với thời điểm hiện tại, **When** xem danh sách hồ sơ thuê, chi tiết hồ sơ thuê hoặc tra cứu xung đột xe theo `BR-09`, **Then** hệ thống tự động bật cờ quá hạn kèm thời lượng đang quá hạn, hiển thị danh sách lịch giữ chỗ/phân công tương lai bị ảnh hưởng để điều phối xử lý theo `BR-09`, và tuyệt đối không cho phép bàn giao hoặc đưa xe vào chuyến vận tải/đơn thuê tiếp theo khi xe chưa chuyển sang trạng thái đã trả/giải phóng.
2. **Given** hồ sơ thuê `HANDED_OVER` được ghi nhận trả tại `thời điểm trả thực tế` trễ hơn `thời điểm kết thúc đặt giữ` ban đầu, **When** nhân viên `DSP` xác nhận ghi nhận trả xe thành công, **Then** hệ thống lưu và hiển thị chính xác thời lượng trả muộn (ví dụ: số giờ và số phút vượt quá so với kết thúc đặt giữ) trên biên bản trả xe, đồng thời **không tự động tính tiền phạt hay tự ý thay đổi tổng phải thu của đơn thuê**.
3. **Given** xe thuê trả muộn hoặc phát sinh chi phí sửa chữa/nhiên liệu/phụ kiện sau khi đối chiếu giao nhận, **When** nhân viên `DSP` tạo đề nghị phụ phí ngay trên hồ sơ thuê thông qua cơ chế `SAL-08` (kèm mô tả, số tiền đề nghị bằng VND và bằng chứng theo `NFR-07`), **Then** hệ thống ghi nhận một đề nghị phụ phí ở trạng thái chờ phê duyệt (`PENDING`) gắn vào đơn thuê liên kết để chuyển `MGR` xét duyệt, không tự cộng vào khoản phải thu trước khi `MGR` chấp nhận (`BR-13`).

---

### User Story 3 - Đặt trạng thái bảo dưỡng `MAINTENANCE` theo `TRN-01`, bất biến biên bản, chống gửi lặp, RBAC và bảo mật công khai (Priority: P3)

Là nhân viên điều phối (`DSP`), kinh doanh (`SAL`) và quản lý (`MGR`), khi xe trả về có hư hỏng cần kiểm tra/sửa chữa, hệ thống cần hỗ trợ đặt xe sang trạng thái `MAINTENANCE` sau khi kiểm tra không còn lịch tương lai theo `TRN-01`; toàn bộ biên bản trả xe đã xác nhận phải bất biến, hỗ trợ chống gửi lặp và ghi chú bổ sung có tác giả/thời gian, phân quyền chặt chẽ (`NFR-01`) và không lộ dữ liệu đối chiếu nội bộ qua tra cứu công khai (`BR-18`).

**Why this priority**: Sau khi xe về bãi, việc tách rõ trạng thái giải phóng khỏi đơn thuê với quyết định đưa xe đi bảo dưỡng ngăn ngừa trường hợp đặt nhầm xe hỏng sang bảo dưỡng mà bỏ qua lịch khách kế tiếp đã giữ, đồng thời hoàn chỉnh vòng kiểm toán `BR-17`/`BR-18` trước khi chuyển sang bước đóng hồ sơ `RNT-05`.

**Independent Test**: Kiểm thử độc lập bằng cách: (a) Trả xe và đánh dấu `cần kiểm tra/bảo dưỡng`: nếu xe không còn lịch tương lai -> xe chuyển `MAINTENANCE` đồng thời hồ sơ đạt `RETURNED`; nếu xe còn lịch tương lai `RESERVED`/`ASSIGNED` -> hệ thống vẫn hoàn tất giải phóng hồ sơ vừa trả (`RETURNED`), cảnh báo/từ chối tự động đặt `MAINTENANCE` kèm danh sách lịch tương lai cần điều phối xử lý qua `TRN-01`/`RNT-02`; (b) Thao tác gửi lặp cùng khóa chống lặp trả về biên bản nhận lại đã ghi nhận mà không nhân đôi tệp; (c) Thử sửa/xóa biên bản trả đã xác nhận đều bị chặn, `DSP` thêm ghi chú bổ sung giai đoạn trả gắn rõ tác giả + thời gian; (d) Ma trận RBAC `DSP` ghi / `SAL`, `MGR` chỉ đọc / chặn vai trò khác, và tra cứu công khai `PUB-04` chỉ hiển thị trạng thái/mốc trả an toàn (`BR-18`).

**Acceptance Scenarios**:

1. **Given** nhân viên `DSP` ghi nhận trả xe thành công và chọn tùy chọn `xe cần kiểm tra/sửa chữa (đặt MAINTENANCE)`, **When** xe không còn lịch đặt giữ hoặc phân công vận tải nào còn hiệu lực trong tương lai (sau khi giải phóng kỳ thuê hiện tại), **Then** hồ sơ chuyển `RETURNED`, lịch kỳ thuê hiện tại được giải phóng, và trạng thái xe chuyển từ `ACTIVE` sang `MAINTENANCE` kèm nhật ký lý do theo `TRN-01`.
2. **Given** nhân viên `DSP` ghi nhận trả xe với tùy chọn `đặt MAINTENANCE`, nhưng xe vẫn còn ít nhất một lịch đặt giữ thuê xe hoặc chuyến vận tải đã xếp trong tương lai, **When** xác nhận ghi nhận trả xe, **Then** hệ thống vẫn hoàn tất ghi nhận trả xe (`HANDED_OVER -> RETURNED`) và giải phóng xe khỏi kỳ thuê vừa kết thúc, đồng thời **không đặt xe sang `MAINTENANCE` một cách âm thầm**, mà hiển thị cảnh báo rõ các lịch tương lai cần điều phối xử lý trước (đổi xe hoặc hủy giữ theo `RNT-02`/`TRN-01`) rồi mới chuyển `MAINTENANCE`.
3. **Given** hai thao tác gửi lặp cùng khóa chống lặp khi ghi nhận trả xe hoặc hai nhân viên gửi đồng thời trên cùng hồ sơ `HANDED_OVER`, **When** xử lý diễn ra tuần tự hoặc song song, **Then** hệ thống chỉ ghi nhận đúng một bộ biên bản trả xe (lần lặp cùng khóa trả nguyên trạng kết quả đã ghi nhận mà không nhân đôi tệp đính kèm; thao tác đồng thời lệch phiên bản nhận thông báo xung đột tải lại).
4. **Given** biên bản trả xe đã xác nhận (`RETURNED`), **When** xem lại hồ sơ từ tài khoản `DSP`, `SAL` hoặc `MGR`, **Then** toàn bộ đối chiếu lúc giao và lúc trả (bao gồm chênh lệch ODO, thời lượng vượt hạn nếu có, danh sách bằng chứng bàn giao và nhận lại) được hiển thị tách bạch và không thể sửa/xóa; riêng `DSP` có thể thêm ghi chú bổ sung nối tiếp cho phần nhận lại kèm tác giả và dấu thời gian (trước khi chốt `COMPLETED`).
5. **Given** người dùng không thuộc `DSP` cố gắng ghi nhận trả xe, thêm ghi chú bổ sung hoặc đề nghị đặt bảo dưỡng, hoặc khách hàng tra cứu qua cổng công khai (`PUB-04`), **When** hệ thống kiểm tra quyền và kết xuất dữ liệu, **Then** thao tác ghi trái quyền bị từ chối ở tầng nghiệp vụ (`NFR-01`), còn `PUB-04` chỉ hiển thị mốc công khai `"Đã trả xe thuê"` kèm thời điểm trả thực tế, tuyệt đối không lộ tên người nhận/trả, ODO, chênh lệch hư hỏng/nhiên liệu/phụ kiện, cảnh báo quá hạn nội bộ, tệp bằng chứng hay ghi chú bổ sung (`BR-18`).

---

### Edge Cases

- **Trả xe sớm hơn thời điểm kết thúc dự kiến**: Khi thời điểm trả thực tế hợp lệ (`>= thời điểm bàn giao` và `<= hiện tại`) nhưng sớm hơn giờ hẹn trả dự kiến, hệ thống rút ngắn/giải phóng lịch xe tại thời điểm trả thực tế (thời gian vượt hạn bằng `0`), giúp xe sẵn sàng ngay cho khoảng trống từ sau thời điểm trả trên lịch dùng chung mà không sửa đè lịch sử bàn giao gốc.
- **Ghi nhận muộn thời điểm trả xe**: Nhân viên có thể nhập `thời điểm trả thực tế` trước thời điểm thao tác hiện tại (nhưng không sớm hơn thời điểm bàn giao); hệ thống lưu riêng `thời điểm trả thực tế` và `thời điểm hệ thống ghi nhận trả`. Nếu có phát sinh lịch đặt mới được xếp sát sau khi trả nhưng trước thời điểm nhập muộn, việc giải phóng vẫn cập nhật mốc kết thúc kỳ thuê tại thời điểm trả thực tế mà không ghi đè lịch khác.
- **Xe đang quá hạn chưa trả trong lúc điều phối việc mới**: Khi một xe có hồ sơ `HANDED_OVER` đã qua giờ hẹn trả, bất kỳ màn hình giữ/phân công xe (`RNT-01`, `RNT-02`, `TRN-02`, `RNT-03`) nào đều vẫn coi xe là đang bận (`BR-09`) cho tới khi `RNT-04` được xác nhận hoàn tất.
- **Tệp bằng chứng nhận lại không hợp lệ (`NFR-07`)**: Thiếu tệp, tệp rỗng, giả mạo phần mở rộng, định dạng ngoài `PDF`/`JPG`/`PNG` hoặc dung lượng vượt `5 MB/tệp` phải bị từ chối trước khi thay đổi trạng thái hồ sơ/xe và phải giữ lại toàn bộ dữ liệu hợp lệ đã nhập.
- **Kilomet trả bằng kilomet giao (`ODO trả == ODO giao`)**: Hợp lệ (chênh lệch = `0 km`, ví dụ xe chưa lăn bánh hoặc giao tại bãi xong khách trả lại ngay); chỉ số âm hoặc `ODO trả < ODO giao` bị từ chối rõ ràng.
- **Xử lý khi đề nghị chuyển `MAINTENANCE` vướng lịch tương lai**: Việc không chuyển được sang `MAINTENANCE` do còn lịch tương lai không làm rollback mất kết quả ghi nhận trả xe hợp lệ của đơn thuê vừa kết thúc (tránh khiến xe tiếp tục bị kẹt giả ở `HANDED_OVER`), mà tách thành thông báo cảnh báo rõ ràng để điều phối xử lý lịch tương lai qua `TRN-01` hoặc `RNT-02`.
- **An toàn nội dung nhập (`NFR-12`)**: Các chuỗi người trả, tình trạng thân xe, nhiên liệu, phụ kiện, ghi chú bảo dưỡng và ghi chú bổ sung được loại bỏ khoảng trắng đầu/cuối, kiểm tra độ dài (`1–200` cho tên người trả, `<= 2000` cho mô tả/ghi chú) và làm sạch để không thực thi mã/kịch bản độc hại.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống CHỈ cho phép ghi nhận trả xe khi hồ sơ thuê xe đang ở trạng thái `HANDED_OVER` (và thuộc đơn dịch vụ không bị `CANCELLED`); mọi trạng thái khác (`UNASSIGNED`, `RESERVED`, `RETURNED`, `COMPLETED`, `CANCELLED`) phải bị từ chối.
- **FR-002**: Chỉ người dùng đã xác thực thuộc vai trò `DSP` mới được thực hiện ghi nhận trả xe, gửi đề nghị phụ phí (`SAL-08`), thêm ghi chú bổ sung giai đoạn trả hoặc yêu cầu chuyển xe sang bảo dưỡng (`MAINTENANCE`); `SAL` và `MGR` chỉ được xem đối chiếu giao-nhận và tải tệp bằng chứng ở chế độ chỉ đọc; mọi vai trò khác (`WHS`, `FIN`, `ADM`) và khách chưa đăng nhập không được truy cập hoặc thao tác (`NFR-01`).
- **FR-003**: Biểu mẫu ghi nhận trả xe PHẢI thu thập và kiểm tra hợp lệ đầy đủ thông tin theo `TPL-RNT-001`: thời điểm trả thực tế, tên/người đại diện trả xe (`1–200` ký tự), số kilomet trả (`ODO trả`), mô tả tình trạng thân xe khi trả, mô tả mức nhiên liệu khi trả, tình trạng danh sách phụ kiện khi trả và ít nhất một tệp ảnh hoặc biên bản nhận lại hợp lệ.
- **FR-004**: Hệ thống PHẢI cưỡng chế kiểm tra tính hợp lệ của chỉ số và mốc thời gian khi trả: `ODO trả` phải là số nguyên không âm và không nhỏ hơn `ODO giao` đã chốt ở `RNT-03`; `thời điểm trả thực tế` không được sớm hơn `thời điểm bàn giao thực tế` (`RNT-03`) và không được nằm ở tương lai (theo múi giờ `Asia/Ho_Chi_Minh`), hỗ trợ lưu tách biệt `thời điểm hệ thống ghi nhận trả`.
- **FR-005**: Toàn bộ tệp đính kèm giai đoạn nhận lại PHẢI tuân thủ `NFR-07`: chỉ chấp nhận `PDF`, `JPG`, `PNG`, dung lượng tối đa `5 MB/tệp`, kiểm tra chữ ký định dạng và dung lượng ở tầng xử lý nghiệp vụ trước khi lưu, đặt tên tệp an toàn không thực thi, tách biệt giai đoạn nhận lại khỏi phần bằng chứng bàn giao gốc, và kiểm soát quyền khi tải về.
- **FR-006**: Khi dữ liệu và bằng chứng hợp lệ, hệ thống PHẢI cập nhật nguyên tử (`NFR-05`): chuyển hồ sơ thuê `HANDED_OVER -> RETURNED`; lưu đầy đủ thông tin phần nhận lại vào hồ sơ thuê mà **không ghi đè** bất kỳ dữ liệu hay bằng chứng nào của phần bàn giao (`TPL-RNT-001`); giải phóng lịch sử dụng xe dùng chung của hồ sơ tại `thời điểm trả thực tế` (chuyển lịch kết thúc/giải phóng tại mốc thực tế); đồng bộ trạng thái vận hành đơn thuê (`RETURNED`) trong khi giữ nguyên trạng thái chung đơn ở `IN_PROGRESS` cho tới `RNT-05`; tăng phiên bản hồ sơ; và ghi nhận nhật ký kiểm toán (`BR-17`).
- **FR-007**: Hệ thống PHẢI tự động xác định và hiển thị trạng thái **quá hạn chưa trả** bất cứ khi nào hồ sơ đang `HANDED_OVER` và thời điểm hiện tại đã vượt qua `thời điểm kết thúc đặt giữ`, giữ nguyên khóa xe `BR-09` không cho điều phối hoặc bàn giao công việc kế tiếp, đồng thời liệt kê rõ các lịch tương lai bị ảnh hưởng để `DSP` xử lý theo `BR-09`.
- **FR-008**: Khi ghi nhận trả xe thành công với `thời điểm trả thực tế` muộn hơn `thời điểm kết thúc đặt giữ`, hệ thống PHẢI tính và lưu/hiển thị số thời gian trả muộn (giờ/phút vượt), tuyệt đối **không tự động tính tiền phạt hay tự thay đổi giá trị đơn thuê** (`BR-13`, `FAQ-RNT-001`), và cho phép `DSP` chuyển tiếp/tạo nhanh đề nghị phụ phí theo quy trình `SAL-08` gắn với đơn dịch vụ liên kết.
- **FR-009**: Khi nhân viên `DSP` chọn đánh dấu xe trả cần kiểm tra/sửa chữa để đặt `MAINTENANCE`, hệ thống PHẢI kiểm tra lịch tương lai của xe theo `TRN-01` sau khi đã giải phóng kỳ thuê vừa trả: nếu không còn lịch đặt giữ/phân công hiệu lực trong tương lai thì chuyển trạng thái xe sang `MAINTENANCE` kèm audit; nếu còn lịch tương lai thì vẫn hoàn tất việc ghi nhận trả (`RETURNED`) và trả về cảnh báo kèm danh sách lịch tương lai cần điều phối xử lý trước khi đặt `MAINTENANCE`.
- **FR-010**: Hệ thống PHẢI hỗ trợ gửi lại thao tác an toàn với khóa chống lặp khi ghi nhận trả xe (`NFR-05`) để không sinh trùng biên bản hay bằng chứng nhận lại, xử lý xung đột phiên bản nếu có thao tác song song, bảo toàn tính bất biến (không sửa/xóa) của dữ liệu & bằng chứng trả xe sau khi xác nhận, và cho phép `DSP` thêm ghi chú bổ sung nối tiếp cho phần nhận lại kèm tác giả và thời gian.
- **FR-011**: Mọi dữ liệu chi tiết về đối chiếu giao-nhận xe (chênh lệch ODO, tình trạng thân xe, nhiên liệu, phụ kiện, cảnh báo quá hạn, thời lượng trả muộn, tệp bằng chứng, ghi chú bảo dưỡng và ghi chú bổ sung) PHẢI được cô lập hoàn toàn khỏi cổng tra cứu công khai `PUB-04` (`BR-18`); trang công khai chỉ được phép hiển thị mốc công khai `"Đã trả xe thuê"` kèm thời điểm trả thực tế.

### Key Entities *(include if feature involves data)*

- **Hồ sơ thuê xe (Rental Record)**: Mở rộng thêm nhóm thông tin phần nhận lại xe (`RETURNED`): thời điểm trả thực tế, thời điểm hệ thống ghi nhận trả, người nhận lại (`DSP`), người trả xe, điện thoại người trả nếu có, `ODO trả`, tình trạng thân xe lúc trả, nhiên liệu lúc trả, phụ kiện lúc trả, cờ cần bảo dưỡng sau trả, số phút trả muộn, khóa chống lặp trả xe, cùng thông tin đối chiếu chênh lệch với lúc giao (quãng đường đã chạy và trạng thái quá hạn tính theo thời điểm hiện tại khi đang `HANDED_OVER`).
- **Tệp bằng chứng thuê xe (Rental Evidence)**: Tái sử dụng cấu trúc chứng từ `NFR-07` với phân loại giai đoạn nhận lại (`RETURN`), liên kết hồ sơ thuê, bảo đảm tách biệt và không ghi đè các bằng chứng giai đoạn bàn giao (`HANDOVER`).
- **Ghi chú bổ sung biên bản (Rental Protocol Note)**: Mở rộng tái sử dụng cấu trúc ghi chú nối tiếp cho giai đoạn `RETURN`, lưu nội dung, tác giả (`DSP`) và thời điểm tạo.
- **Lịch sử dụng nguồn lực dùng chung (Shared Resource Booking)**: Khi hồ sơ chuyển `RETURNED`, lịch giữ thuê chuyển sang trạng thái đã hoàn thành/giải phóng (`COMPLETED`) với mốc kết thúc được cập nhật đúng về `thời điểm trả thực tế`.
- **Phương tiện (Truck)**: Có thể chuyển trạng thái từ `ACTIVE` sang `MAINTENANCE` sau khi trả xe nếu thỏa điều kiện kiểm tra không còn lịch tương lai theo `TRN-01`.
- **Đề nghị phụ phí đơn dịch vụ (Service Order Surcharge - `SAL-08`)**: Liên kết trực tiếp tới đơn dịch vụ thuê xe khi `DSP` cần đề xuất thu thêm phí trả muộn hoặc hư hỏng/thiếu phụ kiện để `MGR` xét duyệt.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% lượt trả xe hợp lệ (đủ trường `TPL-RNT-001`, bằng chứng `NFR-07 <= 5 MB`, `ODO trả >= ODO giao`, `thời điểm trả >= bàn giao` và không ở tương lai) chuyển hồ sơ sang `RETURNED`, giải phóng lịch xe tại thời điểm trả thực tế và giữ nguyên vẹn 100% dữ liệu/bằng chứng phần bàn giao gốc.
- **SC-002**: 100% dữ liệu nhập sai quy tắc (`ODO trả < ODO giao`, thời điểm trả trước bàn giao hoặc ở tương lai, thiếu tệp hoặc sai `NFR-07`) bị từ chối với thông báo rõ trường lỗi và giữ nguyên toàn bộ giá trị hợp lệ đã nhập.
- **SC-003**: 100% hồ sơ đang `HANDED_OVER` đã qua giờ kết thúc đặt giữ đều bật cờ quá hạn, chặn tuyệt đối giao việc mới (`BR-09`) và mọi lượt trả xe muộn đều hiển thị đúng thời lượng vượt mà không phát sinh bất kỳ khoản phạt tự động nào (`0` trường hợp tự sửa tổng phải thu đơn).
- **SC-004**: 100% yêu cầu đặt xe `MAINTENANCE` sau khi trả chỉ cập nhật trạng thái xe khi không còn lịch tương lai (`TRN-01`); nếu còn lịch tương lai, 100% trường hợp vẫn hoàn tất giải phóng hồ sơ về `RETURNED` kèm danh sách lịch tương lai xung đột cần xử lý.
- **SC-005**: Trong kịch bản gửi lặp hoặc thao tác đồng thời, `0%` trường hợp nhân đôi biên bản/bằng chứng trả xe; `100%` biên bản trả đã chốt bất biến và `0%` chi tiết đối chiếu nội bộ bị lộ trên kênh tra cứu công khai `PUB-04`.

## Assumptions

- Module `RNT-03` (bàn giao xe với thời điểm bàn giao thực tế và số kilomet lúc giao), `TRN-01` (quản lý trạng thái xe `ACTIVE`/`MAINTENANCE` & kiểm tra lịch tương lai), `SAL-08` (tạo và phê duyệt phụ phí đơn dịch vụ) và `PUB-04` đã hoàn thiện trong hệ thống và được tích hợp trực tiếp.
- Quyết định đóng hồ sơ cuối cùng (`RETURNED -> COMPLETED` sau khi kiểm tra không còn phụ phí `PENDING`) thuộc phạm vi module kế tiếp **`RNT-05` — Hoàn tất hồ sơ thuê**, do đó `RNT-04` giữ trạng thái chung đơn hàng ở `IN_PROGRESS` sau khi chuyển hồ sơ thuê sang `RETURNED`.
- Nếu `DSP` không tìm thấy xe hoặc có lý do kỹ thuật/xung đột lịch tương lai khiến không thể chuyển xe sang `MAINTENANCE` ngay lúc trả xe, điều phối viên sẽ sử dụng màn hình đổi/bỏ giữ `RNT-02` hoặc điều chỉnh chuyến `TRN-05` trước khi đặt `MAINTENANCE` theo đúng quy trình `TRN-01`.

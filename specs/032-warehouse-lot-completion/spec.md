# Feature Specification: Kết thúc dịch vụ kho (WHS-06)

**Feature Branch**: `032-warehouse-lot-completion`  
**Created**: 2026-11-29  
**Status**: Draft  
**Input**: User description: "tạo module cho WHS-06"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - WHS kiểm tra điều kiện và chủ động xác nhận kết thúc lô kho về tồn 0 (Priority: P1)

Nhân viên kho (`WHS`) mở hồ sơ lô hàng đang lưu kho (`IN_STORAGE`) đã xuất giao hết hàng (mọi dòng hàng có tồn hiện tại bằng `0`), rà soát bảng kiểm tra sẵn sàng đóng dịch vụ, đánh dấu xác nhận **không còn đợt nhận hàng tiếp theo** (cùng ghi chú đóng lô tùy chọn) và hoàn tất kết thúc dịch vụ kho để chuyển đồng bộ cả lô và đơn kho liên kết sang trạng thái hoàn tất (`COMPLETED`).

**Why this priority**: Hiện thực hóa ranh giới giữa "tồn tạm thời bằng 0" (vẫn có thể nhập thêm đợt mới) và "chính thức kết thúc dịch vụ kho" (`WHS-06`), bảo đảm trạng thái hoàn tất vận hành phản ánh đúng cam kết kết thúc tiếp nhận và giao nhận, không phụ thuộc tiến độ thu tiền (`BR-06`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách chuẩn bị một lô `IN_STORAGE` gắn đơn `IN_PROGRESS` (chưa thu đủ tiền / `UNPAID`) đã nhập và xuất sạch tồn về `0` trên mọi dòng, mở màn hình kiểm tra điều kiện đóng, thử gửi khi chưa xác nhận "không còn đợt nhận hàng tiếp theo" (bị từ chối), sau đó xác nhận đầy đủ để thấy cả lô và đơn chuyển sang `COMPLETED` kèm thời điểm chốt và người chốt.

**Acceptance Scenarios**:

1. **Given** một lô đang ở trạng thái `IN_STORAGE` thuộc đơn kho `IN_PROGRESS` có mọi dòng hàng đều có tồn bằng `0`, không còn chứng từ nháp, không còn điều chỉnh chờ duyệt và không còn phụ phí chờ duyệt, **When** `WHS` tích xác nhận không còn đợt nhận hàng tiếp theo và thực hiện đóng dịch vụ kho, **Then** hệ thống chuyển đồng thời trạng thái lô từ `IN_STORAGE` sang `COMPLETED` và trạng thái đơn từ `IN_PROGRESS` sang `COMPLETED`, lưu thời điểm hoàn tất và người chốt, đồng thời ghi nhật ký kiểm toán (`BR-17`).
2. **Given** đơn kho liên kết đang có trạng thái thanh toán chưa thu đủ (`UNPAID` hoặc `PARTIALLY_PAID`), nhưng mọi điều kiện vận hành của lô đã đạt, **When** `WHS` thực hiện kết thúc dịch vụ kho, **Then** hệ thống vẫn cho phép chuyển hoàn tất `COMPLETED` bình thường (`BR-06`: phân biệt hoàn thành vận hành và thanh toán), giữ nguyên khoản phải thu để bộ phận Tài chính theo dõi.
3. **Given** mọi dòng hàng đã về tồn `0`, nhưng `WHS` chưa đánh dấu xác nhận không còn đợt nhận hàng tiếp theo, **When** `WHS` gửi yêu cầu kết thúc dịch vụ kho, **Then** hệ thống từ chối đóng dịch vụ và yêu cầu xác nhận rõ cam kết không còn đợt nhập tiếp theo.
4. **Given** người dùng nhấn xác nhận đóng dịch vụ kho lặp lại cùng thao tác hoặc hai phiên `WHS` thực hiện đóng đồng thời cùng một lô, **When** hệ thống xử lý các yêu cầu đó, **Then** chỉ đúng một lần chuyển trạng thái `COMPLETED` và ghi một bản ghi kiểm toán hợp lệ; lần gửi lặp trả về kết quả đã đóng nhất quán hoặc báo xung đột phiên bản an toàn (`NFR-05`).

---

### User Story 2 - Chặn kết thúc và hiển thị chi tiết các việc tồn đọng cần xử lý trước (Priority: P2)

Khi một lô kho chưa đủ điều kiện đóng — còn dòng hàng tồn lớn hơn `0`, lô chưa từng nhập kho (`WAITING_RECEIPT`) hoặc đã đóng/hủy, hoặc vẫn còn phiếu nhập/xuất nháp (`DRAFT`), chứng từ điều chỉnh chờ duyệt (`PENDING`) hoặc phụ phí chờ duyệt (`PENDING`) — hệ thống PHẢI chặn kết thúc dịch vụ và hiển thị danh sách cụ thể từng nhóm việc còn tồn đọng kèm liên kết xử lý.

**Why this priority**: Ngăn ngừa đóng nhầm dịch vụ khi hàng vẫn còn trong kho hoặc còn chứng từ dở dang ảnh hưởng tới tồn kho, đối chiếu hay khoản phải thu (`NEG-15`, `BR-11`, `BR-12`, `BR-13`).

**Independent Test**: Có thể kiểm thử độc lập bằng cách lần lượt tạo từng điều kiện chặn trên một lô (`stock > 0`, phiếu nhập `DRAFT`, phiếu xuất `DRAFT`, điều chỉnh `PENDING`, phụ phí `PENDING`, lô `WAITING_RECEIPT`) và xác nhận bảng kiểm tra hiển thị chính xác từng việc tồn đọng, chặn đóng lô (`IN_STORAGE` / `IN_PROGRESS` giữ nguyên) và liệt kê mã chứng từ/phụ phí đang chờ.

**Acceptance Scenarios**:

1. **Given** lô đang `IN_STORAGE` có ít nhất một dòng hàng có tồn lớn hơn `0`, **When** `WHS` kiểm tra hoặc thử đóng lô, **Then** hệ thống từ chối kết thúc và chỉ rõ số lượng/danh sách dòng hàng còn tồn cần xuất hết hoặc điều chỉnh.
2. **Given** lô có mọi dòng tồn bằng `0`, nhưng còn ít nhất một phiếu nhập nháp (`DRAFT`) hoặc phiếu xuất nháp (`DRAFT`), **When** `WHS` kiểm tra hoặc thử đóng lô, **Then** hệ thống chặn kết thúc dịch vụ và hiển thị mã từng phiếu nháp đang mở để nhân viên kho xác nhận hoặc hủy trước (`NEG-15`).
3. **Given** lô có mọi dòng tồn bằng `0`, nhưng còn chứng từ điều chỉnh chờ quản lý phê duyệt (`PENDING`) hoặc đề nghị phụ phí chờ quản lý phê duyệt (`PENDING`), **When** `WHS` kiểm tra hoặc thử đóng lô, **Then** hệ thống chặn kết thúc dịch vụ và hiển thị rõ từng mã điều chỉnh/đề nghị phụ phí đang chờ phê duyệt (`NEG-15`).
4. **Given** lô đang ở trạng thái chờ nhận hàng lần đầu (`WAITING_RECEIPT`, tồn bằng `0` vì chưa phát sinh nhập) hoặc đã `CANCELLED`, **When** `WHS` thử đóng dịch vụ qua `WHS-06`, **Then** hệ thống từ chối vì lô chưa phát sinh lưu kho thực tế (`WAITING_RECEIPT` không kết thúc thành `COMPLETED` mà thuộc phạm vi hủy đơn trước thực hiện `BR-15`).

---

### User Story 3 - Khóa bất biến sau hoàn tất, bảo toàn tra cứu lịch sử và phân quyền chặt chẽ (Priority: P3)

Sau khi lô kho và đơn dịch vụ đã chuyển `COMPLETED`, mọi thao tác sửa đổi nghiệp vụ tiếp theo (nhập thêm hàng, xuất hàng, thêm/sửa dòng hàng, lập hoặc duyệt điều chỉnh, hay đề nghị phụ phí mới) đều bị khóa hoàn toàn; trong khi toàn bộ lịch sử chứng từ, đối chiếu tồn và nhật ký kiểm toán vẫn tra cứu đọc được theo đúng phân quyền vai trò (`NFR-01`) và cô lập dữ liệu công khai (`BR-18`).

**Why this priority**: Bảo vệ tính toàn vẹn sau chốt dịch vụ (nhu cầu lưu kho mới phải mở đơn dịch vụ mới), đồng thời kiểm chứng sự liên thông khóa chặt qua tất cả các phân hệ liên quan (`WHS-01`, `WHS-02`, `WHS-03`, `WHS-04`, `WHS-05`, `SAL-08`) và tuân thủ ranh giới quyền `PUB-04`.

**Independent Test**: Có thể kiểm thử độc lập trên một lô vừa được `WHS` đóng `COMPLETED`: thử lần lượt lập phiếu nhập mới, phiếu xuất mới, sửa dòng, lập điều chỉnh mới và lập phụ phí mới (tất cả đều bị từ chối); đăng nhập các vai trò `WHS`, `MGR`, `SAL`, `DSP` để xác nhận vẫn đọc được đầy đủ hồ sơ & lịch sử; xác nhận chỉ `WHS` được phép đóng (các vai trò `MGR`/`SAL`/`DSP` bị từ chối thao tác đóng, `FIN`/`ADM`/ẩn danh bị chặn); và kiểm tra `PUB-04` chỉ hiển thị trạng thái công khai `Hoàn tất` mà không lộ chi tiết nội bộ.

**Acceptance Scenarios**:

1. **Given** một lô kho và đơn kho liên kết đã chuyển sang trạng thái `COMPLETED`, **When** nhân viên kho hoặc kinh doanh thử lập phiếu nhập mới, phiếu xuất mới, sửa thông tin lô/dòng, lập/duyệt điều chỉnh hay tạo đề nghị phụ phí mới trên lô/đơn này, **Then** mọi thao tác ghi đó đều bị từ chối rõ ràng và yêu cầu tạo đơn dịch vụ mới nếu có nhu cầu phát sinh mới.
2. **Given** một lô đã `COMPLETED`, **When** `WHS`, `MGR`, `SAL` hoặc `DSP` mở trang chi tiết lô, đối chiếu tồn (`WHS-04`) hoặc danh sách điều chỉnh, **Then** toàn bộ chứng từ nhập, xuất, điều chỉnh, thời điểm chốt, người chốt và nhật ký kiểm toán (`BR-17`) đều hiển thị đầy đủ ở chế độ chỉ đọc.
3. **Given** người dùng có vai trò `MGR` (không kiêm `WHS`), `SAL`, `DSP`, `FIN`, `ADM` hoặc khách chưa đăng nhập, **When** thử gọi thao tác đóng dịch vụ kho, **Then** hệ thống từ chối quyền thực thi (`NFR-01`); `FIN`, `ADM` và khách chưa đăng nhập không truy cập được màn hình nghiệp vụ đóng lô kho.
4. **Given** khách hàng tra cứu tiến độ đơn kho đã `COMPLETED` qua kênh công khai (`PUB-04`) bằng mã hồ sơ và token hợp lệ, **When** hệ thống trả kết quả tra cứu, **Then** khách thấy trạng thái hoàn tất và mốc thời gian công khai phù hợp, tuyệt đối không bị rò rỉ ghi chú đóng lô nội bộ, tên nhân viên chốt, số dư tài chính hay mã chứng từ `GRN-`/`GIN-`/`ADJ-` (`BR-18`).

---

### Edge Cases

- **Tồn bằng `0` do mới xuất hết đợt hiện tại nhưng vẫn còn đợt nhập bổ sung dự kiến**: Hệ thống không bao giờ tự chuyển `COMPLETED` khi tồn vừa giảm về `0`; lô vẫn ở trạng thái `IN_STORAGE` và đơn vẫn `IN_PROGRESS` cho tới khi `WHS` chủ động đánh dấu không còn đợt nhận hàng tiếp theo và xác nhận đóng (`WHS-03` + `WHS-06`).
- **Tồn về `0` sau khi `MGR` phê duyệt điều chỉnh giảm nhập (`WHS-05`)**: Nếu sau một điều chỉnh giảm nhập được duyệt khiến toàn bộ các dòng của lô có tồn bằng `0` và không còn đề nghị `PENDING` nào khác, lô đủ điều kiện đóng tại `WHS-06` nhưng vẫn phải qua bước `WHS` chủ động xác nhận đóng.
- **Đề nghị điều chỉnh hoặc phụ phí vừa phát sinh ngay trước khi `WHS` bấm nút đóng**: Nhờ kiểm tra nguyên tử cùng cơ chế khóa nghiệp vụ kho (`NFR-05`), nếu có chứng từ nháp, điều chỉnh `PENDING` hoặc phụ phí `PENDING` vừa được tạo ngay trước thời điểm chốt, thao tác đóng phải phát hiện ngay và từ chối đóng với thông báo danh sách việc tồn đọng mới nhất.
- **Phụ phí đã được xử lý xong (`APPROVED` hoặc `REJECTED`)**: Chỉ phụ phí ở trạng thái chờ duyệt (`PENDING`) mới chặn đóng dịch vụ; phụ phí đã được `MGR` chấp nhận (`APPROVED`) hoặc từ chối (`REJECTED`) không cản trở `WHS-06`.
- **Gửi lặp thao tác đóng (`double submit` / `idempotency`)**: Nếu lô đã `COMPLETED` bởi chính thao tác trước với cùng khóa chống lặp, hệ thống trả về thông báo trạng thái đã hoàn tất nhất quán mà không ghi thêm nhật ký `LOT_COMPLETED` trùng lặp. Nếu đã `COMPLETED` từ phiên khác (không trùng khóa chống lặp), hệ thống thông báo lô đã được đóng hoàn tất trước đó.
- **Dữ liệu ghi chú kết thúc chứa ký tự nguy hiểm hoặc quá dài (`NFR-12`)**: Ghi chú đóng lô quá `1.000` ký tự hoặc chứa thẻ `<script>`/HTML nguy hiểm phải bị từ chối rõ ràng và giữ nguyên phần nhập của người dùng khi hiển thị lại biểu mẫu.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp cho nhân viên kho (`WHS`) màn hình và chức năng kiểm tra sẵn sàng đóng dịch vụ (`readiness checklist`) cho từng lô kho, hiển thị rõ trạng thái lô, trạng thái đơn kho liên kết và trạng thái từng điều kiện bắt buộc trước khi đóng.
- **FR-002**: Hệ thống CHỈ cho phép kết thúc dịch vụ kho (`WHS-06`) khi thỏa mãn đồng thời mọi điều kiện sau:
  - Lô hàng đang ở trạng thái `IN_STORAGE` (và đơn kho liên kết nếu có đang ở trạng thái `IN_PROGRESS`);
  - Tất cả các dòng hàng thuộc lô đều có tồn hiện tại bằng `0`;
  - Không còn bất kỳ phiếu nhập nháp (`DRAFT`) nào thuộc lô;
  - Không còn bất kỳ phiếu xuất nháp (`DRAFT`) nào thuộc lô;
  - Không còn bất kỳ chứng từ điều chỉnh (`PENDING`) nào thuộc lô (`WHS-05`);
  - Không còn bất kỳ đề nghị phụ phí chờ duyệt (`PENDING`) nào thuộc đơn kho liên kết (`SAL-08`);
  - Nhân viên kho (`WHS`) đã chủ động tích chọn xác nhận **không còn đợt nhận hàng tiếp theo**.
- **FR-003**: Khi bất kỳ điều kiện nào tại FR-002 chưa thỏa mãn, hệ thống PHẢI từ chối đóng dịch vụ và hiển thị chi tiết từng hạng mục còn tồn đọng (danh sách dòng còn tồn `> 0`, mã phiếu nhập/xuất `DRAFT`, mã điều chỉnh `PENDING`, mã/nội dung phụ phí `PENDING`) để người dùng xử lý đúng nguồn trước khi quay lại đóng.
- **FR-004**: Điều kiện đóng dịch vụ kho KHÔNG phụ thuộc vào trạng thái thanh toán của đơn (`UNPAID`, `PARTIALLY_PAID` hay `PAID`); đơn vẫn được đóng `COMPLETED` khi thỏa mãn toàn bộ điều kiện vận hành tại FR-002 (`BR-06`).
- **FR-005**: Khi đóng dịch vụ thành công, hệ thống PHẢI thực hiện cập nhật đồng thời và nguyên tử (`NFR-05`):
  - Chuyển trạng thái lô kho từ `IN_STORAGE` sang `COMPLETED`, lưu thời điểm hoàn tất, người chốt (`WHS`) và ghi chú kết thúc tùy chọn (tối đa `1.000` ký tự, lọc/khử mã độc `NFR-12`);
  - Chuyển trạng thái đơn dịch vụ kho liên kết (nếu có) từ `IN_PROGRESS` sang `COMPLETED`, bảo toàn toàn bộ giá trị báo giá/phụ phí/thanh toán để Finance theo dõi công nợ;
  - Ghi nhận nhật ký kiểm toán hoàn tất trên hồ sơ lô và trên đơn dịch vụ liên kết (`BR-17`) bao gồm người thực hiện, vai trò, thời điểm (hiển thị theo `Asia/Ho_Chi_Minh`), trạng thái trước/sau và tóm tắt xác nhận kết thúc tiếp nhận.
- **FR-006**: Thao tác kết thúc dịch vụ PHẢI hỗ trợ kiểm soát đồng thời (khóa tài nguyên kho + kiểm tra phiên bản lô) và chống gửi lặp bằng khóa chống lặp (`NFR-05`), đảm bảo không sinh hai bản ghi hoàn tất hay hoàn tất khi vừa phát sinh việc tồn đọng đồng thời.
- **FR-007**: Sau khi lô và đơn đã đạt trạng thái `COMPLETED`, hệ thống PHẢI khóa bất biến toàn bộ thao tác phát sinh hoặc thay đổi nghiệp vụ tiếp theo (thêm/sửa dòng hàng, sửa thông tin lô, lập/xác nhận phiếu nhập, lập/xác nhận phiếu xuất, lập/duyệt điều chỉnh, hoặc đề nghị phụ phí mới) trên lô/đơn này; mọi nhu cầu mới phải thực hiện qua đơn dịch vụ mới.
- **FR-008**: Toàn bộ chứng từ nhập, xuất, điều chỉnh, thông tin đối chiếu (`WHS-04`), thông tin thời điểm chốt/người chốt và nhật ký kiểm toán của lô đã `COMPLETED` PHẢI tiếp tục được tra cứu, đọc và tải bằng chứng bình thường bởi các vai trò được cấp quyền (`WHS`, `MGR`, `SAL`, `DSP`).
- **FR-009**: Hệ thống PHẢI kiểm soát phân quyền nghiêm ngặt ở phía máy chủ (`NFR-01`): chỉ `WHS` được xem trang đóng lô và thực hiện đóng dịch vụ; `MGR` (không kiêm `WHS`), `SAL`, `DSP` được xem trạng thái và kết quả đã đóng trên hồ sơ lô/đối chiếu tồn nhưng bị từ chối thao tác đóng; `FIN`, `ADM` và người dùng chưa đăng nhập bị từ chối truy cập các chức năng đóng lô kho.
- **FR-010**: Kênh tra cứu công khai (`PUB-04`) đối với đơn kho đã `COMPLETED` chỉ phản ánh trạng thái công khai tương ứng và mốc thời gian công khai, tuyệt đối không làm rò rỉ ghi chú đóng lô nội bộ, tên nhân viên kho thực hiện chốt, số dư công nợ hay mã chứng từ nội bộ (`BR-18`).

### Key Entities

- **Hồ sơ kiểm tra sẵn sàng đóng lô**: Trạng thái đánh giá tức thời trước khi đóng một lô kho gồm tổng hợp điều kiện đạt/chưa đạt, danh sách dòng hàng còn tồn lớn hơn `0`, danh sách mã phiếu nhập nháp, danh sách mã phiếu xuất nháp, danh sách mã điều chỉnh chờ duyệt, danh sách phụ phí chờ duyệt và lý do chặn cụ thể nếu có.
- **Thông tin hoàn tất lô kho**: Dấu vết bất biến gắn vào lô kho gồm trạng thái `COMPLETED`, người chốt, thời điểm hoàn tất, xác nhận không còn đợt nhận hàng tiếp theo và ghi chú kết thúc tùy chọn.
- **Đơn dịch vụ kho liên kết 1-1**: Đơn hàng dịch vụ kho chuyển trạng thái đồng bộ từ `IN_PROGRESS` sang `COMPLETED` cùng thời điểm hoàn tất lô kho, giữ nguyên nghĩa vụ thanh toán độc lập (`BR-06`).
- **Nhật ký kiểm toán hoàn tất**: Bản ghi lịch sử bất biến trên cả hồ sơ lô và hồ sơ đơn lưu đầy đủ thay đổi trạng thái và người thực hiện theo `BR-17`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `100%` trường hợp kiểm soát điều kiện đóng lô (`NEG-15`: còn tồn `> 0`, còn phiếu nhập/xuất nháp, còn điều chỉnh `PENDING`, còn phụ phí `PENDING`, thiếu xác nhận không còn đợt nhận tiếp theo, hoặc lô `WAITING_RECEIPT`/`CANCELLED`) đều bị chặn chính xác và hiển thị rõ đầy đủ các việc còn tồn đọng.
- **SC-002**: `100%` lô kho đạt đủ điều kiện vận hành đều hoàn tất được (`IN_STORAGE -> COMPLETED` đồng bộ với đơn `IN_PROGRESS -> COMPLETED`) bất kể đơn chưa thu đủ tiền (`BR-06`), đồng thời thao tác gửi lặp hay cạnh tranh không làm thay đổi sai lệch dữ liệu hoặc ghi nhật ký trùng lặp (`NFR-05`).
- **SC-003**: `100%` thao tác nhập kho, xuất kho, điều chỉnh, sửa dòng hay tạo phụ phí mới thực hiện sau khi lô/đơn đã `COMPLETED` đều bị từ chối an toàn, trong khi `100%` chứng từ và lịch sử trước đó vẫn truy xuất đọc được đầy đủ.
- **SC-004**: `100%` ma trận phân quyền (`WHS` thực hiện đóng; `MGR`, `SAL`, `DSP` chỉ đọc lịch sử, không tự đóng; `FIN`, `ADM` và ẩn danh bị chặn) và ranh giới cô lập `PUB-04` (`BR-18`) đạt kiểm thử bảo mật.

## Assumptions

- Việc khóa không cho đề nghị phụ phí mới sau khi đơn đã `COMPLETED` đã được quy định chung trong mô-đun phụ phí (`SAL-08`); mô-đun `WHS-06` sẽ kiểm chứng tích hợp chặt điều kiện hai chiều (chặn đóng khi còn phụ phí `PENDING` và chặn phụ phí mới sau khi đóng `COMPLETED`).
- Với đơn kho còn ở trạng thái `WAITING_RECEIPT` (chưa từng xác nhận phiếu nhập nào, tồn bằng `0`), nghiệp vụ chấm dứt xử lý được thực hiện theo quy trình hủy đơn trước thực hiện (`SAL-09` / `BR-15`), không thực hiện kết thúc dịch vụ hoàn tất (`WHS-06`).
- Toàn bộ giao diện mới kế thừa bố cục chung của hệ thống hiện hành, tuân thủ múi giờ hiển thị `Asia/Ho_Chi_Minh`, kiểm tra XSS trên ghi chú kết thúc (`NFR-12`) và giữ nguyên nội dung người dùng đã nhập khi phát sinh lỗi xác thực.

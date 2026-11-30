# Feature Specification: Xem dashboard vận hành và tài chính cơ bản (ADM-05)

**Feature Branch**: `041-operations-finance-dashboard`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "tạo module cho ADM-05" (from `docs/07_Administration_and_Reporting.pdf`)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Dashboard tổng hợp vận hành & tài chính cho Quản lý (MGR) (Priority: P1)

Là quản lý (`MGR`), tôi muốn xem bảng tổng quan hiển thị đầy đủ các chỉ số tồn việc hiện tại (snapshot) và chỉ số phát sinh theo khoảng ngày lọc để nắm bắt nhanh tình trạng yêu cầu, đơn dịch vụ, chuyến hàng, thuê xe, đội xe, lô kho và công nợ phải thu.

**Why this priority**: Đây là màn hình điều hành trung tâm cho `MGR` theo `ADM-05` và `POL-ADM-002`, giúp phát hiện điểm nghẽn (yêu cầu chưa phân công, chuyến/thuê quá hạn, đơn quá hạn thanh toán).

**Independent Test**: Đăng nhập bằng `MGR`, mở Dashboard và gọi API chỉ số, kiểm tra số liệu snapshot khớp với dữ liệu thực tế trong từng phân hệ, kiểm tra thời gian cập nhật (`Asia/Ho_Chi_Minh`) và bộ lọc khoảng ngày phát sinh.

**Acceptance Scenarios**:

1. **Given** quản lý `MGR` mở màn hình Dashboard hoặc gọi API tổng quan, **When** xem khối chỉ số hiện tại (snapshot), **Then** hệ thống hiển thị đầy đủ: Yêu cầu `NEW` / chưa phân công; Đơn theo dịch vụ/trạng thái; Chuyến & đơn thuê đang thực hiện và quá hạn; Xe đang sử dụng / bảo dưỡng; Lô đang còn hàng; Tổng còn phải thu (VND) và số đơn quá hạn thanh toán; kèm dấu thời gian cập nhật (`Asia/Ho_Chi_Minh`) và không bị cắt ngầm theo ngày tạo đơn.
2. **Given** `MGR` chọn bộ lọc khoảng ngày (`from_date` → `to_date`) cho các chỉ số phát sinh, **When** hệ thống tính toán theo múi giờ `Asia/Ho_Chi_Minh` (bao gồm hết ngày `to_date` đến `23:59:59`), **Then** mỗi chỉ số dùng đúng mốc thời gian quy định: yêu cầu mới theo ngày tạo, đơn mới theo ngày xác nhận, đơn hoàn tất theo ngày hoàn tất, và số thu/đảo tiền theo thời điểm giao dịch; nếu hiển thị giá trị đơn đã hoàn tất thì ghi đúng nhãn "Tổng giá trị đơn đã hoàn tất" (không gọi là lợi nhuận hoặc doanh thu kế toán).
3. **Given** một đơn dịch vụ có nhiều dòng phí hoặc nhiều giao dịch thu tiền, **When** tính tổng số lượng đơn trên dashboard và đối chiếu với danh sách chi tiết, **Then** mỗi đơn chỉ được đếm đúng một lần (`DISTINCT`), số trên dashboard khớp 100% với danh sách chi tiết khi click mở cùng điều kiện lọc.

---

### User Story 2 - Phân quyền chỉ số & chi tiết theo vai trò (Role-Scoped Dashboard) (Priority: P1)

Là nhân viên nội bộ thuộc từng bộ phận (`SAL`, `DSP`, `WHS`, `FIN`, `ADM`), tôi muốn Dashboard và API tổng quan chỉ hiển thị đúng các chỉ số và danh sách chi tiết thuộc phạm vi quyền của vai trò mình, tuyệt đối không để lộ tổng số liệu tài chính hay dữ liệu vận hành/kho cho vai trò không được cấp quyền.

**Why this priority**: Tuân thủ nghiêm ngặt tiêu chí chấp nhận ADM-05 (*"dashboard vai trò khác chỉ có chỉ số và chi tiết trong phạm vi quyền, không lộ tổng tài chính qua API không được cấp"*) và `NFR-01`.

**Independent Test**: Đăng nhập lần lượt bằng `DSP`, `WHS`, `FIN`, `SAL`, `ADM`, gọi cả SSR `/dashboard` và API tổng quan, xác nhận `DSP`/`WHS`/`ADM` không nhận được tổng còn phải thu hay giá trị đơn hoàn tất trong cả HTML lẫn JSON API, và không mở được drill-down ngoài quyền.

**Acceptance Scenarios**:

1. **Given** tài khoản `DSP` mở Dashboard hoặc API tổng quan, **When** hệ thống trả dữ liệu, **Then** chỉ trả về chỉ số vận tải/thuê xe/đội xe (xe sẵn sàng/đang dùng/bảo dưỡng, chuyến/đơn thuê đang thực hiện & quá hạn), **không** trả về hoặc hiển thị tổng còn phải thu, số đơn quá hạn thanh toán, tổng giá trị đơn hay chi tiết tài chính/kho trái quyền.
2. **Given** tài khoản `WHS` mở Dashboard hoặc API tổng quan, **When** hệ thống trả dữ liệu, **Then** chỉ trả về chỉ số kho (lô đang còn hàng, chứng từ chờ xử lý), **không** cộng gộp tồn kho khác đơn vị tính (`BR-10`) và **không** lộ chỉ số tài chính hay doanh số.
3. **Given** tài khoản `FIN` mở Dashboard hoặc API tổng quan, **When** hệ thống trả dữ liệu, **Then** chỉ trả về chỉ số tài chính (tổng còn phải thu, số đơn quá hạn thanh toán, thu/đảo phát sinh trong kỳ), **không** trả về chỉ số điều phối xe/tài xế hay kho.
4. **Given** tài khoản chỉ mang vai trò `ADM`, **When** mở Dashboard hoặc API tổng quan, **Then** chỉ thấy thông tin tổng quan quản trị hệ thống, **không** lộ tổng tài chính hay chi tiết đơn hàng/kho/chuyến vận tải.

---

### User Story 3 - Mở danh sách chi tiết (Drill-down) khớp điều kiện lọc (Priority: P2)

Là người dùng được cấp quyền (`MGR`, `SAL`, `DSP`, `WHS`, `FIN`), tôi muốn nhấn vào một thẻ chỉ số trên Dashboard để mở danh sách chi tiết tương ứng đúng điều kiện lọc (hoặc điều hướng thẳng về màn hình danh sách phân hệ kèm bộ lọc) nhằm kiểm tra và xử lý từng hồ sơ cụ thể.

**Why this priority**: Giúp chuyển từ quan sát chỉ số sang hành động xử lý công việc nhanh chóng mà không cần tự nhập lại điều kiện lọc.

**Independent Test**: Trên Dashboard của `MGR`, nhấn vào chỉ số "Yêu cầu NEW / chưa phân công", "Lô đang còn hàng", "Đơn quá hạn thanh toán", xác nhận danh sách mở ra có số lượng bản ghi khớp với con số hiển thị trên thẻ chỉ số.

**Acceptance Scenarios**:

1. **Given** `MGR` đang xem thẻ chỉ số (ví dụ: `Đơn quá hạn thanh toán` hoặc `Lô đang còn hàng`), **When** nhấn vào liên kết chi tiết của chỉ số đó, **Then** hệ thống mở danh sách chi tiết với cùng điều kiện lọc, số lượng dòng khớp với chỉ số trên thẻ.
2. **Given** một vai trò không được cấp quyền xem phân hệ đó (ví dụ `DSP` thử gọi API drill-down chỉ số tài chính), **When** gửi yêu cầu trực tiếp, **Then** hệ thống từ chối với mã `403`.

---

### Edge Cases

- Khi không có dữ liệu trong khoảng ngày lọc hoặc hệ thống chưa phát sinh giao dịch, các chỉ số trả về `0` (không trả `null` hay lỗi chia cho 0).
- Tổng còn phải thu và các giá trị tiền luôn tính bằng số nguyên VND chính xác (`>= 0`), đơn `CANCELLED` có phải thu hiệu lực bằng `0` và bị loại khỏi danh sách cần thu (`BR-13`).
- Số lượng tồn kho của các dòng hàng khác đơn vị tính (`Thùng`, `Pallet`, `Kg`) tuyệt đối không cộng dồn với nhau (`BR-10`); chỉ số kho đếm theo số lô còn hàng (`DISTINCT warehouse_lots` có tổng tồn > 0).
- Khoảng ngày lọc có `from_date > to_date` phải bị từ chối với thông báo lỗi rõ ràng (`400`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Hệ thống PHẢI cung cấp trang Dashboard (`/dashboard`) và API tổng quan (`/api/v1/dashboard/summary`) tổng hợp các chỉ số vận hành và tài chính cơ bản theo `POL-ADM-002`.
- **FR-002**: Các chỉ số snapshot tại thời điểm xem PHẢI bao gồm (theo quyền vai trò):
  - Yêu cầu `NEW` và yêu cầu chưa phân công phụ trách (`assigned_user_id IS NULL`);
  - Số lượng đơn dịch vụ theo loại dịch vụ (`FREIGHT`, `RENTAL`, `WAREHOUSE`) và trạng thái (`CONFIRMED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`);
  - Chuyến vận tải đang thực hiện (`ASSIGNED`, `PICKED_UP`, `IN_TRANSIT`, `DELIVERED`) và quá hạn;
  - Đơn thuê xe đang thực hiện (`RESERVED`, `HANDED_OVER`, `RETURNED`) và quá hạn;
  - Xe đang sử dụng (đang giữ/đang thực hiện booking) và xe đang bảo dưỡng (`MAINTENANCE`);
  - Số lô kho đang còn hàng (có ít nhất một dòng tồn > 0, không cộng dồn tồn khác đơn vị tính);
  - Tổng còn phải thu (VND, loại trừ đơn `CANCELLED`) và số đơn quá hạn thanh toán.
- **FR-003**: Snapshot hiện tại KHÔNG được giới hạn ngầm theo ngày tạo đơn và PHẢI ghi nhận dấu thời gian cập nhật theo `Asia/Ho_Chi_Minh`.
- **FR-004**: Bộ lọc khoảng ngày (`from_date`, `to_date` theo `Asia/Ho_Chi_Minh`, tính hết `23:59:59` của `to_date`) PHẢI áp dụng cho các chỉ số phát sinh theo đúng mốc thời gian: yêu cầu mới (`created_at`), đơn mới (`created_at`/xác nhận), đơn hoàn tất (`updated_at` khi `COMPLETED`), tổng giá trị đơn đã hoàn tất (ghi đúng nhãn, không gọi là doanh thu/lợi nhuận kế toán), và tổng tiền đã thu ròng (`PaymentTransaction` `POSTED`).
- **FR-005**: Mọi phép đếm đơn/lô/chuyến/yêu cầu PHẢI đếm duy nhất (`DISTINCT`), không đếm trùng khi đơn có nhiều dòng phí hoặc nhiều giao dịch thanh toán.
- **FR-006**: Hệ thống PHẢI thực thi phân quyền dữ liệu nghiêm ngặt ở cả backend API và UI theo vai trò hiệu lực (`MGR` xem toàn bộ; `SAL`, `DSP`, `WHS`, `FIN`, `ADM` chỉ nhận đúng nhóm chỉ số thuộc quyền mình; các nhóm ngoài quyền trả `null`/ẩn hoàn toàn ở backend để không rò rỉ tổng tài chính qua API).
- **FR-007**: Mỗi chỉ số được phép xem PHẢI hỗ trợ mở danh sách chi tiết (`drill-down`) cùng điều kiện lọc, đảm bảo số đếm khớp với danh sách.

### Key Entities *(include if feature involves data)*

- **Tổng hợp Dashboard (`DashboardSummaryPayload`)**: Cấu trúc dữ liệu phân tách theo từng miền (`requests`, `orders`, `transport`, `rentals`, `fleet`, `warehouse`, `finance`, `admin`), kèm `snapshot_at_vn`, `period_from`, `period_to`, trong đó các miền ngoài quyền của người gọi là `None` (không trả dữ liệu).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `MGR` xem được toàn bộ 7 nhóm chỉ số vận hành & tài chính cơ bản trên Dashboard và API trong dưới 2 giây (`NFR-04`).
- **SC-002**: 100% chỉ số đếm trên Dashboard khớp với số lượng bản ghi của danh sách chi tiết khi mở drill-down cùng điều kiện, không đếm trùng đơn.
- **SC-003**: 100% kiểm thử phân quyền trên `/api/v1/dashboard/summary` chứng minh `DSP`, `WHS`, `ADM` không nhận được tổng còn phải thu, số đơn quá hạn thanh toán hoặc giá trị đơn hoàn tất.
- **SC-004**: 100% lọc khoảng ngày phát sinh theo `Asia/Ho_Chi_Minh` tính đúng đến `23:59:59` của ngày kết thúc và trả lỗi `400` khi `from_date > to_date`.

## Assumptions

- Số liệu trên `src/web/dashboard.py` hiện có (chỉ mới có thống kê xe/tài xế/booking) sẽ được nâng cấp theo `ADM-05` để phục vụ đúng từng vai trò mà vẫn giữ tương thích với các test hiện có đang kiểm tra `/dashboard` của `DSP` và `SAL`.
- Một tài khoản kiêm nhiệm nhiều vai trò (`UserSession.roles`) sẽ nhận tổng hợp các miền chỉ số tương ứng với tất cả các vai trò mình giữ.

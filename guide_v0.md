# GUIDELINE V0 – ROAD V2.0

**Lab Day 20 | Nhóm 188 | Phiên bản: v0**

**1. Phạm vi và lý do chọn lớp**

Bộ dữ liệu hiện có 10 clip, mỗi clip gồm 20 frame liên tiếp, tổng cộng 200 frame. Dữ liệu bao gồm giao lộ, đường đô thị, hẻm không vạch, đường bị phương tiện che khuất, cao tốc trời mưa và giao thông ban đêm.

Nhóm chọn 4 lớp chính:

| Lớp | Kiểu hình đề xuất | Thuộc tính dự kiến |
|---|---|---|
| lane | Polyline | Loại vạch, màu vạch, occluded |
| drivable | Polygon | Loại vùng đường, occluded |
| traffic_light | Rectangle | Trạng thái đèn, occluded |
| traffic_sign | Rectangle | Nhóm biển báo, occluded |
| crosswalk | Polygon | Loại vạch cho người đi bộ |

Ưu tiên lane và drivable để xử lý các cảnh hẻm, vạch mờ và che khuất; traffic_light và traffic_sign để nhận diện phần tử điều khiển giao thông.

Tên, giá trị và tính bắt buộc của thuộc tính phải đối chiếu Guideline Road v2.0 chính thức trước khi tạo label CVAT.

**2. Quy tắc gán nhãn video**

1. Giữ ID: Một phần tử đường giữ cùng Track ID trong suốt thời gian xác định được đó là cùng một đối tượng.
2. Che khuất: Khi xe máy hoặc phương tiện khác che một phần đối tượng, đánh dấu occluded theo quy định; không suy diễn hình dạng khi không đủ căn cứ.
3. Kết thúc track: Đánh dấu outside khi đối tượng ra khỏi khung hình hoặc không còn quan sát được theo quy tắc vòng đời track.
4. Mở track mới: Chỉ tạo ID mới khi xuất hiện đối tượng khác hoặc không thể xác định đối tượng xuất hiện lại có phải đối tượng cũ hay không.
5. Thuộc tính theo thời gian: Chỉ thay đổi thuộc tính khi trạng thái thực tế thay đổi, ví dụ đèn xanh chuyển sang đỏ; không đổi thuộc tính do lóa sáng hoặc sai sót giữa các frame.

**3. Vùng không gán**

Không gán chữ giờ, tốc độ, GPS, logo in trên video, nắp capo, bảng điều khiển xe, cần gạt nước và vết bẩn trên kính. Không gán phương tiện hoặc người đi bộ vì nằm ngoài phạm vi 4 lớp đã chọn.

**4. Các ca còn chưa rõ**

- c05: Ranh giới drivable trên cầu nhỏ và hẻm không vạch.
- c08: Vạch đường bị xe buýt và xe máy che khuất.
- c09: Vạch đường mờ do mưa và cần gạt nước.
- c10: Đèn tín hiệu bị lóa sáng vào ban đêm.
- c02: Phân biệt vạch làn đường với vạch dành cho người đi bộ.

Các trường hợp chưa rõ được ghi vào edge-case log, thảo luận và gửi form nếu cần thay đổi guideline.

**5. Quyền riêng tư và nguồn dữ liệu**

Làm mờ biển số và khuôn mặt nhận diện được trong ảnh minh chứng. Chỉ sử dụng dữ liệu đã xác minh quyền sử dụng và đáp ứng quy định nguồn của Lab 20.

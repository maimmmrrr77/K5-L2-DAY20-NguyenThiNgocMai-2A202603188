# CHANGELOG – Nhóm 188

## v0 → v1

Trạng thái: DRAFT – Chờ phê duyệt.

### Cơ sở thay đổi

Kết quả IAA v0 trên hai overlap clip c08 và c10, với ba annotator.

| Class | F1 v0 |
|---|---:|
| lane | 0.5182 |
| drivable | 0.5990 |
| traffic_light | 0.3563 |
| traffic_sign | 0.7320 |
| crosswalk | 0.0000 |

### Các thay đổi đề xuất

| ID | Nội dung thay đổi | Lý do |
|---|---|---|
| CH01 | Làm rõ phạm vi và điểm đầu/cuối của lane | EC03: Độ lệch 12.032 px tại c08 frame 0 |
| CH02 | Thống nhất phân chia direct và alternative | EC01: Drivable không ghép được giữa Mai và Mạnh |
| CH03 | Thống nhất điều kiện gán crosswalk | EC02: Không có nhãn crosswalk ghép thành công |
| CH04 | Làm rõ phạm vi box và trạng thái đèn | EC04: Bất đồng unknown và green |
| CH05 | Chuẩn hóa quy tắc phân loại biển báo | EC05: Bất đồng other và information |
| CH06 | Cập nhật danh sách thuộc tính theo XML thực tế | Guideline v0 chưa liệt kê đầy đủ thuộc tính |
| CH07 | Sửa mô tả phạm vi từ 4 lớp thành 5 lớp | Không nhất quán trong guideline v0 |
| CH08 | Bổ sung kiểm tra tracking và nội suy | IAA v0 ghi nhận 6 nghi vấn ID switch và 1 nghi vấn flicker |

### Các yếu tố giữ nguyên

- Hai overlap clip: c08 và c10.
- Năm lớp nhãn.
- Dữ liệu đánh giá.
- Công cụ tính IAA.
- IoU threshold = 0.5.
- Lane buffer radius = 5 px.

### Kết quả Round 2

- Đã xuất sáu bản ứng viên từ sáu XML v0 tương ứng. Kiểm tra SHA256 xác nhận cả 14 XML Round 1 giữ nguyên.
- Đã bỏ nét gấp ngược có diện tích bằng 0 ở 22 polygon. Pipeline kiểm tra vùng phủ có diện tích, thuộc tính và danh tính track theo từng frame trước khi xuất.
- Còn hai polygon crosswalk tự giao trong bản c10 của Mạnh, track 5 ở frame 19 và track 6 ở frame 16. Cả hai có nhiều vùng diện tích sau khi tách tự giao và đang chờ xác minh trên ảnh.
- EC01–EC05 đã có overlay và ghi chú quan sát. Các đề xuất hình học và thuộc tính theo guideline v1 chờ quyết định có bằng chứng.
- IAA v1 có Micro F1 0,5694 và Macro F1 0,4411. Cả năm F1 theo lớp giữ nguyên. Evaluator ghi nhận 6 nghi vấn đổi ID và 1 nghi vấn flicker.
- QC lấy 60 nhãn từ tám XML clip riêng hiện có. Các kết quả kiểm ảnh đang chờ reviewer. Team-gold hiện có hai XML ứng viên và danh sách adjudication.

[Báo cáo IAA](iaa_report.md)

### Tối ưu polygon drivable sau Round 2

- Thử tolerance 1, 2 và 3 px với Shapely `simplify(preserve_topology=True)`. Chỉ giữ đoạn nối nằm trong polygon gốc. Khi chọn tolerance cho từng track, kiểm tra lại góc, hình học và độ ổn định giữa các frame.
- Đã tối ưu 106/204 polygon Round 2. Tổng số đỉnh giảm từ 18.749 xuống 5.016, tương đương 73,2%. IoU thấp nhất giữa polygon gốc và polygon đã sửa là 0,98858. Không phát hiện phần diện tích thêm vào. Cả 171 cặp frame liền nhau thuộc các track đã chỉnh đều đạt kiểm tra hình học.
- Đã đối chiếu ảnh gốc của ba trường hợp minh họa. Đánh giá thị giác toàn bộ vẫn ở trạng thái `PENDING_REVIEW`. Hai XML Team-gold ứng viên hiện không có polygon drivable.
- IAA v1 giảm một cặp ghép drivable tại c08 frame 3, track Mai #10 và Thường #4. IoU giữa hai annotator đi từ 0,50046 xuống 0,49893. F1 drivable giảm từ 0,5990 xuống 0,5941, Micro F1 từ 0,5694 xuống 0,5684.

### Hiệu chỉnh Round 2 theo ảnh

- Giữ nguyên kết quả tối ưu drivable. Hiệu chỉnh 19 giá trị màu của c10 Mai track 0 thành `green` và 42 giá trị nhóm biển trên ba track: biển chỉ dẫn và bãi đỗ c08, biển cấm rẽ phải c10. Phạm vi cụm đèn và các biển khó đọc còn trong hàng đợi.
- Với crosswalk c10 Mạnh, track 5 frame 19 giữ vùng chính và bỏ mảnh rời 1 px². Track 6 bắt đầu ở frame 17 vì hai mảnh nhỏ dưới xe ở frame 16 chưa đủ căn cứ gán. Hai track vẫn còn trong danh sách kiểm phạm vi vạch.
- Team-gold ứng viên dùng ít nhất hai nguồn nhất trí về hình học. Track ứng viên theo dõi qua ID nguồn và độ chồng lấp. Ứng viên có vùng drivable ở cả 40 frame, với 263 nhãn trên 21 track. Bất đồng thuộc tính và nhãn chỉ có một nguồn vẫn chờ phân xử.
- Cả tám XML đạt kiểm tra hình học và cấu trúc. IAA sau hiệu chỉnh đạt Micro F1 0,5689 và Macro F1 0,4401. F1 drivable giữ ở 0,5941. Còn 6 nghi vấn đổi ID và 0 nghi vấn flicker trong IAA.

### Kiểm tra cuối Round 2

- Xóa đúng 8 điểm trùng liên tiếp trong 8 polyline đã chỉ định. Kiểm tra trước/sau xác nhận đường, Track ID, thuộc tính và số nhãn hiện diện giữ nguyên.
- Chuyển 19 polygon drivable đã tối ưu sang `keyframe=1` tại hình học đang lưu. Mô phỏng giữ keyframe theo bộ nạp CVAT và nội suy bằng evaluator cho thấy 19 polygon này bị thay đổi trước khi ghim, với IoU thấp nhất 0,97062. Sau khi ghim, cả 19 khớp hình học lưu trong XML. Mô phỏng cũng cho thấy 10 frame drivable lân cận chưa ghim đổi kết quả nội suy so với mô phỏng trước. Cần kiểm tra lại bằng bản CVAT thực tế. [Mã nguồn bộ nạp CVAT](https://github.com/cvat-ai/cvat/blob/develop/cvat/apps/dataset_manager/formats/cvat.py#L1419-L1423)
- Đối chiếu 45 crosswalk c10 trên ảnh gốc. Có 4 trường hợp thấy vạch qua đường cần vẽ lại phạm vi, 10 trường hợp sai phạm vi và 31 trường hợp chưa đủ rõ. Lane c08 #0 và #9 cùng hướng theo vạch L1 bên trái xe buýt. Các frame 4–7 và 13 vẫn thấy đoạn vạch gần, cần chốt điểm cắt trước khi sửa Team-gold.
- Sáu cờ đổi ID gồm bốn lượt đổi cặp ghép do box trùng một frame ở c08 và hai cờ cho cùng một lần tách vạch quanh xe máy ở c10. Sáu cờ vẫn có trong đầu ra evaluator.
- Giữ 60 mẫu QC và seed 42. Trong sáu `AUTO_FAIL`, năm mẫu c03 có `edge_zone=false` ngoài schema dự phòng và một mẫu c03 có polygon tự giao.
- Kiểm tra cuối xác nhận 91 track, 1.293 nhãn hiện diện và không có lỗi hình học trong tám XML theo validator. IAA Micro F1 giữ 0,5689. Cả 14 SHA256 Round 1 khớp.

[Ca cần phân xử](edge_cases.csv) · [Phiếu QC2](qc2_sheet.csv)

### Nhập bản xuất QC từ dashboard

- Đã đối chiếu bản xuất với 60 mẫu gốc, seed 42. Kết quả là 45 PASS và 15 FAIL. Các dòng kiểm riêng theo mã QCV giữ trạng thái hiện có vì dashboard ghi quyết định tổng thể theo mẫu.
- Trong ứng viên c03 riêng, bỏ phần nét gấp ngược có diện tích bằng 0 của drivable track 5 và bỏ crosswalk track 20 ở vùng nắng trên mặt đường. Hai chỉnh sửa xử lý ba mẫu FAIL. Giữ nguyên XML Round 1. Năm mẫu `edge_zone` chờ schema task CVAT và bảy mẫu FAIL còn lại chờ mô tả lỗi hoặc tọa độ sửa.
- Dọn hai điểm trùng liên tiếp trong marker outside của c10 Mạnh, track 8 frame 7 và track 9 frame 3. Tám XML đạt kiểm tra cấu trúc, với 91 track, 1.293 nhãn hiện diện và 20/20 frame có nhãn trong từng XML. Bốn CSV do evaluator tạo giống trước khi dọn hình học. SHA256 của cả 14 XML Round 1 khớp.
- Chưa nhận bốn bản xuất phân xử còn lại. Team-gold giữ trạng thái candidate và quyết định bàn giao là HOLD.

### Hồ sơ bàn giao

- Guideline v0 được trình bày trên một trang. Bản PDF v1 thể hiện trạng thái DRAFT. Các kết quả QC theo mẫu nằm trong phiếu QC2 và vị trí ảnh đối chiếu nằm trong edge_cases.csv.
- Ghi nhận QC2 tại mốc 45 PASS và 15 FAIL. Ba mẫu đã sửa trong ứng viên riêng c03 vẫn giữ kết quả QC đã nộp, chờ kiểm lại. Những thay đổi guideline CH01–CH08 vẫn chờ mã form và quyết định duyệt.

### Đề xuất chờ gửi form

Chưa có mã form hoặc xác nhận duyệt. Điền mã và kết quả thực tế vào hồ sơ sau khi gửi form lớp.

| Ca | Vấn đề và đề xuất | Phạm vi ảnh hưởng |
|---|---|---|
| EC02 · Crosswalk | c10 f06–f19 có xe che và vùng phản sáng. Chỉ vẽ cụm vạch nhìn thấy, loại vạch dừng và phản chiếu. Dùng frame lân cận khi cần xác minh biên. | Sáu track nguồn, 45 nhãn đối chiếu. |
| EC03 · Lane | c08 thiếu đoạn L1 ở f04–f07 và f13. Dừng polyline tại điểm thấy được trước vật cản. Giữ ID nếu đối chiếu ảnh xác nhận cùng vạch và ghi cờ che khuất theo frame. | Hai track L1 của candidate c08 cùng các track nguồn. |
| EC04 · Đèn | c10 f00–f02 có hai vùng sáng theo chiều dọc. Xác minh màu qua chuỗi frame và thống nhất box của cụm đèn. | c10 Mai #0, Mạnh #11 và Thường #3. |

### Mục còn mở khi nộp

- Xác minh giấy phép c05/c06 và hai nhóm clip trùng nguồn. Bộ có 10 clip từ 4 video gốc. Chưa có nhật ký clip đã loại hoặc xác nhận đủ định mức cho từng nhóm cảnh.
- Bổ sung `crosswalk_decisions.csv`, `lane_decisions.csv`, `tracking_decisions.csv` và `cvat_interpolation_checklist.csv`. Team-gold còn ở trạng thái candidate, chưa có phép đo dựa trên bản chốt. Số ID switch thực tế trước khi sửa pre-label cũng chưa xác minh.
- Kiểm lại ba mẫu đã sửa ở ứng viên c03, xác minh năm mẫu `edge_zone` và bổ sung mô tả cho bảy mẫu FAIL còn lại. Cần phân loại mức lỗi theo mã QC trước khi áp dụng ngưỡng 5%.
- Xin duyệt guideline sau khi gửi ít nhất ba form. Thành viên tự hoàn thành exit ticket và retro.
- Dùng bộ hồ sơ trong Drive giới hạn. Ảnh toàn khung và contact sheet còn thông tin nhận diện. Metadata trong 22 XML có 19 trường email, 19 trường username và 19 URL việc CVAT. Cần xử lý quyền chia sẻ, ảnh, metadata và lịch sử Git trước khi công khai.

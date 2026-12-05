# PRE-LABEL REPORT – LAB DAY 20

**Nhóm 188 | Road V2.0 | Task 2 | Clip c10**

## 1. Phạm vi và dữ liệu

Clip c10: giao lộ ban đêm, 20 frame (0–19), 1280 × 720 px. Đánh giá hồi cứu trên bản pre-label tự động và bản Round 1 đã QC, không phải nhật ký thao tác trực tiếp tại thời điểm QC.

- Trước QC có 50 track, nguồn `auto`. XML đối chiếu trùng byte với `annotations.xml` trong ZIP pre-label và có SHA256 `acf12228158119c8e3ca998f69b8bed12c9d73cb50d6e17feefbda2bdb457988`.
- Summary ghi phương pháp, CUDA và trạng thái pending. Các trường accept, edit, delete, missed và ID switch trong summary để trống.
- Sau QC là XML Round 1 c10 của Mai, 12 track, CVAT video 1.1, metadata job. [XML sau QC](cvat_export/round1/188_c10_mai_v0.xml)
- Đã đối chiếu lại số track, số shape hiện diện và SHA256 của hai bản để đóng hồ sơ.

## 2. Model và phương pháp

| Lớp | Model / phương pháp | Hạn chế |
|---|---|---|
| lane | OpenCV HoughLinesP heuristic | Dễ bắt cạnh không phải vạch, thiếu vạch dài |
| drivable | nvidia/segformer-b0-finetuned-cityscapes-640-1280 | Biên vùng đường cần hiệu chỉnh, có thể sinh vùng nhỏ rời |
| traffic_light | YOLO11n | Đèn nhỏ, xa, lóa sáng; màu cần QC |
| traffic_sign | Grounding DINO Tiny | Box trùng, quá rộng; nhóm biển cần QC |
| crosswalk | Grounding DINO + OpenCV heuristic | Có thể nhầm vạch hoặc vùng sáng với crosswalk |

Môi trường: Google Colab, CUDA (theo summary JSON). Tracking theo pipeline ghép đối tượng theo hình học và chuyển động; tham số chi tiết không được lưu trong summary. Nhãn được import và QC trong CVAT.

## 3. Thống kê trước và sau QC

Đếm track XML và hình học hiển thị (outside=0), không tính outside marker.

| Class | Track trước | Track sau | Nhãn theo frame trước | Nhãn theo frame sau |
|---|---:|---:|---:|---:|
| lane | 18 | 2 | 63 | 40 |
| drivable | 11 | 3 | 36 | 22 |
| traffic_light | 8 | 3 | 14 | 60 |
| traffic_sign | 9 | 4 | 78 | 37 |
| crosswalk | 4 | 0 | 17 | 0 |
| **Tổng** | **50** | **12** | **208** | **159** |

Chênh lệch số track không phải số track bị xóa: có thể có gộp track, vẽ lại hoặc bổ sung.

## 4. Đánh giá 10 track đầu tiên theo yêu cầu Task 2

Phương pháp đối chiếu hồi cứu: ghép cùng lớp, cùng frame; IoU hình học >= 0.5 (lane dùng buffer bán kính 5 px). Ưu tiên bản tương ứng có nhiều frame khớp và hình học gần nhất; không ghép bằng ID số vì ID thay đổi khi export. Giữ = hình học, thuộc tính chung và phạm vi hiển thị không đổi; sửa = thay đổi ít nhất một yếu tố; xóa/loại = không còn bản tương ứng được chọn, kể cả dự đoán trùng. Thuộc tính edge_zone không tồn tại trong schema sau QC nên không dùng để xác định sửa.

| ID trước | Class | ID sau | Phân loại hồi cứu | Bằng chứng |
|---:|---|---:|---|---|
| 0 | lane | — | Loại | IoU cao nhất 0.025 |
| 1 | lane | — | Loại | IoU cao nhất 0 |
| 2 | lane | — | Loại | IoU cao nhất 0.019 |
| 3 | lane | — | Loại | IoU cao nhất 0 |
| 4 | drivable | 11 | Sửa | Khớp 20/20 frame, IoU trung bình 0.716; polygon thay đổi |
| 5 | traffic_light | 0 | Sửa | Khớp 2/2 frame gốc; sửa màu/box và kéo dài tới frame 19 |
| 6 | traffic_sign | — | Loại | IoU cao nhất 0 |
| 7 | traffic_sign | 6 | Sửa | 19 frame gốc giữ nguyên box; bổ sung frame 19 |
| 8 | traffic_sign | — | Loại | Trùng ứng viên track 7; 10 frame IoU >= 0.5 với track 6 sau QC nhưng track 7 tương ứng tốt hơn |
| 9 | crosswalk | — | Loại | Không còn crosswalk trong bản sau QC |

| Kết quả | Số track | Tỷ lệ |
|---|---:|---:|
| Giữ nguyên | 0 | 0% |
| Sửa | 3 | 30% |
| Xóa/loại khỏi bản tương ứng | 7 | 70% |
| **Tổng mẫu ban đầu** | **10** | **100%** |

Đây là phân loại theo kết quả đối chiếu XML, không chứng minh chính xác số thao tác Delete trong CVAT. Ví dụ track 8 có thể bị loại do trùng hoặc gộp. Không tính missed vào mẫu số 10.

## 5. Đối chiếu mở rộng toàn clip (tham khảo)

Theo phép ghép một-một ưu tiên số frame IoU >= 0.5, sau đó IoU, có 8 cặp tương ứng: 14→1, 38→3, 40→4, 43→5 (giữ); 4→11, 5→0, 7→6, 24→2 (sửa). Còn 42 track tự động không được chọn ghép (gồm dự đoán trùng/phân mảnh) và 4 track sau QC chưa có ứng viên cùng lớp đạt ngưỡng.

| Chỉ số hồi cứu toàn clip | Số lượng |
|---|---:|
| Giữ nguyên | 4 |
| Sửa | 4 |
| Không có cặp được chọn / loại | 42 |
| Track sau QC không ghép được (ứng viên missed) | 4 |

Tỷ lệ trên 50 track gốc: giữ 8%, sửa 8%, loại/không ghép 84%. Đây là thống kê bổ sung, không thay thế mẫu 10 track. Các ứng viên missed cần xác minh ảnh; không đồng nhất với số đối tượng thực bị model bỏ sót vì có thể có dự đoán lệch hình học hoặc thay đổi cách vẽ.

## 6. Ba trường hợp model bỏ sót – ứng viên có bằng chứng XML

| ID | Clip/frame CVAT | Ảnh | Track sau QC | Bằng chứng |
|---|---|---|---:|---|
| PL01 | c10 / 0 | 188_c10_001.jpg | 7 | Đèn xanh nhỏ, box (655.13,383.57,665.13,398.84); không có box traffic_light gốc giao nhau với track này trong 20 frame |
| PL02 | c10 / 0 | 188_c10_001.jpg | 8 | Đèn xanh nhỏ thứ hai, box (643.36,388.75,655.55,400.18); không có box traffic_light gốc giao nhau trong 20 frame |
| PL03 | c10 / 16 | 188_c10_017.jpg | 10 | Lane R1, không có polyline lane gốc nào ở frame 16; track R1 không có IoU dương với dự đoán lane gốc trong các frame chung |

PL01–PL03 vẫn là ứng viên bỏ sót theo tiêu chí ghép XML. Ca thứ tư là lane L1 track 9, IoU cao nhất 0,031, có thể là dự đoán lệch hình học. Biển nhỏ track 2 có ứng viên gốc track 24. [Frame PL01–PL02](frames/c10/188_c10_001.jpg) · [Frame PL03](frames/c10/188_c10_017.jpg)

## 7. ID switch trước QC

Số ID switch xác nhận: **N/A (chưa xác minh trực quan)**. Summary JSON để qc.id_switch = null.

Có dấu hiệu phân mảnh: track traffic_light 5 chỉ hiển thị frame 0–1, trong khi track 0 sau QC hiển thị xuyên suốt frame 0–19. Track tự động 16 có các box gần vị trí đèn ở các frame sau nhưng IoU thấp; cần xem video để xác nhận có phải cùng đối tượng. Không tính số lần outside hoặc số track biến mất là ID switch.

## 8. Lựa chọn pre-label cho Round 1

Pre-label đa mô hình được dùng làm bản ứng viên để giảm công tạo nhãn ban đầu, đặc biệt cung cấp vùng drivable và vị trí một số biển báo. Tuy nhiên cần QC thủ công hình học, thuộc tính, đối tượng nhỏ và liên kết track; không dùng trực tiếp nhãn tự động làm ground truth.

## 9. Hạn chế và trạng thái

- Kết quả hồi cứu từ XML trước/sau; không có nhật ký từng thao tác QC.
- Vị trí ba ứng viên bỏ sót được ghi theo frame và track. Số ID switch thực tế của pre-label chưa được xác minh.
- Bản Round 1 là tham chiếu sau QC, không phải ground truth tuyệt đối.
- Không suy rộng tỷ lệ của c10 cho toàn bộ 10 clip.

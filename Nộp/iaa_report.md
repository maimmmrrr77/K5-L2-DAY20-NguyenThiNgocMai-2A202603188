# IAA v0 và v1 | Road V2.0, nhóm 188

Đã chạy lại IAA v1 sau khi bỏ hai điểm trùng ở các marker outside của c10 Mạnh. Bảng lớp, bảng từng cặp, κ thuộc tính và danh sách bất đồng đều trùng với lần chạy trước. SHA256 của sáu XML v1 khớp mốc kiểm tra.

## Ba mốc đánh giá

Mốc bàn giao vẫn dùng ba phép đo dưới đây. Team-gold c08 và c10 còn ở trạng thái candidate. Chỉ số theo Team-gold đã chốt và kiểm thử import/export trên CVAT thực tế vẫn chưa xác định. [Quyết định bàn giao](decision.md)

| Chỉ số | Round 1 v0 | Round 2 sau tối ưu | Round 2 sau hiệu chỉnh |
|---|---:|---:|---:|
| F1 lane | 0.5182 | 0.5182 | 0.5182 |
| F1 drivable | 0.5990 | 0.5941 | 0.5941 |
| F1 traffic_light | 0.3563 | 0.3563 | 0.3563 |
| F1 traffic_sign | 0.7320 | 0.7320 | 0.7320 |
| F1 crosswalk | 0.0000 | 0.0000 | 0.0000 |
| Micro F1 | 0.5694 | 0.5684 | 0.5689 |
| Macro F1 | 0.4411 | 0.4401 | 0.4401 |
| Mean IoU | 0.7181 | 0.7186 | 0.7186 |
| Lane deviation (px) | 2.9242 | 2.9242 | 2.9242 |
| ID switch candidates | 6 | 6 | 6 |
| Flicker candidates | 1 | 1 | 0 |

Đây là các bản hiệu chỉnh có hỗ trợ công cụ. Nhãn dùng chung cho ứng viên Team-gold không tham gia phép đo IAA.

Đánh giá c08 (vạch bị che) và c10 (giao lộ ban đêm), 20 frame mỗi clip, đủ ba cặp annotator trên mỗi clip. Cả hai lượt dùng cùng evaluator, IoU ≥ 0,5 và buffer lane 5 px. A là mẫu số precision, B là mẫu số recall.

| Lớp | F1 v0 | F1 v1 | Δ F1 | Precision v0 | Precision v1 | Recall v0 | Recall v1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| lane | 0.5182 | 0.5182 | 0.0000 | 0.5561 | 0.5561 | 0.4851 | 0.4851 |
| drivable | 0.5990 | 0.5941 | -0.0050 | 0.5931 | 0.5882 | 0.6050 | 0.6000 |
| traffic_light | 0.3563 | 0.3563 | 0.0000 | 0.3563 | 0.3563 | 0.3563 | 0.3563 |
| traffic_sign | 0.7320 | 0.7320 | 0.0000 | 0.8194 | 0.8194 | 0.6614 | 0.6614 |
| crosswalk | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

| Chỉ số | v0 | v1 |
|---|---:|---:|
| Micro F1 | 0.5694 | 0.5689 |
| Macro F1 | 0.4411 | 0.4401 |
| Mean IoU | 0.7181 | 0.7186 |
| Lane deviation (px) | 2.9242 | 2.9242 |
| ID switch candidates | 6 | 6 |
| Flicker candidates | 1 | 0 |

Micro F1 gộp số lượt khớp và số nhãn theo cặp. Macro F1 lấy trung bình F1 của năm lớp. Mean IoU và lane deviation lấy trung bình theo số lượt ghép. Các cờ ID switch và flicker cần đối chiếu ảnh qua các frame liên tiếp.

## Mức khớp thuộc tính và Cohen’s κ

| Lớp | Thuộc tính | N v0 | Khớp v0 | κ v0 | N v1 | Khớp v1 | κ v1 |
|---|---|---:|---:|---:|---:|---:|---:|
| lane | style | 114 | 1.0000 | 1.0000 | 114 | 1.0000 | 1.0000 |
| lane | color | 114 | 1.0000 | N/A | 114 | 1.0000 | N/A |
| lane | position | 114 | 1.0000 | 1.0000 | 114 | 1.0000 | 1.0000 |
| lane | kind | 114 | 1.0000 | N/A | 114 | 1.0000 | N/A |
| drivable | area_type | 121 | 1.0000 | 1.0000 | 120 | 1.0000 | 1.0000 |
| traffic_light | color | 57 | 0.6316 | 0.0000 | 57 | 1.0000 | N/A |
| traffic_light | type | 57 | 1.0000 | N/A | 57 | 1.0000 | N/A |
| traffic_light | facing | 57 | 1.0000 | N/A | 57 | 1.0000 | N/A |
| traffic_sign | group | 295 | 0.2847 | 0.0862 | 295 | 0.5458 | 0.3269 |
| traffic_sign | facing | 295 | 1.0000 | N/A | 295 | 1.0000 | N/A |

Mức khớp là tỷ lệ giá trị giống nhau trong các cặp hình học đã ghép và có đủ thuộc tính. κ hiệu chỉnh mức khớp kỳ vọng do phân bố nhãn. Nếu cả hai phía chỉ có một giá trị, κ không xác định dù tỷ lệ khớp là 100%. Sửa thuộc tính có thể tăng mức khớp hoặc κ. F1 hình học phụ thuộc class, số nhãn và IoU của hình, nên sửa riêng thuộc tính không làm đổi F1.

## Ba nhóm có F1 thấp nhất mỗi lượt

| Lượt | Clip | Cặp | Lớp | F1 |
|---|---|---|---|---:|
| v0 | c08 | mai / manh | drivable | 0.0000 |
| v0 | c10 | mai / manh | crosswalk | 0.0000 |
| v0 | c10 | manh / thuong | crosswalk | 0.0000 |
| v1 | c08 | mai / manh | drivable | 0.0000 |
| v1 | c10 | mai / manh | crosswalk | 0.0000 |
| v1 | c10 | manh / thuong | crosswalk | 0.0000 |

Sáu XML v1 xuất phát từ sáu XML v0 tương ứng và được hiệu chỉnh có hỗ trợ công cụ. Đồng thuận v1 mô tả các bản sau hiệu chỉnh tập trung. Thiết kế đợt này không cung cấp ba lượt gán nhãn v1 độc lập.

Trong sáu cờ đổi ID, bốn cờ ở c08 là đổi cặp ghép giữa các box trùng biển. Hai cờ ở c10 cùng chỉ một lần tách vạch do xe máy che. [Ca cần phân xử](edge_cases.csv)

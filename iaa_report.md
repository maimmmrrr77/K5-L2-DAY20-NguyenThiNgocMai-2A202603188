# Task 4 — Đồng thuận v0 | Nhóm 188

**Phạm vi:** 40 frame (0–19 trên mỗi clip), cặp TV3–Mạnh. c08: đường đô thị có vạch mờ và bị xe che; c10: giao lộ có đèn ban đêm. Dùng hai bản Round 1 độc lập mỗi clip: hậu tố `thuong_v0` và `manh_v0`. Chưa có cặp file overlap của người gán nhãn thứ ba trong workspace; đây không phải điểm tổng hợp của cả nhóm.

## Kết quả

| Clip | Lớp | TV3 | Mạnh | Khớp | Precision (TV3) | Recall (so với Mạnh) | F1 |
|---|---|---:|---:|---:|---:|---:|---:|
| c08 | drivable | 60 | 20 | 20 | 0,333 | 1,000 | 0,500 |
| c08 | traffic_sign | 107 | 99 | 84 | 0,785 | 0,848 | 0,816 |
| c10 | drivable | 20 | 20 | 20 | 1,000 | 1,000 | 1,000 |
| c10 | traffic_sign | 48 | 37 | 29 | 0,604 | 0,784 | 0,682 |
| c10 | traffic_light | 60 | 40 | 23 | 0,383 | 0,575 | 0,460 |
| c10 | crosswalk | 0 | 46 | 0 | — | 0,000 | 0,000 |

Đơn vị đếm là **nhãn trên frame**, không phải số track. Bỏ các shape có `outside=1`; giữ phần nhìn thấy của shape có cờ occluded. Ghép tham lam một-một, cùng lớp và cùng frame, theo IoU giảm dần từ 0,5. IoU dùng diện tích hình chữ nhật hoặc diện tích polygon tích phân theo hàng ảnh (bước 1 px). Không xem một annotator là ground truth. F1 crosswalk phản ánh chênh lệch phạm vi lớp; cần thống nhất phạm vi trước khi quy về lỗi hình học. Không có nhãn đèn hoặc crosswalk ở cả hai bản c08.

| Clip | Vạch TV3/Mạnh | Cặp theo vị trí | Lệch trung bình | Mốc lab |
|---|---:|---:|---:|---:|
| c08 | 35/40 | 35 | 88,67 px | ≤ 5 px |
| c10 | 40/45 | 40 | 3,65 px | ≤ 5 px |

Vạch được ghép theo vị trí như L1/R1, chọn cặp gần nhất khi có nhiều ứng viên. Khoảng cách là trung bình hai chiều từ các mẫu cách khoảng 2 px trên mỗi polyline đến cạnh gần nhất của đường bên kia. Dùng khoảng cách thay cho IoU vì XML là polyline không có bề rộng; con số bao gồm khác biệt về độ dài đoạn gán nhãn.

| Clip | Thuộc tính đáng chú ý | Khớp thô | Cohen’s κ |
|---|---|---:|---:|
| c08 | Kiểu nét lane | 20/35 | 0,000 |
| c08 | Nhóm biển | 55/84 | 0,000 |
| c10 | Nhóm biển | 29/29 | 1,000 |
| c10 | Màu đèn | 23/23 | Không xác định: cùng một giá trị |

Các thuộc tính còn lại trên các cặp đối sánh đều khớp nhưng không có biến thiên đủ để tính κ: loại vùng direct, màu/kind của vạch; thêm kiểu lane ở c10; hướng biển; hướng/loại đèn c10. Các vùng alternative không ghép không góp vào κ.

**ID switch:** đếm khi track TV3 liên tiếp ghép sang ID khác của Mạnh, không tính khác biệt số ID giữa hai file; có 1 lần ở lane c10 và 0 ở các lớp còn lại. Đây là tín hiệu cần xem lại ghép track, chưa khẳng định ai gán sai. **Flicker:** không phát hiện lần đổi thuộc tính nào giữa hai frame hiện diện liên tiếp trong cùng track; chỉ số này không đánh giá đoạn nhãn xuất hiện/mất đi.

## Ba ca để xử lý ở Task 5

1. **c10, frame 6–19 — có gán crosswalk trong v0 không?** Mạnh có 46 lượt nhãn, TV3 không có. Chốt phạm vi lớp trước khi chạy lại phép đo hoặc dựng team-gold; không tự thêm nhãn vào Round 1.
2. **c10, frame 0–1 và 5 — khác cách tách cụm đèn.** TV3 có 3 box, Mạnh có 2, chỉ 1 cặp qua ngưỡng IoU mỗi frame. Đặt overlay cạnh nhau để kiểm tra đèn nào là một cụm, đèn nào là đối tượng riêng và phạm vi quanh vùng lóa.
3. **c08, frame 15–17 — vị trí cùng tên nhưng đường vạch không trùng.** Cặp lệch nhất từng frame lần lượt khoảng 220, 212 và 207 px. Đối chiếu vạch nhìn thấy, điểm kết thúc khi bị che và quy tắc đặt L1/R1 trước khi chỉnh guideline. Đồng thời lưu ý chênh lệch 3 vùng so với 1 vùng drivable của cả clip khi thảo luận tách direct/alternative.

**Chưa thực hiện:** điền dòng nhóm vào tab “Bảng đồng thuận” của Sheet lớp (chưa có đường dẫn hoặc quyền truy cập được xác nhận). Giữ nguyên toàn bộ nhãn Round 1.

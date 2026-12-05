# Round 2 | Lab Day 20, nhóm 188

Chạy từ workspace bằng PowerShell và Python 3.13. Pipeline dùng NumPy, SciPy, Shapely và Pillow. Môi trường hiện tại có ba gói đầu trong `.venv` và Pillow trong Python gốc. Chạy trên CPU và dùng dữ liệu cục bộ.

```powershell
.venv/Scripts/python.exe -B tools/run_round2.py
```

- `round2_refine.py` tạo sáu XML ứng viên, kiểm tra cấu trúc đối chiếu kích thước JPEG, kiểm tra thuộc tính theo schema và tạo overlay từ bất đồng v0. Frame 0 tương ứng ảnh 001. Biên hình học CVAT chấp nhận x = chiều rộng và y = chiều cao tại cạnh canvas.
- Quy tắc sửa cấu trúc giữ nguyên tập nhãn, Track ID, thuộc tính và diện tích phủ theo frame. Với polygon tự giao chỉ có một vùng diện tích, script bỏ phần nét gấp ngược diện tích 0 khi việc làm đó giữ nguyên hình học nội suy. Polygon tách thành nhiều vùng cần quyết định trên ảnh. Báo cáo xác thực phân biệt shape lưu trực tiếp và shape nội suy ước lượng của evaluator.
- `build_team_gold.py` ghép một-một theo lớp và frame ở IoU 0,5. Ứng viên cần ít nhất hai nguồn có hình hợp lệ. Khi thuộc tính hoặc che khuất còn bất đồng, script lưu giá trị tạm và đưa mục vào hàng đợi phân xử. Nhãn một nguồn đi thẳng vào hàng đợi. Track ứng viên liên kết qua ID nguồn và độ chồng lấp, đồng thời đánh dấu outside tại các khoảng thiếu đề xuất.
- `qc_round2.py` ưu tiên XML v1 của clip riêng nếu có, lấy mẫu luân phiên theo cặp clip–class từ nhãn hiện diện với seed 42. Tám clip riêng hiện chỉ có XML v0. QCV-21 và QCV-22 dùng cờ của evaluator, QCV-23 dùng khoảng cách Hausdorff giữa biên liên tiếp để gợi ý ca cần kiểm tra chuyển động, và QCV-24 liệt kê vòng đời theo track. QCD-27 so tên ảnh, kích thước và hash RGB sau giải mã. Ảnh gần trùng do nén hoặc biến đổi cần phép kiểm bổ sung. QCD-25 so `sources.csv`, sidecar và video cục bộ, đồng thời nhóm theo ID video YouTube. Các trang nguồn đã được thử mở nhưng không lấy được thông tin giấy phép từ trang video. Các mã QC1-01–12 và QC2-13–20 được đề bài nhắc tới, còn định nghĩa chi tiết cần lấy từ Phiếu QC gốc của Day 11/Day 20.
- `run_round2.py` tái chạy v0 vào thư mục tạm để đối chiếu bốn CSV gốc, chạy evaluator v1 với cấu hình cố định, tạo Team-gold ứng viên, QC và báo cáo so sánh. Manifest ghi hash trước và sau cùng hash nguồn của từng XML và các kết quả chính. Lưu bản làm việc đã bổ sung nhận xét QC trước khi tái tạo CSV.

## Áp dụng quyết định có bằng chứng

Sau khi có quyết định thực tế, có thể chạy `tools/run_round2.py --decisions <file.json>`. Tệp JSON là một mảng quyết định cho từng shape đã có. Mỗi mục cần `source_annotation` là đường dẫn tương đối dạng `cvat_export/round1/...`, `source_sha256`, `track_id`, `frame`, `label`, `review_reference`, `guideline_rule`, `evidence` là đường dẫn đến tệp bằng chứng, và `changes` là ánh xạ trường sang giá trị đã xác minh. Dùng `points`, bốn tọa độ box, cờ CVAT hoặc `attribute:<tên>`. Khi đổi thuộc tính bất biến, quyết định cần bao phủ mọi shape liên quan để pass kiểm tra tính nhất quán. Các thao tác thêm, bỏ hoặc tách track cần được thực hiện trong CVAT và có quyết định giải trình về danh tính.

## Đọc kết quả và xác minh

- `change_log.csv` ghi giá trị gốc và mới cho sửa cấu trúc. `review_queue.csv` xếp EC01–EC05 đầu danh sách, sau đó là các sự kiện evaluator. Hai hàng lỗi hình học chưa giải quyết có trong `validation_report.json` và `change_log.csv`.
- Overlay toàn khung dùng để kiểm nội bộ. Trước khi đưa ảnh vào biểu mẫu, slide hoặc bảng chung, hoàn tất QCD-26 trên hình sẽ dùng. Các nhận xét EC01–EC05 ghi trong `edge_cases.csv` là quan sát và đề xuất, với hình cắt đối chiếu EC04/EC05 trong `results/round2/overlays/edge_detail.jpg`.
- Reviewer ghi `PASS` hoặc `FAIL` và dẫn chứng sau khi xem ảnh hoặc kiểm tra nguồn. `AUTO_PASS` và `AUTO_FAIL` phản ánh phép kiểm cấu trúc tương ứng. Bộ 60 mẫu có 8 clip và đủ 5 lớp. Lỗi cấu trúc trên các mẫu c03 liên quan đến thuộc tính `edge_zone` ngoài schema dự phòng. XML c03 thiếu metadata nhãn, nên cần lấy schema task CVAT để xác định thuộc tính này. Hai polygon tự giao của c03 cũng có trong báo cáo nguồn QC.
- Sau khi coach xác nhận guideline và reviewer hoàn tất QC, adjudication và kiểm nguồn, cập nhật memo theo mục 7 của đề bài.

## Tối ưu polygon drivable trong thư mục Nộp

```powershell
.venv/Scripts/python.exe -B tools/simplify_drivable.py
```

Script giữ bản sao XML và IAA v1 trước tối ưu tại `results/round2/drivable_simplification/before/`. Thử 1, 2 và 3 px cho từng track. Các đỉnh Shapely giữ lại và các góc có hai cạnh hỗ trợ từ 6 px, đổi hướng từ 30°, làm điểm neo. Nếu một đoạn nối đi ra ngoài polygon gốc, script giữ thêm đỉnh để đoạn nối nằm bên trong. Polygon phải giảm số đỉnh, hợp lệ, nằm trong khung và đạt IoU ít nhất 0,98. Các shape outside được giữ nguyên.

Kiểm tra từng cặp frame hiện diện liên tiếp dựa trên chênh lệch trước/sau của IoU theo thời gian, mức dịch tâm và khoảng cách Hausdorff giữa hai biên. Ngưỡng lần lượt là 0,02, tolerance và hai lần tolerance. Điều kiện giữ vùng phủ kiểm soát phần mở rộng do tối ưu so với nhãn gốc. Độ chính xác ranh giới gốc với cảnh thật vẫn cần kiểm ảnh. Các kết quả có trong `tolerance_trials.csv`, `temporal_checks.csv`, `polygon_stats.csv`, `audit.csv` và `summary.json` dưới thư mục kết quả tối ưu.

## Hiệu chỉnh sau tối ưu

```powershell
.venv/Scripts/python.exe -B tools/review_round2.py
```

Script lấy checkpoint XML đã tối ưu, lưu kết quả IAA tại mốc đó và áp dụng các hiệu chỉnh gắn với ảnh trong `results/round2/overlays/guideline/`. Kết quả ba mốc có trong `results/iaa_three_stages.csv`. Các mục cần kiểm nhanh nằm trong `results/round2/focused_review_queue.csv`. Ứng viên Team-gold và phiếu QC vẫn cần reviewer xác minh trước khi cập nhật quyết định.

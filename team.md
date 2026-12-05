# PHÂN CÔNG CÔNG VIỆC – LAB DAY 20

**Nhóm:** 188  
**Số thành viên:** 3  
**Chủ đề:** Xưởng nhãn video Road/SVM

## 1. Thành viên và vai trò

| Thành viên | Họ tên | MSV | Round 1 | Round 2 |
|---|---|---|---|
| TV1 | Nguyễn Thị Ngọc Mai | 2A202603188 | Data Lead + Annotator | Guideline Owner |
| TV2 | Phạm Đức Mạnh | 2A202603079 | Reviewer + Annotator | Annotator chính |
| TV3 | Bùi Thị Thường | 2A202603136 | Guideline Owner + Annotator | Reviewer |

## 2. Phân chia dữ liệu

- Dữ liệu hiện có: 10 clip × 20 frame = 200 frame.
- Overlap: `c08` (vạch bị phương tiện che khuất) và `c10` (giao lộ có đèn vào ban đêm).
- Cả ba thành viên gán độc lập hai overlap clip, mỗi người một bản nhãn.
- Clip riêng được phân bổ như sau:

| Thành viên | Overlap clip | Clip riêng | Tổng clip | Tổng frame |
|---|---|---|---:|---:|
| TV1 | c08, c10 | c01, c03,  | 4 | 80 |
| TV2 | c08, c10 | c02, c04, c09 | 5 | 100 |
| TV3 | c08, c10 | c06, c07, c05 | 5 | 100 |
| **Tổng lượt gán** | **120 frame** | **160 frame** | **14** | **280** |

TV3 nhận ít clip riêng hơn để phụ trách guideline, form và tổng hợp tài liệu.

## 3. Phân công theo nhiệm vụ

| Nhiệm vụ | TV1 | TV2 | TV3 | Sản phẩm |
|---|---|---|---|---|
| Task 0 – Dữ liệu | Điều phối, cắt frame, tạo task CVAT | Kiểm tra chất lượng clip | Kiểm tra nguồn, giấy phép | sources.csv, contact_sheet.jpg, frames/ |
| Task 1 – Guideline v0 | Góp ý quy tắc kỹ thuật | Kiểm tra khả năng áp dụng | Soạn guideline, đối chiếu Road v2.0 | guideline_v0.pdf |
| Task 2 – Pre-label | Chạy model, export/import | Kiểm tra nhãn giữ/sửa/xóa/bỏ sót | Ghi số liệu và tổng hợp | prelabel_report.md |
| Task 3 – Round 1 | Gán phần được giao | Gán phần được giao | Gán phần được giao | cvat_export/round1/ |
| Task 4 – IAA v0 | Chạy công cụ đo | Kiểm tra số liệu, tìm bất đồng | Tổng hợp báo cáo | iaa_report.md |
| Task 5 – Edge case | Phân tích lỗi kỹ thuật | Đối chiếu các bản nhãn | Quản lý edge-case log, gửi form và cập nhật guideline | edge_cases.csv, guideline_v1.pdf, changelog.md |
| Task 6 – Round 2 và QC | Quản lý guideline v1, tính lại IAA | Điều phối sửa nhãn | Điều phối QC và chốt team-gold | cvat_export/round2/, team-gold, qc2_sheet.csv, decision.md |
| Task 7 – Present | Chuẩn bị số liệu kỹ thuật | Chuẩn bị kết quả QC và quyết định | Tổng hợp 5 slide | present.pdf |

Cả ba cùng tham gia sửa nhãn Round 2, thống nhất quyết định cuối và hoàn thành exit ticket/retro cá nhân.

## 4. Gán thử theo guideline v0

| Thành viên | Frame | Trọng tâm |
|---|---|---|
| TV1 | 188_c08_001.jpg | Vạch bị che, vùng drivable |
| TV2 | 188_c10_010.jpg | Đèn tín hiệu ban đêm, biển báo |
| TV3 | 188_c03_015.jpg | Vạch rõ, ranh giới vùng đường |

Ghi các điểm còn phân vân vào edge-case log. Chốt bốn lớp dự kiến: `lane`, `drivable`, `traffic_light`, `traffic_sign`; đối chiếu thuộc tính bắt buộc với Road v2.0 chính thức trước khi gán.

## 5. Danh sách task CVAT

| TV1 | TV2 | TV3 |
|---|---|---|
| 188_c08_ann1 | 188_c08_ann2 | 188_c08_thuong_v0 |
| 188_c10_ann1 | 188_c10_ann2 | 188_c10_thuong_v0 |
| 188_c01 | 188_c02 | 188_c06 |
| 188_c03 | 188_c04 | 188_c07 |
| 188_c05 | 188_c09 | — |

- Export định dạng **CVAT for video 1.1**.
- Lưu riêng bản Round 1 và Round 2, không ghi đè.
- Không xem nhãn của người khác trên overlap trước khi đo IAA v0.
- Chốt hai bản team-gold sau khi thống nhất: `188_c08_team_gold`, `188_c10_team_gold`.

## 6. QC và bàn giao

| Người kiểm | Người được kiểm | Số nhãn dự kiến |
|---|---|---:|
| TV1 | TV2 | 20 |
| TV2 | TV3 | 20 |
| TV3 | TV1 | 20 |
| **Tổng** | | **60** |

Kiểm tra chéo tối thiểu 60 nhãn; kiểm tra nguồn, quyền riêng tư và quy cách frame trên toàn bộ dữ liệu. Nhóm cùng quyết định Release / Hold / Rework dựa trên số liệu thực tế.

## 7. Checklist sản phẩm nộp
- Link drive: https://drive.google.com/drive/folders/133FG-RqZq0ugcQbmguXtW7T4r5g9kMFL?usp=sharing
- [ ] `sources.csv`, `contact_sheet.jpg`, `frames/`
- [ ] `guideline_v0.pdf`, `guideline_v1.pdf`, `changelog.md`
- [ ] `prelabel_report.md`
- [ ] `cvat_export/` (Round 1, Round 2, team-gold)
- [ ] `iaa_report.md` (v0 và v1)
- [ ] `edge_cases.csv` (ít nhất 5 ca), ít nhất 3 form gửi coach
- [ ] `qc2_sheet.csv`, `decision.md`
- [ ] `present.pdf` (5 slide)
- [ ] Exit ticket và retro cá nhân


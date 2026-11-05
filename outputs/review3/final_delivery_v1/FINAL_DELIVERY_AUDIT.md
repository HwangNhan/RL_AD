# Audit bàn giao — final_delivery_v1

**Kết luận: `FINAL_DELIVERY_READY_WITH_MANUAL_ITEMS`.** Cả 13 mục kiểm đều đạt; không có sai số, không có sai lệch integrity. Còn các việc thủ công không chặn việc bàn giao (xem cuối báo cáo).

Audit đọc trực tiếp chữ trong file DOCX và PPTX đã giao, gồm cả ghi chú slide. Lượt này không train, không chạy episode, không chạy UAT, không chạy toàn bộ test.

## Kết quả 13 mục

| # | Mục | Kết quả | Bằng chứng đo được |
|---:|---|---|---|
| 1 | Số trong DOCX và PPTX khớp nguồn | **Đạt** | 110/110 phép so theo từng dòng với `main_benchmark.csv`, `complete_benchmark.csv`. 0 số nằm ngoài chương và tài liệu đã audit |
| 2 | Mọi câu "Q thắng" đúng luật | **Đạt** | Nhãn trong bảng DOCX, slide 11, 12, 15 khớp cột `winner` của CSV. Đã đọc từng câu có chữ "thắng" |
| 3 | Không nói Q thắng Greedy về return hoặc P(goal) | **Đạt** | Cả hai dòng ghi "Chưa xác nhận". Cụm từ rủi ro chỉ xuất hiện trong danh sách câu cấm |
| 4 | Không gọi là production-ready | **Đạt** | "production-ready": 0 lần. "production system": chỉ ở dạng phủ định |
| 5 | Không có A3 trong demo đang dùng | **Đạt** | Hai ZIP demo đều thuộc ADSynth. A3 chỉ được nhắc như giới hạn hoặc lịch sử |
| 6 | Không dùng kết quả một task làm kết luận | **Đạt** | 0 số một task trong DOCX, slide, ghi chú. Câu cảnh báo ở slide 16 và mục 4.6 |
| 7 | Không giấu đối chứng mạnh | **Đạt** | Bảng 4.5, mục 4.5, slide 15, câu 6 ở mục Hạn chế và slide 18 |
| 8 | Reward, transition có nhãn nguồn và giả định | **Đạt** | Bảng 3.2, mục 3.4, slide 7, slide 17 |
| 9 | Hình rõ và có nguồn | **Đạt, chỉ trên LibreOffice** | DOCX 9/9, slide 8/8 ảnh trùng SHA-256 với file gốc; đều có dòng nguồn |
| 10 | Không có placeholder giả làm dữ liệu thật | **Đạt** | Chỉ có ở trang ghi chú DOCX và slide 1, tô màu nổi bật |
| 11 | README, R3_LOG sửa đúng phạm vi | **Đạt** | Xem mục dưới |
| 12 | Không sửa source | **Đạt** | Backend 178, frontend 155, test 225: không đổi |
| 13 | Không sửa bằng chứng | **Đạt** | Bằng chứng 26/26, khóa cũ 32/32 khớp bản ghi |

## Tuyên bố bắt buộc

| Tuyên bố | DOCX | Slide |
|---|---|---|
| Nguyên mẫu nghiên cứu, không phải hệ thống vận hành | 4.6 | 16 |
| Reward là trọng số mô phỏng có nguồn, không phải chi phí thật | 3.4, 4.7 | 7 |
| Uniform(0; 0,2) là giả định mô phỏng chung | 3.4 | 7, 17 |
| NetSecGame không phải môi trường AD | 3.4 | 7, 17 |
| Q thắng Dijkstra ít hop ở các chỉ số đã xác nhận | 4.1, 4.9 | 11, 18 |
| Q không thắng Dijkstra trọng số xác suất về expected return | 4.5, 4.8 | 15 |
| Q chưa xác nhận thắng Greedy topology về return, P(goal) | 4.1, 4.8 | 11, 18 |
| Static-abort là quy ước, có thể bất lợi cho Dijkstra | 4.7 | 9 |
| Gỡ choke point là kiểm chứng phản thực tế trên graph | 3.1, 4.2 | 5, 12 |
| UAT cuối dùng ADSynth; chưa UAT trên SharpHound thật ngoài A3 | 4.6, 4.8 | 16, 17 |
| Kết quả một task trên `/grounded` không phải kết luận | 4.6 | 16 |

## Quét cụm từ rủi ro

Quét DOCX, slide, ghi chú, phần đầu README và các file `.md` trong thư mục này.

| Cụm từ | Số lần | Đánh giá |
|---|---:|---|
| Q thắng toàn diện | 1 | Hợp lệ: danh sách câu cấm trong `DEMO_REHEARSAL.md` |
| Q luôn tốt hơn | 1 | Hợp lệ: như trên |
| Q tối ưu | 1 | Hợp lệ: như trên |
| production-ready | 0 | — |
| production system | 5 | Hợp lệ: đều là "không phải" |
| real-world detection probability | 0 | — |
| Q thắng Greedy về return | 1 | Hợp lệ: danh sách câu cấm |
| remediation đã áp dụng trên AD thật | 1 | Hợp lệ: danh sách câu cấm |
| UAT trên SharpHound thật ngoài A3 | 5 | Hợp lệ: đều là "chưa UAT" hoặc "em chưa UAT" |

Không có câu nào khẳng định các nội dung trên.

## README và R3_LOG

- **README:** sửa hai chỗ đã báo. Đảo ngược đúng hai chỗ này thì SHA-256 trùng bản trước khi sửa.
- **Khác biệt có từ trước:** so với git, README còn khác ở dòng `Chạy BFS` / `Chạy Dijkstra`. Dòng này không do lượt này sửa, xem `README_CHANGE_REPORT.md`.
- **R3_LOG:** chỉ append 586 byte. 79.520 byte đầu giữ nguyên, SHA-256 khớp.

## Integrity (`integrity_after.json`)

| Nhóm | Số file | Không đổi |
|---|---:|---:|
| Bằng chứng, khớp manifest | 26 | Có |
| File khóa cũ, khớp bản ghi | 32 | Có |
| Lõi C5, baseline | 10 | Có |
| Dữ liệu final | 19 | Có |
| Bảng và hình | 35 | Có |
| `final_submission_v1` | 12 | Có |
| Báo cáo lịch sử | 36 | Có |
| Source backend | 178 | Có |
| Source frontend | 155 | Có |
| Test backend | 225 | Có |
| ZIP A3 | 6 | Có |

## Lỗi audit này phát hiện và đã sửa

| Lỗi | Sửa |
|---|---|
| Bảng 4.2: tiêu đề và số bị ngắt giữa chừng | Chia lại độ rộng cột, render và xem lại |
| Checklist ghi sai đường dẫn `demo/_retired_a3/` | Sửa thành đường dẫn đầy đủ |
| `SLIDE_VISUAL_QA.md` ghi tiêu đề slide là text box | Sửa: tiêu đề là placeholder của layout |
| `PRE_FLIGHT.md` nêu trạng thái cổng không có bằng chứng ở thời điểm đầu lượt | Ghi rõ thời điểm kiểm tra thực tế |

## Giới hạn của chính audit này

- **Phạm vi so theo dòng:** 110 phép so gồm bảng benchmark, choke, đối chứng mạnh (5 trong 8 dòng chất lượng) và slide 11, 12, 15. Bảng latency và các số trong văn xuôi chỉ được kiểm là có trong tài liệu nguồn đã audit, không so từng ô với CSV.
- **Tuyên bố bắt buộc và câu "thắng":** dò bằng từ khóa, rồi tôi đọc lại; không phải chứng minh tự động.
- **Hình thức:** chỉ kiểm bằng LibreOffice. Word và PowerPoint thật chưa mở.
- **Trích dẫn:** nội dung mới đối chiếu trên preprint.
- **Giờ nói và demo:** là ước tính, chưa diễn tập; các bước demo soát với code và tài liệu UAT, không chạy lại trong lượt này.

## Việc thủ công còn lại

Điền thông tin cá nhân; đối chiếu trích dẫn với bản nhà xuất bản; mở bằng Word và PowerPoint; đưa vào mẫu của trường; diễn tập và bấm giờ.

Giới hạn nghiên cứu vẫn giữ nguyên: chưa UAT trên SharpHound thật ngoài A3; 198 test lỗi lịch sử không được sửa trong lượt này.

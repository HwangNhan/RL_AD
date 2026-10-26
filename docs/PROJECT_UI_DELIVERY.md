# Giao diện toàn dự án đã tích hợp

Ngày 15/10/2026. Đã đưa bố cục mẫu vào ứng dụng React thật, không còn là HTML
minh họa. Mặc định sáng và xanh ngọc; có nền tối và tông nghiên cứu tại Cấu hình
hoặc thanh trên. Lựa chọn phong cách được lưu trên trình duyệt.

## Mở ứng dụng

Dừng cửa sổ chạy bản cũ nếu đang chiếm cổng 5173 hoặc 8000. Từ PowerShell:

```powershell
Set-Location "C:\Users\NguyenNhan\Desktop\A1"
python run_app.py --open
```

Lệnh này mở cả giao diện và bộ xử lý Python. Địa chỉ mặc định:
`http://127.0.0.1:5173/overview`. Giữ cửa sổ lệnh mở; **Ctrl+C** dừng hai tiến trình
do lệnh tạo. Không tự tắt tiến trình đã có của người dùng. Nhật ký khởi động ở
`outputs/app_sessions/<lượt mở>/`.

Nếu cần cổng khác:

```powershell
python run_app.py --port 5175 --api-port 8002 --open
```

Chỉ kiểm tra môi trường và cổng, không mở ứng dụng:

```powershell
python run_app.py --check
```

Vẫn có thể chạy riêng theo hướng dẫn bàn giao cũ. Xem kết quả đã xuất không cần
Python đang chạy; chạy phân tích mới cần bộ xử lý. Không có cài dependency mới
trong đợt giao diện này.

## Luồng sử dụng

1. Chọn bộ dữ liệu ở thanh trên, hoặc xem **Nguồn dữ liệu** để kiểm tra xuất xứ.
2. Mở **Huấn luyện RL**. Chọn hồ sơ R1 hoặc phần thưởng có xét rủi ro.
3. Ứng dụng tự chuẩn bị các điểm đầu–mục tiêu hợp lệ. Chọn cặp cần kiểm tra,
   seed, số lượt huấn luyện và giới hạn bước rồi bấm **Chạy phân tích**.
4. Có thể chuyển trang khi đang chạy. Báo cáo mới dùng chung trong **So sánh**,
   **Điểm nghẽn**, **Khắc phục**, **Báo cáo**, đồng thời nêu rõ mã lượt chạy.
5. **Đồ thị tấn công** mặc định chỉ hiện đường được chọn. **Đường tấn công**
   trình bày các bước và bằng chứng. Chọn thuật toán rồi tải đường tương ứng.
6. Từ **Điểm nghẽn**, mở **Xem tác động** để sang đúng ứng viên khắc phục đã mô
   phỏng. Ứng viên chưa có kết quả được ghi rõ, không tự tạo số liệu.
7. **Báo cáo** tải CSV đánh giá từng seed, JSON nguồn hoặc CSV/HTML của lượt chạy
   mới. Mọi seed không thành công vẫn có mặt trong bảng và bản xuất.

Không yêu cầu người dùng chọn mã kịch bản hoặc bấm kết nối API. Nội bộ vẫn dùng
cấu hình đã được backend xác minh; không tự mở khả năng chạy cặp nguồn–đích tùy ý.
Hồ sơ rủi ro chưa đủ tham số được chặn; có thể chọn R1 để kiểm chứng chức năng.

## 11 trang được tích hợp

| Trang | Nội dung |
|---|---|
| Tổng quan | Counts thật, luồng làm việc và mức sẵn sàng dữ liệu |
| Nguồn dữ liệu | 7 bộ đã xuất, chọn dữ liệu và nguồn gốc/giới hạn |
| Đồ thị tấn công | Cytoscape, lọc/phóng to, đường đã chọn và nhãn theo phong cách |
| Đường tấn công | Q-learning/BFS/Dijkstra từ bằng chứng, các bước và nguồn quyền |
| Huấn luyện RL | Chạy Python thật, lịch sử R1 đã xuất, checkpoint rủi ro và seed |
| So sánh thuật toán | Các mục tiêu khác nhau, phần thưởng, rủi ro, thời gian và kết quả |
| Điểm nghẽn | Tên nguồn/đích dễ đọc, độ bao phủ mẫu và liên kết khắc phục |
| Khắc phục | Chọn ứng viên, số liệu trước–sau và đường thay thế |
| Báo cáo | CSV/JSON và báo cáo lượt chạy mới |
| Kiến trúc | Pipeline và phạm vi hiện tại |
| Cấu hình | Phong cách trình bày và thông tin phiên xem |

Graph tập trung bỏ mũi tên capability gốc trùng cặp với hành động để giảm rối;
quan hệ thành viên nhóm vẫn giữ. Chế độ toàn bộ vẫn hiển thị quan hệ gốc.
Lượt chạy mới chỉ được chấp nhận nếu báo cáo khớp điểm đầu, mục tiêu và hồ sơ.
Mã hành động phải khớp catalog đã xuất trước khi vẽ đường; không suy đoán một
chuỗi hành động khi catalog thiếu hoặc dữ liệu không đồng bộ.

## Kiểm chứng và bằng chứng

Tại `outputs/project_ui_integration/20261015T140841Z/`:

- Python regression: **203 passed**, bao gồm golden và kiểm tra gói public-demo.
- Frontend: **55 passed**; tăng 7 kiểm thử so với trước khi tích hợp.
- Typecheck, lint và build: đạt; xem nhật ký từng lệnh trong thư mục trên.
- Browser thật: mở đủ 11 trang, ba phong cách và màn hình hẹp; không ghi nhận
  ngoại lệ JavaScript. Thử liên kết từ điểm nghẽn sang đúng ứng viên khắc phục.
- Chạy Python thật qua giao diện: fixture SYNTHETIC_STEALTH, seed 43, 100 lượt,
  giới hạn 3 bước, RISK_UTILITY_V1 và gamma=1. Chuyển trang khi chạy vẫn nhận được
  kết quả, tải CSV/HTML và vẽ đúng từng mã hành động của báo cáo.
- Ở cấu hình thử ngân sách nhỏ này, Q-learning chọn **2 bước**, phần thưởng
  **21,2**, rủi ro mô hình **64%**; Dijkstra có đường 3 bước, phần thưởng
  **93,43588**. Kết quả chưa tối ưu được giữ nguyên. Đây là kiểm chứng tích hợp
  giao diện, không phải bằng chứng hội tụ hoặc ưu thế RL.
- Lệnh `run_app.py` đã được thử khởi động cả hai dịch vụ, kiểm tra phản hồi,
  thoát theo nhánh Ctrl+C, đóng cổng do nó mở và từ chối cổng đã bị chiếm.

`verification.json` ghi kiểm tra hash các file dữ liệu, lõi Python, tests Python,
configs và bản xuất UI có trước lượt này. Các thay đổi source giao diện được
liệt kê riêng. Không đổi reward, Q-key, Action Model hoặc golden.

Các nhóm file chính: layout và CSS/Tailwind; `AppearanceProvider`,
`ResearchProvider`, `RunAnalysisForm`; các trang hiện có; bộ đọc đường từ báo cáo;
`TrainingHistoryChart`; tests giao diện và `run_app.py`. Kế hoạch ở
`docs/PROJECT_UI_IMPLEMENTATION.md`.

## Giới hạn còn lại

- AD Lab cuối cùng vẫn chờ thu thập; ADSynth chưa thực nghiệm.
- Chưa có baseline Greedy độc lập. Đánh giá tham lam của bảng Q được ghi rõ.
- Kết quả mới được giữ khi chuyển trang trong cùng phiên ứng dụng. Tải lại toàn
  trang sẽ quay về bản xuất đã lưu; artifacts Python của lượt mới vẫn còn trên
  đĩa tại `outputs/api_jobs/`. Chưa có giao diện duyệt toàn bộ lịch sử tác vụ.
- Không tự ghi đè bản xuất graph bằng một lượt huấn luyện. Nếu thay dữ liệu,
  cần xuất lại graph/catalog tương ứng trước khi xem đường trên UI.
- Dữ liệu thật chưa có risk profile sẵn sàng sẽ không chạy hồ sơ rủi ro.

# Diễn tập demo

Dùng cho buổi diễn tập trên chính máy bảo vệ. Lúc này chưa có ai chạy thử trên máy đó; cần bấm giờ thật.

**Bối cảnh:** demo chỉ dùng hai trang. A3 không được dùng ở bất kỳ bước nào, kể cả fallback.

## Chuẩn bị (làm trước 15 phút)

```powershell
python run_app.py --check
$env:RLADPATH_DATA_ROOT = "$env:TEMP\rladpath_demo"
New-Item -ItemType Directory -Force $env:RLADPATH_DATA_ROOT | Out-Null
python run_app.py --open
```

| ZIP | Đường dẫn | Start | Goal | Goal mode |
|---|---|---|---|---|
| Chính (ADSynth) | `outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip` | `WS-00000` | `ENTERPRISE ADMINS` | `OBJECT_CONTROL` |
| Dự phòng (ADSynth) | `outputs/v2_1/graphs/seed2026102501/v21_dev_2026102501/converted/v21_dev_2026102501.zip` | `S-00060` | `ENTERPRISE ADMINS` | `OBJECT_CONTROL` |

Không có ZIP SharpHound thật nào ngoài lab A3 trong repo; `20261027001812_BloodHound.zip` cũng thuộc lab A3, không dùng.

## Luồng demo (khoảng 6 phút)

| # | Giờ đích | Thao tác | Câu nói |
|---:|---:|---|---|
| 1 | 0:00 | Mở http://127.0.0.1:5173/rl-final-results | "Đây là bằng chứng luận văn đã khóa. Trang chỉ đọc, kiểm mã băm trước khi hiển thị." |
| 2 | 0:30 | Chỉ 3 card, rồi bảng chính | "Mỗi ô ghi Q thắng, Q thua hoặc chưa xác nhận theo luật khóa trước kết quả." |
| 3 | 1:30 | Chỉ Expected return, cột so với Greedy | "Trung bình nghiêng về Q nhưng khoảng tin cậy chứa 0, nên **chưa xác nhận**." |
| 4 | 2:00 | Kéo xuống Điểm mạnh / Hạn chế, rồi ma trận thắng/thua | "Bên trái là chỗ Q thắng thật; bên phải là chỗ Q thua hoặc chưa xác nhận." |
| 5 | 2:40 | Bấm **Phân tích grounded-v2**, chọn ZIP chính | "Phần này chỉ minh họa pipeline trên **một task**, dữ liệu tổng hợp ADSynth." |
| 6 | 3:10 | Tìm và chọn Start, Goal, goal mode | "Em chọn điểm đầu và mục tiêu." |
| 7 | 3:40 | Bấm **Chạy phân tích** | "Hệ thống train Q bằng đúng cấu hình đã freeze, 50.000 episode. Tiến độ báo theo giai đoạn." |
| 8 | 4:00 | Chỉ 3 card, đường đi, choke top-3, dòng **cache miss** | "**Đây là một task, không phải kết luận nghiên cứu.** Choke point đo trên bản sao graph." |
| 9 | 4:50 | Bấm **Phân tích task khác**, chọn lại đúng ZIP, cùng start/goal, chạy | "Cùng dataset, cấu hình và seed: dòng này giờ ghi **cache hit**, không train lại, số liệu giữ nguyên." |
| 10 | 5:20 | Kéo xuống **Lịch sử**, bấm **Mở** một lượt | "Mọi lượt được lưu lại và mở lại được." |
| 11 | 5:40 | Bấm **Xuất MD** | "Xuất được dạng JSON, CSV và Markdown." |

Thời gian train của task này đo trong UAT: khoảng 2 s; cả lượt khoảng 3 s. Hãy đo lại trên máy bảo vệ.

## Cách đọc nhãn thắng/thua

| Nhãn | Nghĩa | Không được hiểu là |
|---|---|---|
| ✓ Q thắng | Nghiêng về Q, KTC 95% không chứa 0, ≥ 6/10 nhóm | Q tốt hơn ở mọi điều kiện |
| ✗ Q thua | KTC nằm hẳn về phía đối thủ, đối thủ tốt hơn ≥ 6/10 nhóm | Q vô dụng |
| ? Chưa xác nhận | Các trường hợp còn lại | Hòa, hoặc Q thắng nhẹ |

## Khi có sự cố

Không dùng A3 trong mọi trường hợp.

| Sự cố | Làm gì | Câu nói |
|---|---|---|
| Backend lỗi ("Backend unavailable") | Thử khởi động lại một lần, không quá 30 giây. Nếu vẫn lỗi: mở `figures/fig_win_loss_matrix.png`, `tables/TABLE_MAIN_BENCHMARK.md`, rồi ảnh `release_uat_v1/screenshots/` | "Máy demo đang có sự cố. Đây là ảnh từ lần UAT, và bằng chứng luận văn không phụ thuộc vào trang này." |
| Train hoặc phân tích lỗi | Đọc mã lỗi. `no_path`, `invalid_goal`: kiểm tra start/goal/goal mode. Sau đó thử ZIP dự phòng. Cuối cùng mở lượt đã chạy trong Lịch sử, hoặc ảnh `uat08_06_completed.png` | "Phân tích trực tiếp đang lỗi với mã này. Phần này chỉ là minh họa pipeline; kết quả nghiên cứu nằm ở trang bằng chứng." |
| `evidence_changed`, `frozen_config_violated` | Dừng demo trang đó; chuyển sang `tables/` và `figures/`; kiểm tra sau buổi bảo vệ. Không sửa hash | "Hệ thống đang báo sai lệch so với bản đã khóa, nên em không trình bày số từ trang này." |
| Upload báo trùng | Không phải lỗi: giao diện tự dùng lại dataset | — |
| Hỏi về A3 | Trả lời ngắn | "Dữ liệu lab A3 chỉ giữ làm lịch sử, không dùng trong demo hay UAT cuối. Vì vậy em chưa UAT trên SharpHound thật ngoài A3." |

Đường dẫn trong bảng tính từ `outputs/review3/rl_final_integration_v1/`.

## Sau demo

Làm theo `outputs/review3/rl_final_integration_v1/release_uat_v1/POST_DEMO_CLEANUP.md`.

## Câu không được nói

Q thắng toàn diện; Q luôn tốt hơn; Q tối ưu; Q thắng Greedy về return hoặc P(goal); Q tốt hơn Dijkstra trọng số xác suất; hệ thống đã sẵn sàng triển khai thật; xác suất phát hiện là số đo thực tế; remediation đã áp dụng trên AD thật; dùng số một task làm kết luận.

# Kịch bản demo trước hội đồng (khoảng 6 phút)

Chỉ dùng hai trang: `/rl-final-results` và `/grounded`. **Không dùng A3 ở bất kỳ bước nào, kể cả fallback.**

Lệnh khởi động và chi tiết kỹ thuật: `outputs/review3/rl_final_integration_v1/release_uat_v1/DEMO_RUNBOOK.md`. Làm `PRE_DEMO_CHECKLIST.md` (cùng thư mục) trước buổi bảo vệ.

**Dataset:** `outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip` (ADSynth, dữ liệu tổng hợp, ngoài A3).

## Kịch bản bình thường

| # | Thời lượng | Thao tác | Câu nói |
|---:|---:|---|---|
| 1 | 30 s | Mở http://127.0.0.1:5173/rl-final-results | "Đây là bằng chứng luận văn đã khóa. Trang chỉ đọc, và kiểm mã băm trước khi hiển thị." |
| 2 | 60 s | Chỉ 3 card return, rồi bảng chính | "Q 50,56; Dijkstra ít hop 37,79; Greedy topology 42,81. Mỗi ô ghi Q thắng, Q thua hoặc chưa xác nhận theo luật đã khóa." |
| 3 | 30 s | Chỉ dòng Expected return, cột so với Greedy | "Return so với Greedy là **chưa xác nhận**, vì khoảng tin cậy chứa 0. Em không gọi đây là thắng." |
| 4 | 40 s | Kéo xuống Điểm mạnh / Hạn chế, rồi Hình | "Bên trái là chỗ Q thắng thật, bên phải là chỗ Q thua hoặc chưa xác nhận." Mở ma trận thắng/thua. |
| 5 | 30 s | Bấm **Phân tích grounded-v2**, chọn ZIP | "Phần này chỉ minh họa pipeline trên một task. Dataset là ADSynth, dữ liệu tổng hợp." |
| 6 | 30 s | Tìm `WS-00000`, chọn **Start**; tìm `ENTERPRISE ADMINS`, chọn **Goal**; goal mode `OBJECT_CONTROL` | "Em chọn điểm đầu và mục tiêu." |
| 7 | 20 s | Bấm **Chạy phân tích**, chỉ thanh tiến độ | "Hệ thống train Q bằng đúng cấu hình đã freeze, 50.000 episode. Task nhỏ này mất vài giây; tiến độ báo theo giai đoạn." |
| 8 | 50 s | Chỉ 3 card, đường đi, choke top-3 | "Ba phương pháp, cùng một evaluator. **Đây là một task, không có khoảng tin cậy, không phải kết luận nghiên cứu.** Choke point đo trên bản sao graph." |
| 9 | 30 s | Bấm **Phân tích task khác**, chọn lại đúng ZIP và cùng start/goal, chạy | "Cùng dataset, cấu hình và seed. Dòng Train / cache giờ ghi cache hit, không train lại, số liệu giữ nguyên." |
| 10 | 30 s | Kéo xuống **Lịch sử**, bấm **Mở** một lượt, bấm **Xuất MD** | "Mọi lượt được lưu lại và xuất được dạng JSON, CSV, Markdown." |

Thời gian train của bước 7 đo trong UAT trên task này: khoảng 2 s; cả lượt khoảng 3 s. Hãy đo lại trên máy bảo vệ trong lúc diễn tập.

## Fallback nếu backend lỗi

Dấu hiệu: góc trên ghi "Backend unavailable", hoặc trang báo không kết nối được.

1. Thử khởi động lại một lần (`Ctrl+C`, rồi lệnh trong runbook). Không dành quá 30 giây.
2. Nếu vẫn lỗi, chuyển sang file đã khóa:
   - `outputs/review3/rl_final_integration_v1/figures/fig_win_loss_matrix.png`
   - `outputs/review3/rl_final_integration_v1/tables/TABLE_MAIN_BENCHMARK.md`
3. Minh họa giao diện bằng ảnh UAT: `outputs/review3/rl_final_integration_v1/release_uat_v1/screenshots/uat08_15_evidence_desktop.png` và `uat08_13_cache_hit.png`.
4. **Câu nói:** "Máy demo đang có sự cố. Đây là ảnh chụp từ lần UAT, và bằng chứng luận văn không phụ thuộc vào trang này."

## Fallback nếu train hoặc phân tích lỗi

Dấu hiệu: trang báo lỗi kèm mã, hoặc thanh tiến độ đứng quá lâu.

1. Đọc mã lỗi. Nếu `no_path` hoặc `invalid_goal`: kiểm tra lại start, goal, goal mode.
2. Thử ZIP dự phòng, cũng là ADSynth: `outputs/v2_1/graphs/seed2026102501/v21_dev_2026102501/converted/v21_dev_2026102501.zip`, Start `S-00060`, Goal `ENTERPRISE ADMINS`.
3. Nếu vẫn lỗi, mở lại lượt đã chạy lúc diễn tập trong bảng **Lịch sử** (nếu vẫn dùng cùng data root). Nói rõ đó là lượt đã chạy trước.
4. Nếu không có lịch sử, dùng ảnh `uat08_06_completed.png` và `uat08_13_cache_hit.png`. Vẫn giữ trang `/rl-final-results` là nội dung chính.
5. **Câu nói:** "Phân tích trực tiếp đang lỗi với mã này. Phần này chỉ là minh họa pipeline; kết quả nghiên cứu nằm ở trang bằng chứng."

Nếu mã lỗi là `evidence_changed` hoặc `frozen_config_violated`: **dừng demo trang đó**, chuyển sang `tables/` và `figures/`, nói rõ hệ thống đang báo sai lệch, và kiểm tra sau buổi bảo vệ. Không sửa hash.

## Câu phải nói

- "Trang phân tích là minh họa một task, không phải kết quả nghiên cứu."
- "Dataset này là ADSynth, dữ liệu tổng hợp."
- "Choke point là kiểm chứng phản thực tế trên bản sao graph, không sửa AD thật."
- "Return so với Greedy topology là chưa xác nhận."
- "Khi xác suất đã biết đầy đủ, Dijkstra trọng số xác suất tốt hơn Q về return."
- "Đây là nguyên mẫu nghiên cứu."

## Câu không được nói

- Q thắng toàn diện, Q luôn tốt hơn, Q tối ưu.
- Q thắng Greedy về return hoặc P(goal).
- Q tốt hơn Dijkstra trọng số xác suất.
- Q luôn nhanh hơn. (Phải nêu điều kiện: chỉ khi Dijkstra phải lập đường.)
- Hệ thống đã sẵn sàng triển khai thật.
- Xác suất phát hiện này là số đo thực tế.
- Remediation đã áp dụng trên AD thật.
- Trên demo Q cao hơn, vậy Q tốt hơn. (Không dùng số một task để kết luận.)

## Nếu hội đồng hỏi về A3

"Dữ liệu lab A3 được giữ làm lịch sử và không dùng trong demo hay UAT cuối. ZIP thật còn lại cũng thuộc lab đó nên cũng bị loại. Vì vậy em chưa UAT trên SharpHound thật ngoài A3, đây là hạn chế em đã ghi."

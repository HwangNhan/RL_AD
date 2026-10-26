# Bảng thuật ngữ RL-ADPath (EN–VI)

Ví dụ lấy từ run `bb3f3f65…` (entry `EX01U2`, target `EX01HVCOMPUTER`).

| Thuật ngữ | Tiếng Việt | Định nghĩa một câu | Ví dụ trong dự án |
|---|---|---|---|
| SharpHound | (công cụ thu thập) | Công cụ thu thập quan hệ Active Directory ra các file JSON trong ZIP. | `v22_ext_2026102701.zip` |
| Dataset | Bộ dữ liệu | Snapshot ZIP đã kiểm tra và đăng ký trong registry. | `UP_b42ac29a68ae4e9a` |
| SHA-256 | Mã băm | Dấu vân tay nội dung; chống trùng và kiểm file nguyên vẹn. | `c35f66d8…be4f` |
| Staging / atomic commit | Vùng tạm / commit nguyên tử | Nhập vào thư mục tạm rồi đổi tên một lần để không có dữ liệu nửa chừng. | `.staging-UP_xxx` → thư mục thật |
| Capability graph | Đồ thị khả năng | Đồ thị "ai làm được gì lên ai" từ SharpHound. | 1147 node, 5628 edge |
| Action | Hành động | Một bước tấn công mô hình hóa có xác suất thành công/phát hiện/chi phí. | `WriteOwner`, `AdminTo` |
| Entry / Target | Điểm vào / Mục tiêu | Principal xuất phát / đối tượng cần chiếm. | EX01U2 → EX01HVCOMPUTER |
| Goal mode | Chế độ đích | Cách xác định "đã tới đích". | `OBJECT_CONTROL` |
| Horizon | Chân trời (số bước tối đa) | Giới hạn bước của một episode. | 8 |
| Auto task selection | Tự chọn task | Chọn cặp entry/target chỉ bằng cấu trúc và enumeration chính xác, không đọc kết quả RL. | selector `auto-task-selection-v2-stratified` |
| Structural prescreen | Sàng lọc cấu trúc | Xếp hạng nhanh cặp bằng đặc trưng topo không nhãn. | 452 cặp prescreen, 41,5 s |
| Exact enumeration | Liệt kê chính xác | Duyệt đủ mọi đường tối thiểu trong horizon. | 2 route |
| `complete_reachable` | Duyệt xong, có đường | Kết luận chắc chắn có đường. | cặp được chọn |
| `complete_unreachable` | Duyệt xong, không đường | Chứng minh không đường trong horizon. | sau khi gỡ M→M2: 0 đường |
| `inconclusive_timeout` / `_max_states` | Chưa kết luận (hết giờ / hết trạng thái) | **Không** có nghĩa là không có đường. | 8 cặp trong run |
| Choke point | Nút thắt | Phụ thuộc mà mọi đường đều qua; gỡ thì hết đường. | M→M2 WriteOwner |
| Hard choke point | Nút thắt cứng | Coverage 1,0 **và** counterfactual `complete_unreachable`. | 2 trong run |
| Coverage | Độ phủ | Tỉ lệ đường tối thiểu đi qua candidate. | G1→C1: 0,5 |
| Counterfactual | Phản thực | Gỡ candidate trên **bản sao** đồ thị rồi kiểm lại. | `paths_after_removal = 0` |
| Ground truth | Chân lý đối chứng | Nhãn nút thắt từ enumeration + counterfactual, không từ RL. | `ground_truth_status: complete` |
| Adaptive opportunity gate | Cổng cơ hội thích nghi | Kiểm tra task có chỗ chính sách thích nghi thật sự khác kế hoạch tĩnh không. | pass, gap 8,49 |
| Policy switch state | Trạng thái đổi chính sách | Trạng thái mà hành động tối ưu DP khác Dijkstra tĩnh. | 239 |
| Occupancy | Độ chiếm | Xác suất chính sách tối ưu ghé trạng thái đó. | ≥ 0,01 |
| Regret | Hối tiếc | Thiệt giá trị khi đi theo hành động tĩnh. | ≥ 0,1 |
| Adaptive value gap | Khoảng giá trị thích nghi | V_DP − V_Dijkstra tĩnh tại trạng thái đầu. | 66,93 − 58,44 = 8,49 |
| Tri-state verdict | Phán quyết ba trạng thái | True / False / None (chưa kết luận). | `pass: None` khi hết giờ |
| `analysis_level` | Mức phân tích | adaptive_comparison / path_and_choke_point / unreachable / inconclusive. | `adaptive_comparison` |
| Q-learning | Học Q | RL dạng bảng học giá trị Q(s,a) từ tương tác. | Candidate C |
| State / Action / Reward | Trạng thái / Hành động / Phần thưởng | Thành phần MDP. | alert level, WriteOwner, +100 khi tới đích |
| Alert level | Mức cảnh báo | Số lần bị phát hiện cộng dồn; ≥ 3 thì bị chặn. | ngưỡng 3 |
| Retryable | Có thể thử lại | Hành động thất bại vẫn thử lại được. | WriteOwner có; AdminTo không |
| Epsilon-greedy | Tham lam-ε | Với xác suất ε chọn ngẫu nhiên, còn lại chọn Q lớn nhất. | 1,0 → 0,05, ×0,999/episode |
| Visit-based alpha | Alpha theo số lần thăm | α/√số lần thăm (s,a). | α = 0,5 |
| Gamma | Hệ số chiết khấu | Trọng số tương lai. | 1,0 |
| Reverse episode replay | Replay ngược episode | Cập nhật lại các bước của episode theo thứ tự ngược. | 1 lượt |
| Seed | Hạt giống ngẫu nhiên | Giá trị khởi tạo RNG; dùng nhiều seed để giảm may rủi. | 21–25 |
| Candidate C | Ứng viên C | Bộ siêu tham số đã đóng băng được chọn theo quy tắc cam kết trước. | 10.000 episode |
| Exact DP / oracle | DP chính xác / "tiên tri" (cận trên) | Chính sách tối ưu giải chính xác; cận trên, không phải đối thủ phải thắng. | 66,93 |
| Q/DP | Tỉ lệ Q trên DP | Giá trị kỳ vọng của Q chia cho DP; **không phải accuracy**. | 0,989531 |
| Exact evaluation | Đánh giá chính xác | Tính kỳ vọng theo phân phối, không lấy mẫu Monte Carlo. | `exact_expectation_same_environment` |
| BFS | Duyệt theo chiều rộng | Chọn đường ít hop nhất. | 58,44 |
| Static Dijkstra | Dijkstra tĩnh | Đường chi phí thấp nhất tính ở alert 0. | 58,44 |
| Replanning Dijkstra | Dijkstra lập lại | Tính lại đường sau mỗi quan sát. | 63,43 |
| Win/Tie/Loss | Thắng/Hòa/Thua | So Q với từng baseline theo seed, dung sai 1e-9. | 5/0/0 |
| Replay validation | Kiểm tra phát lại | Chạy lại chuỗi hành động trên môi trường để chắc hợp lệ. | `replayValid: true` |
| Convergence (stability) | Hội tụ / ổn định | Chẩn đoán biên độ 3 checkpoint cuối; **không** là chứng minh. | `stability_not_observed_all_seeds` |
| Policy freezing | Đóng băng chính sách | Cố định chính sách tham lam trước khi đánh giá. | — |
| Risk matrix | Ma trận rủi ro | Bảng p0, s, retry… cho mỗi hành động. | AdminTo p0 0,15, s 3,0 |
| Detection formula | Công thức phát hiện | p = clip(p0·(1+s·alert), 0, 0,95). | 0,15 → 0,60 → 0,95 |
| Calibrated = false | Chưa hiệu chỉnh | Số liệu là giả định thiết kế, không đo từ SOC. | toàn bộ bảng rủi ro |
| Graph clone | Bản sao đồ thị | Bản sao trong bộ nhớ dùng cho gỡ thử; AD thật không đổi. | `source_graph_unchanged: true` |
| Remediation simulation | Mô phỏng khắc phục | Đếm đường còn lại sau khi gỡ dependency trên clone. | 2 → 0 |
| Freeze hash | Hash đóng băng | Hash cấu hình risk/Q khóa trước khi chạy. | `2b274b39…`, `56b4205c…` |
| Amendment | Phụ lục sửa đổi | Cơ chế có hash để sửa file bị khóa một cách có kiểm chứng. | `A1_screening_budget_v1` |
| Worker / watchdog | Tiến trình chạy / chó giữ nhà | Subprocess chạy phân tích / luồng cắt khi quá hạn. | 900 s |
| Neo4j bridge | Cầu Neo4j | Xuất bundle đồ thị offline; chỉ đồng bộ DB khi bật. | `bundle_ready_not_connected` |
| Demo vs Research Mode | Chế độ Demo / Nghiên cứu | Demo ẩn chi tiết kỹ thuật; Research hiện hash đầy đủ. | công tắc trên topbar |

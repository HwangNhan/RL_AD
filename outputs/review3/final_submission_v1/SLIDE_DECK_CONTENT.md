# Nội dung slide bảo vệ

18 slide, tổng lời nói khoảng 13–15 phút. Đường dẫn hình tính từ `outputs/review3/rl_final_integration_v1/`.

**Quy ước trên slide:** Q = Q-learning C5; "Dijkstra" = Dijkstra ít hop; "Greedy" = Greedy topology, trừ khi ghi rõ −ln(ps). Không đưa quá 3 con số vào phần nói của mỗi slide.

---

## Slide 1. Tên đề tài

- **Nội dung:** `[Tên đề tài chính thức]`; RL-ADPath: Q-learning cho đường tấn công và choke point Active Directory; họ tên, GVHD, ngày bảo vệ.
- **Hình/bảng:** không.
- **Nguồn:** không.
- **Lời nói (30 s):** Kính chào hội đồng. Em xin trình bày đồ án về việc dùng Q-learning để phân tích đường tấn công trong Active Directory. Toàn bộ thí nghiệm chạy trên graph mô phỏng. Hệ thống dự đoán và xếp hạng choke point, không thực hiện thay đổi nào trên hệ thống thật.

## Slide 2. Bài toán Active Directory

- **Nội dung:** kẻ tấn công leo quyền qua chuỗi quan hệ; mỗi bước có thể thành công, thất bại hoặc bị phát hiện; người phòng thủ cần biết nên ưu tiên quan hệ nào.
- **Hình/bảng:** sơ đồ tự vẽ: user → group → Domain Admins.
- **Nguồn:** tự vẽ.
- **Lời nói (40 s):** Trong Active Directory, kẻ tấn công thường không vào thẳng quyền cao nhất mà đi qua một chuỗi quan hệ giữa các đối tượng. Mỗi bước không chắc chắn: có thể thành công, thất bại, hoặc bị phát hiện và kết thúc. Với người phòng thủ, câu hỏi thực tế là: nếu chỉ xử lý được vài quan hệ, nên ưu tiên quan hệ nào.

## Slide 3. Hạn chế của đường ngắn nhất truyền thống

- **Nội dung:** đường ngắn nhất giả định đường đi tĩnh; không tính thất bại, phát hiện; không có phản ứng sau failure.
- **Hình/bảng:** sơ đồ tự vẽ: một đường bị failure, Dijkstra dừng, policy chọn nhánh khác.
- **Nguồn:** tự vẽ.
- **Lời nói (40 s):** Công cụ truyền thống tìm đường ít bước nhất. Đường đó được lập một lần và không thay đổi. Nếu một bước thất bại, kế hoạch đổ vỡ. Nó cũng không phân biệt một bước dễ bị phát hiện với một bước an toàn. Từ đó có câu hỏi: một policy học từ trải nghiệm có làm tốt hơn không, khi không biết trước xác suất?

## Slide 4. Mục tiêu nghiên cứu

- **Nội dung:** RQ1: Q-learning có tốt hơn baseline truyền thống về chất lượng tấn công mô phỏng không? RQ2: occupancy của policy có xếp hạng choke point tốt hơn không? Phạm vi: mô phỏng, không sửa AD thật.
- **Hình/bảng:** không.
- **Nguồn:** không.
- **Lời nói (35 s):** Đồ án có hai câu hỏi. Thứ nhất, Q-learning có đạt kết quả tốt hơn hai baseline truyền thống không. Thứ hai, policy học được có giúp xếp hạng choke point tốt hơn không. Em đánh giá bằng holdout tách biệt, với luật thống kê khóa trước khi xem kết quả.

## Slide 5. Kiến trúc pipeline

- **Nội dung:** ZIP SharpHound → kiểm tra an toàn → graph và action → Q C5 / Dijkstra / Greedy → đánh giá chính xác → choke top-3 → lịch sử và xuất file.
- **Hình/bảng:** sơ đồ tự vẽ theo chuỗi trên.
- **Nguồn:** `release_uat_v1/DEMO_RUNBOOK.md`.
- **Lời nói (40 s):** Pipeline bắt đầu từ file SharpHound, được kiểm tra an toàn rồi chuyển thành graph và tập action. Ba phương pháp chạy trên cùng một bài toán. Điểm quan trọng là chúng được đánh giá bằng cùng một evaluator chính xác trên MDP, nên kết quả so được với nhau và tái lập được.

## Slide 6. Mô hình MDP

- **Nội dung:** state: quyền đang có, edge đã thất bại, số bước còn lại; action: edge khả dụng; ba kết quả: thành công / thất bại / bị phát hiện; horizon H = d* + 1.
- **Hình/bảng:** bảng 3 kết quả và hệ quả.
- **Nguồn:** `THESIS_CHAPTER_3_4_FINAL.md`, mục C.
- **Lời nói (45 s):** Bài toán được mô hình thành MDP. State gồm các quyền đang có, các edge đã thất bại và số bước còn lại. Mỗi action cho một trong ba kết quả. Thất bại thì episode tiếp tục nhưng edge đó bị chặn. Bị phát hiện thì kết thúc ngay. Horizon bằng khoảng cách ngắn nhất cộng một.

## Slide 7. Reward và nguồn

- **Nội dung:** R = −1 + 100·I(goal) − 50·I(detected); ròng: −1, +99, −51; hệ số theo Rigaki et al. 2024 (NetSecGame); pf, pd ~ U(0; 0,2) theo Goel et al. 2022; là giả định mô phỏng.
- **Hình/bảng:** `tables/TABLE_REWARD_OUTCOMES.md`.
- **Nguồn:** `tables/TABLE_REWARD_OUTCOMES.md`; `configs/reward_profile_rigaki_goel_v1_pilot.yaml`.
- **Lời nói (50 s):** Reward gồm chi phí mỗi bước, thưởng khi tới mục tiêu và phạt khi bị phát hiện. Hệ số lấy từ Rigaki và cộng sự, trong môi trường an ninh mạng NetSecGame. Mô hình xác suất theo Goel và cộng sự, cho graph Active Directory. Giá trị +99 và −51 là giá trị ròng suy ra từ công thức. Em nói rõ: đây là giả định mô phỏng có công bố, không phải chi phí hay xác suất đo được.

## Slide 8. Q-learning C5

- **Nội dung:** tabular; 50.000 episode; α = 0,5/√n; γ = 1; ε 1,0 → 0,4; count-based; reverse replay; goal-aware filter; đã freeze.
- **Hình/bảng:** `figures/fig_q_convergence.png`.
- **Nguồn:** `configs/grounded_v2_c5_freeze.yaml`.
- **Lời nói (50 s):** Phương pháp chính là Q-learning dạng bảng với goal-aware filter. Filter chỉ giữ các action còn có thể tới mục tiêu theo topology, không đọc xác suất. Vì vậy em gọi đây là Q có filter, không phải Q thuần. Cấu hình được freeze trước holdout. Đường hội tụ cho thấy return vẫn tăng ở 50.000 episode, tức policy chưa bão hòa.

## Slide 9. Hai baseline truyền thống

- **Nội dung:** Dijkstra ít hop: cost = 1, lập đường một lần, dừng khi failure. Greedy topology: chọn successor gần goal nhất, chọn lại sau failure. Cả hai không đọc xác suất.
- **Hình/bảng:** `tables/TABLE_METHOD_INFORMATION.md`.
- **Nguồn:** `tables/TABLE_METHOD_INFORMATION.md`.
- **Lời nói (40 s):** Hai baseline đúng theo đề cương đều là truyền thống, chỉ dùng topology. Dijkstra có mỗi edge cost bằng một và dừng khi gặp failure. Greedy chọn bước gần mục tiêu nhất và chọn lại được sau failure, nên là đối thủ khó hơn về mặt phản ứng. Không baseline nào đọc xác suất.

## Slide 10. Thiết kế đánh giá

- **Nội dung:** 41 entry × 3 manifest; seed 101–105; 615 run Q; 10 nhóm cấu trúc; dev tách khỏi holdout; luật thắng: nghiêng về Q + KTC 95% không chứa 0 + ≥ 6/10 nhóm.
- **Hình/bảng:** bảng development và holdout.
- **Nguồn:** `THESIS_CHAPTER_3_4_FINAL.md`, mục G, H.
- **Lời nói (50 s):** Em tách development và holdout, không có entry chung. Mọi lựa chọn phương pháp chỉ dùng development. Một chỉ số chỉ được gọi là Q thắng khi đạt đủ ba điều kiện khóa trước. Nếu không đạt, em ghi "chưa xác nhận", kể cả khi trung bình đang nghiêng về Q. Các số em trình bày tiếp theo đều theo luật này.

## Slide 11. Kết quả return, P(goal), P(detected)

- **Nội dung:** return 50,56 / 37,79 / 42,81; P(goal) 0,643 / 0,527 / 0,601; P(detected) 0,204 / 0,250 / 0,289. Q thắng Dijkstra cả ba. So với Greedy: chỉ P(detected) được xác nhận.
- **Hình/bảng:** `figures/fig_expected_return.png`, `figures/fig_win_loss_matrix.png`.
- **Nguồn:** `tables/TABLE_MAIN_BENCHMARK.md`.
- **Lời nói (55 s):** So với Dijkstra ít hop, Q thắng cả ba chỉ số, return cao hơn 12,77 điểm và tốt hơn ở cả mười nhóm. So với Greedy, Q có xác suất bị phát hiện thấp hơn. Nhưng em nhấn mạnh: return so với Greedy tuy cao hơn 7,75 điểm, khoảng tin cậy vẫn chứa 0, nên chưa xác nhận. Đổi lại, Q dùng nhiều action hơn cả hai baseline.

## Slide 12. Choke point

- **Nội dung:** top-3 theo occupancy, gỡ trên bản sao graph, đo lại bằng DP. ΔV 22,79 so với 18,30; ΔP(goal) 0,234 so với 0,208; coverage 0,538 so với 0,300. Đây là phản thực tế.
- **Hình/bảng:** `figures/fig_choke_delta.png`, `figures/fig_alternative_coverage.png`.
- **Nguồn:** `tables/TABLE_CHOKE_RESULTS.md`.
- **Lời nói (50 s):** Mỗi phương pháp chọn ba edge nó đi qua nhiều nhất. Em gỡ chúng trên bản sao graph và đo lại attacker tối ưu. Top-3 của Q làm giảm giá trị attacker nhiều hơn và trúng tuyến tối ưu nhiều hơn cả hai baseline. Thanh lỗi trên hình rộng vì các nhóm khác nhau nhiều; kết luận dựa trên chênh lệch ghép cặp. Em không áp dụng gì lên AD thật.

## Slide 13. Latency và RAM

- **Nội dung:** cold: Q 0,0095 s, Dijkstra 0,251 s. Cached: Dijkstra 0,035 µs, 145 byte. Warm: Q 65 µs, Greedy 36 ms. RAM lạnh Greedy 0,25 MiB. Train Q khoảng 40 s.
- **Hình/bảng:** `figures/fig_latency.png`, `figures/fig_serving_ram.png`.
- **Nguồn:** `tables/TABLE_PRACTICAL_TRADEOFFS.md`.
- **Lời nói (45 s):** Về hiệu năng, kết quả phụ thuộc điều kiện. Q nhanh hơn Dijkstra chỉ khi Dijkstra phải lập đường từ đầu. Khi đường đã lưu, Dijkstra nhanh hơn và nhẹ hơn rõ rệt. Greedy dùng ít RAM hơn Q. Q nhanh hơn Greedy ở mỗi quyết định warm, nhưng phải trả chi phí train khoảng 40 giây mỗi task.

## Slide 14. Đối chứng mạnh

- **Nội dung:** Dijkstra −ln(ps) biết xác suất: return 54,07 so với Q 50,56; thắng cả ba chỉ số choke; DP oracle 60,39 là cận trên. Không thuộc baseline chính.
- **Hình/bảng:** bảng rút gọn từ `THESIS_CHAPTER_3_4_FINAL.md`, mục M.
- **Nguồn:** `outputs/review3/R3_FINAL_RL_RESULTS.md`; `outputs/reward_reference_v2_grounded/final_evaluation_v1/complete_benchmark.csv`.
- **Lời nói (50 s):** Em chủ động trình bày phần này. Nếu xác suất từng edge đã biết đầy đủ, Dijkstra trọng số xác suất cho return cao hơn Q và cũng tốt hơn về choke point. Q không thay thế được planner biết đủ xác suất. Đóng góp của Q nằm ở trường hợp không biết trước xác suất. DP chỉ là cận trên để tham chiếu. Baseline truyền thống được thêm sau holdout để khớp đề cương; việc này được công khai.

## Slide 15. Giao diện và demo

- **Nội dung:** `/rl-final-results`: bằng chứng đã khóa, kiểm SHA. `/grounded`: upload ADSynth, chạy ba phương pháp trên một task, cache, lịch sử, xuất file. UAT 120/120 và 50/50.
- **Hình/bảng:** `release_uat_v1/screenshots/uat08_15_evidence_desktop.png`, `release_uat_v1/screenshots/uat08_13_cache_hit.png`.
- **Nguồn:** `release_uat_v1/UAT_REPORT.md`.
- **Lời nói (40 s):** Kết quả được tích hợp thành hai trang. Một trang hiển thị bằng chứng đã khóa. Một trang chạy pipeline trên dataset ADSynth. Em phân biệt rõ: số trên trang phân tích là minh họa một task, không phải kết luận nghiên cứu. Em sẽ demo ngắn nếu hội đồng cho phép.

## Slide 16. Hạn chế

- **Nội dung:** nhiều action hơn; cần train; thua khi đường lưu sẵn; Greedy ít RAM hơn; không thắng Dijkstra −ln(ps); return so với Greedy chưa xác nhận; UAT cuối dùng ADSynth, chưa UAT trên SharpHound thật ngoài A3; reward và xác suất là giả định; phụ thuộc manifest.
- **Hình/bảng:** `tables/TABLE_RL_LIMITATIONS.md`.
- **Nguồn:** `tables/TABLE_RL_LIMITATIONS.md`; `THESIS_CHAPTER_3_4_FINAL.md`, mục O, P.
- **Lời nói (55 s):** Em xin nêu các hạn chế chính. Dữ liệu là tổng hợp, một graph, một mục tiêu. Reward và xác suất là giả định mô phỏng. Baseline được căn chỉnh sau holdout, nên có rủi ro thiên lệch; em đã khóa định nghĩa trước kết quả mới và giữ nguyên kết quả cũ. Em cũng chưa kiểm thử sản phẩm trên SharpHound thật ngoài lab A3. Đây là nguyên mẫu nghiên cứu, không phải sản phẩm vận hành.

## Slide 17. Kết luận

- **Nội dung:** Q hơn Dijkstra ít hop về return, P(goal), P(detected). Q xếp hạng choke point tốt hơn hai baseline truyền thống. So với Greedy, P(detected) được xác nhận, return chưa. Có chi phí: action, train. Không thắng khi xác suất đã biết.
- **Hình/bảng:** `figures/fig_win_loss_matrix.png`.
- **Nguồn:** `THESIS_CHAPTER_3_4_FINAL.md`, mục Q.
- **Lời nói (45 s):** Tóm lại, khi không biết trước xác suất, Q-learning có filter cho kết quả tốt hơn Dijkstra ít hop trên holdout, và xếp hạng choke point tốt hơn hai baseline truyền thống. Lợi thế có điều kiện và có chi phí. Khi xác suất đã biết, planner dùng xác suất vẫn tốt hơn. Em xin hết, xin cảm ơn hội đồng.

## Slide 18. Q&A

- **Nội dung:** Cảm ơn; đường dẫn tài liệu; slide dự phòng: bảng đầy đủ.
- **Hình/bảng:** `tables/TABLE_MAIN_BENCHMARK.md` (dự phòng).
- **Nguồn:** `DEFENSE_QA.md`.
- **Lời nói (khoảng 30 s):** Em xin nhận câu hỏi. Nếu cần, em có thể mở bảng đầy đủ với khoảng tin cậy và số nhóm thắng, hòa, thua cho từng chỉ số.

# Hỏi – đáp bảo vệ RL-ADPath (46 câu)

> Số liệu từ run thật `bb3f3f65…` (Q/DP 0,9895; 2 route; 2 hard choke; 5 seed). Mọi câu trả lời bám theo code/config hiện tại; chi tiết ở [RL_ADPATH_COMPLETE_WALKTHROUGH.md](RL_ADPATH_COMPLETE_WALKTHROUGH.md).

## A. Động cơ và thiết kế

**1. Vì sao dùng RL?** Khi bị phát hiện hoặc thất bại, giá trị của một tuyến thay đổi theo trạng thái (mức cảnh báo, hành động đã hỏng). Kế hoạch tĩnh không phản ứng được; RL học chính sách theo trạng thái. Trong run: Q 66,23 so với Dijkstra tĩnh 58,44.

**2. Sao không dùng Dijkstra là đủ?** Dijkstra tĩnh tính chi phí ở alert 0 nên không thấy AdminTo trở nên rất rủi ro khi alert tăng (0,15 → 0,60). Nó vẫn là baseline; Dijkstra lập kế hoạch lại (63,43) gần hơn nhưng vẫn thấp hơn Q.

**3. DP đã tối ưu, vậy sao cần Q-learning?** DP cần mô hình đầy đủ và giải chính xác; ở đây là oracle để **đo** Q. Q-learning là phương pháp học từ tương tác, không cần mô hình chuyển trạng thái tường minh khi mở rộng; DP chỉ khả thi trên lát nhỏ (≤300.000 state).

**4. Nguồn của mô hình rủi ro?** Bảng thiết kế `configs/v2_2_action_risk.yaml`, `calibrated: false`. MITRE/Event ID chỉ là nhãn tham chiếu. Không đo từ SOC thật.

**5. Có dùng AD thật không?** Không. Chỉ đọc file ZIP SharpHound; không kết nối AD, không chạy hành động.

**6. Có thay đổi AD thật không?** Không. Mô phỏng khắc phục chạy trên graph clone trong bộ nhớ (`source_graph_unchanged: true`).

**7. Nút thắt do RL tìm hay do ground truth xác nhận?** Do **ground truth** (enumeration + counterfactual) xác nhận. RL không quyết định nhãn nút thắt.

**8. Hard choke khác "rủi ro cao" thế nào?** Hard choke là cấu trúc (mọi đường đều qua, gỡ thử còn 0 đường); rủi ro cao là xác suất phát hiện theo mô hình. Độc lập nhau.

**9. Vì sao coverage 50% không phải hard?** Còn đường khác không đi qua cạnh đó; gỡ nó không làm mất đường. Ví dụ G1→C1 AdminTo: coverage 0,5, `not_choke_point`.

## B. Q-learning và so sánh

**10. Q/DP có phải accuracy không?** Không. Là tỉ lệ **giá trị kỳ vọng** của chính sách Q so với DP tối ưu: 66,226/66,927 = 0,9895.

**11. Q/DP = 0,9895 nghĩa là gì?** Chính sách Q đóng băng đạt ≈ 98,95% giá trị của chính sách tối ưu trong môi trường mô phỏng đã khóa của task này.

**12. Q có thể vượt DP không?** Không (trong cùng mô hình DP là tối ưu). Mọi claim "Q beats DP" bị cấm. Seed 25 đạt 0,9996, vẫn < 1.

**13. Vì sao Q > BFS/Dijkstra nhưng < DP?** BFS/Dijkstra tĩnh không phản ứng với cảnh báo/thất bại; Q học phản ứng đó từ mẫu hữu hạn nên gần nhưng không bằng nghiệm chính xác.

**14. 5 seed có đủ không?** Đủ để cho thấy tính nhất quán trong task này (5/5 thắng, Q/DP 0,984–0,9996), **không** đủ để khái quát hóa. Hãy nói "5 seed xác nhận, chưa chứng minh tổng quát".

**15. Đã chứng minh hội tụ chưa?** Chưa. Nhãn trong kết quả là `exploratory_reward_stability_not_proof_of_q_convergence`.

**16. `stability_not_observed_all_seeds` có phải thất bại?** Không. 4/5 seed thỏa tiêu chí ổn định; seed 21 biên độ 3,47 > ngưỡng 3,19. Chất lượng chính sách đo bằng đánh giá chính xác, không bằng đường cong train.

**17. Vì sao reward lúc train dao động?** ε-greedy còn khám phá (sàn 0,05) và môi trường ngẫu nhiên; chỉ số train ≠ chỉ số đánh giá chính xác.

**18. Đánh giá là chính xác hay Monte Carlo?** Chính xác: tính kỳ vọng theo phân phối bốn kết quả mỗi bước (`exact_expectation_same_environment`), không nhiễu lấy mẫu.

**19. Tham số Q-learning?** α=0,5 (theo lượt thăm: α/√n), γ=1,0, ε 1,0→0,05 (×0,999/episode), 10.000 episode, reverse replay 1 lượt, seed 21–25 (config đóng băng).

**20. Vì sao chọn Candidate C?** Quy tắc cam kết trước trong `v2_2_tuning_plan_v1.yaml`: C có min cluster mean Q/DP cao nhất (0,98269 vs D 0,98132). Không tuning lại.

**21. Vì sao không dùng V2.3?** Ablation V2.3 **không** vượt qua kiểm chứng nên không thăng cấp; được lưu nguyên để minh bạch.

**22. W/T/L tính thế nào?** Với từng seed so expected return chính xác của Q với từng baseline, hòa nếu chênh ≤ 1e-9. Run: 5/0/0 trước cả ba baseline; DP không nằm trong W/T/L.

**23. Phương pháp tốt nhất có phải đi ít bước nhất?** Không. Q (5,71 bước kỳ vọng) và DP (5,68) nhiều hơn BFS (5,07) vì thử lại và né rủi ro để tăng xác suất tới đích (0,93 so với 0,84).

**24. Q-table chỉ 219 mục có nhỏ quá không?** Môi trường là lát phụ thuộc của target (10 action); số trạng thái thực sự đạt được nhỏ. Đây là đặc điểm của task, không phải lỗi.

**25. Có nguy cơ overfit overlay không?** Có rủi ro đáng nói: task được chọn (EX01) cùng họ với template `t5_late_branch` trong benchmark có overlay thiết kế. Selector không dùng nhãn hay Q, nhưng đồ thị là tổng hợp có cấu trúc thích nghi do thiết kế. Vì vậy chỉ claim trên topo kiểm soát, chưa claim cho AD tự nhiên.

**26. Fallback / invalid action là gì?** Nếu Q-table chưa thăm trạng thái, `q_chooser` dùng quy tắc xác định; hành động không hợp lệ bị `legal_actions` loại.

## C. Gate và selector

**27. Đồ thị không qua gate thì sao?** Kết quả là `path_and_choke_point`: vẫn có đường và nút thắt, **không** train, `methods = {}`. Không phải "RL thất bại".

**28. `inconclusive` có phải "không có đường"?** Không. Nghĩa là chưa kết luận do hết giờ/trạng thái. Chỉ `complete_unreachable` mới là chứng minh không đường.

**29. Selector có đọc Q-table không?** Không; chỉ cấu trúc và enumeration chính xác → không cherry-pick.

**30. Vì sao selector báo 8/3 choke còn kết quả 7/2?** Kết quả cuối bỏ candidate có nguồn là chính entry; selector đếm cả. Khác định nghĩa đếm.

**31. Gate dùng gì?** Exact DP vs Dijkstra tĩnh, occupancy ≥ 0,01, regret ≥ 0,1, gap ≥ 1,0, switch depth ≥ 1, witness ≥ 4. Gap run: 8,49.

**32. Vì sao gate trả `None`?** Hết ngân sách (enumeration 30 s, DP 8 s) → `inconclusive_*_timeout`, không bị coi là False.

**33. Có thể nới gate để ra kết quả đẹp không?** Không. Gate và rủi ro không được đổi để kết quả đẹp hơn (ràng buộc dự án).

## D. Hệ thống và vận hành

**34. Vì sao phân tích mất ~4 phút?** 96% là chọn task: 64.600 cặp tiềm năng, prescreen 41,5 s, rồi exact survey từng cặp (≤8 s/cặp). Huấn luyện 5 seed chỉ ≈ 8 s. Run: 234,8 s.

**35. Đóng trình duyệt thì sao?** Worker chạy phía server, vẫn tiếp tục; mở lại Lịch sử để xem.

**36. Quá hạn thì sao?** Selector 360 s, workflow 840 s, watchdog 900 s; run chuyển lỗi/interrupted có thông điệp.

**37. Upload trùng ZIP?** HTTP 409, trả dataset đã có.

**38. ZIP độc hại (path traversal, ZIP bomb)?** Bị từ chối (422): kiểm traversal, symlink, ZIP lồng, giới hạn 512 mục/128 MiB/64 MiB.

**39. Vì sao có staging?** Để commit nguyên tử; registry chỉ ghi sau cùng, lỗi giữa chừng không để lại dataset.

**40. Xóa trong Lịch sử có mất artifact không?** Không; chỉ ghi tombstone (xóa mềm).

**41. Hash chứng minh gì?** Chứng minh đúng file/cấu hình, không bị sửa sau khi đóng băng. Không chứng minh mô hình khớp thực tế.

**42. Neo4j có bắt buộc không?** Không. Chỉ xuất bundle offline và kiểm hash vòng; đồng bộ DB cần `RLADPATH_NEO4J_SYNC_ENABLED=true`.

**43. Review 2 khác phân tích tại chỗ thế nào?** Review 2 là bản phát hành V2.2 chính thức (`/api/review2/current`); phân tích tại chỗ là run của dữ liệu bạn tải lên.

## E. Giới hạn và hướng tiếp

**44. Giới hạn lớn nhất?** Xác suất là giả định thiết kế; một task, topo tổng hợp; chưa hiệu chỉnh từ log; chưa thử topo chưa thấy.

**45. Bước tiếp theo?** Cấu hình AD thật có nhiều route/phân nhánh chung, thu thập lại SharpHound, kiểm gate, hiệu chỉnh rủi ro từ log/telemetry, thử topo chưa thấy.

**46. Có hệ thống khuyến nghị khắc phục tự động không?** Không. Chỉ mô phỏng gỡ phụ thuộc trên clone để xếp ưu tiên; phạm vi là task đã chọn.

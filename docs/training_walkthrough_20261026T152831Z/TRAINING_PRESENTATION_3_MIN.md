# Bản thuyết trình 3 phút — RL-ADPath (huấn luyện và đánh giá)

> Nói chậm, khoảng 400–450 từ. Số liệu từ run `bb3f3f65d03c43a3947ea15e2fe12bfe`. Chi tiết: [FULL_TRAINING_WALKTHROUGH.md](FULL_TRAINING_WALKTHROUGH.md).

**(0:00–0:30) Bài toán.**
"Nhóm em làm việc **offline** trên dữ liệu SharpHound của một AD Lab và trên dữ liệu ADSynth. Hệ thống không kết nối AD thật và không thực thi hành động nào. Câu hỏi: trong mô hình mà mỗi hành động có thể thất bại và có thể bị phát hiện, một tác tử **học tăng cường (Q-learning)** chọn đường tốt đến mức nào so với BFS, Dijkstra và lời giải tối ưu chính xác (DP)?"

**(0:30–1:15) Dữ liệu và task.**
"ZIP được kiểm tra an toàn, nhập thành dataset, dựng đồ thị khả năng rồi sinh các hành động như AdminTo, HasSession, WriteOwner, GenericAll. Hệ thống **tự chọn task** chỉ bằng cấu trúc và liệt kê chính xác, không đọc kết quả huấn luyện, nên không chọn task cho RL trông tốt. Trước khi train có một **cổng cơ hội thích nghi**: nếu chính sách tối ưu không khác kế hoạch tĩnh thì không train. Dữ liệu AD Lab thật của em có một đường duy nhất nên cổng không đạt; hệ thống vẫn trả đường và hai nút thắt, **không phải RL thất bại**."

**(1:15–2:00) Huấn luyện.**
"Môi trường có trạng thái gồm các đối tượng đã kiểm soát, mức cảnh báo và hành động không-retry đã hỏng. Phần thưởng: +100 khi tới đích, trừ 1 mỗi bước, trừ chi phí công sức, trừ 4 lần mức tăng cảnh báo khi bị phát hiện, −5 khi thất bại, −50 khi bị chặn. Q-learning dạng bảng: alpha 0,5 giảm theo căn số lần thăm, gamma 1, epsilon từ 1 xuống 0,05 theo mỗi episode, **10.000 episode, 5 seed, mỗi seed một Q-table mới**, có replay ngược episode. Cấu hình **Candidate C** được chọn bằng quy tắc cam kết trước rồi đóng băng."

**(2:00–2:40) Đánh giá.**
"Sau train, chính sách tham lam được đóng băng và đánh giá **chính xác**, không lấy mẫu, cùng môi trường với các baseline. Trên task mẫu: BFS và Dijkstra tĩnh 58,4; Dijkstra lập lại 63,4; **Q-learning 66,2**; DP tối ưu 66,9. **Q/DP = 0,9895** — là tỉ lệ giá trị so với oracle, không phải độ chính xác. Q thắng cả ba baseline ở 5/5 seed, nhưng DP là cận trên nên Q không vượt DP."

**(2:40–3:00) Giới hạn trung thực.**
"Xác suất là **giả định thiết kế**, chưa hiệu chỉnh từ SOC. Độ ổn định reward chỉ là chẩn đoán, **chưa chứng minh hội tụ**. Trên hai cấu trúc phức tạp hơn, t4 và t6, Q-learning chưa đạt cổng (Q/DP 0,91 và 0,62); thử V2.3 cải thiện nhưng vẫn chưa đạt nên không được thăng cấp. Nút thắt do **kiểm chứng gỡ thử trên bản sao đồ thị** xác nhận, không phải do RL. Bước tiếp theo là cấu hình AD thật có nhiều tuyến, thu thập lại và hiệu chỉnh rủi ro từ log."

---

# 10 câu phản biện thường gặp (bám implementation)

1. **Q-learning có học được gì mà Dijkstra lập lại không làm được?**
   Trong run: Q 66,23 vs Dijkstra lập lại 63,43 vs DP 66,93 (`result.json: methods.*.expectedReturn`). Q là chính sách theo trạng thái học từ tương tác (`q_trainer.py`); Dijkstra lập lại là heuristic quan sát alert và tính lại đường. Khác biệt chỉ nói về **task này**.

2. **Q/DP = 0,9895 là gì?**
   `V_Q / V_DP` trong cùng môi trường, tính chính xác (`tuning_v22.evaluate_seed`: `q_over_dp = v_q / v_dp`). Không phải accuracy; không vượt 1.

3. **Đã chứng minh hội tụ chưa?**
   Chưa. `convergence.claim = exploratory_reward_stability_not_proof_of_q_convergence`; tiêu chí là biên độ 3 checkpoint cuối ≤ 5%; 4/5 seed thỏa, seed 21 không.

4. **Có overfit vào overlay không?**
   Cấu trúc thích nghi do overlay `adsynth_derived_controlled` (synthetic, non-empirical) tạo ra. Tuning/confirmation t1–t3 cùng graph seed 2026102601; confirmation chỉ đổi seed huấn luyện. t4–t6 là cấu trúc khác nhưng train mới trên task đó (không zero-shot) và t4/t6 không đạt. Vì vậy chỉ claim trên loại topology kiểm soát.

5. **Có dùng AD thật không?**
   Chỉ đọc snapshot SharpHound từ AD Lab (DCOnly) và dữ liệu ADSynth. Không kết nối AD, không thực thi hành động. Kết quả trên ZIP AD Lab thật là `path_and_choke_point` (1 route, 2 hard choke, gate False, không train).

6. **Xác suất phát hiện lấy từ đâu?**
   `configs/v2_2_action_risk.yaml`: `calibrated: false`, `parameter_status: designed_ordinal_assumption`; MITRE/Event ID chỉ là nhãn. Có đúng một lần chỉnh trong giai đoạn fixture (hạ ACL từ 0,30–0,40 xuống 0,10–0,18), sau đó khóa.

7. **Vì sao chọn Candidate C?**
   Quy tắc cam kết trước: tiêu chí đầu là max của min-cụm mean Q/DP; C 0,98269 > D 0,98132. D qua gate đã sửa trong tuning còn C thì không, nhưng C qua confirmation (seed 21–25) và quy tắc không dùng gate làm tiêu chí đầu. Đây là điểm cần nói thẳng.

8. **Nút thắt do RL tìm à?**
   Không. Nhãn do enumeration chính xác + counterfactual trên graph clone. Xếp hạng theo policy chỉ tồn tại ở nhánh nghiên cứu và luồng legacy `online_v22`, và được chấm bằng ground truth; với universe nhỏ (10/8/11 ứng viên) Hit@3 hoàn hảo không phải bằng chứng mạnh.

9. **5 seed có đủ không? W/T/L 5/0/0 nghĩa là gì?**
   5 seed chỉ đo tính nhất quán khi train trên **một** task; không phải xác suất thắng mọi graph; không có kiểm định thống kê.

10. **Vì sao t4 và t6 thất bại, và V2.3 giải quyết được không?**
    Q/DP 0,9119 và 0,6217. Số state đạt được t4 692 và t6 1097 so với 227–263 ở t1–t3; "capacity limitation" là kết luận nhãn của người làm, chưa phải chứng minh. V2.3 (ngân sách theo state) nâng t4 lên 0,9659 và t6 lên 0,7773 nhưng vẫn trượt các check switch-accuracy nên `not_promoted`.

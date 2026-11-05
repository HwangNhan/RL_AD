# R3 – Kết quả RL cuối cùng của RL-ADPath (grounded-v2), 2026-11-04

File bàn giao tổng. Mọi bảng chi tiết nằm trong `outputs/reward_reference_v2_grounded/final_evaluation_v1/`: `FINAL_RL_REPORT.md`, `complete_benchmark.csv`, `rl_strengths.csv`, `limitations.csv`, `final_group_summary.csv`, `final_runs.jsonl.gz`, `plan.yaml`, `freeze.yaml`, `integrity_report.json`.

**Phạm vi:** kiểm chứng counterfactual trên bản sao graph mô phỏng (dataset ADSynth tổng hợp). Hệ thống chỉ dự đoán và xếp hạng choke point. Nó không khuyến nghị và không thực hiện sửa đổi nào trên Active Directory thật.

## 1. Phương pháp cuối
**Goal-aware filtered Q-learning (grounded-v2 C5):** tabular Q-learning kết hợp cắt tỉa action theo khả năng tới goal trong số bước còn lại. Cấu hình freeze ở `configs/grounded_v2_c5_freeze.yaml`:
- alpha = 0,5/√n, gamma = 1, epsilon 1,0 → 0,4, exploration count-based, 1 lượt reverse replay, 50.000 episode.
- Ranking choke point: theo occupancy của chính policy Q.

Các hướng cải tiến đã thử đều không qua gate đã khóa trước:
- td_repair (sàn α / replay / ép coverage)
- q_afterstate (chia sẻ giá trị theo successor)
- q_advantage_occupancy (ranking choke mới)
- Dyna-Q model-assisted RL (5/20/50 bước planning)

Phương pháp cuối được chốt lúc 2026-11-04 19:26 +0700, trước khi job holdout đầu tiên chạy.

## 2. Reward và transition
- **Reward** (`reward_profile_rigaki_goel_v1`): −1 mỗi action; +100 khi tới goal (bước cuối ròng +99); −50 khi bị phát hiện (ròng −51). Trọng số theo Rigaki và cộng sự, ICAART 2024; đây là trọng số mô phỏng, không phải chi phí đo được.
- **Transition:** với mỗi edge, pf và pd ~ U(0; 0,2), lấy một lần cho mỗi manifest; ps = 1 − pf − pd. Mỗi lần thực hiện action ra đúng một trong ba kết quả:
  - **failure:** không kết thúc episode, edge đó bị chặn tới hết episode;
  - **detection:** kết thúc episode ngay;
  - **success:** đi tới state kế tiếp, hoặc tới goal (kết thúc).
- **Horizon:** H = d* + 1.
- **Nguồn xác suất:** Goel và cộng sự, GECCO 2022, DOI 10.1145/3512290.3528729. U(0; 0,2) là giả định mô phỏng chung có công bố, không phải xác suất đo thực nghiệm của từng kỹ thuật AD.
- **Baseline chính:** Dijkstra **trọng số xác suất** (w = −ln ps), static-abort, lập đường một lần và không lập lại. **Đây không phải Dijkstra fewest-hop của đề cương.**

## 3. Kết quả development (15 task, 8 nhóm, 3 manifest, seed 1–5)
| Thí nghiệm | Kết luận theo luật khóa | Số chính |
|---|---|---|
| Pilot 225 run | NO_OVERALL_RETURN_WIN | Q 50,64; Dijkstra 56,78; Greedy 42,28. Q thua Dijkstra 0/8 nhóm, thắng Greedy 8/8 nhóm |
| Choke top-3 | CHOKE_REMEDIATION_NO_WIN | delta_V: Q 12,01; Dijkstra 13,10; Greedy 6,71 |
| td_repair_v1 | TD_REPAIR_NO_WINNER | Mọi cấu hình kém C5 |
| q_afterstate_v1 | AFTERSTATE_NO_WINNER | A1 có mean thấp hơn C5 nhưng chỉ nhờ 1 case, không tái lập |
| q_advantage_occupancy_v1 | ADVANTAGE_OCCUPANCY_NO_WIN | Cải thiện 3/6 case, cần 4/6 |
| Dyna-Q smoke | DYNA_Q_NO_WINNER | Mean DP−Q: D5 21,7; D20 18,0; D50 17,1 (C5 13,0). Return 44,7–49,3 so với Dijkstra 58,7 |

**Chẩn đoán (root_cause_v1):** Q còn cách policy tối ưu DP 14,07 điểm. Baseline biết ps của toàn graph, riêng điều này đáng 18,64 điểm cho Dijkstra. Static-abort được phép dừng giữa chừng, đóng góp 2,36 điểm.

## 4. Kết quả holdout cuối (41 entry báo cáo, seed 101–105, manifest 20261111/12/13 đăng ký trước)
- 615 run RL, 123/123 job hoàn tất.
- 10 nhóm cấu trúc, tính trước khi chạy.
- Gộp theo: seed → task → nhóm theo manifest → manifest → trung bình không trọng số 10 nhóm.
- Mỗi chênh lệch kèm KTC 95% (t-interval trên 10 nhóm) và số nhóm thắng/hòa/thua.

| | RL (C5) | Dijkstra static-abort | Dijkstra fallback | Greedy | DP oracle |
|---|---|---|---|---|---|
| Expected return | 50,56 | **54,07** | 52,36 | 48,15 | 60,39 |
| P(goal) | 0,643 | 0,653 | 0,653 | 0,616 | 0,722 |
| P(detected) | 0,204 | **0,168** | 0,197 | 0,198 | 0,173 |
| Expected actions | 3,53 | **2,80** | 3,08 | 3,60 | 3,11 |

- **So với Dijkstra:** return −3,50, KTC [−6,73; −0,27], thắng 1/10 nhóm.
- **So với Greedy:** return +2,42, KTC [−0,92; 5,75], thắng 7/10 nhóm. KTC chứa 0 nên **chưa được xác nhận**.
- **Hội tụ:** return exact của policy tại 1k / 5k / 10k / 25k / 50k episode là 38,0 / 45,3 / 47,2 / 49,0 / 50,6, vẫn còn tăng ở mốc 50k.

## 5. Bảng benchmark đầy đủ (holdout)
| Metric | RL | Dijkstra | Greedy | DP | Winner (so với Dijkstra / so với Greedy) | Phạm vi |
|---|---|---|---|---|---|---|
| Expected return | 50,56 | 54,07 | 48,15 | 60,39 | Dijkstra / không rõ | danh nghĩa |
| P(goal) | 0,643 | 0,653 | 0,616 | 0,722 | không rõ / không rõ | danh nghĩa |
| P(detected) | 0,204 | 0,168 | 0,198 | 0,173 | Dijkstra / không rõ | độ kín đáo |
| Expected actions | 3,53 | 2,80 | 3,60 | 3,11 | Dijkstra / không rõ | công sức |
| Cold inference latency | 0,0095 s | 3,72 s (lập đường) | 0,95 s | — | **RL** / không rõ | khởi động lạnh |
| Warm / cached latency | 65 µs | ≈ 0,04 µs (đường đã lưu) | 80 ms | — | Dijkstra / không rõ | đã nạp sẵn |
| Serving RAM (lạnh) | 5,9 MiB | 290 MiB (lập đường) | 1,9 MiB | — | **RL** / Greedy | RAM phục vụ |
| Serving RAM (đường đã lưu) | 5,9 MiB | ≈ 159 byte | — | — | Dijkstra / — | RAM phục vụ |
| Training time | 40 s / task / seed | 0 | 0 | — | Dijkstra / Greedy | trả trước |
| Choke top-3 delta_V | 22,79 | 25,38 | 20,82 | — | Dijkstra / không rõ | counterfactual |
| Choke top-3 delta_P_goal | 0,234 | 0,254 | 0,221 | — | Dijkstra / **RL** | counterfactual |
| Alternative-edge coverage | 0,538 | 0,742 | 0,428 | — | Dijkstra / **RL** | counterfactual |
| Tỷ lệ entry không còn đường tới goal | 0,301 | 0,300 | 0,300 | — | không rõ / không rõ | counterfactual |

## 6. Điểm RL thắng thật trên holdout
Một metric chỉ được tính là RL thắng khi: chênh lệch nghiêng về RL, KTC 95% không chứa 0, và RL tốt hơn ở ≥ 6/10 nhóm.

| Điểm RL làm tốt | RL | Đối thủ | Mức cải thiện | Điều kiện áp dụng | Ý nghĩa thực tiễn |
|---|---|---|---|---|---|
| Cold inference latency | 0,0095 s | Dijkstra −ln(ps) 3,72 s | 3,71 s [2,49; 4,93]; 10/10 nhóm | Chỉ khi Dijkstra phải lập đường lạnh; RL cần train trước khoảng 40 s | Ra quyết định nhanh khi không có đường lưu sẵn |
| Serving RAM (lạnh) | 5,9 MiB | Dijkstra lúc lập đường 290 MiB | 284 MiB [190; 379]; 10/10 nhóm | Chỉ so với lúc lập đường; đường đã lưu ≈ 159 byte | Máy phục vụ ít RAM, không lưu sẵn đường |
| Choke top-3 delta_P_goal | 0,234 | Greedy 0,221 | +0,013 [0,001; 0,024]; 6/10 nhóm (3 hòa) | Counterfactual, budget 3 edge | Xếp hạng choke point tốt hơn Greedy |
| Alternative-edge coverage | 0,538 | Greedy 0,428 | +0,110 [0,023; 0,197]; 8/10 nhóm | Như trên | Như trên |

## 7. Giới hạn
| Chỉ số RL chưa thắng | Kết quả | Nguyên nhân | Cách diễn giải |
|---|---|---|---|
| Expected return so với Dijkstra | −3,50; 1/10 nhóm | Q chưa đạt tối ưu; Dijkstra biết ps; static-abort được dừng | RL không thay được planner biết đủ xác suất |
| Expected return / P(goal) / delta_V so với Greedy | nghiêng về RL nhưng KTC chứa 0 | Phương sai giữa các nhóm | Chưa được xác nhận trên holdout (development thì thắng 8/8 nhóm) |
| P(goal) so với Dijkstra | −0,010, KTC chứa 0 | — | Không khác biệt được xác nhận |
| P(detected) so với Dijkstra | thua −0,036 | Q thực hiện nhiều action hơn | RL **không** kín đáo hơn |
| Expected actions so với Dijkstra | thua −0,74; 0/10 nhóm | Không dừng giữa chừng, đi tiếp sau failure | RL tốn công hơn |
| Latency khi đã nạp sẵn; RAM khi đường đã lưu | thua | Dijkstra chỉ cần đọc đường đã lưu | Lợi thế chỉ đúng khi Dijkstra lập đường từ đầu |
| Serving RAM so với Greedy | thua (5,9 MiB so với 1,9 MiB) | Q-table | — |
| Training time | 40 s so với 0 | RL phải train | Chi phí trả trước |
| Choke delta_V / delta_P_goal / coverage so với Dijkstra | thua | Đường Dijkstra trỏ thẳng vào goal; occupancy ưu tiên edge đầu đường | Dijkstra xác định choke point tốt hơn |

## 8. Ý nghĩa thực tiễn
**RL phù hợp hơn khi:**
- cần ra quyết định nhiều lần sau khi đã train;
- RAM phục vụ hạn chế và không thể lưu sẵn đường;
- policy phải phản ứng tuần tự với failure theo state;
- chấp nhận chi phí train trả trước (khoảng 40 s cho mỗi task).

**Dijkstra trọng số xác suất phù hợp hơn khi:**
- graph và xác suất đã biết đầy đủ;
- chỉ cần một đường tĩnh, và đường có thể lưu sẵn;
- không muốn trả chi phí train.

Trong thí nghiệm này, Dijkstra cũng cho return, độ kín đáo và chất lượng choke point tốt hơn.

## 9. Tái lập
**Plan và code:**
- Plan `final_evaluation_v1/plan.yaml`, sha `578ceb28…`, khóa trước mọi kết quả.
- Freeze `freeze.yaml`: Phase 0 cho kết quả PHASE0_INTEGRITY_OK.
- Code: `scripts/reward_grounded_v2_final.py` (pipeline, resume được, ghi file atomic), `scripts/reward_grounded_v2_final_report.py`, `src/rladpath/training/q_trainer_dyna_v1.py` (11 test). Toàn bộ test grounded: 162/162 pass.
- Manifest holdout sinh tất định từ seed (SHA lần lượt `15998b42…`, `7d3de3b3…`, `4a52259d…`) và được kiểm lại trong mọi worker.

**Integrity:**
- Không đổi: 32/32 file khóa cũ và file của pipeline. Không ghi Q-table, checkpoint hay trace. Không tuning trên holdout.
- **3 vi phạm invariant** `baselines_not_above_dp`, đều ở manifest 20261112, task 1052/1108/1308 (cùng một nhóm cấu trúc). Dijkstra static-abort đạt 58,807, cao hơn DP 58,724.
  - Nguyên nhân đã kiểm chứng: DP oracle không được phép dừng giữa chừng, còn static-abort thì được. DP **có** quyền dừng đạt 60,405.
  - Giữ nguyên các dòng này. DP chỉ là cận trên cho các policy không dừng. Mọi invariant của RL đều đạt.
- Thời gian máy: khoảng 10,2 giờ CPU-worker, chạy song song 6 worker trong khoảng 2 giờ. RAM đỉnh mỗi worker 1,55 GiB (gồm cả DP). RAM khi train ≤ 293 MiB.

## 10. Kết luận được phép dùng trong luận văn
> "Trên 41 entry holdout, goal-aware filtered Q-learning có độ trễ suy luận lạnh (0,0095 s so với 3,72 s) và RAM phục vụ khi phải lập đường từ đầu (5,9 MiB so với 290 MiB) thấp hơn Dijkstra trọng số xác suất; lợi thế này không còn khi Dijkstra đã lưu sẵn đường, và RL cần khoảng 40 s train cho mỗi task. Khi dùng để xếp hạng choke point, RL tốt hơn Greedy về mức giảm xác suất đạt mục tiêu (+0,013) và độ phủ tuyến tấn công tối ưu (+0,11). RL không vượt Dijkstra trọng số xác suất về expected return, xác suất đạt mục tiêu, xác suất bị phát hiện, số action hay hiệu quả xác định choke point, và holdout không xác nhận RL vượt Greedy về expected return."

**Không dùng các câu sau:**
- "RL vượt Greedy về expected return, xác suất đạt mục tiêu và hiệu quả xác định choke point": holdout không xác nhận.
- Câu dành cho trường hợp Dyna-Q thắng: Dyna-Q không qua smoke.
- "Q-learning tốt hơn Dijkstra toàn diện", "RL kín đáo hơn".
- "Nhanh hơn ~390 lần" mà không kèm điều kiện "so với Dijkstra lập đường lạnh".
- "Thực tiễn tốt hơn" mà không nêu điều kiện triển khai.

---

## Ghi chú bổ sung (2026-11-04, sau amendment baseline_alignment_v1)
Báo cáo này là **báo cáo strong-comparator trước amendment**: nó so Q với các baseline biết xác suất (Dijkstra −ln ps, Greedy theo ps, DP). Nội dung phía trên giữ nguyên, không sửa.

Đề cương đăng ký baseline truyền thống (Dijkstra ít hop, Greedy topology). So sánh với các baseline đó nằm trong `outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md`; đó là báo cáo luận văn cuối. Kết luận so với baseline biết xác suất trong file này vẫn có hiệu lực, làm đối chứng mạnh bổ sung.
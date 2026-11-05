# R3 – Kết quả RL cuối cùng, căn chỉnh baseline theo đề cương (2026-11-04)

**Quan hệ với các báo cáo khác:**
- Đây là báo cáo luận văn cuối **sau amendment baseline_alignment_v1**.
- `R3_FINAL_RL_RESULTS.md` vẫn được giữ nguyên làm **báo cáo strong-comparator trước amendment**, tức so với baseline dùng xác suất.
- Chi tiết: `outputs/reward_reference_v2_grounded/baseline_alignment_v1/` (`AMENDMENT.md`, `plan.yaml`, `main_benchmark.csv`, `BASELINE_ALIGNMENT_REPORT.md`, …) và `final_evaluation_v1/`.

**Phạm vi:** kiểm chứng counterfactual trên bản sao graph mô phỏng (dataset ADSynth tổng hợp). Hệ thống chỉ dự đoán và xếp hạng choke point, không khuyến nghị hay thực hiện sửa đổi trên Active Directory thật.

## 1. Lý do amendment
- **Lệch so với đề cương:** đề cương đăng ký so sánh với **Dijkstra đường ngắn nhất truyền thống** (ít hop). Đánh giá cuối trước đó lại dùng Dijkstra trọng số xác suất (−ln ps) và Greedy theo xác suất. Hai baseline này đọc xác suất thành công của toàn graph, mạnh hơn và không khớp với đề cương.
- **Thời điểm:** amendment được lập **sau** holdout và được công khai. Định nghĩa baseline mới được khóa trước khi có kết quả baseline mới đầu tiên.
- **Q không đổi:** Q đã freeze, không train lại.
- **Kết quả cũ giữ nguyên:** baseline xác suất được giữ làm đối chứng mạnh bổ sung.
- **Việc đã xảy ra trước amendment:** một chẩn đoán fewest-hop đã được tính trên development (root_cause_v1). Trên holdout chưa từng tính.

## 2. Ba phương pháp
| Phương pháp | Thông tin dùng khi ra quyết định | Cách hoạt động |
|---|---|---|
| **Goal-aware filtered Q-learning** (grounded-v2 C5, đã freeze) | Mẫu tự trải nghiệm; filter khả năng tới goal | Tabular Q-learning, 50.000 episode, policy greedy phản ứng theo state (kể cả sau failure) |
| **Traditional static fewest-hop Dijkstra** | Chỉ topology, start, goal | Cost = 1 cho mỗi edge; tie-break theo edge identity; lập một lần; static-abort khi có failure |
| **Traditional topology-only Greedy** | Chỉ topology, goal, action hợp lệ | Chọn action có hop tới goal nhỏ nhất; hòa thì theo edge identity; chọn lại sau failure |

## 3. Reward và transition
- **Reward:** −1 mỗi action; +100 khi tới goal (bước cuối ròng +99); −50 khi bị phát hiện (ròng −51). Trọng số theo Rigaki và cộng sự, ICAART 2024; đây là trọng số mô phỏng.
- **Transition:** với mỗi edge, pf và pd ~ U(0; 0,2), lấy một lần cho mỗi manifest; ps = 1 − pf − pd.
  - Failure: không kết thúc episode; edge đó bị chặn đến hết episode.
  - Detection: kết thúc episode.
- **Horizon:** H = d* + 1.
- **Nguồn xác suất:** Goel và cộng sự, GECCO 2022, DOI 10.1145/3512290.3528729. Đây là giả định mô phỏng chung, không phải xác suất đo thực nghiệm.

## 4. Thiết lập holdout
- 41 entry báo cáo; target Domain Admins (−512); d* = 3.
- 3 manifest đăng ký trước: 20261111/12/13, có SHA.
- Q: seed 101–105, tổng 615 run, có sẵn từ đánh giá cuối.
- Hai baseline truyền thống: tất định, mỗi task×manifest đánh giá 1 lần.
- 10 nhóm cấu trúc, tính trước khi chạy.
- Cách gộp: task → nhóm theo manifest → manifest → trung bình không trọng số của 10 nhóm.
- So sánh: chênh lệch cặp theo 10 nhóm, kèm KTC 95%.
- **Luật Q thắng:** chênh lệch nghiêng về Q, KTC không chứa 0, và Q tốt hơn ở ≥ 6/10 nhóm.

## 5. Bảng chính

| Metric | Q-learning | Dijkstra ít hop | Greedy topology | Winner |
|---|---|---|---|---|
| Expected return | **50,56** | 37,79 | 42,81 | Q so với Dijkstra (+12,77, 10/10 nhóm); với Greedy chưa xác nhận (+7,75, KTC chứa 0) |
| P(goal) | **0,643** | 0,527 | 0,601 | Q so với Dijkstra (+0,116, 10/10); với Greedy chưa xác nhận |
| P(detected) | **0,204** | 0,250 | 0,289 | Q so với cả hai (thấp hơn 0,046 và 0,085) |
| Expected actions | 3,53 | **2,42** | 2,82 | Dijkstra / Greedy |
| Cold latency | **0,0095 s** | 0,25 s | 0,097 s | Q so với Dijkstra (10/10); với Greedy chưa xác nhận |
| Warm / cached latency | 65 µs | **≈ 0,04 µs** (đường lưu) | 36 ms | Dijkstra (đường lưu); Q so với Greedy (10/10) |
| Serving RAM (lạnh) | 5,9 MiB | 17,7 MiB | **0,25 MiB** | Greedy; với Dijkstra chưa xác nhận |
| Training time | 40 s / task / seed | **0** | **0** | Dijkstra / Greedy |
| Choke top-3 delta_V | **22,79** | 18,30 | 18,30 | Q so với cả hai (+4,50; 8/10 thắng, 2/10 hòa) |
| Choke top-3 delta_P_goal | **0,234** | 0,208 | 0,208 | Q so với cả hai (+0,026; 6/10 thắng) |
| Alternative-edge coverage | **0,538** | 0,300 | 0,300 | Q so với cả hai (+0,238; 10/10) |

## 6. Metric Q thắng thật
| Điểm Q làm tốt | Q | Đối thủ | Mức cải thiện (KTC 95%) | Điều kiện | Ý nghĩa |
|---|---|---|---|---|---|
| Expected return | 50,56 | Dijkstra ít hop 37,79 | +12,77 [3,92; 21,63]; 10/10 nhóm | Holdout 41 entry, 3 manifest | Policy thích ứng theo state đạt return cao hơn đường ngắn nhất tĩnh |
| P(goal) | 0,643 | Dijkstra ít hop 0,527 | +0,116 [0,044; 0,188]; 10/10 nhóm | như trên | Tới mục tiêu thường xuyên hơn |
| P(detected) | 0,204 | Dijkstra ít hop 0,250 | thấp hơn 0,046 [0,007; 0,085]; 9/10 nhóm | như trên | Ít bị phát hiện hơn đường ít hop |
| P(detected) | 0,204 | Greedy topology 0,289 | thấp hơn 0,085 [0,039; 0,131]; 10/10 nhóm | như trên | Ít bị phát hiện hơn Greedy topology |
| Cold latency | 0,0095 s | Dijkstra ít hop 0,25 s | 0,24 s [0,02; 0,46]; 10/10 nhóm | Chỉ khi Dijkstra lập đường từ đầu; Q cần train trước khoảng 40 s | Ra quyết định nhanh khi chưa có đường lưu |
| Warm latency | 65 µs | Greedy topology 36 ms | 36 ms [5; 67]; 10/10 nhóm | Q-table đã nạp sẵn | Mỗi quyết định nhanh hơn Greedy |
| Choke top-3 delta_V | 22,79 | Dijkstra ít hop / Greedy topology 18,30 | +4,50 [1,93; 7,07]; 8 thắng, 2 hòa, 0 thua | Counterfactual, budget 3 edge | Xếp hạng choke point làm giảm return của attacker tối ưu nhiều hơn |
| Choke top-3 delta_P_goal | 0,234 | cả hai 0,208 | +0,026 [0,008; 0,045]; 6/10 nhóm | như trên | Làm giảm khả năng tới goal nhiều hơn |
| Alternative-edge coverage | 0,538 | cả hai 0,300 | +0,238 [0,119; 0,357]; 10/10 nhóm | như trên | Trúng tuyến tấn công tối ưu nhiều hơn |

## 7. Metric Q thua hoặc chưa xác nhận
| Chỉ số | Kết quả | Nguyên nhân | Cách diễn giải |
|---|---|---|---|
| Expected actions | Q 3,53, Dijkstra 2,42, Greedy 2,82 | Q đi tiếp sau failure, không dừng giữa chừng | Q tốn nhiều bước hơn để đổi lấy P(goal) và return |
| Training time | 40 s so với 0 | Q phải train mỗi task | Chi phí trả trước |
| Cached latency / RAM khi đường đã lưu | Dijkstra ≈ 0,04 µs và ≈ 159 byte | Đọc một đường đã lưu gần như miễn phí | Lợi thế latency và RAM của Q chỉ đúng khi Dijkstra lập đường từ đầu |
| Serving RAM so với Greedy topology | 5,9 MiB so với 0,25 MiB | Q-table | Greedy nhẹ hơn |
| Return / P(goal) / cold latency so với Greedy topology | nghiêng về Q, KTC chứa 0 | Phương sai giữa các nhóm | **Chưa xác nhận** |
| Serving RAM (lạnh) so với Dijkstra ít hop | nghiêng về Q, KTC chứa 0 | — | Chưa xác nhận |
| Tỷ lệ entry không còn đường tới goal | ≈ hòa | — | Không khác biệt |

## 8. Phần bổ sung: so sánh với baseline mạnh dùng xác suất (trước amendment, không chạy lại)
| Metric | Q | Dijkstra −ln(ps) | Greedy theo ps | DP |
|---|---|---|---|---|
| Expected return | 50,56 | **54,07** | 48,15 | 60,39 |
| P(goal) | 0,643 | 0,653 | 0,616 | 0,722 |
| P(detected) | 0,204 | **0,168** | 0,198 | 0,173 |
| Expected actions | 3,53 | **2,80** | 3,60 | 3,11 |
| Choke delta_V | 22,79 | **25,38** | 20,82 | — |

- Q **thua** Dijkstra −ln(ps) về return, P(detected), số action và cả ba chỉ số choke.
- Q chỉ thắng Dijkstra −ln(ps) ở cold latency và RAM lạnh, và thắng Greedy theo ps ở choke delta_P_goal và coverage.
- Kết luận cũ giữ nguyên. Kết luận mới **không** được dùng để phủ nhận nó.

## 9. Ý nghĩa thực tiễn
**Q-learning phù hợp hơn khi:**
- xác suất thành công từng bước **không biết trước** (đúng giả định của Dijkstra và Greedy truyền thống);
- cần policy phản ứng tuần tự với failure;
- cần ra quyết định nhiều lần sau khi đã train;
- chấp nhận chi phí train trả trước (khoảng 40 s mỗi task).

**Dijkstra ít hop / Greedy topology phù hợp hơn khi:**
- cần lời giải tức thì không phải train;
- ưu tiên số bước ít nhất;
- đường có thể lưu sẵn (Dijkstra), hoặc RAM cực thấp (Greedy).

**Khi xác suất từng edge đã biết đầy đủ**, Dijkstra trọng số xác suất cho return và chất lượng choke point tốt hơn Q (mục 8).

## 10. Integrity và reproducibility
- **Plan và amendment:**
  - Plan amendment `7efe5f11…` khóa trước kết quả mới đầu tiên.
  - `AMENDMENT.md` công khai thời điểm lập và chẩn đoán development đã có trước đó.
  - `integrity_before.json` và `integrity_after.json`: không đổi ở 32/32 file khóa cũ, mọi input, toàn bộ `final_evaluation_v1/` và các báo cáo cũ.
- **Quá trình chạy:**
  - Q **không** được train lại; giá trị đọc từ `final_runs.jsonl.gz`.
  - 123/123 job hoàn tất, 0 vi phạm invariant, 0 padding.
  - DP trước khi gỡ edge trùng với lần chạy cuối ở 123/123.
- **Tái lập:**
  - Code: `src/rladpath/experiment_v2/traditional_baselines_v1.py` (7 test), `scripts/reward_grounded_v2_baseline_alignment.py`.
  - Manifest holdout sinh tất định từ seed và được kiểm SHA.

## 11. Câu kết luận được phép dùng
> "Trên 41 entry holdout, goal-aware filtered Q-learning đạt expected return cao hơn Dijkstra ít hop truyền thống (50,56 so với 37,79), xác suất đạt mục tiêu cao hơn (0,643 so với 0,527) và xác suất bị phát hiện thấp hơn (0,204 so với 0,250), đồng thời xác định choke point hiệu quả hơn cả Dijkstra ít hop và Greedy topology (delta_V +4,50; delta_P_goal +0,026; độ phủ tuyến tấn công tối ưu +0,24). So với Greedy topology, Q có xác suất bị phát hiện thấp hơn (0,204 so với 0,289); chênh lệch expected return so với Greedy topology (+7,75) chưa được xác nhận thống kê. Đổi lại, Q thực hiện nhiều action hơn và cần khoảng 40 s train cho mỗi task. Khi so với Dijkstra trọng số xác suất, vốn biết đầy đủ xác suất thành công của từng edge, Q không vượt về expected return hay hiệu quả xác định choke point."

**Không được viết:**
- "Q-learning tốt hơn Dijkstra" mà không nói rõ là Dijkstra ít hop truyền thống.
- "Q tốt hơn Greedy về return".
- "Q kín đáo hơn mọi baseline": Dijkstra −ln(ps) có P(detected) thấp hơn.
- "Nhanh hơn" mà không nêu điều kiện cold/cached.
- Bất kỳ câu nào bỏ qua phần so sánh với baseline mạnh ở mục 8.

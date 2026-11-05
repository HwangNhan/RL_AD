# Chương 3–4: Phương pháp và kết quả Q-learning cho đường tấn công Active Directory

Mọi con số trong tài liệu này lấy từ các nguồn đã khóa trong `FINAL_EVIDENCE_MANIFEST.json`. Bảng nằm ở `tables/`, hình ở `figures/`.

**Phạm vi:** hệ thống dự đoán và xếp hạng choke point trên graph AD mô phỏng. Việc gỡ edge chỉ là **kiểm chứng phản thực tế (counterfactual) trên bản sao graph**. Không có khuyến nghị hay thao tác nào được thực hiện trên Active Directory thật.

---

## Chương 3. Phương pháp

### A. Mô hình graph Active Directory

- **Dữ liệu:** dataset ADSynth tổng hợp, được chuyển thành graph tấn công. Node là principal (user, group, computer…). Edge là một khả năng tấn công (capability) từ principal đang kiểm soát tới principal khác, theo action model `a3-capabilities-v2` (membership, quyền ACL, Kerberos ticket…).
- **Lát cắt thí nghiệm:** 4.366 action (edge). Mỗi edge có định danh ổn định gồm id, loại, capability, source, target, actor, member, permission holder và permission mode.
- **Mục tiêu:** Domain Admins (RID −512), chế độ OBJECT_CONTROL. Mỗi entry (điểm xuất phát) có khoảng cách ngắn nhất tới mục tiêu d* = 3.

### B. State, action và transition

- **State (decision-v3):** gồm
  - tập principal đang kiểm soát, membership đã thêm, ticket đã có;
  - số bước còn lại;
  - tập edge đã thất bại trong episode;
  - cờ bị phát hiện.
- **Action:** một edge khả dụng trong state hiện tại và chưa thất bại.
- **Transition:** mỗi lần thực hiện edge e cho đúng **một** trong ba kết quả:

| Kết quả | Xác suất | Hệ quả |
|---|---|---|
| Thành công | ps(e) | state mới theo action model |
| Thất bại | pf(e) | không kết thúc; e bị chặn tới hết episode (không thử lại) |
| Bị phát hiện | pd(e) | kết thúc episode ngay |

- **Horizon:** H = d* + 1 = 4 bước. Hết horizon thì kết thúc episode, không có reward bổ sung.
- **Xác suất theo edge:** pf(e), pd(e) ~ U(0; 0,2), lấy **một lần** cho mỗi edge trong mỗi manifest, và ps = 1 − pf − pd ∈ [0,6; 1].
  - Lấy mẫu tất định bằng SHA-256 của (namespace, seed, thành phần, edge key), không dùng hash của Python.
  - Manifest được tái sinh và kiểm SHA ở mọi worker.

### C. Reward và nguồn

Công thức: R(s, a, s') = −1 + 100·I(goal) − 50·I(detected).

| Thành phần | Giá trị | Loại | Nguồn |
|---|---|---|---|
| Chi phí mỗi action | −1 | **hệ số trích dẫn** | Rigaki, Lukáš, Catania, García — ICAART 2024, DOI 10.5220/0012391800003636 |
| Thưởng tới goal | +100 | **hệ số trích dẫn** | như trên |
| Phạt bị phát hiện | −50 | **hệ số trích dẫn** | như trên |
| Bước tới goal | **+99** ròng | **suy ra** (−1 + 100) | — |
| Bước bị phát hiện | **−51** ròng | **suy ra** (−1 − 50) | — |
| Thất bại (failure) | −1 | suy ra (chỉ có chi phí bước) | — |
| Dead-end, hết horizon | 0 bổ sung | **quy ước triển khai** | — |
| Action bị mask | 0 (không được thực hiện) | **quy ước triển khai** | — |
| pf, pd ~ U(0; 0,2) | — | **giả định mô phỏng chung** | Goel và cộng sự, GECCO 2022, DOI 10.1145/3512290.3528729 (arXiv:2204.03397) |

Các trọng số này là trọng số mô phỏng có tiền lệ công bố, không phải chi phí đo được. U(0; 0,2) không phải xác suất thực nghiệm của bất kỳ kỹ thuật AD cụ thể nào. Chi tiết: `tables/TABLE_REWARD_OUTCOMES.md`.

### D. Q-learning cấu hình C5

Đây là tabular Q-learning, freeze tại `configs/grounded_v2_c5_freeze.yaml`. Không tuning thêm sau freeze.

| Tham số | Giá trị |
|---|---|
| Learning rate | α = 0,5 / √(số lần thăm cặp state–action) |
| Discount | γ = 1 (horizon hữu hạn) |
| ε-greedy | 1,0 → 0,4, hệ số suy giảm 0,9999389158169231 mỗi episode |
| Khám phá | count-based (ưu tiên action ít được thử) |
| Replay | 1 lượt replay ngược mỗi episode |
| Số episode | 50.000 mỗi task × seed |
| Suy luận | greedy theo Q; hòa thì chọn id nhỏ nhất; state chưa gặp thì chọn action hợp lệ id nhỏ nhất |

**Lý do chọn C5:** các vòng thử sau đều không vượt C5 theo luật khóa trước, nên C5 được giữ:
- tinh chỉnh khám phá r5;
- sửa TD (α-floor, replay ×4, ép coverage);
- afterstate;
- Dyna-Q (D5/D20/D50, DP−Q trung bình 21,7/18,0/17,1 so với 13,0 của C5).

### E. Filter khả năng tới goal (goal-aware filter)

- **Khi train:** action chỉ được giữ nếu từ state kế tiếp (khi thành công) vẫn còn đường tới goal trong số bước còn lại. Đây là kiểm tra reachability trên topology với horizon hữu hạn.
- **Fallback:** nếu filter loại hết action thì dùng toàn bộ action hợp lệ.
- **Filter không dùng xác suất ps/pf/pd.** Lúc suy luận, policy chạy trên môi trường không filter.
- **Kiểm chứng:**
  - Filter không bao giờ loại action tối ưu của DP: DP có filter = DP không filter ở 45/45 trường hợp.
  - Không có filter, Q gần như không học được: P(goal) = 0 ở 13/15 task dev.

Tên phương pháp vì vậy là **Goal-aware filtered Q-learning**, không phải "Q-learning thuần".

### F. Baseline 1: Dijkstra ít hop truyền thống

- Mỗi edge có cost = 1. Dijkstra tìm đường ít hop nhất từ entry tới goal; hòa thì theo định danh edge.
- Lập đường **một lần** và chỉ dùng topology, entry và goal; không biết ps/pf/pd.
- Khi một bước thất bại, episode dừng (static-abort).

### G. Baseline 2: Greedy topology truyền thống

- Tại mỗi state, chọn action hợp lệ có khoảng cách hop tới goal nhỏ nhất sau khi thành công; hòa thì theo định danh edge.
- Chọn lại sau failure, vì edge thất bại bị loại khỏi tập hợp lệ. Không dùng xác suất.

Thông tin mỗi phương pháp dùng: `tables/TABLE_METHOD_INFORMATION.md`. Cả hai baseline là tất định, đánh giá chính xác một lần cho mỗi task × manifest; 7 test đơn vị.

### H. Giao thức holdout

| Hạng mục | Giá trị |
|---|---|
| Phát triển (dev) | 15 task / 8 nhóm × manifest 20261104/05/06 — mọi lựa chọn phương pháp chỉ dùng tập này |
| Holdout | 41 entry báo cáo, không dùng khi phát triển |
| Manifest holdout | 20261111 (SHA 15998b42…), 20261112 (7d3de3b3…), 20261113 (4a52259d…), mỗi manifest 4.366 edge |
| Seed Q | 101–105 → 41 × 3 × 5 = **615 run** |
| Nhóm | 10 nhóm cấu trúc (các entry có tập action ban đầu giống hệt nhau sau khi thay entry bằng ký hiệu chung), tính trước khi đánh giá |
| Đánh giá | Return, P(goal), P(detected) và số action là **kỳ vọng chính xác** của policy (evaluator DP trên MDP), không phải trung bình mẫu |

### I. Chỉ số và cách gộp

- **Chất lượng tấn công:** expected return ↑, P(goal) ↑, P(detected) ↓, số action kỳ vọng ↓.
- **Chi phí phục vụ:**
  - cold latency ↓ (Q: nạp Q-table + quyết định đầu; Dijkstra: lập đường; Greedy: quyết định đầu);
  - warm/cached latency ↓;
  - RAM phục vụ ↓ (tracemalloc);
  - thời gian train ↓.
- **Choke point (mục K):** ΔV ↑, ΔP(goal) ↑, alternative-edge coverage ↑, tỷ lệ entry mất đường tới goal.
- **Gộp:** seed → task → nhóm (trong mỗi manifest) → trung bình 3 manifest → trung bình **không trọng số** của 10 nhóm.
- **So sánh:** chênh lệch ghép cặp theo 10 nhóm, KTC 95% dạng t (9 bậc tự do, t = 2,262).
- **Luật "Q thắng", khóa trước kết quả:** chênh lệch nghiêng về Q **và** KTC không chứa 0 **và** Q tốt hơn ở ≥ 6/10 nhóm.
  - Nếu KTC nằm hẳn phía đối thủ và đối thủ tốt hơn ở ≥ 6/10 nhóm: "Q thua".
  - Các trường hợp còn lại: "chưa xác nhận".

---

## Chương 4. Kết quả

### J. Kết quả holdout

Bảng đầy đủ: `tables/TABLE_MAIN_BENCHMARK.md`. Ma trận: `figures/fig_win_loss_matrix.png`.

| Chỉ số | Q-learning | Dijkstra ít hop | Greedy topology | Q so với Dijkstra ít hop | Q so với Greedy topology |
|---|---|---|---|---|---|
| Expected return ↑ | **50,56** | 37,79 | 42,81 | **thắng** +12,77 [3,92; 21,63], 10/0/0 | chưa xác nhận +7,75 [−0,42; 15,92], 8/0/2 |
| P(goal) ↑ | **0,643** | 0,527 | 0,601 | **thắng** +0,116 [0,044; 0,188], 10/0/0 | chưa xác nhận +0,042 [−0,019; 0,103], 7/0/3 |
| P(detected) ↓ | **0,204** | 0,250 | 0,289 | **thắng** −0,046 [0,007; 0,085], 9/0/1 | **thắng** −0,085 [0,039; 0,131], 10/0/0 |
| Số action kỳ vọng ↓ | 3,53 | **2,42** | 2,82 | thua, 0/0/10 | thua, 0/0/10 |
| Cold latency ↓ | **9,5 ms** | 251 ms | 97 ms | **thắng**, 10/0/0 | chưa xác nhận, 8/0/2 |
| Warm/cached latency ↓ | 65 µs | **0,035 µs** (đường lưu) | 36 ms | thua, 0/0/10 | **thắng**, 10/0/0 |
| RAM phục vụ lạnh ↓ | 5,92 MiB | 17,70 MiB | **0,25 MiB** | chưa xác nhận, 8/0/2 | thua, 0/0/10 |
| RAM khi đường đã lưu ↓ | 5,92 MiB | **145 byte** | — | thua, 0/0/10 | — |
| Thời gian train ↓ | 40 s / task / seed | **0** | **0** | thua | thua |

Ghi chú: chênh lệch P(detected) ghi theo hướng "Q thấp hơn bao nhiêu". KTC là của mức giảm. W/T/L là số nhóm Q thắng/hòa/thua.

**Diễn giải:**
- Q vượt Dijkstra ít hop về cả ba chỉ số chất lượng tấn công. Lý do: Q phản ứng theo state, tức chọn edge khác sau failure thay vì dừng, nên tới goal thường xuyên hơn.
- So với Greedy topology, vốn cũng chọn lại sau failure, Q **chỉ được xác nhận** thấp hơn về P(detected). Return và P(goal) nghiêng về Q nhưng KTC chứa 0.
- Cái giá: Q tốn thêm khoảng 1,1 action so với Dijkstra và 0,7 action so với Greedy, và cần train trước.
- **Hội tụ** (`fig_q_convergence`): return chính xác của policy tại 1k / 5k / 10k / 25k / 50k episode là 38,0 / 45,3 / 47,2 / 49,0 / 50,6. Policy vượt Dijkstra ít hop từ khoảng 1k episode và Greedy topology từ khoảng 5k episode (so sánh mô tả, không kiểm định). Return vẫn tăng ở 50k, chưa bão hòa.

### K. Kiểm chứng choke point (counterfactual)

**Cách làm:**
1. Mỗi phương pháp tính **occupancy chính xác** của policy của nó (xác suất đi qua từng edge).
2. Lấy 3 edge có occupancy cao nhất.
3. Gỡ 3 edge đó trên **bản sao graph**.
4. Đo lại attacker tối ưu bằng DP chính xác:
   - ΔV = mức giảm return tối ưu;
   - ΔP(goal) = mức giảm xác suất tới goal;
   - coverage = tỷ lệ occupancy của tuyến tối ưu ban đầu nằm trên edge bị gỡ.

| Chỉ số | Q | Dijkstra ít hop | Greedy topology | Q so với từng baseline |
|---|---|---|---|---|
| ΔV ↑ | **22,79** | 18,30 | 18,30 | **thắng** +4,50 [1,93; 7,07], 8/2/0 |
| ΔP(goal) ↑ | **0,234** | 0,208 | 0,208 | **thắng** +0,026 [0,008; 0,045], 6/3/1 |
| Coverage ↑ | **0,538** | 0,300 | 0,300 | **thắng** +0,238 [0,119; 0,357], 10/0/0 |
| Tỷ lệ entry mất đường tới goal | 0,301 | 0,300 | 0,300 | chưa xác nhận, 1/9/0 |

- Hai baseline có top-3 **trùng nhau ở 123/123** task × manifest, vì Greedy đi đúng đường ít hop từ state đầu. Padding top-3 bằng 0.
- Q phân bổ occupancy lên cả các nhánh thay thế (sau failure). Vì vậy top-3 của Q trúng tuyến tối ưu của attacker nhiều hơn.
- Đây là **kiểm chứng trên bản sao graph mô phỏng**, không phải remediation đã áp dụng trên AD thật.

### L. Đánh đổi thực tiễn

Chi tiết: `tables/TABLE_PRACTICAL_TRADEOFFS.md`, `figures/fig_latency.png`, `figures/fig_serving_ram.png`.

- **Q phù hợp khi:**
  - xác suất từng bước không biết trước;
  - cần policy phản ứng theo failure;
  - cần xếp hạng choke point;
  - chấp nhận khoảng 40 s train mỗi task × seed.
- **Dijkstra ít hop phù hợp khi:** cần ít bước nhất, không muốn train, hoặc có thể lưu đường sẵn (0,035 µs và 145 byte mỗi lần dùng).
- **Greedy topology phù hợp khi:** cần RAM rất thấp (0,25 MiB).
- **Latency phụ thuộc kịch bản:**
  - Q nhanh hơn Dijkstra **chỉ khi Dijkstra phải lập đường** (cold).
  - Q chậm hơn hẳn khi Dijkstra đọc đường đã lưu.
  - Q nhanh hơn Greedy ở mỗi quyết định warm (65 µs so với 36 ms).

### M. Hạn chế

1. **Đối chứng mạnh:** khi biết đầy đủ xác suất từng edge, Dijkstra −ln(ps) vượt Q (bảng dưới; nguồn `R3_FINAL_RL_RESULTS.md`, không chạy lại).
2. **Số action và chi phí train:** Q thua cả hai baseline truyền thống về số action kỳ vọng và thời gian train.
3. **So với Greedy topology:** return, P(goal) và cold latency chưa được xác nhận thống kê.
4. **Khoảng cách tới tối ưu:** Q (50,56) còn cách DP oracle (60,39) khoảng 9,8 điểm. Nguyên nhân chính là sai số ước lượng ở các state nhiều action (tới khoảng 2.300 action) và việc khám phá chưa đủ. Return vẫn tăng ở 50k episode.
5. **Giả định mô phỏng:**
   - Dữ liệu AD là tổng hợp (ADSynth).
   - Xác suất U(0; 0,2) là giả định chung.
   - Kết quả phụ thuộc manifest: ở giai đoạn pilot dev, kết luận đổi chiều giữa các manifest.
6. **Phạm vi holdout:** chỉ một target (Domain Admins), d* = 3, horizon 4 bước.
7. **Mỗi task cần train riêng:** Q-table không chuyển giao giữa các entry.

**Đối chứng mạnh (probability-aware), chỉ mang tính bổ sung:**

| Chỉ số | Q | Dijkstra −ln(ps) | Greedy theo ps | DP oracle |
|---|---|---|---|---|
| Expected return | 50,56 | **54,07** | 48,15 | 60,39 |
| P(goal) | 0,643 | 0,653 | 0,616 | 0,722 |
| P(detected) | 0,204 | **0,168** | 0,198 | 0,173 |
| Số action kỳ vọng | 3,53 | **2,80** | 3,60 | 3,11 |
| Choke ΔV | 22,79 | **25,38** | 20,82 | — |

Q thua Dijkstra −ln(ps) về return, P(detected), số action và cả ba chỉ số choke point. Q chỉ thắng ở cold latency và RAM lạnh.

### N. Amendment sau holdout

- **Đề cương** đăng ký so sánh với Dijkstra đường ngắn nhất truyền thống (ít hop).
- **Đánh giá cuối ban đầu** (`final_evaluation_v1`) lại dùng Dijkstra −ln(ps) và Greedy theo xác suất. Hai baseline này đọc xác suất của toàn graph, mạnh hơn đề cương.
- **Amendment `baseline_alignment_v1`:**
  - được lập **sau** khi đã có kết quả holdout và được công khai (`AMENDMENT.md`);
  - định nghĩa hai baseline truyền thống được khóa trong plan `7efe5f11…` **trước** kết quả baseline mới đầu tiên;
  - Q **không** train lại; giữ nguyên holdout, manifest, nhóm, evaluator, cách gộp và luật thắng.
- **Đã có trước amendment:** một chẩn đoán fewest-hop trên **dev** (root_cause_v1). Trên holdout chưa từng tính trước amendment.
- **Kết quả cũ:** giữ nguyên làm đối chứng mạnh (mục M), không bị thay thế hay che giấu.
- **Rủi ro HARKing:** vì amendment lập sau khi biết kết quả với baseline mạnh, người đọc cần đánh giá kết quả bảng chính **cùng với** mục M.

### O. Kết luận

> Trên 41 entry holdout, goal-aware filtered Q-learning đạt expected return cao hơn Dijkstra ít hop truyền thống (50,56 so với 37,79), xác suất đạt mục tiêu cao hơn (0,643 so với 0,527) và xác suất bị phát hiện thấp hơn (0,204 so với 0,250). Q đồng thời xác định choke point hiệu quả hơn cả Dijkstra ít hop và Greedy topology (ΔV +4,50; ΔP(goal) +0,026; độ phủ tuyến tấn công tối ưu +0,24). So với Greedy topology, Q có xác suất bị phát hiện thấp hơn (0,204 so với 0,289); chênh lệch expected return so với Greedy topology (+7,75) chưa được xác nhận thống kê. Đổi lại, Q thực hiện nhiều action hơn và cần khoảng 40 s train cho mỗi task. Khi so với Dijkstra trọng số xác suất, vốn biết đầy đủ xác suất thành công của từng edge, Q không vượt về expected return hay hiệu quả xác định choke point.

**Không được viết:** "Q thắng toàn diện", "Q luôn nhanh hơn", "Q tối ưu", "Q thắng Greedy về return", "Q tốt hơn weighted Dijkstra", "remediation đã áp dụng trên AD thật".

# Chương 3–4: Phương pháp và kết quả Q-learning cho đường tấn công Active Directory

Bản này thay thế `outputs/review3/rl_final_integration_v1/THESIS_RL_METHOD_AND_RESULTS.md` khi viết luận văn. Bản cũ giữ nguyên làm lịch sử. Các khác biệt được ghi trong `FINAL_AUDIT.md`.

**Quy ước trong mọi bảng:**
- ↑ là cao hơn tốt, ↓ là thấp hơn tốt.
- Bộ ba W/T/L là số nhóm Q thắng / hòa / thua trên 10 nhóm.
- Chênh lệch luôn tính theo hướng có lợi cho Q: số dương nghĩa là Q tốt hơn, kể cả với chỉ số ↓.
- Trong ngoặc vuông là KTC 95% của chênh lệch.
- Nhãn: **Q thắng**, **đối thủ thắng**, **chưa xác nhận**, theo luật ở mục H.

---

# Chương 3. Phương pháp

## A. Bài toán nghiên cứu

Kẻ tấn công trong Active Directory (AD) thường chiếm dần quyền theo chuỗi quan hệ giữa các đối tượng. Các công cụ truyền thống tìm đường ngắn nhất trên graph quyền. Cách này giả định đường đi là tĩnh: nó không tính tới việc một bước có thể thất bại, bị phát hiện, và kẻ tấn công có thể đổi hướng sau đó.

Đồ án đặt hai câu hỏi trên graph AD mô phỏng:

1. Một policy học từ trải nghiệm có đạt kết quả tốt hơn các baseline truyền thống chỉ dùng topology không, khi kết quả mỗi bước là ngẫu nhiên và không biết trước xác suất?
2. Occupancy (xác suất đi qua từng edge) của policy đó có giúp xếp hạng choke point tốt hơn không?

**Phạm vi:** hệ thống dự đoán và xếp hạng choke point trên graph mô phỏng. Việc gỡ edge chỉ là kiểm chứng phản thực tế trên bản sao graph. Hệ thống không khuyến nghị và không thực hiện thay đổi nào trên Active Directory thật.

## B. Mô hình graph AD

- **Dữ liệu:** dataset tổng hợp ADSynth, chuyển thành graph tấn công. Node là principal (user, group, computer…). Edge là một khả năng tấn công từ principal đang kiểm soát tới đối tượng khác, theo action model `a3-capabilities-v2`. Tên này chỉ là tên action model dùng chung, không phải dữ liệu A3.
- **Lát cắt thí nghiệm:** 4.366 action (edge).
- **Định danh edge:** ổn định, gồm id, loại, capability, source, target, actor, member, permission holder và permission mode.
- **Mục tiêu:** Domain Admins (RID −512), chế độ `OBJECT_CONTROL`.

## C. State, action, transition và horizon

**State** gồm: tập principal đang kiểm soát, membership đã thêm, ticket đã có, số bước còn lại, tập edge đã thất bại trong episode và cờ bị phát hiện.

**Action:** một edge khả dụng trong state hiện tại và chưa thất bại.

**Transition:** mỗi lần thực hiện edge `e` cho đúng một trong ba kết quả:

| Kết quả | Xác suất | Hệ quả |
|---|---|---|
| Thành công | ps(e) = 1 − pf(e) − pd(e) | Chuyển state theo action model |
| Thất bại | pf(e) | Không kết thúc; `e` bị chặn tới hết episode |
| Bị phát hiện | pd(e) | Kết thúc episode ngay |

**Xác suất:** pf(e), pd(e) ~ U(0; 0,2), độc lập, lấy **một lần** cho mỗi edge trong mỗi manifest, không lấy lại theo episode. Vì vậy ps(e) nằm trong [0,6; 1]. Việc lấy mẫu tất định bằng SHA-256; manifest được sinh lại và kiểm SHA.

**Horizon:** H = d* + 1, với d* là khoảng cách ít hop nhất. Cả 41 entry holdout có d* = 3, nên H = 4. Hết horizon thì kết thúc episode, không có reward bổ sung.

## D. Reward và nguồn

**R = −1 + 100·I(goal) − 50·I(detected)**

| Tình huống | Reward ròng của bước | Loại giá trị |
|---|---:|---|
| Thành công trung gian | −1 | Hệ số trích dẫn |
| Thất bại | −1 | Hệ số trích dẫn; luật chặn edge là quy ước của đồ án |
| Tới goal | +99 | **Suy ra** từ công thức: −1 + 100 |
| Bị phát hiện | −51 | **Suy ra** từ công thức: −1 − 50 |
| Dead-end, không thực hiện action mới | 0 bổ sung | Quy ước của đồ án |
| Hết horizon, không thực hiện action mới | 0 bổ sung | Quy ước của đồ án |

**Nguồn hệ số reward.** Rigaki, Lukáš, Catania và Garcia, "Out of the Cage: How Stochastic Parrots Win in Cyber Security Environments", ICAART 2024, DOI 10.5220/0012391800003636. Bài báo mô tả môi trường NetSecGame: −1 cho mỗi bước, 100 khi tới goal, −50 khi bị defender phát hiện.

Có ba điểm cần nói rõ:
- NetSecGame là môi trường an ninh mạng, không phải môi trường AD. Áp các hệ số này cho AD là lựa chọn mô hình hóa của đồ án.
- Bài báo có hai cách diễn đạt về −1: "any step" ở phần mô tả reward, và "each step where the goal is not reached" ở phần mô tả agent. Đồ án theo cách thứ nhất, nên bước tới goal có giá trị ròng +99.
- Đây là trọng số mô phỏng có tiền lệ công bố, **không phải chi phí thực tế đã đo**.

**Nguồn mô hình transition.** Goel, Ward, Neumann, Neumann, Nguyen và Guo, "Defending Active Directory by Combining Neural Network based Dynamic Program and Evolutionary Diversity Optimisation", GECCO 2022, DOI 10.1145/3512290.3528729, arXiv:2204.03397. Bài báo mô hình mỗi edge AD có pd và pf, với ps = 1 − pd − pf: bị phát hiện thì kết thúc, thất bại thì thử edge khác.

U(0; 0,2) là phân phối bài báo dùng cho trường hợp pf và pd độc lập; bài báo còn xét trường hợp tương quan thuận và nghịch. Đồ án chỉ dùng trường hợp độc lập.

**U(0; 0,2) là giả định mô phỏng đã công bố, không phải xác suất thực nghiệm của từng kỹ thuật AD.** Áp một phân phối chung cho mọi loại edge là quy ước của đồ án.

## E. Q-learning C5 và goal-aware filter

Phương pháp chính là **goal-aware filtered tabular Q-learning**, cấu hình C5, freeze tại `configs/grounded_v2_c5_freeze.yaml`.

| Tham số | Giá trị |
|---|---|
| Learning rate | α = 0,5/√n, với n là số lần thăm |
| Discount | γ = 1 |
| ε-greedy | 1,0 → 0,4, hệ số giảm 0,9999389158169231 |
| Khám phá | count-based |
| Replay | 1 lượt reverse replay |
| Số episode | 50.000 cho mỗi task × seed |
| Suy luận | greedy theo Q; hòa thì chọn id nhỏ nhất |

**Goal-aware filter.** Khi train, một action chỉ được đề xuất nếu từ successor (khi action thành công) vẫn còn đường tới goal trong số bước còn lại; nếu không action nào đạt thì đề xuất mọi action hợp lệ. Filter đọc graph, goal, số bước còn lại và state; **không** đọc ps/pf/pd, giá trị DP hay đường Dijkstra.

Vì filter dùng thông tin topology nên đây **không** phải "Q-learning thuần". Hai đo lường trên development cho thấy vai trò của nó:
- **Có ích:** bỏ filter thì ở 13/15 task, policy cuối có P(goal) = 0 (manifest 20261104, seed 1).
- **Không làm mất tối ưu:** giá trị DP có filter bằng DP đầy đủ ở 45/45 task × manifest.

**Lý do giữ C5.** Các hướng cải tiến sau đều không qua gate khóa trước, trên development: sửa TD (td_repair), afterstate, xếp hạng choke theo advantage, Dyna-Q (khoảng cách tới DP 21,7 / 18,0 / 17,1, so với 13,0 của C5). Sau khi freeze không có tuning thêm.

## F. Hai baseline truyền thống

**Traditional static fewest-hop Dijkstra**
- Mỗi edge có cost = 1; chỉ dùng topology, start và goal.
- Nhiều đường cùng số hop thì chọn chuỗi edge identity nhỏ nhất.
- Lập đường một lần; gặp failure thì dừng (static-abort).

**Traditional topology-only Greedy**
- Tại mỗi state, chọn action hợp lệ có successor gần goal nhất theo hop; hòa thì theo edge identity.
- Sau failure, chọn lại trong các action còn hợp lệ.
- Không đọc xác suất, reward, Q hay DP.

Cả hai baseline tất định, mỗi task × manifest đánh giá một lần. Việc không đọc xác suất được kiểm bằng AST và test.

| Phương pháp | Đọc xác suất khi quyết định | Cần train | Phản ứng sau failure |
|---|---|---|---|
| Q-learning C5 | Không; chỉ học qua mẫu outcome | Có | Có |
| Dijkstra ít hop | Không | Không | Không |
| Greedy topology | Không | Không | Có |

Chi tiết: `outputs/review3/rl_final_integration_v1/tables/TABLE_METHOD_INFORMATION.md`.

## G. Thiết kế development và holdout

| Hạng mục | Development | Holdout |
|---|---|---|
| Entry | 15 task, 8 nhóm | 41 entry, 10 nhóm cấu trúc |
| Manifest | 20261104, 20261105, 20261106 | 20261111, 20261112, 20261113 |
| Seed Q | 1–5 | 101–105 |
| Số run Q | 225 (pilot) | **615** |
| Dùng để | Chọn phương pháp, chẩn đoán | Chỉ báo cáo kết quả cuối |

Hai tập entry không trùng nhau (đã kiểm tra trên plan). Nhóm cấu trúc gồm các entry có tập action ban đầu giống nhau, sau khi thay entry bằng ký hiệu chung; nhóm được tính trước khi đánh giá. Kích thước nhóm không đều, từ 1 đến 8 entry.

Phương pháp cuối được chốt trước khi job holdout đầu tiên chạy. Mọi giá trị chất lượng là **kỳ vọng chính xác** của policy, tính bằng evaluator trên MDP, không phải trung bình mẫu.

## H. Luật thống kê và KTC 95%

**Cách gộp:** seed → task → nhóm → trung bình 3 manifest → trung bình **không trọng số** của 10 nhóm.

**So sánh:** chênh lệch ghép cặp theo 10 nhóm, KTC 95% dạng t với 9 bậc tự do (t = 2,262).

| Nhãn | Điều kiện, khóa trước kết quả |
|---|---|
| **Q thắng** | Chênh lệch nghiêng về Q **và** KTC không chứa 0 **và** Q tốt hơn ở ≥ 6/10 nhóm |
| **Đối thủ thắng** | KTC nằm hẳn về phía đối thủ **và** đối thủ tốt hơn ở ≥ 6/10 nhóm |
| **Chưa xác nhận** | Các trường hợp còn lại |

---

# Chương 4. Kết quả

## I. Kết quả benchmark

Nguồn: `outputs/reward_reference_v2_grounded/baseline_alignment_v1/main_benchmark.csv`.

| Chỉ số | Q-learning C5 | Dijkstra ít hop | Greedy topology | Q so với Dijkstra | Q so với Greedy |
|---|---:|---:|---:|---|---|
| Expected return ↑ | 50,56 | 37,79 | 42,81 | **Q thắng** +12,77 [3,92; 21,63], 10/0/0 | **Chưa xác nhận** +7,75 [−0,42; 15,92], 8/0/2 |
| P(goal) ↑ | 0,643 | 0,527 | 0,601 | **Q thắng** +0,116 [0,044; 0,188], 10/0/0 | **Chưa xác nhận** +0,042 [−0,019; 0,103], 7/0/3 |
| P(detected) ↓ | 0,204 | 0,250 | 0,289 | **Q thắng** +0,046 [0,007; 0,085], 9/0/1 | **Q thắng** +0,085 [0,039; 0,131], 10/0/0 |
| Số action kỳ vọng ↓ | 3,53 | 2,42 | 2,82 | **Đối thủ thắng** −1,11 [−1,41; −0,82], 0/0/10 | **Đối thủ thắng** −0,71 [−0,87; −0,55], 0/0/10 |

Hình: `outputs/review3/rl_final_integration_v1/figures/fig_expected_return.png`, `fig_goal_detection.png`, `fig_expected_actions.png`, `fig_win_loss_matrix.png` (cùng thư mục).

**Diễn giải:**
- So với Dijkstra ít hop, Q đạt return và P(goal) cao hơn, P(detected) thấp hơn. Khác biệt về cách hoạt động là Q chọn tiếp sau failure, còn Dijkstra dừng lại.
- So với Greedy topology, vốn cũng chọn lại sau failure, **chỉ** P(detected) được xác nhận. Return và P(goal) nghiêng về Q ở trung bình nhưng KTC còn chứa 0. Vì vậy không thể kết luận Q hơn Greedy về hai chỉ số này.
- Cái giá là Q thực hiện nhiều action hơn cả hai baseline.

## J. Kết quả choke-point

**Cách đo:**
1. Mỗi phương pháp tính occupancy chính xác của policy của nó.
2. Lấy 3 edge có occupancy cao nhất.
3. Gỡ 3 edge đó trên **bản sao graph**.
4. Đo lại attacker tối ưu bằng DP chính xác.

Đây là kiểm chứng phản thực tế trên graph mô phỏng, không phải sửa AD thật.

| Chỉ số | Q-learning C5 | Dijkstra ít hop | Greedy topology | Q so với từng baseline |
|---|---:|---:|---:|---|
| Choke top-3 ΔV ↑ | 22,79 | 18,30 | 18,30 | **Q thắng** +4,50 [1,93; 7,07], 8/2/0 |
| Choke top-3 ΔP(goal) ↑ | 0,234 | 0,208 | 0,208 | **Q thắng** +0,026 [0,008; 0,045], 6/3/1 |
| Alternative-edge coverage ↑ | 0,538 | 0,300 | 0,300 | **Q thắng** +0,238 [0,119; 0,357], 10/0/0 |
| Tỷ lệ entry mất đường tới goal ↑ | 0,301 | 0,300 | 0,300 | **Chưa xác nhận** +0,001 [−0,001; 0,003], 1/9/0 |

Hình: `outputs/review3/rl_final_integration_v1/figures/fig_choke_delta.png`, `fig_alternative_coverage.png`.

**Ghi chú:**
- Top-3 của hai baseline trùng nhau ở 123/123 task × manifest, vì Greedy đi đúng đường ít hop từ state đầu. Hai cột baseline vì thế bằng nhau, và so với Dijkstra hay Greedy cũng là cùng một phép so.
- Coverage là tỷ lệ occupancy của tuyến tấn công tối ưu ban đầu nằm trên 3 edge bị gỡ. Nó không đếm số đường thay thế.
- ΔP(goal) đạt ngưỡng 6/10 nhóm vừa đúng mức tối thiểu.

## K. Learning convergence

| Episode | 1.000 | 5.000 | 10.000 | 25.000 | 50.000 |
|---|---:|---:|---:|---:|---:|
| Return chính xác của policy Q ↑ | 38,0 | 45,3 | 47,2 | 49,0 | 50,6 |

Hình: `outputs/review3/rl_final_integration_v1/figures/fig_q_convergence.png`. Nguồn: `final_runs.jsonl.gz`.

Return vẫn tăng ở mốc 50.000, nên policy **chưa bão hòa**. Đây là mô tả; không có kiểm định cho từng mốc. Số episode không được tăng trên holdout, vì điều đó sẽ là tuning sau khi xem kết quả.

## L. Hiệu năng: latency, RAM, training

| Chỉ số ↓ | Q-learning C5 | Dijkstra ít hop | Greedy topology | Q so với Dijkstra | Q so với Greedy |
|---|---:|---:|---:|---|---|
| Cold latency | 0,0095 s | 0,251 s | 0,097 s | **Q thắng** +0,242 s [0,023; 0,461], 10/0/0 | **Chưa xác nhận** +0,088 s [−0,014; 0,189], 8/0/2 |
| Warm / cached latency mỗi quyết định | 65 µs | 0,035 µs | 36 ms | **Đối thủ thắng** −64 µs [−104; −25], 0/0/10 | **Q thắng** +35,7 ms [4,7; 66,7], 10/0/0 |
| Serving RAM lạnh | 5,92 MiB | 17,70 MiB | 0,25 MiB | **Chưa xác nhận** +11,78 MiB [−2,10; 25,67], 8/0/2 | **Đối thủ thắng** −5,66 MiB [−9,62; −1,70], 0/0/10 |
| RAM khi Dijkstra đã lưu đường | 5,92 MiB | 145 byte | — | **Đối thủ thắng** −5,91 MiB [−10,10; −1,73], 0/0/10 | — |
| Thời gian train | 39,99 s | 0 | 0 | **Đối thủ thắng** −39,99 s [−54,80; −25,19], 0/0/10 | **Đối thủ thắng**, cùng số |

Hình: `outputs/review3/rl_final_integration_v1/figures/fig_latency.png`, `fig_serving_ram.png`.

**Định nghĩa:**
- Cold của Q: nạp Q-table và quyết định đầu.
- Cold của Dijkstra: lập đường.
- Warm của Q: mỗi quyết định khi bảng đã nạp.
- Cached của Dijkstra: đọc action kế tiếp của đường đã lưu.

**Diễn giải:** Q chỉ nhanh hơn Dijkstra **khi Dijkstra phải lập đường từ đầu**, và Q cần train trước. Khi đường đã lưu, Dijkstra thắng rõ về cả latency và RAM. Thời gian train 39,99 s là trung bình cho mỗi task × seed; từng run dao động từ 14,6 s đến 104,6 s. Latency và RAM phụ thuộc máy đo (xem mục O).

## M. Đối chứng mạnh bổ sung (probability-aware)

Phần này **không** thuộc baseline chính của đề cương. Các phương pháp ở đây đọc xác suất của toàn graph, tức biết thông tin mà Q và hai baseline chính không được đọc trực tiếp. DP là oracle: một cận trên để tham chiếu, không phải đối thủ.

Nguồn: `outputs/reward_reference_v2_grounded/final_evaluation_v1/complete_benchmark.csv`.

| Chỉ số | Q-learning C5 | Dijkstra −ln(ps) | Q so với Dijkstra −ln(ps) | Greedy theo ps | Q so với Greedy theo ps | DP oracle |
|---|---:|---:|---|---:|---|---:|
| Expected return ↑ | 50,56 | 54,07 | **Đối thủ thắng** −3,50 [−6,73; −0,27], 1/0/9 | 48,15 | **Chưa xác nhận** +2,42 [−0,92; 5,75], 7/0/3 | 60,39 |
| P(goal) ↑ | 0,643 | 0,653 | **Chưa xác nhận** −0,010 [−0,033; 0,013], 2/0/8 | 0,616 | **Chưa xác nhận** +0,027 [−0,001; 0,054], 7/0/3 | 0,722 |
| P(detected) ↓ | 0,204 | 0,168 | **Đối thủ thắng** −0,036 [−0,060; −0,012], 1/0/9 | 0,198 | **Chưa xác nhận** −0,006 [−0,025; 0,013], 4/0/6 | 0,173 |
| Số action ↓ | 3,53 | 2,80 | **Đối thủ thắng** −0,74 [−0,97; −0,51], 0/0/10 | 3,60 | **Chưa xác nhận** +0,07 [−0,01; 0,15], 6/0/4 | 3,11 |
| Choke ΔV ↑ | 22,79 | 25,38 | **Đối thủ thắng** −2,59 [−4,51; −0,66], 2/2/6 | 20,82 | **Chưa xác nhận** +1,97 [−0,15; 4,09], 6/2/2 | — |
| Choke ΔP(goal) ↑ | 0,234 | 0,254 | **Đối thủ thắng** −0,021 [−0,033; −0,008], 0/3/7 | 0,221 | **Q thắng** +0,013 [0,001; 0,024], 6/3/1 | — |
| Coverage ↑ | 0,538 | 0,742 | **Đối thủ thắng** −0,204 [−0,300; −0,108], 1/0/9 | 0,428 | **Q thắng** +0,110 [0,023; 0,197], 8/0/2 | — |
| Cold latency ↓ | 0,0095 s | 3,72 s | **Q thắng** +3,71 s [2,49; 4,93], 10/0/0 | 0,953 s | **Chưa xác nhận** +0,94 s [−0,64; 2,53], 8/0/2 | — |
| Serving RAM lạnh ↓ | 5,92 MiB | 289,95 MiB | **Q thắng** +284,04 MiB [189,49; 378,58], 10/0/0 | 1,93 MiB | **Đối thủ thắng** −3,99 MiB [−7,51; −0,47], 1/0/9 | — |

**Kết luận của phần này:** khi xác suất từng edge đã biết đầy đủ, Dijkstra −ln(ps) tốt hơn Q về return, P(detected), số action và cả ba chỉ số choke. Q **không** thắng Dijkstra trọng số xác suất về expected return. So với đối thủ này, Q chỉ thắng ở cold latency và RAM lạnh, là các lợi thế không còn khi đường đã lưu.

**Khoảng cách tới tối ưu:** Q (50,56) còn cách DP (60,39) 9,83 điểm. Telemetry trên 6 run development cho thấy phần mất chủ yếu do sai số ước lượng ở action đã thử nhiều lần và thiếu khám phá ở các state rất nhiều action (tới 2.308 action). Đây là chẩn đoán trên development, không phải đo trên holdout.

**Ghi chú về DP:** DP oracle không có quyền chủ động dừng. Ở 3 dòng holdout (manifest 20261112, task 1052/1108/1308), Dijkstra −ln(ps) với static-abort đạt 58,807, cao hơn DP 58,724, vì static-abort được dừng giữa chừng. DP có quyền dừng đạt 60,405. Các dòng này được giữ nguyên và công khai.

## N. UAT và tích hợp sản phẩm

Hệ thống có hai trang:
- `/rl-final-results`: hiển thị bằng chứng đã khóa, kiểm SHA-256 trước khi trả dữ liệu.
- `/grounded`: upload ZIP, chọn start/goal, chạy cả ba phương pháp trên **một task**, kèm cache Q-table, lịch sử và xuất file.

| Kiểm thử | Kết quả | Nguồn |
|---|---:|---|
| UAT qua HTTP thật | 120/120 check | `release_uat_v1/uat_http_final.json` |
| UAT trình duyệt tương tác | 50/50 check | `release_uat_v1/uat_browser_final.json` |
| Lỗi tích hợp phát hiện và đã sửa | 15 | `release_uat_v1/UAT_FIXES.md` |
| Test backend | 2.450 pass, 149 fail, 49 error | `release_uat_v1/TEST_REPORT.md` |
| Test frontend | 383/383 pass | như trên |

(`release_uat_v1/` nằm trong `outputs/review3/rl_final_integration_v1/`.)

**Giới hạn của phần này:**
- UAT cuối dùng **ADSynth**, chưa UAT trên SharpHound thật ngoài A3. Dữ liệu A3 đã bị loại khỏi demo và UAT.
- 198 test backend lỗi là lỗi lịch sử: đúng 198 test ID này cũng lỗi khi chạy trên code trước khi tích hợp, và không có test ID lỗi mới. Phần lớn đến từ hash gate của V2.2 và registry A3 không còn trong workspace.
- Kết quả trên `/grounded` là mô tả một task, không có KTC, **không** được dùng làm kết luận nghiên cứu.
- Hệ thống là nguyên mẫu nghiên cứu, không phải sản phẩm vận hành thật.

## O. Threats to validity

**Giá trị nội tại**
- **Amendment sau holdout.** Đánh giá cuối ban đầu dùng Dijkstra −ln(ps). Baseline truyền thống được thêm **sau** khi đã thấy kết quả holdout, nhằm khớp đề cương. Rủi ro là HARKing. Biện pháp giảm rủi ro: định nghĩa baseline mới, tie-break và luật thắng được khóa trong plan `7efe5f11…` trước kết quả baseline mới đầu tiên; Q không train lại; kết quả cũ giữ nguyên và trình bày ở mục M. Trước amendment đã có một chẩn đoán fewest-hop trên development, cũng được công khai. Rủi ro này được giảm, không bị loại bỏ, nên người đọc cần xem mục I cùng với mục M.
- **Static-abort bất lợi cho Dijkstra ít hop.** Một phần lợi thế của Q so với Dijkstra ít hop đến từ việc baseline này dừng sau failure. Biến thể ít hop có fallback không được đánh giá. Greedy topology có chọn lại, và trước nó return của Q chưa được xác nhận.
- **Không hiệu chỉnh đa so sánh.** Luật thắng áp dụng riêng cho từng chỉ số, không hiệu chỉnh cho nhiều phép so. Các kết quả có KTC sát 0 (P(detected) so với Dijkstra, ΔP(goal)) cần được đọc thận trọng.
- **Thống kê theo nhóm.** Chỉ có 10 nhóm với kích thước không đều (3 nhóm chỉ có 1 entry), và mỗi nhóm có trọng số bằng nhau.

**Giá trị cấu trúc**
- **Reward là trọng số mô phỏng,** mượn từ môi trường an ninh mạng khác, không phải chi phí đo được.
- **U(0; 0,2) áp chung cho mọi loại edge,** không phản ánh khác biệt giữa các kỹ thuật AD. Không có detection tương quan giữa các bước hay defender thích ứng.
- **Filter đưa kiến thức topology vào quá trình học.** Kết quả là của Q có filter, không phải của Q thuần.

**Giá trị ngoại tại**
- **Dữ liệu tổng hợp:** một graph ADSynth, một target (Domain Admins), d* = 3, horizon 4. Không suy rộng sang AD thật.
- **Phụ thuộc manifest:** trên development, so với Dijkstra −ln(ps), Q dương ở cả 8/8 nhóm với manifest 20261105 nhưng âm ở cả 8/8 nhóm với 20261106. Kết luận có thể đổi theo cách lấy mẫu xác suất.
- **Q-table theo từng task:** không chuyển giao giữa các entry.

**Độ tin cậy đo lường**
- Chỉ số chất lượng là kỳ vọng chính xác, tái lập được. Latency và RAM phụ thuộc máy và tải. Số của Q đo trong đợt đánh giá cuối, số của hai baseline đo trong đợt amendment, nên hai đợt có thể khác tải máy.

## P. Hạn chế

1. Q dùng nhiều action hơn cả hai baseline.
2. Q cần train, khoảng 40 s mỗi task × seed; hai baseline không cần.
3. Dijkstra thắng về cached latency và RAM khi lưu đường.
4. Greedy dùng ít serving RAM hơn.
5. Expected return và P(goal) so với Greedy topology chưa được xác nhận.
6. Q không thắng Dijkstra trọng số xác suất về expected return.
7. Policy chưa bão hòa ở 50.000 episode và còn cách DP 9,83 điểm.
8. UAT cuối dùng ADSynth, chưa UAT trên SharpHound thật ngoài A3.
9. Choke point chỉ là kiểm chứng phản thực tế trên graph mô phỏng, không phải sửa AD thật.
10. Reward và xác suất là giả định mô phỏng.

## Q. Kết luận

> Trên 41 entry holdout, goal-aware filtered Q-learning đạt expected return cao hơn Dijkstra ít hop truyền thống (50,56 so với 37,79), xác suất đạt mục tiêu cao hơn (0,643 so với 0,527) và xác suất bị phát hiện thấp hơn (0,204 so với 0,250), đồng thời xác định choke point hiệu quả hơn cả Dijkstra ít hop và Greedy topology (ΔV +4,50; ΔP(goal) +0,026; độ phủ tuyến tấn công tối ưu +0,24). So với Greedy topology, Q có xác suất bị phát hiện thấp hơn (0,204 so với 0,289); chênh lệch expected return so với Greedy topology (+7,75) chưa được xác nhận thống kê. Đổi lại, Q thực hiện nhiều action hơn và cần khoảng 40 s train cho mỗi task. Khi so với Dijkstra trọng số xác suất, vốn biết đầy đủ xác suất thành công của từng edge, Q không vượt về expected return hay hiệu quả xác định choke point.

**Trả lời hai câu hỏi nghiên cứu:**
1. Có, so với Dijkstra ít hop. So với Greedy topology, chỉ P(detected) được xác nhận.
2. Có, so với cả hai baseline truyền thống, trên graph mô phỏng. Không, so với Dijkstra trọng số xác suất.

**Hướng tiếp theo** (không thực hiện trong đồ án): thử trên SharpHound thật ngoài lab A3; dùng xác suất có hiệu chỉnh theo kỹ thuật; thử phương pháp chuyển giao được giữa các task.

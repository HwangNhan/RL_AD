# Báo Cáo Chẩn Đoán Khả Năng Học (Learnability) và Đối Chứng Cơ Chế Thăm Dò Trên ADSynth

## 1. Mục Tiêu và Thiết Lập Thực Nghiệm

Khảo sát hành vi học của Tabular Q-learning trên đồ thị ADSynth (`UP_43e41dd21ecb4860`, kịch bản `configs/scenarios/adsynth_multihop_dc.yaml`), chẩn đoán nguyên nhân gây chậm trễ trong việc tìm thấy đường tấn công mục tiêu, và kiểm nghiệm có đối chứng các cơ chế thăm dò (Epsilon-greedy mặc định vs Count-based exploration tùy chọn thử nghiệm) trên cả hai mô hình hành động `a1-capabilities-v2` và `a3-capabilities-v2`.

### Cấu hình thực nghiệm:
- **Dataset**: ADSynth `UP_43e41dd21ecb4860` (1,109 nodes, 5,548 edges).
- **Mô hình hành động khảo sát**:
  - `a1-capabilities-v2`: Catalog 635 actions (1 hành động khả dụng tại $s_0$).
  - `a3-capabilities-v2`: Catalog 32,460 actions (67 hành động khả dụng tại $s_0$).
- **Kịch bản**: `adsynth_multihop_dc` (Entry: `...-1161`, Target: `...-1008`, Goal Mode: `OBJECT_CONTROL`).
- **Độ sâu tối đa (Horizon)**: 6 bước.
- **Ngân sách học**: 300 episodes/seed.
- **Tham số Q-learning**: $\alpha = 0.2$, $\gamma = 0.9$, $\epsilon_{\text{start}} = 1.0$, $\epsilon_{\text{min}} = 0.05$, $\epsilon_{\text{decay}} = 0.985$.
- **Tập hạt giống (Seeds)**: 42, 43, 44.

---

## 2. Chẩn Đoán Hành Vi Thăm Dò Của Baseline ($\epsilon$-Greedy) Trên Mô Hình A1

Dựa trên dữ liệu theo dõi vết thực thi chi tiết (`outputs/learnability_study/`):

1. **Nút thắt phân nhánh hành động tại $s_2$**:
   - Tại trạng thái $s_0$: Chỉ có 1 hành động hợp lệ (`ADMIN_ACCESS` tới workstation).
   - Tại trạng thái $s_1$: Chỉ có 1 hành động hợp lệ (`SESSION_CREDENTIAL_ACCESS` chiếm quyền người dùng).
   - Tại trạng thái $s_2$: Sau khi có quyền của nhóm Domain Admins, số hành động khả dụng tăng lên 278 hành động (trong đó 274 hành động `CONTROL_OBJECT`, 3 hành động `ADMIN_ACCESS`, 1 hành động `DIRECTORY_REPLICATION_ACCESS`).
   - Trong 278 hành động này, chỉ có 1 hành động dẫn thẳng tới Domain Controller mục tiêu.

2. **Hành vi thăm dò ngẫu nhiên khi $\epsilon$ suy giảm**:
   - Với $\epsilon_{\text{decay}} = 0.985$, sau 100 episodes $\epsilon \approx 0.22$; sau 150 episodes $\epsilon \approx 0.10$.
   - Nếu trong các episode đầu tác nhân chưa chọn trúng hành động mục tiêu tại $s_2$ (xác suất chọn ngẫu nhiên đều là $1/278 \approx 0.36\%$), bảng Q-table toàn bộ vẫn mang giá trị âm do phạt bước đi (-1).
   - Khi đó, trong các lượt exploit, tác nhân chọn các hành động có giá trị khởi tạo 0 hoặc hòa điểm, thường đi vào các nhánh rẽ dài 6 bước (bị ngắt bởi `max_steps`).
   - Kết quả trên Baseline (`a1-capabilities-v2`):
     - **Seed 42**: Đạt mục tiêu lần đầu ở episode 33.
     - **Seed 43**: Đạt mục tiêu lần đầu ở episode 187 (tỷ lệ episode thành công trong training: 23.0%).
     - **Seed 44**: Đạt mục tiêu lần đầu ở episode 157 (tỷ lệ episode thành công trong training: 28.3%).

3. **Hiện tượng no-op**:
   - Trong `AttackPathEnv`, logic lọc hành động khả dụng (`get_available_actions`) đã loại bỏ các cạnh mà đối tượng đích đã bị kiểm soát. Do đó, số bước no-op thuần túy ($s_{t+1} == s_t$) là 0%.
   - Sự chậm trễ diễn ra dưới dạng chuỗi hành động rẽ nhánh hợp lệ nhưng không dẫn tới đích trước khi hết ngân sách bước.

---

## 3. Các Cơ Chế Thăm Dò Được Kiểm Nghiệm

1. **$\epsilon$-Greedy (Mặc định)**:
   - Khám phá ngẫu nhiên đều trên tập hành động khả dụng $\mathcal{A}(s)$.

2. **Count-Based Exploration (Tùy chọn thử nghiệm)**:
   - Trong pha khám phá ($\text{random} < \epsilon$): Ưu tiên các hành động có số lần viếng thăm nhỏ nhất:
     $$\mathcal{A}_{\text{cand}} = \arg\min_{a \in \mathcal{A}(s)} N(s, a)$$
   - Trong pha khai thác: Giải quyết hòa điểm Q-value cao nhất bằng cách ưu tiên hành động có $N(s, a)$ nhỏ nhất.

3. **Adaptive Discovery Decay (Thử nghiệm)**:
   - Giữ $\epsilon \ge 0.5$ cho tới khi chạm đích lần đầu, sau đó kích hoạt suy giảm $\epsilon_{\text{decay}} = 0.985$.

---

## 4. Bảng Kết Quả Đối Chứng Chi Tiết

### Bảng 1: Mô hình hành động `a1-capabilities-v2` (Catalog 635 actions)

| Chiến Lược Thăm Dò | Seed | Episode Đạt Goal Lần Đầu | Tỷ Lệ Episode Đạt Goal (Training) | Số State Đã Thăm $\|S_{\text{visited}}\|$ | Tổng Số Bước Học | Chi Phí Hops (Greedy Eval) | Kết Quả Greedy Eval | Replay | $T_{\text{train}}$ (s) | $T_{\text{eval}}$ (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline** ($\epsilon$-greedy, decay cố định) | 42 | 33 | 221 / 300 (73.7%) | 287 | 1,141 | 3 hops | Thành công (goal) | True | 0.2331s | 0.0001s |
| *(Mặc định)* | 43 | 187 | 69 / 300 (23.0%) | 734 | 1,595 | 3 hops | Thành công (goal) | True | 0.3469s | 0.0003s |
| | 44 | 157 | 85 / 300 (28.3%) | 690 | 1,549 | 3 hops | Thành công (goal) | True | 0.3262s | 0.0001s |
| **Baseline Trung Bình** | — | **125.7 ep** | **125.0 / 300 (41.7%)** | **570.3** | **1,428.3** | **3.0 hops** | **100% Goal** | **True** | **0.3021s** | **0.0002s** |
| | | | | | | | | | | |
| **Count-Based** (decay cố định) | 42 | 17 | 231 / 300 (77.0%) | 254 | 1,107 | 3 hops | Thành công (goal) | True | 0.2508s | 0.0001s |
| *(Tùy chọn thử nghiệm)* | 43 | 43 | 230 / 300 (76.7%) | 257 | 1,110 | 3 hops | Thành công (goal) | True | 0.2390s | 0.0001s |
| | 44 | 123 | 152 / 300 (50.7%) | 501 | 1,347 | 3 hops | Thành công (goal) | True | 0.3114s | 0.0001s |
| **Count-Based Trung Bình** | — | **61.0 ep** | **204.3 / 300 (68.1%)** | **337.3** | **1,188.0** | **3.0 hops** | **100% Goal** | **True** | **0.2671s** | **0.0002s** |
| | | | | | | | | | | |
| **Adaptive Decay** ($\epsilon$-greedy) | 42 | 33 | 127 / 300 (42.3%) | 570 | 1,673 | 5 hops | Thành công (goal) | True | 0.3570s | 0.0002s |
| | 43 | 120 | 86 / 300 (28.7%) | 689 | 1,547 | 3 hops | Thành công (goal) | True | 0.3109s | 0.0001s |
| | 44 | 62 | 53 / 300 (17.7%) | 778 | 1,646 | 3 hops | Thành công (goal) | True | 0.3842s | 0.0001s |
| **Adaptive Decay Trung Bình** | — | **71.7 ep** | **88.7 / 300 (29.6%)** | **679.0** | **1,622.0** | **3.7 hops** | **100% Goal** | **True** | **0.3507s** | **0.0001s** |
| | | | | | | | | | | |
| **Count-Based + Adaptive** | 42 | 17 | 218 / 300 (72.7%) | 292 | 1,147 | 3 hops | Thành công (goal) | True | 0.2517s | 0.0001s |
| | 43 | 43 | 199 / 300 (66.3%) | 355 | 1,203 | 3 hops | Thành công (goal) | True | 0.2606s | 0.0001s |
| | 44 | 123 | 119 / 300 (39.7%) | 601 | 1,449 | 3 hops | Thành công (goal) | True | 0.3287s | 0.0001s |
| **Kết Hợp Trung Bình** | — | **61.0 ep** | **178.7 / 300 (59.6%)** | **416.0** | **1,266.3** | **3.0 hops** | **100% Goal** | **True** | **0.2803s** | **0.0001s** |

---

### Bảng 2: Mô hình hành động `a3-capabilities-v2` (Catalog 32,460 actions)

Kiểm tra khả năng tương thích của task ADSynth với mô hình hành động A3:
- **Tính hợp lệ của task**: Đường 3-hop tồn tại và đã được kiểm chứng độc lập qua `replay(env, path) = {'success': True, 'path_length': 3, 'total_reward': 98.0}`.
- **Hành vi học tập trong ngân sách 300 episodes**:

| Chiến Lược Thăm Dò | Seed | Episode Đạt Goal Lần Đầu | Tỷ Lệ Episode Đạt Goal (Training) | Số State Đã Thăm $\|S_{\text{visited}}\|$ | Tổng Số Bước Học | Chi Phí Hops (Greedy Eval) | Kết Quả Greedy Eval | Replay | $T_{\text{train}}$ (s) | $T_{\text{eval}}$ (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline** ($\epsilon$-greedy) | 42 | None | 0 / 300 (0.0%) | 1,552 | 1,800 | 6 hops | max_steps | False | 0.3657s | 0.0009s |
| | 43 | None | 0 / 300 (0.0%) | 1,553 | 1,800 | 6 hops | max_steps | False | 0.3663s | 0.0010s |
| | 44 | None | 0 / 300 (0.0%) | 1,554 | 1,800 | 6 hops | max_steps | False | 0.3548s | 0.0009s |
| **Count-Based** | 42 | None | 0 / 300 (0.0%) | 1,557 | 1,800 | 6 hops | max_steps | False | 0.4040s | 0.0009s |
| | 43 | None | 0 / 300 (0.0%) | 1,557 | 1,800 | 6 hops | max_steps | False | 0.4071s | 0.0009s |
| | 44 | None | 0 / 300 (0.0%) | 1,557 | 1,800 | 6 hops | max_steps | False | 0.4027s | 0.0009s |

*Nhận xét về mô hình A3*:
- Mô hình `a3-capabilities-v2` mở rộng catalog lên 32,460 actions; tại trạng thái ban đầu $s_0$ có 67 hành động khả dụng (thay vì 1 hành động như trong mô hình A1).
- Trong ngân sách hữu hạn 300 episodes, việc thăm dò ngẫu nhiên đồng đều hoặc count-based thuần túy chưa đủ để tác nhân tình cờ chọn đúng chuỗi 3 hành động mục tiêu giữa hàng chục ngàn khả năng phân nhánh. BFS cũng trả về `inconclusive` khi giới hạn ngân sách trạng thái.

---

## 5. Phân Tích Khoa Học & Phân Biệt Các Chỉ Số

Cần phân biệt rõ ràng giữa các khái niệm đo lường:
1. **Tỷ lệ episode thành công trong training**: Tỷ lệ phần trăm các episode trong quá trình huấn luyện mà tác nhân chạm tới đích. Chỉ số này phản ánh tần suất nhận được tín hiệu reward trong khi đang học, **không phải là tỷ lệ hội tụ toán học của policy**.
2. **Episode đạt goal lần đầu**: Số episode cần thiết trước khi tác nhân lần đầu tiên tìm thấy trạng thái đích và bắt đầu lan truyền reward dương ngược về Q-table.
3. **Số state đã thăm ($\|S_{\text{visited}}\|$)**: Số trạng thái duy nhất mà tác nhân đã duyệt qua. Việc Count-based có $\|S_{\text{visited}}\|$ thấp hơn trên mô hình A1 (337.3 vs 570.3) là hệ quả của việc tác nhân tìm thấy đích sớm hơn và chuyển sang khai thác đường đi ngắn 3 bước thay vì tiếp tục lang thang vào các nhánh cụt 6 bước. **Không thể kết luận các trạng thái không thăm là "trạng thái vô ích"**.
4. **Kết quả Greedy Evaluation**: Đánh giá chính thức sau huấn luyện khi đặt $\epsilon = 0$. Cả baseline và count-based trên mô hình A1 đều cho kết quả greedy evaluation đạt đích tối ưu 3 hops và vượt qua kiểm chứng `replay()`.

---

## 6. Kiểm Thử Hệ Thống và Tính Toàn Vẹn

1. **Unit Test Bộ Chính Sách Thăm Dò**:
   [`tests/test_exploration_policies.py`](file:///c:/Users/NguyenNhan/Desktop/A1/tests/test_exploration_policies.py) (8/8 passed):
   - Kiểm tra bounds, count preference, tie-breaking, adaptive decay, alias module import, và tích hợp QLearningAgent.
   - Kiểm tra từ chối nghiêm ngặt các giá trị chiến lược không hợp lệ (báo `ValueError`, không fallback âm thầm).
   - Kiểm tra lưu và đọc checkpoint bảo toàn metadata và đảm bảo greedy evaluation cho kết quả nhất quán.

2. **Hồi quy toàn bộ Workspace**:
   - `tests/test_performance_equivalence.py`: 7/7 passed.
   - Toàn bộ suite A3 (`test_a3_*.py`): 99/99 passed.
   - Toàn bộ workspace test suite: **501 passed, 1 deselected** (0 failed).

3. **Toàn vẹn dữ liệu A3**:
   Mã băm SHA-256 của cả 4 snapshot A3 lab giữ nguyên tuyệt đối:
   - `baseline`: `38f70fbd5ed4ca3e1a1cf738ca5318f26340a4dfeab925e0ee5167f847057b7d`
   - `acl_abuse`: `835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5`
   - `kerberoast`: `27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11`
   - `restored`: `ebdc3f8dd6a958f3a8d83b6501f33986a6ceef394ea0f7ab4f189ab6a2da2902`

---

## 7. Kết Luận và Giới Hạn

1. **Vị thế thuật toán**:
   - $\epsilon$-greedy tiếp tục được giữ làm **chiến lược mặc định** của hệ thống.
   - Count-based exploration là một **tùy chọn thử nghiệm có triển vọng** (`promising experimental option`), giúp giảm số episode cần thiết để tìm thấy đích lần đầu trên kịch bản có phân nhánh lớn như mô hình A1.
   - **Không tuyên bố đảm bảo hội tụ hoặc vượt BFS/Dijkstra** chỉ từ kết quả trên 3 seed.

2. **Giới hạn hiện tại**:
   - Checkpoint hiện tại phục vụ **đánh giá inference policy** (`save -> load -> greedy evaluation`). Chưa hỗ trợ tiếp tục huấn luyện chính xác (resume training) do chưa tuần tự hóa trạng thái RNG, epsilon, bộ đếm viếng thăm $N(s, a)$ và scheduler.
   - Trên các không gian hành động có kích thước rất lớn như `a3-capabilities-v2` (32,460 actions), cả $\epsilon$-greedy và count-based đều cần ngân sách episode lớn hơn hoặc cơ chế heuristic tiền xử lý để phát hiện đường đích ban đầu.

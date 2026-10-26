# CHƯƠNG 3: KIẾN TRÚC HỆ THỐNG VÀ THIẾT KẾ MÔ HÌNH HỌC TĂNG CƯỜNG (RL-ADPath)

*Tài liệu đầu vào kỹ thuật cung cấp nội dung chi tiết cho Chương 3 của Khóa luận / Đồ án tốt nghiệp:*
**"Ứng dụng học tăng cường trong xác định nút thắt bảo mật môi trường Active Directory"**

---

## 3.1. Tổng Quan Kiến Trúc Hệ Thống

Hệ thống RL-ADPath được xây dựng theo kiến trúc hướng dịch vụ module hóa (modular architecture), vận hành trên một đường ống một chiều (one-way pipeline), bảo đảm tính bất biến của dữ liệu quan sát và khả năng tái lập độc lập của thuật toán:

```
[ SharpHound Collection (.zip) ]
                 │
                 ▼
[ Module 1: SharpHound Normalizer & Verifier ]
  • Kiểm tra toàn vẹn băm SHA-256 đối chiếu manifest.
  • Chuẩn hóa các tệp JSON thực thể: Users, Groups, Computers, Domains, GPOs, OUs.
  • Bóc tách siêu dữ liệu thu thập (Collector Metadata Provenance).
                 │
                 ▼
[ Module 2: NetworkX Attack Graph Builder ]
  • Xây dựng đồ thị có hướng đa cạnh MultiDiGraph.
  • Biểu diễn quan hệ quan sát: MemberOf, AdminTo, ACLCapability, HasSPN, Session.
  • Duy trì danh mục đối tượng (Object Identifier / SID) và thuộc tính bảo mật gốc.
                 │
                 ▼
[ Module 3: Action Model & Catalog Engine ]
  • Trích xuất danh mục hành động (Action Catalog) từ năng lực đồ thị.
  • Thiết lập tiền điều kiện (Preconditions) và hiệu ứng chuyển đổi (Effects) cụ thể.
                 │
                 ▼
[ Module 4: Custom RL Environment (AttackPathEnv) ]
  • Cấu trúc trạng thái ADState 4 chiều bất biến: (controlled, tickets, memberships, time).
  • Định nghĩa các chế độ mục tiêu (Goal Modes) và mô hình phần thưởng R1_GOAL_STEP_V1.
  • Cung cấp hàm chuyển trạng thái thuần túy (Pure Transition) không làm biến đổi môi trường.
                 │
                 ▼
[ Module 5: Planning & Reinforcement Learning Suite ]
  • Q-Learning Agent (huấn luyện chính sách thích nghi dạng bảng với bảng Q thưa).
  • Bounded BFS & Dijkstra Planners (đối chuẩn mốc tối ưu trên cùng không gian trạng thái).
  • Independent Replay Engine (kiểm chứng tính khả thi của chuỗi hành động).
                 │
                 ▼
[ Module 6: Security Bottleneck & Remediation Simulator ]
  • Trích xuất ứng viên nút thắt (Candidate Extraction) có nguồn gốc chứng cứ.
  • Mô phỏng can thiệp trên bản sao đồ thị (In-Memory Graph Clone Remediation).
  • Khảo sát tính khả tiếp và tìm kiếm đường tấn công thay thế (Alternative Path Search).
                 │
                 ▼
[ Module 7: Delivery Layer: Fast API Service & Live React UI ]
  • RESTful API bất đồng bộ theo dõi tiến trình nền.
  • Giao diện trực quan hóa Cytoscape, phân tách rõ nguồn kết quả Live API vs Kết quả đã lưu.
```

---

## 3.2. Chuẩn Hóa Dữ Liệu SharpHound Và Xây Dựng Đồ Thị Năng Lực

### 3.2.1. Tiếp Nhận Và Kiểm Tra Toàn Vẹn
Dữ liệu đầu vào của hệ thống là gói nén ZIP sinh ra bởi công cụ chuẩn công nghiệp SharpHound (phiên bản v2.16.0). Trước khi đưa vào đồ thị, hệ thống:
1. Xác minh mã băm SHA-256 của tệp nén nguồn và từng tệp JSON thành phần đối chiếu với tệp `manifest.yaml`.
2. Kiểm tra tính hợp lệ của lược đồ (Schema) và trích xuất siêu dữ liệu thu thập (Collector Version, Scope, Host, Account, Timestamp).
3. Loại bỏ các bản ghi dư thừa mà không sửa đổi tệp gốc.

### 3.2.2. Xây Dựng Đồ Thị Đa Hướng (NetworkX MultiDiGraph)
Đồ thị tấn công $G = (V, E)$ được hình thành từ các thực thể Active Directory:
- **Tập đỉnh ($V$)**: Các đối tượng bảo mật định danh bằng SID (Security Identifier) hoặc GUID đối với GPO/OU. Bao gồm 7 loại thực thể chuẩn (`User`, `Group`, `Computer`, `Domain`, `GPO`, `OU`, `Container`) và 2 thực thể quy ước (`AUTHENTICATED_ATTACKER`, `EXTERNAL_ATTACKER`).
- **Tập cạnh ($E$)**: Các quan hệ và năng lực bảo mật quan sát được:
  - `MemberOf`: Quan hệ thành viên nhóm (thừa kế bắc cầu, không phải là hành động tấn công).
  - `AdminTo`: Quyền quản trị viên cục bộ trên máy trạm/máy chủ.
  - `ACLCapability`: Tập hợp các quyền truy cập danh mục (ACE: `GenericAll`, `WriteDacl`, `WriteOwner`, `Owns`, `AddMember`, `AddKeyCredentialLink`).
  - `DCSyncCapability`: Năng lực sao chép thư mục miền (`GetChanges` và `GetChangesAll`).
  - `HasSPN`: Thuộc tính biểu thị tài khoản dịch vụ có đăng ký Service Principal Name phục vụ Kerberoasting.

---

## 3.3. Mô Hình Hóa Bài Toán Học Tăng Cường (RL Formulation)

### 3.3.1. Không Gian Trạng Thái (`ADState`)
Để phản ánh chính xác các ngữ nghĩa bảo mật phức tạp mà không làm nảy sinh các giả định sai lệch, trạng thái của môi trường được mô hình hóa dưới dạng một tuple 4 thành phần bất biến:

$$s = \langle \mathcal{C}, \mathcal{T}, \mathcal{M}, t_{\text{rem}} \rangle$$

Trong đó:
1. $\mathcal{C} \subseteq V$ (`controlled_principals`): Tập các định danh SID mà kẻ tấn công đã trực tiếp chiếm quyền kiểm soát.
2. $\mathcal{T} \subseteq V$ (`obtained_tickets`): Tập các tài khoản dịch vụ mà kẻ tấn công đã lấy được vé Kerberos TGS (Service Ticket).
3. $\mathcal{M} \subseteq V \times V$ (`added_memberships`): Tập các cặp quan hệ `(principal_sid, group_sid)` được thêm vào nhóm trong quá trình tấn công.
4. $t_{\text{rem}} \in [0, H]$ (`remaining_steps`): Số bước ngân sách còn lại của tập (horizon).

### 3.3.2. Danh Mục Hành Động (Action Catalog) Và Ranh Giới Ngữ Nghĩa
Mỗi hành động $a \in \mathcal{A}$ trong danh mục được định nghĩa với tiền điều kiện (Preconditions) và hiệu ứng chuyển đổi (Effects) nghiêm ngặt:

1. **`ADD_MEMBER`**:
   - *Tiền điều kiện*: Kẻ tấn công kiểm soát actor; actor có quyền `AddMember` trên nhóm đích; actor chưa phải là thành viên của nhóm.
   - *Hiệu ứng*: $\mathcal{M}' = \mathcal{M} \cup \{(actor, group)\}$.
   - **Ranh giới bảo mật cốt lõi**: `added_memberships` chỉ mở rộng năng lực kế thừa quyền thông qua hàm `get_effective_privileges()`; **tuyệt đối không đưa group vào $\mathcal{C}$** (`controlled_principals`). Quyền thành viên nhóm không đồng nghĩa với quyền chiếm đoạt đối tượng nhóm.
2. **`KERBEROAST`**:
   - *Tiền điều kiện*: Kẻ tấn công kiểm soát tài khoản người dùng miền kích hoạt (`enabled = true`); tài khoản dịch vụ mục tiêu có SPN hợp lệ; vé TGS chưa nằm trong $\mathcal{T}$.
   - *Hiệu ứng*: $\mathcal{T}' = \mathcal{T} \cup \{target\}$.
   - **Ranh giới bảo mật cốt lõi**: Hành động lấy vé TGS chỉ ghi nhận vé vào $\mathcal{T}$; **tuyệt đối không đưa target vào $\mathcal{C}$**. Hệ thống từ chối tự ý suy diễn việc bẻ khóa mật khẩu ngoại tuyến (offline cracking) hay phục hồi mật khẩu plaintext từ snapshot tĩnh.
3. **`CONTROL_OBJECT` & `ADMIN_ACCESS`**:
   - *Tiền điều kiện*: Actor có quyền điều khiển trực tiếp (`GenericAll`, `WriteDacl`, `Owns`, hoặc `AdminTo`).
   - *Hiệu ứng*: $\mathcal{C}' = \mathcal{C} \cup \{target\}$.

### 3.3.3. Các Chế Độ Mục Tiêu (Goal Modes)
Hệ thống hỗ trợ 3 chế độ mục tiêu riêng biệt, loại trừ trường hợp nhầm lẫn:
- **`OBJECT_CONTROL`**: Đạt được khi đối tượng mục tiêu thuộc tập $\mathcal{C}$ (`target \in \mathcal{C}`).
- **`MEMBERSHIP_REACHED`**: Đạt được khi actor trở thành thành viên của nhóm mục tiêu (`(actor, group) \in \mathcal{M}` hoặc đường dẫn `MemberOf`). Chế độ này từ chối `OBJECT_CONTROL`.
- **`TGS_ACQUIRED`**: Đạt được khi tài khoản dịch vụ mục tiêu thuộc tập $\mathcal{T}$ (`target \in \mathcal{T}`).

---

## 3.4. Thiết Kế Hàm Thưởng Hợp Đồng (Reward Contracts)

### 3.4.1. Hợp Đồng Cơ Sở `R1_GOAL_STEP_V1` (Baseline Historical Compatibility)
Hệ thống duy trì hợp đồng thưởng cơ sở định danh `R1_GOAL_STEP_V1` (phiên bản `R1-v1`), tuân thủ logic phân nhánh độc quyền (exclusive branching) không cộng dồn:

$$R(s, a, s') = \begin{cases} 
-5.0 & \text{nếu } a \text{ là hành động không hợp lệ (Invalid Action)} \\
+100.0 & \text{nếu } s' \text{ đạt trạng thái mục tiêu (Goal Reached)} \\
-10.0 & \text{nếu } s' \text{ rơi vào trạng thái bế tắc (Dead End)} \\
-1.0 & \text{cho mỗi bước đi hợp lệ thông thường (Step Penalty)}
\end{cases}$$

- **Ý nghĩa tối ưu**: Step penalty $-1.0$ kết hợp với hệ số chiết khấu $\gamma = 0.9$ tạo ra động lực toán học thúc đẩy chính sách Q-learning ưu tiên chuỗi hành động ngắn nhất đến mục tiêu.
- **Tính minh bạch**: Hàm thưởng này được công bố rõ ràng là **mục tiêu thiết kế toán học (designed objective)** để dẫn đường cho policy, không phải là xác suất bị phát hiện của SIEM hay mức độ rủi ro đo đạc từ log thực tế.

### 3.4.2. Hợp Đồng Đa Mục Tiêu Mở Rộng `R2_MULTI_OBJECTIVE_V1`
Nhằm đáp ứng yêu cầu phân rã mục tiêu và kiểm định độ nhạy của Review 2, hệ thống cung cấp thêm hồ sơ đa mục tiêu độc lập:

$$R = R_{\text{goal}} - C_{\text{action}} - C_{\text{step}} - C_{\text{risk}} - C_{\text{invalid}} - C_{\text{dead\_end}}$$

Trong đó các trọng số được gắn siêu dữ liệu nguồn gốc (Provenance) rõ ràng:
1. $R_{\text{goal}} = +100.0$: Thưởng đạt mục tiêu (`designed objective`, `model assumption`).
2. $C_{\text{step}} = 1.0$ (phạt bước $-1.0$): Phạt độ dài đường đi (`designed path parsimony penalty`, hỗ trợ độ nhạy $C_{\text{step}} \in \{0.25, 1.0, 4.0\}$).
3. $C_{\text{action}}$: Chi phí tương đối theo chủng loại hành động (`literature_derived`, mô hình nỗ lực thứ tự: `GenericAll` $= 1.0$, `WriteDacl` $= 1.5$, `AddMember` $= 2.0$, `Kerberoast` $= 2.5$; hỗ trợ bật/tắt).
4. $C_{\text{risk}}$: Proxy rủi ro lộ vết (`designed ordinal assumption`, `event_observable`): phạt $-2.0$ cho các hành động gây nhiễu quan sát được qua Windows Security Events (Event 4728/4729/4769/5136).
   > [!NOTE]
   > **Nguyên tắc liêm chính**: Sự tồn tại của Event 4769 chỉ chứng minh TGS có thể quan sát được trong phòng thí nghiệm, tuyệt đối không biểu thị xác suất bị phát hiện thật trong thực tế và không tự động quy đổi cơ học thành $-2.0$.
5. $C_{\text{invalid}} = 5.0$, $C_{\text{dead\_end}} = 10.0$: Phạt vi phạm an toàn và thăm dò ngõ cụt.

### 3.4.3. Hợp Đồng Phần Thưởng Security-Aware Mở Rộng `R3_SECURITY_AWARE_V1`
Để đánh giá chính sách RL trong bài toán ra quyết định tuần tự có tính đến xác suất rủi ro, hệ thống thiết lập hợp đồng phần thưởng chuẩn hóa $R_3$:

$$R = R_{\text{goal}} + R_{\text{step}} + R_{\text{effort}} + R_{\text{detection}} + R_{\text{failure}} + R_{\text{dead\_end}} + R_{\text{budget}}$$

Quy ước dấu nhất quán (tổng các thành phần, mọi chi phí phạt là số âm):
- Thưởng thành công: $R_{\text{goal}} = +100.0$ (chỉ khi đạt trạng thái đích).
- Chi phí nỗ lực: $R_{\text{effort}} = -(c_{\text{effort}} \times w_{\text{effort}})$, với $w_{\text{effort}} = 1.0$.
- Phạt phát hiện: $R_{\text{detection}} = -(\Delta_{\text{alert}} \times w_{\text{detection}})$, với $w_{\text{detection}} = 5.0$ (khi sự kiện cảnh báo bị kích hoạt).
- Phạt thất bại hành động: $R_{\text{failure}} = -3.0$ (khi hành động thử nghiệm thất bại do $p_{\text{succ}} < 1$).
- Phạt cạn kiệt ngân sách rủi ro: $R_{\text{budget}} = -15.0$.
- Phạt ngõ cụt: $R_{\text{dead\_end}} = -10.0$; Phạt bước cơ sở: $R_{\text{step}} = -1.0$.

---

## 3.5. Không Gian Trạng Thái Security-Aware V2 Và Hai Cơ Chế Chuyển Trạng Thái

### 3.5.1. Cấu Trúc Trạng Thái `SecurityAwareState`
Trạng thái V2 mở rộng `ADState` gốc, duy trì tính bất biến (immutable), băm được (hashable), và tuần tự hóa xác định (canonical serialization):

$$s_{\text{sec}} = \langle s_{\text{AD}}, \text{alert\_level}, \text{risk\_budget}, \mathcal{F}_{\text{failed}}, \mathcal{O}_{\text{outcomes}} \rangle$$

Trong đó:
1. $s_{\text{AD}}$: Trạng thái Active Directory 4 thành phần kế thừa nguyên vẹn từ V1.
2. $\text{alert\_level} \in \mathbb{N}$: Mức độ cảnh báo lũy kế tích tụ trong hệ thống giám sát SIEM/EDR.
3. $\text{risk\_budget} \in [0, B_0]$: Ngân sách rủi ro còn lại của kẻ tấn công (tiêu hao theo nỗ lực và phát hiện).
4. $\mathcal{F}_{\text{failed}} \subseteq \mathcal{A}$: Tập các hành động đã thử nhưng thất bại (dùng để cấm thử lại nếu hành động không có thuộc tính `retryable`).
5. $\mathcal{O}_{\text{outcomes}}$: Tập các kết quả quan sát lịch sử ảnh hưởng trực tiếp tới quyết định tương lai, bảo đảm nghiêm ngặt **Markov Property**.

### 3.5.2. Hai Cơ Chế Chuyển Trạng Thái (Transition APIs)
Hệ thống cung cấp rõ ràng hai giao diện lập trình chuyển trạng thái độc lập:
1. **`expected_transition(s, a)`**:
   - Chuyển trạng thái xác định theo giá trị kỳ vọng toán học;
   - Dành cho các bộ lập kế hoạch đồ thị tham chiếu (`BFS-hop`, `Dijkstra-effort`, `Dijkstra-risk-static`);
   - Không gieo mẫu ngẫu nhiên (no stochastic sampling).
2. **`sampled_transition(s, a, rng)`**:
   - Chuyển trạng thái ngẫu nhiên gieo mẫu với bộ sinh số ngẫu nhiên được seed (`rng`);
   - Hành động có xác suất thành công $p_{\text{succ}}$ và xác suất phát hiện $p_{\text{det}}$;
   - Dành cho huấn luyện và đánh giá ngẫu nhiên Q-learning với nguyên lý Common Random Numbers (CRN).

---

## 3.6. Danh Mục Các Baseline So Sánh Công Bằng

Hệ thống phân định rạch ròi 6 thuật toán/chính sách trên cùng môi trường:
1. **`BFS-hop`**: Tối ưu tuyệt đối số bước (hop count).
2. **`Dijkstra-effort`**: Tối ưu tuyệt đối chi phí nỗ lực cộng dồn tĩnh ($c_{\text{effort}}$).
3. **`Dijkstra-risk-static`**: Tối ưu chi phí rủi ro tĩnh danh nghĩa ($c_{\text{effort}} + p_{\text{det}} \times \Delta_{\text{alert}}$).
4. **`Random-legal`**: Chính sách chọn hành động hợp lệ ngẫu nhiên đều (uniform random).
5. **`Untrained-QLearning`**: Chính sách Q-learning chưa qua học (bảng Q khởi tạo rỗng).
6. **`Trained-QLearning-R3`**: Chính sách Q-learning tối ưu phần thưởng Security-Aware $R_3$.

---

## 3.7. Thuật Toán Q-Learning Và Cơ Chế Suy Luận Tham Lam

### 3.7.1. Cập Nhật Bảng Q (Tabular Q-Learning)
Do số lượng trạng thái thực tế ghé thăm trong không gian tấn công có cấu trúc thưa, hệ thống sử dụng bảng Q dạng bản đồ băm (sparse hash-mapped Q-table) lưu trữ các cặp $(s, a)$ đã khám phá:

$$Q(s, a) \leftarrow Q(s, a) + \alpha \left[ R(s, a, s') + \gamma \max_{a' \in \mathcal{A}(s')} Q(s', a') - Q(s, a) \right]$$

- Siêu tham số tối ưu khóa trước Final Test: $\alpha = 0.1$, $\gamma = 0.9$, $\epsilon$-decay $= 0.995$, $500$ episodes/seed.

### 3.7.2. Đánh Giá Chính Sách Độc Lập (Frozen-Q Greedy Evaluation)
Sau huấn luyện, bảng Q được **đóng băng hoàn toàn (read-only)**. Quá trình đánh giá suy luận chính sách diễn ra với $\epsilon = 0$ (thuần túy tham lam: $a^* = \arg\max_a Q(s, a)$). Quá trình đánh giá không cập nhật thêm bất kỳ giá trị Q nào vào bảng.

---

## 3.8. Cơ Chế Xác Định Nút Thắt Bảo Mật Và Mô Phỏng Can Thiệp

### 3.8.1. Trích Xuất Ứng Viên Nút Thắt Đa Tuyến (Multi-Rollout Candidate Extraction)
Hệ thống tổng hợp các ứng viên nút thắt từ nhiều lượt chạy thành công của chính sách:
- Tần suất xuất hiện trong các đường đi thành công (`action frequency`).
- Đóng góp rủi ro phát hiện (`detection contribution`).
- Phụ thuộc phân quyền tiên quyết (`permission dependency`).

### 3.8.2. Mô Phỏng Can Thiệp Khắc Phục Trên Bản Sao Đồ Thị (Graph Clone)
Để kiểm tra tính chất "nút thắt" của ứng viên:
1. Đồ thị $G$ và từ điển hành động được sao chép nguyên vẹn trên bộ nhớ RAM: $G_{\text{remed}} \leftarrow \text{clone}(G)$. Đồ thị gốc **bất biến 100%**.
2. Ứng viên đang xét bị loại bỏ khỏi $G_{\text{remed}}$.
3. Hệ thống chạy thuật toán tìm kiếm độc lập từ `source` đến `target` trong cùng phạm vi ngân sách $H$:
   - Nếu không còn đường nào tới đích: Phân loại **`confirmed_within_scope`**.
   - Nếu tìm thấy đường khác: Phân loại **`alternative_path_found`** (ghi nhận đường thay thế và rủi ro tồn dư).

---

## 3.9. Phát Ngôn Bắt Buộc Về Mặt Khoa Học (Scientific Declarations)

Nhằm bảo đảm tính khách quan và liêm chính học thuật, đề tài khẳng định các phát ngôn bắt buộc:
1. **BFS tối ưu số bước khi search hoàn tất**: BFS toán học luôn tìm ra đường có số bước ít nhất; Q-learning không tuyên bố tìm đường ngắn hơn BFS.
2. **Dijkstra tối ưu chi phí đã khai báo khi search hoàn tất**: Dijkstra toán học luôn tìm ra đường có tổng chi phí cạnh tĩnh thấp nhất theo hàm chi phí đã cấu hình.
3. **Q-learning không thay thế các planner này**: Q-learning được đánh giá về năng lực học chính sách thích nghi (policy utility) trong bài toán quyết định tuần tự có tính đến bất định, xác suất phát hiện và khả năng thất bại của hành động.
4. **A3 thật đóng vai trò kiểm chứng ngữ nghĩa, không phải learning benchmark**: Do các bài toán trên A3 có chiều dài 1 bước, A3 được dùng để xác thực đường ống và tính hợp lệ của phân quyền.
5. **Các tham số bảo mật của benchmark là giả định thứ tự được thiết kế (designed ordinal assumptions)**: Các xác suất thành công và phát hiện là tham số thí nghiệm kiểm soát, không phải là xác suất thống kê đo đạc trực tiếp từ môi trường doanh nghiệp thực tế.
6. **Bảng Q dạng bảng (Tabular Q-table) không chuyển giao trực tiếp sang miền AD mới có định danh SID khác**: Khi triển khai sang môi trường mới, quy trình chuẩn là tái sử dụng mã nguồn, bộ mô hình hóa hành động và hợp đồng phần thưởng để huấn luyện lại trên đồ thị mới.


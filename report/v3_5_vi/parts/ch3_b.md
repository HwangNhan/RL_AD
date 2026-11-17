
Table 4: Ký hiệu dùng trong Chương 3–5

| Ký hiệu | Ý nghĩa |
|---|---|
| S, s = (x, F, δ) | không gian trạng thái hữu hạn; một trạng thái gồm trạng thái AD x, tập hành động thất bại F và cờ bị phát hiện δ |
| x, h | trạng thái AD (các đặc quyền kẻ tấn công nắm giữ); h là số bước còn lại, h = H lúc bắt đầu |
| F | tập các hành động thật đã thất bại trong episode hiện tại |
| δ ∈ {0, 1} | cờ bị phát hiện; δ = 1 là trạng thái kết thúc |
| κ(s) | khóa quyết định: dạng chuẩn tắc, băm được của s, dùng bởi Q-learning và DP |
| A_{task} | không gian hành động của task: mọi hành động trong mô hình hợp lệ ở một trạng thái nào đó đến được trong H |
| A_{real}(s) | các hành động thật hợp lệ tại s (action mask) |
| C(s) | tập ứng viên: A_{real}(s) sau bộ lọc mục tiêu, cộng STOP |
| P(s′ ∣ s, a) | xác suất chuyển trạng thái |
| p_s(a), p_f(a), p_d(a) | xác suất thành công, thất bại và bị phát hiện của hành động a; p_s + p_f + p_d = 1 |
| R(s, a, s′) | phần thưởng của một chuyển trạng thái |
| H, γ | horizon (H = 8) và hệ số chiết khấu (γ = 1) |
| π(s), V^{π}(s) | chính sách tất định và expected return của nó |
| V^{*}(s) | giá trị tối ưu, tính bằng DP chính xác |
| Q(κ, a) | giá trị hành động được học |
| α_n, n(κ, a), c | bước học, số lần cập nhật của một cặp và hệ số bước học (α_n = c/√n) |
| ε_{k}, k | xác suất khám phá ở episode huấn luyện k |
| d^{*} | độ dài của chuỗi hành động ngắn nhất (witness) đến Goal A |
| P(goal), P(detected) | xác suất một episode kết thúc ở Goal A hoặc do bị phát hiện |
| ρ_{π}(e) | occupancy: xác suất chính sách π thử cạnh e trong một episode |
| ΔV(e), ΔP_{goal}(e), d^{*}_{−e} | thay đổi của giá trị tối ưu và của xác suất đến mục tiêu tối ưu, và khoảng cách ngắn nhất, khi chỉ gỡ cạnh e |
| B, X^{⋆} | tập cạnh bị chặn; điểm bất động nhỏ nhất của các tác động hành động (Eq. 3.17) |

Một trạng thái là s = (x, F, δ): trạng thái AD x (các tài khoản đã kiểm soát, các máy được quản trị, các quan hệ thành viên đã thêm, các đối tượng đã được cấp quyền và đã sở hữu, các GPO đã kiểm soát và đã sửa đổi, và số bước còn lại h), tập F các hành động đã thất bại trong episode hiện tại, và cờ bị phát hiện δ. Với việc học và DP, trạng thái được rút gọn thành một khóa quyết định chuẩn tắc; giữ F trong khóa làm cho quy tắc không-thử-lại có tính Markov [10]:

$$ \kappa(s)=\big(\mathrm{sort}(x),\ \mathrm{sort}(F),\ \delta\big) $$ (3.2)

Các hành động thật hợp lệ tạo thành một action mask chính xác:

$$ A_{\mathrm{real}}(s)=\{a\in A_{\mathrm{task}}:\ \mathrm{pre}_a(x)\}\setminus F\ \ \ \  \text{if}\ \delta=0,\ h>0,\ \neg\mathrm{goal}(x) $$ (3.3)

Action masking có thể cản trở RL sâu khi tính hợp lệ phụ thuộc vào thứ tự khám phá [9]; ở đây toàn bộ tập hành động của một task được biết trước khi huấn luyện, nên mặt nạ là chính xác. Một hành động **STOP** tự nguyện kết thúc episode với phần thưởng 0; nó là một quyết định, không phải một cạnh, và không bao giờ có thể bị gỡ hay được báo cáo là nút thắt. Mọi phương pháp dùng cùng một horizon cố định **H = 8**, một hằng số thiết kế nội bộ chừa chỗ cho thất bại và đường vòng trên các task có d* từ 2 đến 5, đồng thời giữ cho DP chính xác và việc xác minh khả thi. Một hành động thất bại tiêu tốn một bước; STOP thì không.

### 3.5.2. Mô hình chuyển trạng thái

Mỗi hành động a trong mô hình có ba kết quả loại trừ nhau, theo mô hình kẻ tấn công của Goel và cộng sự [18]: bị phát hiện p_d(a), làm kết thúc episode; thất bại p_f(a), tiêu tốn bước nhưng cho kẻ tấn công tiếp tục; và thành công p_s(a). Trong mô hình đã đăng ký, p_f và p_d được lấy độc lập và đều cho mỗi cạnh ổn định, đúng thiết lập “independent” của [4]:

$$ p_f(a),\ p_d(a)\sim\mathcal{U}(0,\,0.2),\ \ \ \  p_s(a)=1-p_f(a)-p_d(a)\ \ge 0.6 $$ (3.4)

Việc lấy mẫu là tất định khi biết seed của manifest (20261104, 20261105 và 20261106 trong nghiên cứu; 20261104 cho các job Demo). Một số ngẫu nhiên đều u quyết định kết quả [18]:

$$ s'=\left\{\begin{array}{ll}(\mathrm{succ}_a(x),\ F,\ 0) & u<p_s(a)\\ (x^{-},\ F\cup\{a\},\ 0) & p_s(a)\le u<p_s(a)+p_f(a)\\ (x^{-},\ F,\ 1)\ \text{(terminal)} & \text{otherwise}\end{array}\right. $$ (3.5)

Ở đây x⁻ là x với ít hơn một bước, và succ_a(x) thêm tác động của a. Các tác động chỉ thêm đặc quyền, một tính đơn điệu được dùng sau đó để chứng minh tính không đến được (Section 3.10). Một hành động đã thất bại không được thử lại trong cùng episode, như trong [18]. Một episode kết thúc khi đến mục tiêu, khi bị phát hiện, khi hết horizon, khi vào ngõ cụt (không còn hành động thật hợp lệ) hoặc khi STOP. Một *thất bại* là một lần thử không thành công cũng không bị phát hiện; một cạnh *bị chặn* chỉ tồn tại trong việc xác minh ở Section 3.10, không bao giờ trong huấn luyện hay đánh giá.

### 3.5.3. Bản chất của các xác suất

Xác suất thất bại và bị phát hiện là các tham số mô phỏng dựa trên tài liệu. Các nguồn được trích dẫn hỗ trợ cấu trúc kỹ thuật được mô hình hóa và mức độ quan sát được tương đối, nhưng không cung cấp xác suất theo từng kỹ thuật đã được hiệu chỉnh thực nghiệm cho môi trường AD này. Vì vậy chúng không phải tỉ lệ đo được, không mô hình hóa việc phát hiện bởi một sản phẩm IDS hay EDR đã triển khai, và expected return tuyệt đối cùng P(detected) là các đại lượng của mô hình (Section 5.7). Hai tính chất của phép trừu tượng hóa này kéo theo: p_f là xác suất của một thất bại *không bị phát hiện*, và một lần thử không thể vừa thành công vừa gây ra cảnh báo.

## 3.6. Đặt bài toán phần thưởng

Profile phần thưởng *C5 Frozen* gán −1 cho mỗi hành động thật được thực thi, +100 khi hành động đến được mục tiêu và −50 khi bị phát hiện, tái hiện phần thưởng ba thành phần của NetSecGame [13]. Đây là các trọng số mô phỏng thể hiện một thứ tự ưu tiên, không phải chi phí đo trong một mạng AD:

$$ R(s,a,s') = -1 + 100\cdot\mathbb{1}[\mathrm{goal}(s')] \,-\, 50\cdot\mathbb{1}[\mathrm{detected}(s')] $$ (3.6)

Table 5: Phần thưởng ròng cho mỗi chuyển trạng thái theo phần thưởng C5 Frozen

| Chuyển trạng thái | Phần thưởng ròng | Episode kết thúc? |
|---|---|---|
| Thành công, chưa đến mục tiêu / thất bại (không bị phát hiện) | −1 | Không (hành động thất bại bị khóa) |
| Thành công, đến mục tiêu | +99 | Có |
| Bị phát hiện | −51 | Có |
| Hết horizon / ngõ cụt / STOP tự nguyện | 0 | Có |

Mục tiêu là expected return không chiết khấu trên horizon hữu hạn (γ = 1 là chấp nhận được vì mọi episode kết thúc trong H bước):

$$ V^{\pi}(s_0)=\mathbb{E}_{\pi}\Big[\sum_{t=0}^{T-1}R(s_t,a_t,s_{t+1})\Big],\ \ \ \  T\le H $$ (3.7)

Phần thưởng kỳ vọng một bước của mọi hành động đều chứa −50·p_d(a), nên các hành động rủi ro hơn bị phạt tỉ lệ với xác suất bị phát hiện, và một lần thử chỉ đáng bắt đầu khi phần thưởng mục tiêu kỳ vọng lớn hơn chi phí bước và chi phí bị phát hiện kỳ vọng; nếu không, STOP là tối ưu. Hợp đồng (contract) phần thưởng tách biệt với hợp đồng huấn luyện Q: phần thưởng, cấu hình C5, các bộ huấn luyện và bộ đánh giá dùng chung một digest toàn vẹn, và C5, K1, K4 và T2 chỉ khác nhau ở lịch bước học và số episode. Vì vậy kết quả của các chính sách khác nhau có cùng đơn vị; các lần chạy độ nhạy phần thưởng (Section 4.11) chỉ được so sánh theo dấu.

## 3.7. Q-learning dạng bảng, C5 và T2

### 3.7.1. Quy tắc học và khám phá

Q-learning là một phương pháp sai phân thời gian off-policy, có giá trị hành động xấp xỉ q* tối ưu độc lập với chính sách hành vi [10], [12]. RL-ADPath giữ một bảng thưa Q(κ, a) của các cặp đã thăm và, sau mỗi chuyển trạng thái (s, a, r, s′), áp dụng

$$ Q(\kappa,a)\leftarrow Q(\kappa,a)+\alpha_n\Big[r+\gamma\mathrm{max}_{a'\in C(s')}Q(\kappa',a')-Q(\kappa,a)\Big] $$ (3.8)

trong đó C(s′) là tập ứng viên của s′ (các hành động hợp lệ sau bộ lọc mục tiêu, cộng STOP), số hạng bootstrap bằng không tại trạng thái kết thúc, γ = 1 và n là số lần cập nhật của cặp. **Bộ lọc nhận biết mục tiêu** (goal-aware filter) chỉ giữ một hành động hợp lệ nếu mục tiêu vẫn có thể đến được trong số bước còn lại sau khi hành động thành công; đó là một kiểm tra khả năng đến được trên các chuyển trạng thái thành công tất định. Vì vậy bộ học không hoàn toàn model-free: nó không được cho biết các xác suất, nhưng tập ứng viên của nó được tỉa bằng tri thức cấu trúc. Bộ đánh giá luôn dùng toàn bộ môi trường, và các phương pháp đối chứng không có bộ lọc.

Việc khám phá *dựa trên số lần đếm*: với xác suất ε_k, ứng viên được cập nhật ít nhất được chọn (hòa thì chọn ngẫu nhiên có seed), ngược lại chọn argmax Q (hòa thì nghiêng về hành động được cập nhật ít nhất), với

$$ \varepsilon_{k+1}=\mathrm{max}\big(0.4,\ 0.9999389158169231\cdot\varepsilon_k\big),\ \ \ \  \varepsilon_1=1.0 $$ (3.9)

Sau mỗi episode, các chuyển trạng thái của nó được phát lại một lần theo thứ tự ngược với cùng quy tắc (Algorithm 2).

### 3.7.2. Bước học và tính hội tụ

Bước học phụ thuộc vào số lần cập nhật của cặp:

$$ \alpha_n(\kappa,a)=\frac{c}{\sqrt{n(\kappa,a)}} $$ (3.10)

với c = 0.5 cho C5. Kết quả hội tụ kinh điển của Q-learning dạng bảng cần Σ α_n = ∞ và Σ αₙ² < ∞ [10], [12]; c/√n thỏa điều kiện thứ nhất nhưng không thỏa điều kiện thứ hai, nên bảo đảm kinh điển không áp dụng, và không có khẳng định nào về hội tụ tiệm cận. Chẩn đoán ở vòng đóng kỹ thuật (Appendix B) xác định bước học là một yếu tố quan trọng của phương sai giữa các seed của C5, nhưng không tách được nó khỏi các yếu tố khác như độ bao phủ khám phá; điều này dẫn tới các vòng phát triển.

Algorithm 2: Q-learning dạng bảng dựa trên số lần đếm với phát lại ngược (họ C5)

```
Input: goal-filtered environment E, number of episodes N, coefficient schedule c(k), seed
Output: Q-table Q
 1: Q(κ, a) ← 0 for every pair; n(κ, a) ← 0; ε ← 1.0
 2: for k ← 1 to N do
 3:     s ← initial state of E; τ ← empty trace
 4:     while s is not terminal do
 5:         C ← goal-filtered legal real actions of s, plus STOP if STOP is allowed
 6:         with probability ε: a ← arg min { n(κ(s), b) : b ∈ C } ▷ ties: seeded random choice
 7:         otherwise: a ← arg max { Q(κ(s), b) : b ∈ C } ▷ ties: smallest n(κ(s), b)
 8:         sample the outcome of a (STOP: r ← 0, terminal) and obtain (r, s′)
 9:         UPDATE(s, a, r, s′, c(k)); append (s, a, r, s′) to τ; s ← s′
10:     for each (s, a, r, s′) in τ, in reverse order, do UPDATE(s, a, r, s′, c(k))
11:     ε ← max(0.4, 0.9999389158169231 · ε)
12: return Q
procedure UPDATE(s, a, r, s′, c)
13:     n(κ(s), a) ← n(κ(s), a) + 1; α ← c / √n(κ(s), a)
14:     y ← r if s′ is terminal, else r + max { Q(κ(s′), b) : b ∈ C(s′) }
15:     Q(κ(s), a) ← Q(κ(s), a) + α · (y − Q(κ(s), a))
```

### 3.7.3. Suy luận tham lam và cơ chế dự phòng cho trạng thái chưa thấy

Sau huấn luyện, chính sách là tham lam theo Q trên các ứng viên sau bộ lọc mục tiêu cộng STOP [10], [12]; các hành động chưa thử có giá trị 0, và khi hòa thì chọn định danh hành động nhỏ nhất. Tại một khóa quyết định chưa bao giờ được thăm khi huấn luyện (một *trạng thái chưa thấy*), chính sách dự phòng bằng định danh nhỏ nhất của tập ứng viên. Vì định danh STOP được sắp trước các định danh bắt đầu bằng chữ cái, cơ chế dự phòng này có thể chọn STOP; tần suất điều đó xảy ra chưa được đo. *Tỉ lệ dự phòng trạng thái chưa thấy* là số trạng thái quyết định gặp trong đánh giá chính xác có dùng cơ chế dự phòng, chia cho số trạng thái quyết định gặp được (không trọng số); đây là một chỉ số chẩn đoán độ bao phủ. Với 615 lần chạy C5 gốc, tỉ lệ này là **Unavailable**: nó không được ghi lại.

### 3.7.4. T2 Staged và các hợp đồng huấn luyện

Trên 21 task phát triển, trung vị độ lệch chuẩn giữa các seed của return được học là 0.319 với C5 và 0.076 với K1, cấu hình dùng c = 0.1 (Appendix B). T2 kết hợp hai cấu hình này trong một lần chạy 200,000 episode:

$$ \alpha_n(\kappa,a;k)=\frac{c(k)}{\sqrt{n(\kappa,a)}},\ \ \ \  c(k)=\left\{\begin{array}{ll}0.5, & 1\le k\le 50{,}000\\ 0.1, & 50{,}001\le k\le 200{,}000\end{array}\right. $$ (3.11)

Giai đoạn là một hàm thuần của chỉ số episode; bảng Q, các số lần cập nhật, ε và các luồng số ngẫu nhiên **không bị đặt lại**, và mọi thứ khác là cấu hình C5 đã đóng băng. Do đó bảng Q của T2 tại episode 50,000 trùng từng bit với một lần chạy C5 cùng seed, điều được dùng làm cổng tái lập. T2 vẫn có dạng c/√n trong mỗi giai đoạn và không mang bảo đảm hội tụ nào. Table 16 và Figure 3.?ct tóm tắt hai hợp đồng.

Table 16: Hợp đồng huấn luyện của C5 và T2 (cả hai dùng phần thưởng C5 Frozen, γ = 1, khám phá dựa trên số lần đếm ε 1.0 → 0.4, một lượt phát lại ngược, Q khởi tạo bằng 0 và cùng quy tắc suy luận tham lam)

| Trường | C5 (nghiên cứu đã đăng ký) | T2 Staged (job Demo mới) |
|---|---|---|
| Bước học | 0.5/√n | 0.5/√n cho episode 1–50,000, sau đó 0.1/√n đến 200,000 |
| Số episode | 50,000 | 200,000 (gấp bốn ngân sách C5) |
| Seed Q | 101–105 (nghiên cứu); 1 (Demo) | 101–105 (đánh giá ghép cặp); 1 (Demo) |
| Trạng thái kiểm định | nghiên cứu V4 đã đăng ký | đóng băng ở mức phát triển, không có holdout xác nhận mới |
| Quyết định phát hành | — | phát hành kỹ thuật quyết định hậu kiểm (post-hoc), sau khi đã biết kết quả phát triển, kiểm định và Demo |
| Hạn chế đã biết | tỉ lệ dự phòng đã đăng ký: Unavailable | chỉ trong bối cảnh sẵn sàng Demo (một tệp, VerifiedChoke v2): dự phòng ở 6/56 quyết định (10.7%), job C5 trên cùng tệp 3/42 (7.1%) |

![Figure 3.?ct: Hợp đồng huấn luyện của C5 và T2 và cổng tái lập tại episode 50,000](fig:qa_fig05_c5_t2_training_contracts)

**Trạng thái của T2.** T2 được phát triển sau khi có kết quả C5; nó là một cấu hình kỹ thuật hậu kiểm. Nó đã trượt bốn cổng đã khóa (G5 ở phát triển, V1 và V7 ở kiểm định, D4 ở sẵn sàng Demo) và được phát hành cho các job Demo bằng một quyết định hậu kiểm có ghi lại. Sau đó nó được đánh giá trên cùng 615 cấu hình theo một kế hoạch cố định trước các lần chạy đó; đây không phải holdout bên ngoài và không biến các cổng đã trượt thành đạt. Vì T2 huấn luyện lâu gấp bốn lần, mọi so sánh với C5 đều đánh giá đồng thời lịch học và ngân sách. Không có khẳng định nào về ưu thế phổ quát của T2.

## 3.8. Các phương pháp đối chứng và tham chiếu chính xác

Mọi phương pháp hoạt động trong cùng một môi trường (task, H = 8, manifest, phần thưởng và bộ đánh giá); chúng chỉ khác nhau ở thông tin được dùng (Table 7).

Table 7: Các phương pháp được so sánh trong job Demo và Topology Greedy lịch sử

| Phương pháp | Thông tin sử dụng | Quy tắc quyết định | Sau một thất bại | Vai trò |
|---|---|---|---|---|
| Q-learning (T2 trong Demo, C5 trong nghiên cứu 615) | kết quả lấy mẫu; bảng Q | tham lam theo Q trên ứng viên cộng STOP | quyết định lại | chính sách được học |
| Dijkstra (kế hoạch cố định) | topology; chi phí đơn vị | witness ít hop nhất từ trạng thái ban đầu | dừng | phương pháp đối chứng đường ngắn nhất chi phí đơn vị cố định |
| Myopic Greedy v1 | xác suất và phần thưởng của bước kế tiếp | argmax của phần thưởng tức thời kỳ vọng | quyết định lại | phương pháp đối chứng một bước |
| DP (chính xác) | toàn bộ mô hình | tối ưu Bellman horizon hữu hạn có STOP | tối ưu | tối ưu chính xác / cận trên |
| Topology Greedy (lịch sử) | topology | hành động đầu tiên của một đường ít hop nhất được tính lại ở mỗi trạng thái | lập lại kế hoạch | chỉ là phương pháp đối chứng của nghiên cứu 615 |

**Dijkstra.** Thuật toán Dijkstra tìm một đường có độ dài nhỏ nhất giữa hai nút [19]; kẻ tấn công theo đường ngắn nhất là giả định chuẩn của các nghiên cứu chặn cạnh AD [5]. Với chi phí đơn vị, kế hoạch là witness ít hop nhất, tính một lần từ trạng thái ban đầu với cách phân xử hòa tất định:

$$ \pi_{\mathrm{Dij}}=\mathrm{arg\,min}_{p\in\mathcal{P}(s_0)}|p|\ \ \ \text{(unit cost, fixed from } s_0) $$ (3.12)

Việc dừng sau thất bại đầu tiên là quy tắc thực thi của phương pháp đối chứng này, không phải tính chất của thuật toán, vốn có thể dùng trọng số khác, chẳng hạn −ln p_s [3], hoặc lập lại kế hoạch; các biến thể đó không thuộc phép so sánh đã đăng ký. Vai trò lập lại kế hoạch do Topology Greedy đảm nhận, nên phép so sánh tách được lợi ích của việc đổi nhánh sau thất bại khỏi lợi ích của việc học giá trị dài hạn.

**Myopic Greedy v1** chọn hành động hợp lệ có phần thưởng tức thời kỳ vọng cao nhất và không dùng giá trị tương lai, bảng Q, giá trị DP hay thông tin khả năng đến được (đã kiểm tra bằng các kiểm thử tĩnh và lúc chạy):

$$ \pi_{\mathrm{My}}(s)=\mathrm{arg\,max}_{a\in A_{\mathrm{real}}(s)}\ \sum_{o\in\{\mathrm{succ},\mathrm{fail},\mathrm{det}\}}P(o\mid s,a)\,R(s,a,s'_o) $$ (3.13)

**DP chính xác** giải phương trình tối ưu Bellman horizon hữu hạn bằng đệ quy có ghi nhớ trên các khóa quyết định (STOP được đánh giá trước và chỉ bị thay bởi một giá trị lớn hơn thực sự; tối đa 3,000,000 trạng thái):

$$ V^{*}(s)=\mathrm{max}\left\{0,\ \mathrm{max}_{a\in A_{\mathrm{real}}(s)}\sum_{s'}P(s'\mid s,a)\left[R(s,a,s')+V^{*}(s')\right]\right\} $$ (3.14)

DP là cận trên trong mô hình được đánh giá, không phải đối thủ; phân tích dừng với lỗi nếu Q hoặc Myopic Greedy vượt nó quá 10⁻⁹. Tính giá trị tối ưu của kẻ tấn công trong thiết lập AD tổng quát có thất bại và bị phát hiện là #P-hard [18]; DP chính xác khả thi ở đây chỉ vì lát cắt, profile và H = 8 giữ cho không gian nhỏ. DP cực đại hóa expected return, không phải P(goal), nên P(goal) báo cáo cho DP thuộc về chính sách tối ưu theo return; trên GPO, kế hoạch Dijkstra cố định có P(goal) cao hơn DP (0.250 so với 0.200; Table 38) vì DP thường dừng.

**Đánh giá chính sách chính xác.** Mọi chính sách được đánh giá chính xác: bộ đánh giá liệt kê mọi nhánh kết quả đến H, có ghi nhớ theo khóa quyết định, và trả về expected return, P(goal), P(detected), số hành động kỳ vọng và P(stop). Với một chính sách cố định, đây là đánh giá chính sách; không có chính sách thì là quy nạp ngược trên Eq. (3.14), nên một chính sách và tối ưu được tính bằng cùng một quy trình và Q ≤ DP có thể được kiểm tra đến 10⁻⁹. Tính ngẫu nhiên duy nhất trong một kết quả đến từ huấn luyện (seed) và việc lấy mẫu manifest.

## 3.9. Khảo sát task và phân tích tự động

### 3.9.1. Khảo sát cặp và overview dataset

Trước mọi huấn luyện, bộ khảo sát kiểm tra từng cặp (điểm vào, đích), tối đa 10,000 cặp, bằng tìm kiếm theo chiều rộng tìm witness ngắn nhất trong H = 8 (tối đa 50,000 trạng thái mỗi cặp), và gán một trạng thái: *reachable*, *no path within horizon*, *goal already satisfied* hoặc *inconclusive*. Nó chỉ đọc topology. Một cặp đơn lẻ mô tả một điểm xuất phát của kẻ tấn công, không phải cả ảnh chụp; một chế độ Automatic trước đây chỉ phân tích cặp do selector v2 đề xuất, mà kết quả có thể bị hiểu như một phán quyết về cả dataset. Vì vậy chế độ Automatic chạy bốn bước:
1. **Phạm vi.** Điểm vào là mọi User hoặc Computer đang bật được mô hình chấp nhận, và đích là các nhóm Domain Admins (RID 512) có SID domain khớp. Không tài khoản nào bị loại theo tên hay vai trò. Chỉ các cặp cùng domain được phân tích; các cặp khác domain được đếm là không phân tích. Phạm vi do người dùng thu hẹp được ghi lại như vậy.
2. **Xác minh cấu trúc mọi cặp.** Mỗi cặp nhận một trạng thái (*goal already satisfied*, *no path within H*, *inconclusive*, *verified* hoặc *partial*); với một cặp đến được, các nút thắt đơn cạnh và tập cắt tối thiểu 2 cạnh của nó được tìm bằng quy trình phản thực tế chính xác của Section 3.10, không cần huấn luyện, DP, giá trị Q hay xác suất.
3. **Tổng hợp theo phạm vi** các phán quyết thành một overview dataset mà các khẳng định của nó bị giới hạn bởi độ bao phủ.
4. **Kế hoạch đại diện và phân tích sâu từng cặp** (Section 3.9.2). Không có huấn luyện nào bắt đầu mà không có thao tác của người dùng.

Overview xác minh cấu trúc mọi cặp trong phạm vi; nó không huấn luyện chính sách nào, và không đọc giá trị Q, expected return, P(goal), P(detected), giá trị DP hay bất kỳ kết quả sau huấn luyện nào. Các cặp được xử lý theo một thứ tự cố định đã công bố (luân phiên theo đích, điểm vào theo SHA-256 của digest dataset và SID điểm vào), nên việc cắt theo ngân sách không ưu tiên nhóm tài khoản nào; một lần chạy giới hạn ở 500 cặp được tính và 1,500 giây, mỗi cặp 50,000 trạng thái, 200 phản thực tế và 60 giây, và mỗi kết quả được lưu trước cặp kế tiếp để lần chạy có thể tiếp tục. Một overview chỉ *hoàn tất* khi mọi cặp trong phạm vi đã có kết luận. Các nút thắt được gộp giữa các cặp theo định danh ngữ nghĩa của hành động; CONTROL_GPO và MODIFY_GPO trên cùng một GPO tạo thành một nhóm khắc phục với hai chứng minh hành động riêng. Một nút thắt đã gộp được gắn nhãn *common blocker in scope* chỉ khi độ bao phủ đầy đủ và nó chặn mọi cặp cần leo thang, *blocks every checked pair* khi độ bao phủ chưa đầy đủ, và *per-pair choke* trong các trường hợp còn lại. Tập cắt tối thiểu 2 cạnh được báo cáo theo từng cặp và không bao giờ được gộp. Các khẳng định cấu trúc ở mức toàn dataset chỉ đến từ overview và độ bao phủ của nó.

Việc xác minh cấu trúc dùng lại các thành phần cơ sở của bộ xác minh nút thắt mà không sửa đổi chúng, và giới hạn ứng viên bằng hai quan sát chính xác: mọi nút thắt đơn cạnh nằm trên witness ngắn nhất W, và trong mọi tập cắt tối thiểu 2 cạnh {a, b}, một cạnh nằm trên W và cạnh kia nằm trên bypass witness tìm được sau khi gỡ a. Khi mọi kiểm tra đều có kết luận, kết quả là đầy đủ cho cạnh đơn và tập cắt 2 cạnh. Trên mọi cặp đến được của Demo1 và Demo2 (11 cặp), overview tìm được đúng các nút thắt và tập cắt tối thiểu 2 cạnh như bộ xác minh đầy đủ.

### 3.9.2. Structural planner v2 và hàng đợi phân tích sâu

Structural planner v2 (contract goal-a-v4-structural-planner-v2) suy ra một kế hoạch phân tích sâu tự động chỉ từ bằng chứng cấu trúc: các nút thắt đơn cạnh đã xác minh, các tập cắt tối thiểu 2 cạnh và các số đếm topology trước huấn luyện. Một cặp đủ điều kiện có đường trong H, đã có kết luận, chưa thỏa sẵn mục tiêu và qua được cổng tài nguyên. Kế hoạch gồm một **đại diện nút thắt chính** (một cặp có nút thắt đơn cạnh đã xác minh, nếu có), tối đa hai **đại diện nút thắt bổ sung** được chọn bằng phép phủ tham lam tất định trên các nhóm khắc phục (tối đa ba đại diện nút thắt; các nhóm chưa được đại diện được báo cáo), và tối đa một **đại diện kiểm soát bypass**, là một cặp đã xác minh không có nút thắt đơn cạnh, chỉ trở thành đại diện chính khi không cặp nào có nút thắt đơn cạnh. Table 3.?pk cho các khóa xếp hạng.

Table 3.?pk: Các khóa xếp hạng của structural planner v2 (tiêu chí trước được ưu tiên)

| Hạng | Đại diện nút thắt | Đại diện kiểm soát bypass |
|---|---|---|
| 1 | các nhóm khắc phục chưa được đại diện (nhiều hơn đứng trước) | có tập cắt tối thiểu 2 cạnh đã xác minh |
| 2 | số cặp bị ảnh hưởng phân biệt: các cặp bị chặn bởi ít nhất một nút thắt đã xác minh của cặp (nhiều hơn đứng trước) | số hành động đầu tiên phân biệt (nhiều hơn đứng trước) |
| 3 | số loại kỹ thuật, rồi số điểm rẽ nhánh, rồi số đường đại diện, rồi số đường bypass (nhiều hơn đứng trước) | số đường bypass, rồi số loại kỹ thuật, rồi số điểm rẽ nhánh (nhiều hơn đứng trước) |
| 4 | d* > 1 (đúng đứng trước); rồi số trạng thái và hành động ước lượng (ít hơn đứng trước) | – |
| 5 | SHA-256 của (digest dataset, SID điểm vào, SID đích, profile, H) | cùng khóa SHA-256 |

**Số cặp bị ảnh hưởng phân biệt và số lần xuất hiện chứng minh.** Một nhóm khắc phục có thể gồm nhiều chứng minh hành động cùng chặn những cặp giống nhau. Phiên bản planner đầu tiên xếp hạng theo tổng số cặp qua các chứng minh, nên một cặp như vậy bị đếm hai lần. Planner v2 xếp hạng theo số cặp bị ảnh hưởng phân biệt; tổng vẫn được báo cáo dưới tên *choke–pair proof incidences*, nhưng chỉ để giải thích các chứng minh. Kế hoạch chỉ là một *complete scope plan* khi mọi cặp trong phạm vi đã có kết luận; các kế hoạch được lưu theo dấu vân tay (fingerprint) của overview, và planner là một hàm thuần của overview.

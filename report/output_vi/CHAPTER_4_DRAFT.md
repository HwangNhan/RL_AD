# CHAPTER 4 - THIẾT KẾ VÀ CÀI ĐẶT HỆ THỐNG

## 4.1. Giới thiệu

Chương này mô tả cách phương pháp ở Chapter 3 được hiện thực trong RL-ADPath. Chương tập trung vào kiến trúc và các quyết định thiết kế ảnh hưởng đến tính hợp lệ của kết quả: dữ liệu đầu vào được kiểm tra thế nào, một task và môi trường của nó được dựng ra sao, bốn phương pháp được huấn luyện và đánh giá thế nào, nút thắt được xác minh thế nào, và mỗi kết quả được gắn với đúng mã nguồn và dữ liệu đã tạo ra nó ra sao. Chi tiết giao diện chỉ được tóm tắt khi chúng liên quan đến các tính chất này.

Hệ thống có hai mặt dùng chung một môi trường, một phần thưởng và một bộ đánh giá chính xác:
- một **pipeline nghiên cứu** đã tạo ra, và có thể xác minh lại, nghiên cứu C5 615 lần chạy đã đăng ký;
- một **ứng dụng Demo tương tác**, trong đó người dùng tải lên một ZIP SharpHound, chọn một task và nhận được phép so sánh bốn phương pháp, một đồ thị task và các nút thắt đã xác minh.

## 4.2. Kiến trúc tổng thể

Figure 6 trình bày kiến trúc và luồng phân tích. Ứng dụng gồm một backend web, một frontend web và một worker phân tích tách biệt. Phân tích nặng không bao giờ chạy trong tiến trình web: backend khởi động một worker cho mỗi job và giám sát nó bằng các giới hạn bộ nhớ và thời gian.

Hình tách hai đầu ra dễ bị nhầm lẫn. Pha 4 xếp hạng các cạnh mà mỗi chính sách dùng và đề xuất các bộ khắc phục; đây chỉ là ứng viên. Pha 5 xác minh mọi cạnh hành động được mô hình hóa bằng phép gỡ bỏ phản chứng chính xác, và chỉ pha này mới có thể kết luận một nút thắt.

![Figure 6: Kiến trúc tổng thể và luồng phân tích của RL-ADPath, từ nạp dữ liệu SharpHound và chọn task đến đánh giá chính sách, xác minh nút thắt chính xác, phân tích khắc phục và xuất kết quả](fig:fig4_1_architecture)

Table 9 liệt kê các thành phần cùng trách nhiệm, đầu vào và đầu ra.

Table 9: Các thành phần của RL-ADPath

| Thành phần | Trách nhiệm | Đầu vào | Đầu ra |
|---|---|---|---|
| Nạp và kiểm tra tập dữ liệu | kiểm tra file nén theo giới hạn kích thước và loại; tính digest | ZIP SharpHound | tập dữ liệu đã lưu với digest thô và digest nội dung |
| Trích xuất dữ kiện AD | chuyển các bộ thu thập thành dữ kiện AD có kiểu; tính lát cắt mục tiêu bảo thủ | tập dữ liệu đã lưu | chủ thể, ACE, quan hệ thành viên, phiên, liên kết GPO; chứng nhận lát cắt |
| Khảo sát cặp | phân loại mọi cặp (xuất phát, đích) bằng tìm kiếm theo chiều rộng có giới hạn | dữ kiện AD | trạng thái các cặp và witness ngắn nhất |
| Bộ chọn task tự động | xếp hạng các cặp đến được theo cấu trúc và đề xuất một task | kết quả khảo sát | task được đề xuất (hoặc lựa chọn Manual) |
| Cổng tài nguyên | dựng tập hành động của task trong ngân sách vận hành | task | cho qua, hoặc từ chối trước khi có job |
| Môi trường MDP horizon hữu hạn | dựng task, tập hành động, manifest xác suất, bước chuyển và phần thưởng | dữ kiện AD, task, profile, seed manifest | môi trường dùng chung cho mọi phương pháp |
| Q-learning dạng bảng | huấn luyện bảng Q theo hợp đồng chính sách Q đã chọn | môi trường | bảng Q, digest của nó, các checkpoint, chẩn đoán |
| Dijkstra, Myopic Greedy và DP chính xác | ba phương pháp tham chiếu | môi trường | ba chính sách; tối ưu DP |
| Bộ đánh giá chính sách chính xác | đánh giá chính xác mọi chính sách và bảo đảm Q ≤ DP | môi trường, các chính sách | lợi nhuận, P(goal), P(detected), E[actions], P(stop) |
| Phân tích occupancy và khắc phục | occupancy theo cạnh, bộ khắc phục top-3 và hiệu quả chính xác của chúng | các chính sách, môi trường | điểm nóng, bộ khắc phục, witness đường vòng |
| Bộ xác minh nút thắt | phản chứng từng cạnh, chứng minh trên toàn mô hình, tập cắt tối thiểu | môi trường, giá trị gốc | lớp của cạnh, chứng minh, độ phủ |
| Worker phân tích tách biệt và kho kết quả | thực thi job, tiến độ, bản ghi kết quả kèm digest, cache | yêu cầu job | bản ghi kết quả đã xác minh |
| Giao diện web và dịch vụ xuất | tải lên, chọn task, tiến độ, các màn hình kết quả, đồ thị task, xuất | kết quả phân tích | các màn hình; bản xuất JSON, CSV và Markdown |

Phần mã lõi của mô hình, phần thưởng và việc học khá nhỏ; phần lớn mã cài đặt liên quan đến kiểm tra, hợp đồng và xác minh. Điều này phản ánh sự chú trọng vào xử lý fail-closed (từ chối khi không chắc chắn) và nguồn gốc kết quả hơn là vào độ phức tạp thuật toán. Backend dùng Python 3.14, FastAPI và networkx; frontend dùng React, TypeScript và Cytoscape.js để vẽ đồ thị (phiên bản ở Table 34).

## 4.3. Nạp dữ liệu và dựng đồ thị tấn công

### 4.3.1. Nạp và kiểm tra

Thành phần nạp dữ liệu nhận một file nén ZIP do SharpHound hoặc một bộ sinh tương thích BloodHound tạo ra; SharpHound ghi các bộ thu thập dưới dạng file JSON mà BloodHound nạp được [15]. File tải lên được coi là đầu vào không tin cậy. Trước mọi bước phân tích cú pháp, file phải là ZIP tối đa 128 MiB với tối đa 512 thành phần JSON thông thường, không mã hóa (mỗi thành phần tối đa 64 MiB và tổng cộng 128 MiB, không trùng tên), và các bộ thu thập phải vượt qua kiểm tra lược đồ. Vi phạm bị từ chối bằng một lỗi HTTP và không có tập dữ liệu nào được lưu.

Hai digest định danh một tập dữ liệu: SHA-256 của các byte ZIP thô và một digest của nội dung đã phân tích ở dạng chuẩn tắc. Cả hai được tính lại ở mọi lần đọc sau, nên một file bị sửa hoặc bị cắt cụt không bao giờ được phân tích một cách âm thầm. Các bộ thu thập có tham chiếu chứa đựng (containment) tới một đối tượng nằm ngoài bộ thu thập được chấp nhận kèm một cảnh báo cấu trúc được ghi lại, thay vì được sửa âm thầm.

Thành phần trích xuất dữ kiện chuyển các bộ thu thập thành các dữ kiện có kiểu theo ngữ nghĩa cạnh của BloodHound [14]: các chủ thể với cờ enabled, SPN và LAPS; quan hệ thành viên nhóm trực tiếp; ACE; phân quyền quản trị viên cục bộ; phiên đăng nhập; và GPO cùng các liên kết và quan hệ chứa trong OU.

### 4.3.2. Dựng task

Bộ dựng task nhận các dữ kiện, tài khoản xuất phát, nhóm đích, digest tập dữ liệu, profile và seed manifest. Algorithm 2 trình bày các bước; mọi lỗi đều trả về một trạng thái thay vì một task.

Algorithm 2: Dựng task nghiên cứu với horizon cố định

```
Input: AD facts G, entry account u, target group g, dataset digest, profile ψ, manifest seed σ
Output: a valid task (d*, H, action universe, manifest, slice certificate) or a refusal status
 1: H ← 8; record the task identity (dataset, model, profile, u, g, H, σ)
 2: (G′, certificate) ← conservative goal slice of G for (u, g, H)
 3: G″ ← G′ with the technique families outside ψ masked
 4: w ← fewest-hop witness of Goal A in G″ within H ▷ breadth-first search, deterministic edge order
 5: if no witness exists then return status “no path within horizon”
 6: replay w on the unsliced full model ▷ the build stops with an error if the replay fails
 7: if w is empty then return status “goal already satisfied”
 8: (Aₜₐₛₖ, number of states) ← every action legal in some state reachable within H
 9: draw the failure and detection probabilities of every a ∈ Aₜₐₛₖ from the manifest seed σ
10: return the valid task with d* = |w|, H, Aₜₐₛₖ, the manifest and the certificate
```

Bước dựng tạo ra bốn sản phẩm được các thành phần sau dùng lại: chứng nhận lát cắt (dùng cho các chứng minh trên toàn mô hình), witness và d* (dùng cho Dijkstra, bước khảo sát và giá trị gốc của phép xác minh), tập hành động cùng số trạng thái (dùng cho ứng viên Q, tập ứng viên nút thắt và cổng tài nguyên), và manifest xác suất cùng digest của nó. Tập hành động bị giới hạn ở 2,000,000 trạng thái và 200,000 hành động; ngân sách chặt hơn nhiều của cổng tài nguyên (Section 4.7) áp dụng cho các job Demo.

### 4.3.3. Định danh hành động

Mỗi hành động nhận một định danh ổn định, là digest SHA-1 của nguồn, đích, loại và năng lực của nó; một khóa thứ hai, khóa cạnh, được dùng để lấy mẫu các xác suất của nó (Section 3.4.5). Định danh ổn định bảo đảm rằng cùng một hành động nhận cùng các xác suất trong mọi lần chạy của một manifest, rằng bảng Q, các bộ khắc phục và đồ thị cùng tham chiếu đến một đối tượng, và rằng hòa được phá một cách tất định. Hai hành động khác nhau không bao giờ dùng chung một định danh.

## 4.4. Môi trường và phần thưởng

Mọi phương pháp (bộ huấn luyện, các phương pháp đối chứng, DP, bộ đánh giá và bộ xác minh) truy cập task qua cùng một tập nhỏ các thao tác môi trường: trạng thái ban đầu; các hành động thực hợp lệ của một trạng thái (đã loại hành động thất bại, rỗng khi kết thúc); STOP có được phép hay không; phân phối kết quả chính xác của một hành động cùng trạng thái và phần thưởng kết quả; một bước chuyển được lấy mẫu (chỉ khi huấn luyện); khóa quyết định (Eq. 3.2); và việc gỡ một tập cạnh, trả về một môi trường mới và từ chối STOP. Không phương pháp nào đọc trực tiếp các dữ kiện. Mô hình chuyển trạng thái lấy một số đều cho mỗi hành động thực và ánh xạ nó thành thành công, thất bại hoặc bị phát hiện (Eq. 3.5).

Table 14 liệt kê các thành phần của một trạng thái. Mọi thành phần là giá trị bất biến, giúp trạng thái băm được và khóa quyết định là một bộ chuẩn tắc.

Table 14: Các thành phần của trạng thái

| Thành phần | Nội dung | Thay đổi bởi |
|---|---|---|
| Tài khoản bị kiểm soát | SID của các tài khoản bị kiểm soát (ban đầu là tài khoản xuất phát) | CONTROL_OBJECT (user), KEY_CREDENTIAL_ACCESS, HOST_IDENTITY, SESSION_CREDENTIAL_ACCESS, KERBEROAST |
| Máy được quản trị | các máy tính có quyền quản trị viên cục bộ | ADMIN_ACCESS, CONTROL_OBJECT (LAPS), GPO_APPLY_HOST |
| Quan hệ thành viên đã thêm | các cặp (thành viên, nhóm) được thêm trong episode | ADD_MEMBER |
| Đối tượng được cấp quyền / được sở hữu | đối tượng có quyền tự cấp / đã đổi chủ sở hữu | GRANT_RIGHT / TAKE_OWNERSHIP |
| GPO bị kiểm soát / bị sửa | GPO đang bị kiểm soát / đã bị sửa | CONTROL_GPO / MODIFY_GPO |
| Số bước còn lại h | số bước còn lại (8 lúc bắt đầu) | mọi hành động thực (thành công hoặc thất bại) |
| Hành động thất bại F | các hành động đã thất bại trong episode này | kết quả thất bại |
| Cờ bị phát hiện δ | bị phát hiện (kết thúc) | kết quả bị phát hiện |

Các tập chủ thể nắm quyền không bao giờ được lưu. Việc một chủ thể có nắm một quyền hay không được tính lại từ bao đóng thành viên của các quan hệ thành viên trong bản chụp và các quan hệ thành viên đã thêm, nên MemberOf vẫn là một quan hệ suy ra chứ không phải một biến trạng thái.

Thành phần phần thưởng hiện thực Eq. (3.6) và trả về phần bước, phần mục tiêu và phần bị phát hiện của mọi bước chuyển. Nó từ chối việc báo đạt mục tiêu hoặc bị phát hiện mà không có hành động, ưu tiên việc bị phát hiện nếu cả hai được báo (−51), và không cộng gì cho STOP, ngõ cụt hay hết horizon. Phần thưởng, cấu hình C5, các bộ huấn luyện và bộ đánh giá được băm chung, và digest này không thay đổi trong mọi vòng được kiểm toán.

## 4.5. Cài đặt Q-learning và T2

### 4.5.1. Các bộ huấn luyện

Bộ huấn luyện C5 hiện thực Algorithm 1. Một bộ đếm cập nhật cho mỗi cặp (khóa quyết định, hành động) điều khiển cả mẫu số của bước học lẫn việc khám phá dựa trên số đếm. Bộ huấn luyện T2 dùng lại cùng vòng lặp với một hàm lịch; Algorithm 3 trình bày điểm khác biệt duy nhất.

Algorithm 3: Chuyển pha bên trong vòng huấn luyện T2 duy nhất

```
Input: goal-filtered environment E, seed, checkpoint set K
Output: Q-table Q and the digest of every checkpoint
 1: N ← 200,000; b ← 50,000 (phase boundary); c₁ ← 0.5; c₂ ← 0.1
 2: for k ← 1 to N do
 3:     c ← c₁ if k ≤ b, otherwise c₂ ▷ a pure function of k
 4:     run one episode of Algorithm 1 and its reverse replay with α = c / √n(κ, a)
 5:     ▷ Q, n, ε and the random-number streams carry over; nothing is reset
 6:     if k ∈ K then store a copy of Q and its SHA-256 digest
 7: return Q
```

Vì pha 1 của T2 thực thi đúng đường mã của C5 với cùng seed, checkpoint tại k = 50,000 phải có cùng digest Q với một job C5; các kiểm thử hồi quy phát hành và kiểm thử smoke trong môi trường sạch kiểm tra điều này (Section 5.12).

### 4.5.2. Hợp đồng chính sách Q

Một hợp đồng chính sách Q cố định bộ huấn luyện, lịch bước học, số episode, quy tắc suy luận, một nhãn và một trạng thái kiểm chứng. Bản cài đặt chứa hợp đồng C5 lịch sử (cấu hình của nghiên cứu 615), hợp đồng K1 chỉ dùng cho phát triển, các biến thể K4 và biến thể suy luận thử nghiệm, và hợp đồng T2 Staged đang dùng cho các job Demo mới. Hợp đồng đang dùng mang các trường ở Table 16, được sao vào mọi kết quả và bản xuất.

Table 16: Các trường của hợp đồng T2 đang dùng

| Trường | Giá trị |
|---|---|
| α hiệu dụng | c(k)/√n; c = 0.5 cho episode 1–50,000 và 0.1 cho 50,001–200,000 |
| Số episode / ranh giới pha | 200,000 / 50,000 |
| Hợp đồng phần thưởng | C5 Frozen (không đổi) |
| Kiểm chứng | đóng băng trên tập phát triển, không có holdout xác nhận mới |
| Quyết định phát hành | bản phát hành kỹ thuật được quyết định hậu kiểm, sau khi đã biết kết quả phát triển, kiểm chứng và Demo |
| Hạn chế đã biết | trong kiểm tra sẵn sàng Demo (file VerifiedChoke v2), chính sách dùng fallback ở trạng thái chưa gặp trong 10.7% quyết định (6/56; C5: 3/42 = 7.1%) |

### 4.5.3. Suy luận và chẩn đoán

Chính sách tham lam được dựng như mô tả ở Section 3.6.6. Vì định danh hành động là chuỗi thập lục phân và định danh của STOP bắt đầu bằng dấu gạch dưới, STOP đứng trước các định danh bắt đầu bằng chữ cái theo thứ tự chuỗi thông thường mà bước phá hòa và fallback sử dụng; vì vậy fallback ở một trạng thái chưa gặp có thể chọn STOP. Tần suất điều này xảy ra chưa được đo.

Một thành phần chẩn đoán ghi lại các đại lượng chỉ để đo (lợi nhuận và digest Q theo từng checkpoint, số lần fallback ở trạng thái chưa gặp, độ phủ chính xác theo trạng thái và theo cặp trạng thái–hành động, biên Q tại các điểm quyết định và lý do các episode huấn luyện kết thúc). Một kiểm thử bật/tắt cho thấy việc ghi lại các đại lượng này không làm thay đổi digest Q. Trong khi huấn luyện, worker báo cho giao diện giai đoạn hiện tại, episode hiện tại và ngân sách episode.

## 4.6. Các phương pháp đối chứng và đánh giá chính xác

Dijkstra [19] tính kế hoạch ít hop nhất một lần từ trạng thái ban đầu, phá hòa tất định theo khóa cạnh, và không trả thêm hành động nào sau khi có một hành động thất bại; kế hoạch của nó bằng witness của task. Myopic Greedy v1 tính phần thưởng tức thời kỳ vọng của từng hành động hợp lệ từ phân phối kết quả chính xác và không truy cập giá trị Q, giá trị DP, khoảng cách hay khả năng đến được, điều được các kiểm thử tĩnh và lúc chạy kiểm tra. Bộ giải DP có ghi nhớ, đánh giá STOP trước và bị giới hạn ở 3,000,000 trạng thái. Một giá trị Q hoặc Myopic Greedy vượt DP quá 10⁻⁹ làm job dừng với lỗi. Bản ghi kết quả của một job Demo liệt kê đúng bốn phương pháp; một kết quả cache có phương pháp khác bị từ chối. Topology Greedy chỉ được dùng trong phân tích nghiên cứu 615 và trong các kết quả lịch sử.

Algorithm 4 cho thấy bộ đánh giá chính xác chấm điểm một chính sách thế nào. Nó liệt kê mọi nhánh kết quả, nên các chỉ số được báo cáo không có sai số lấy mẫu.

Algorithm 4: Đánh giá chính xác một chính sách tất định π (và tối ưu DP)

```
Input: environment E with horizon H; a deterministic policy π, or none for the DP optimum
Output: V(s₀), P(goal), P(detected), E[actions], P(stop)
 1: function EVAL(s) ▷ memoized on the decision key κ(s)
 2:     if κ(s) is memoized then return memo[κ(s)]
 3:     if δ = 1 or h = 0 or goal(s) then return (0, 0, 0, 0, 0) ▷ terminal state
 4:     if π is given then C ← {π(s)} ▷ STOP if π gives no action and STOP is allowed
 5:     else C ← {STOP if allowed} ∪ Aᵣₑₐₗ(s) ▷ STOP is evaluated first
 6:     best ← none
 7:     for each a ∈ C do
 8:         if a = STOP then m ← (0, 0, 0, 0, 1)
 9:         else
10:             m ← (0, 0, 0, 0, 0)
11:             for each outcome o ∈ {success, failure, detection} with pₒ(a) > 0 do
12:                 (s′, r, terminal, g, d) ← outcome o of a in s ▷ g, d ∈ {0, 1}: goal reached, detected
13:                 m′ ← (0, 0, 0, 0, 0) if terminal, else EVAL(s′)
14:                 m ← m + pₒ(a) · (r + V(m′), g + G(m′), d + D(m′), 1 + A(m′), S(m′))
15:         if best = none or V(m) > V(best) then best ← m ▷ only a strictly greater value replaces
16:     if best = none then best ← (0, 0, 0, 0, 0) ▷ dead end
17:     memo[κ(s)] ← best; return best
18: return EVAL(s₀)
```

Ở dòng 14, V, G, D, A và S là năm thành phần của một bộ kết quả: lợi nhuận kỳ vọng, P(goal), P(detected), số hành động thực kỳ vọng và P(stop). Phần thưởng r của một bước chuyển đã chứa phần kết thúc (+100 hoặc −50), và một trạng thái kế tiếp kết thúc đóng góp các giá trị 0, nên không có phần thưởng kết thúc nào bị tính hai lần; P(goal) và P(detected) được cộng dồn trên bước chuyển đạt mục tiêu hoặc bị phát hiện. Khi có chính sách, C chứa một hành động và phép đệ quy là đánh giá chính sách; khi không có chính sách, phép lấy max ở dòng 15 là quy nạp ngược trên phương trình Bellman horizon hữu hạn (3.14) [10]. Vì vậy một chính sách và tối ưu được tính bằng cùng một thủ tục trên cùng một môi trường, nên Q ≤ DP có thể được kiểm tra đến 10⁻⁹. Một hành động không hợp lệ, một giới hạn trạng thái hoặc một hạn chót kết thúc việc đánh giá bằng lỗi, không bao giờ bằng một giá trị.

## 4.7. Khảo sát, chọn task và cổng tài nguyên

Dịch vụ khảo sát hiện thực Section 3.9.1. Mỗi cặp nhận một trạng thái: *reachable* (tồn tại witness độ dài 1 ≤ d* ≤ 8), *no path within horizon* (không có đường trong horizon), *goal already satisfied* (witness độ dài 0), hoặc *inconclusive* (không dựng được lát cắt hoặc tìm kiếm vượt 50,000 trạng thái); các cặp vượt giới hạn 10,000 cặp được đếm là chưa khảo sát. Chỉ các cặp reachable mới huấn luyện được. Với mỗi task đã khảo sát, dịch vụ cũng báo cáo các đường đại diện, điểm rẽ nhánh, hành động đường vòng và hành động dùng chung, các loại kỹ thuật và một ước lượng tài nguyên.

Bộ chọn task tự động (selector v2) xếp hạng các cặp reachable theo khóa thứ tự từ điển của Table 21 và đề xuất cặp đầu tiên có bản dựng đầy đủ vượt qua cổng tài nguyên. Cả bước khảo sát, bộ chọn và cổng tài nguyên đều không đọc giá trị Q, lợi nhuận, giá trị DP, P(goal) hay kết quả nút thắt. Figure 7 cho thấy đề xuất cho Demo1 như giao diện hiển thị trong các kiểm thử phát hành.

Table 21: Khóa xếp hạng theo thứ tự từ điển của selector v2; tiêu chí trước được ưu tiên hơn

| Hạng | Tiêu chí |
|---|---|
| A | ít nhất 2 đường đại diện |
| B | ít nhất 2 hành động đầu tiên khác nhau, hoặc một điểm rẽ nhánh |
| C | hành động đường vòng hoặc hành động dùng chung bởi ≥ 2 đường |
| D | nhiều loại kỹ thuật hơn |
| E | d* ≥ 3 |
| F | nhiều hành động được mô hình hóa hơn |
| G | không bắt đầu giữa đường; sau đó ít đặc quyền ban đầu hơn |
| H | ước lượng tài nguyên nhỏ hơn |
| I | định danh ổn định (xuất phát, đích) để phá hòa cuối cùng |

![Figure 7: Chọn task tự động cho Demo1 trên giao diện web](fig:scr_task_selection)

Cổng tài nguyên dựng tập hành động của task trong ngân sách ở Section 3.9.3 (2,000 trạng thái, 200 hành động, 20 giây, 512 MiB). Quyết định của nó được cache theo tập dữ liệu, cặp, định danh task, horizon, profile, digest mô hình và phiên bản của bộ chọn, cổng và ngân sách; một kết quả chưa xác định, như hết thời gian thăm dò, không bao giờ được cache.

## 4.8. Vòng đời job và cache

Việc gửi một job theo Figure 8. Một task có trạng thái khảo sát không phải *reachable*, hoặc vượt ngân sách tài nguyên, bị từ chối (HTTP 409) trước khi có job, worker hay mục lịch sử nào. Ngược lại, backend tính định danh cache và tìm một kết quả cache hợp lệ dưới một khóa; nếu có thì trả về ngay mà không khởi động worker, và một yêu cầu đến khi một worker khác đang chạy bị từ chối (HTTP 429). Nếu không có trong cache, backend ghi yêu cầu job, trong đó ghi mọi giá trị hợp đồng mà worker phải tái tạo, rồi khởi động worker.

![Figure 8: Vòng đời của một job phân tích Demo (kiểm tra trước, cổng tài nguyên, cache, các giai đoạn của worker, hoàn tất)](fig:fig4_2_lifecycle)

Định danh cache là digest của tập dữ liệu và task, digest cấu hình C5 và digest mã nguồn phân tích, các tham số chạy (horizon, Q seed, seed manifest, profile) và định danh các hợp đồng (hợp đồng demo, tập phương pháp, hợp đồng chính sách Q cùng lịch huấn luyện, hợp đồng xác minh nút thắt và hợp đồng phần thưởng). Chế độ chọn **không** thuộc định danh: cùng một task gửi ở chế độ Automatic hay Manual trả về cùng một kết quả, và chế độ chỉ được ghi lại để truy nguồn gốc. Một hợp đồng chính sách Q khác tạo ra khóa khác, nên một kết quả C5 không bao giờ được trả về cho một yêu cầu T2. Trước khi trả về một kết quả cache, kết quả được kiểm tra lại theo khóa cache, hợp đồng demo và horizon, tập phương pháp, hợp đồng chính sách Q và hợp đồng xác minh; mọi sai khác đều bị từ chối như một cache hỏng.

Worker đọc lại tập dữ liệu, xác minh lại cả hai digest và kiểm tra rằng digest cấu hình và mã nguồn vẫn bằng digest trong yêu cầu; nếu không, nó thất bại với lỗi "source digest changed". Sau đó nó chạy các bước ở Table 24 và ghi bản ghi kết quả kèm digest; một kết quả chỉ được coi là hoàn tất khi digest tồn tại và khớp. Backend giám sát cây tiến trình của worker với giới hạn bộ nhớ 3 GiB và thời gian 1,800 giây.

Table 24: Thứ tự các thao tác trong phân tích Demo

| Bước | Thao tác | Đầu ra |
|---|---|---|
| 1 | Dựng task (H = 8, FULL_PROFILE, seed manifest 20261104) | task, d*, tập hành động, manifest |
| 2 | Môi trường; DP chính xác | V*, P*(goal), P*(detected) |
| 3 | Kế hoạch Dijkstra; Myopic Greedy; huấn luyện Q (hợp đồng đang dùng, Q seed 1) kèm checkpoint | ba chính sách, digest Q |
| 4 | Đánh giá chính xác bốn phương pháp; kiểm tra Q ≤ DP và Myopic ≤ DP | chỉ số theo phương pháp |
| 5 | Khắc phục theo phương pháp: occupancy → top-3 → gỡ → DP chính xác | khắc phục theo phương pháp |
| 6 | Chẩn đoán Q | chỉ để đo |
| 7 | Xác minh nút thắt (ngân sách 900 s, 300 s mỗi lần kiểm tra); các tập top-k tính lại phải bằng các bộ khắc phục và giá trị gốc phải bằng DP | kết quả xác minh |
| 8 | Cờ khẳng định: chế độ Demo, không thuộc nghiên cứu 615 đã đăng ký, lát cắt Demo với H = 8, không khẳng định tương đương giá trị | bản ghi kết quả |

Bản ghi kết quả gom định danh của tập dữ liệu, task, mô hình, profile, horizon và manifest cùng digest của chúng; các hợp đồng; chi tiết huấn luyện gồm quyết định phát hành và hạn chế đã biết; task (d*, witness, hành động, chứng nhận lát cắt, phát lại witness trên toàn mô hình, cảnh báo cấu trúc); kết quả của bốn phương pháp, khắc phục và xác minh nút thắt; và các cờ khẳng định. Các bản xuất tuần tự hóa cùng bản ghi dưới dạng JSON, CSV hoặc Markdown, nên không bản xuất nào có thể trình bày một kết quả Demo như một phần của nghiên cứu đã đăng ký. Các job lịch sử (kết quả C5 cũ, K1 và Topology Greedy) vẫn đọc được với nhãn rõ ràng; vì định danh cache khác nhau, các job mới không bao giờ dùng lại chúng.

## 4.9. Bộ xác minh nút thắt

Bộ xác minh nút thắt hiện thực Section 3.10. Khác với các bộ tối ưu chặn cạnh cho đồ thị AD [3], [5], nó không tìm một ngân sách chặn; nó xác minh từng cạnh ứng viên bằng phép gỡ bỏ phản chứng chính xác. Nó gồm một bộ liệt kê ứng viên ghi lý do cho mọi cạnh bị loại, bản thân phép phản chứng (gỡ khỏi môi trường gốc, khoảng cách có giới hạn và DP chính xác), bước kiểm tra trên toàn mô hình (điểm bất động nhỏ nhất với tối đa 10,000 vòng và, nếu cần, một tìm kiếm theo chiều rộng có giới hạn trong H = 8 với tối đa 20,000 trạng thái), bộ phân loại, phần tính occupancy và top-k tái tạo các bộ khắc phục, và một phân tích riêng về các quan hệ hỗ trợ MemberOf. Algorithm 5 trình bày quy trình cho một cạnh.

Algorithm 5: Xác minh một cạnh ứng viên

```
Input: original task environment E, baseline (V*, P*(goal), d*), candidate edge e, H = 8, ε = 10⁻⁹
Output: the class of e
 1: E′ ← fresh copy of E with e removed ▷ never an already modified copy
 2: d′ ← bounded shortest distance to Goal A in E′ within H
 3: if d′ exists then ▷ reachable in the sliced task
 4:     w′ ← shortest witness in E′; replay w′ on the unsliced full model with e blocked
 5:     if the replay fails then return INCONCLUSIVE ▷ slice and full model disagree
 6:     (V′, P′(goal)) ← exact DP on E′
 7:     if P*(goal) − P′(goal) > ε or V* − V′ > ε or d′ > d* then return HIGH-IMPACT EDGE
 8:     if the occupancy of e is positive for some method then return POLICY HOTSPOT ONLY
 9:     return NO MEASURED EFFECT
10: else ▷ unreachable in the sliced task
11:     X* ← least fixed point of all action effects on the full model with e blocked
12:     if Goal A ∉ X* then the proof is the fixed point ▷ unreachable for every horizon
13:     else run a bounded BFS within H on the full model (≤ 20,000 states)
14:         if it finds a path or exceeds the state limit then return INCONCLUSIVE
15:     (V′, P′(goal)) ← exact DP on E′
16:     if P′(goal) > ε then return INCONCLUSIVE
17:     return VERIFIED CHOKE
```

Hết thời gian, giới hạn trạng thái của bộ giải chính xác hoặc một chỉ số không hữu hạn cũng cho kết quả INCONCLUSIVE. Các kết quả phản chứng được cache dưới một khóa gồm digest tập dữ liệu, định danh task, digest mô hình, H, hợp đồng, digest cấu hình và **tập bị chặn đã sắp xếp**, nên các tập bị chặn, horizon hay hợp đồng khác nhau không bao giờ trùng khóa. Table 25 liệt kê các lớp mà bộ xác minh có thể gán.

Table 25: Các lớp cạnh do phép xác minh tạo ra

| Lớp | Ý nghĩa | Báo cáo là nút thắt? |
|---|---|---|
| Nút thắt hành động cấu trúc đã xác minh | gỡ riêng → không đến được trong H = 8, đã chứng minh trên toàn mô hình | có |
| Cạnh khắc phục tác động cao | vẫn đến được sau khi gỡ, nhưng V, P(goal) hoặc d* thay đổi | không |
| Chỉ là điểm nóng của chính sách | được chính sách dùng, không có tác động đo được | không |
| Không có tác động đo được | không được dùng và không có tác động | không |
| Không kết luận | chứng minh chưa hoàn tất | không bao giờ |
| Quan hệ hỗ trợ (MemberOf) | báo cáo riêng như một quan hệ nút cổ chai hỗ trợ | không bao giờ là nút thắt hành động |

Với mỗi ứng viên, kết quả xác minh chứa lớp của nó, ΔV, ΔP(goal), khả năng đến được và d* sau khi gỡ, phương pháp chứng minh và occupancy theo từng phương pháp. Nó cũng liệt kê các nút thắt đã xác minh, các cạnh tác động cao, bộ khắc phục của từng phương pháp (hiệu quả, tối thiểu, tập con tối thiểu, witness đường vòng), các tập cắt tối thiểu đã xác minh, các quan hệ nút cổ chai hỗ trợ và các số đếm độ phủ. Các cạnh và tập không kết luận được liệt kê, nhưng không bao giờ như nút thắt.

## 4.10. Giao diện người dùng và trực quan hóa đồ thị

Backend cung cấp các dịch vụ nghiên cứu (kết quả 615 đã khóa và bằng chứng bổ sung) và các dịch vụ phân tích (quản lý tập dữ liệu, khảo sát, gửi job, trạng thái, lịch sử, đồ thị task và xuất). Lỗi được trả về dưới dạng mã có cấu trúc, không bao giờ là traceback hay đường dẫn file.

Frontend có màn hình Data & Analysis (tải lên, kiểm tra, khảo sát, chọn Automatic hoặc Manual và gửi) và màn hình Result hiển thị tên file được phân tích và task, cho thấy tiến độ của worker rồi đến các tab kết quả: tổng quan, đồ thị task, quá trình học, nút thắt, so sánh bốn phương pháp, ma trận rủi ro, khắc phục và bằng chứng. Giao diện tránh các từ phán quyết như "thắng"; các kiểm thử trình duyệt kiểm tra điều này, cùng với việc không có lỗi script và không tràn nội dung ở chiều rộng 1,440 và 390 pixel.

Đồ thị task theo cách trình bày nút–cạnh được BloodHound phổ biến [2]. Dịch vụ đồ thị dựng lại task từ bản chụp đã xác minh và đối chiếu với kết quả đã lưu (digest tập dữ liệu, mô hình, H, profile, digest manifest, witness, d* và tập hành động). Nếu có bất kỳ sai khác nào, nó không vẽ gì và báo rằng nguồn gốc đồ thị không khả dụng; một đồ thị không đầy đủ hoặc gần đúng không bao giờ được vẽ. Các cạnh hành động được tô màu theo vai trò, theo thứ tự nút thắt đã xác minh, cạnh tác động cao, điểm nóng của chính sách, đường vòng và hành động khác; các cạnh MemberOf được thêm vào dưới dạng nét đứt, chỉ khi chúng nằm trên một đường đến đích, và được gắn nhãn là quan hệ hỗ trợ. Với Demo1, giao diện vẽ cấu trúc của Figure 2 và tô đỏ hai nút thắt đã xác minh: cạnh AdminTo GG_RLD1_W02_ADM → RLAD-WIN02 và cạnh HasSession RLAD-WIN02 → RLD1.DA (Section 5.8.4).

## 4.11. Toàn vẹn, tái lập và kiểm thử

Các biện pháp kiểm soát ở Section 3.12 được hiện thực bằng một bước xác minh phát hành tự động (digest sổ đăng ký neo trong mã, cấu hình, tập dữ liệu, kế hoạch, manifest, an toàn đường dẫn, tính hữu hạn, trùng lặp, Q ≤ DP và tính nhất quán của trung bình), digest SHA-256 của 3,113 file đã khóa được kiểm tra trước và sau mỗi vòng làm việc, kế hoạch đã khóa cho mọi vòng đăng ký trước, các file cấu hình khớp từng byte và một bước tái lập trong môi trường sạch. Bộ kiểm thử chứa 414 hàm kiểm thử backend trong 41 module dành riêng cho hệ thống V4, nhóm theo mô hình và môi trường, nạp dữ liệu, hợp đồng Demo, hợp đồng chính sách Q, chọn task và cổng tài nguyên, worker và job, xác minh nút thắt và đồ thị, và toàn vẹn nghiên cứu. Phần lớn các hành vi fail-closed mô tả trong chương này có một kiểm thử riêng được viết để thất bại trước khi thay đổi tương ứng được thực hiện. Trạng thái đo được của các biện pháp này được báo cáo ở Section 5.12, và các định danh được liệt kê ở Appendix A.

## 4.12. Tóm tắt chương

Bản cài đặt tách bạch các mối quan tâm của phương pháp: nạp dữ liệu không tin cậy với giới hạn chặt và digest nội dung; dựng task với horizon cố định và các sản phẩm kiểm chứng được; một giao diện môi trường dùng chung cho mọi phương pháp; một phần thưởng khóa theo từng byte; các hợp đồng chính sách Q có tên với lựa chọn đang dùng và trạng thái tường minh; các phương pháp đối chứng và đánh giá chính xác với ràng buộc Q ≤ DP; một bộ xác minh nút thắt có các phán quyết được chứng minh trên toàn mô hình; và một hệ thống job có định danh cache bao gồm mọi hợp đồng có thể làm thay đổi kết quả. Hành vi fail-closed là quy tắc thiết kế chung: cache cũ, mã nguồn đã thay đổi, đồ thị không kiểm chứng được, task quá lớn và chứng minh chưa hoàn tất đều bị từ chối thay vì được xấp xỉ.

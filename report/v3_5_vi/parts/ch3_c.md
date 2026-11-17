
Một thao tác chạy kế hoạch như một hàng đợi (Figure 3.?ap, sau Section 3.9.3): mỗi đại diện được huấn luyện riêng, qua cùng giao diện job, kiểm tra trước (preflight), cổng tài nguyên và bộ đệm như chế độ Manual, từ một ảnh chụp kế hoạch bất biến có thể hủy và tiếp tục. Một job đã có chỉ được dùng lại khi yêu cầu đã lưu và kết quả đã xác minh của nó khớp toàn bộ định danh job mong đợi (dataset, cặp, profile, H, các digest mô hình, nguồn và cấu hình, phần thưởng, các hợp đồng Q-policy và method-set, và khóa bộ đệm). Mỗi kết quả phân tích sâu áp dụng cho một cặp điểm vào → đích và mang câu: “This deep-analysis result applies to this entry → target pair. Dataset-wide structural claims come from the dataset overview.” Selector v2, vốn xếp hạng các cặp theo mức độ có tính minh họa về topology và có thể ưu tiên một cặp không có nút thắt đã xác minh nào, chỉ sắp xếp các cặp của chế độ Manual. Overview, planner và selector đều không đọc giá trị Q, return, giá trị DP, P(goal), xác suất bị phát hiện, kết quả sau huấn luyện hay tên tài khoản nào.

### 3.9.3. Cổng tài nguyên

DP chính xác và việc xác minh chính xác tăng theo không gian task, và một job Demo phải hoàn thành trong vài phút trên máy xách tay. Vì vậy cổng tài nguyên dựng không gian dưới một ngân sách vận hành (tối đa 2,000 trạng thái, 200 hành động, 20 giây và 512 MiB) và từ chối một task lớn hơn trước khi có job nào được tạo (HTTP 409). Ngân sách này là giới hạn vận hành của Demo tương tác, không phải giới hạn khoa học: 41 task đã đăng ký có không gian FULL_PROFILE từ 5 đến 1,340 trạng thái, trong khi các cặp xuất phát từ máy tính của một tệp tải lên lớn vượt 100,000 trạng thái chỉ trong vài giây. Đây là dạng thực tế của hiện tượng bùng nổ không gian trạng thái giới hạn RL dạng bảng và DP chính xác (Section 5.7).

![Figure 3.?ap: Phân tích tự động: overview dataset, structural planner v2 và hàng đợi phân tích sâu](fig:qa_fig07_automatic_overview_planner_v2)

## 3.10. Xác minh nút thắt

### 3.10.1. Thuật ngữ

Hệ thống phân biệt năm khái niệm. Một **policy hotspot** là một cạnh mà chính sách thử với xác suất dương; *occupancy* ρ_π(e) của nó là xác suất chính xác mà chính sách π thử cạnh đó trong một episode, tương tự về tinh thần với một phân phối on-policy [10], và không nói gì về tính cần thiết. Một **cạnh khắc phục tác động cao** (high-impact remediation edge) là một cạnh mà việc gỡ nó làm thay đổi giá trị (ΔP(goal) hoặc ΔV trên 10⁻⁹, hoặc d* lớn hơn) trong khi mục tiêu vẫn đến được qua một đường vòng. Một **nút thắt hành động cấu trúc đã xác minh** (verified structural action choke) là một cạnh mà *riêng* việc gỡ nó đã làm Goal A không còn đến được trong H = 8, được chứng minh trên toàn mô hình. Một **tập cắt tối thiểu đã xác minh** là một tập từ hai cạnh trở lên cùng nhau làm Goal A không còn đến được trong khi không tập con thực sự nào làm được (*minimal* – tối thiểu theo bao hàm, không nhất thiết *minimum* – nhỏ nhất). Một **quan hệ thắt cổ chai hỗ trợ** (supporting bottleneck relation), chẳng hạn một dữ kiện MemberOf nằm trên mọi witness, được báo cáo riêng và không bao giờ là nút thắt hành động. Nút thắt được định nghĩa trên các cạnh hành động, vì một biện pháp khắc phục gỡ bỏ một đặc quyền; cùng phép thử áp dụng cho mọi hành động nhắm vào một đối tượng cho ra *nút thắt theo nút* (node choke) (Section 4.9.3). Mọi kết quả đúng cho một task (một tài khoản xuất phát, Goal A, một profile, H = 8); giao diện hiển thị cảnh báo: “Policy hotspots are frequently used policy edges. They are not security choke points unless exact counterfactual verification confirms them.”

### 3.10.2. Phản thực tế đơn cạnh và chứng minh trên toàn mô hình

Ứng viên là mọi hành động trong mô hình hợp lệ ở một trạng thái nào đó đến được trong H; STOP, các quan hệ hỗ trợ, các cạnh chỉ để hiển thị, các đầu mút không hợp lệ hoặc khác domain, các hành động bị profile cấm và các bản trùng bị loại kèm lý do được ghi lại. Với mỗi ứng viên e, một bản sao mới của môi trường *gốc* được dựng với e bị gỡ, và khoảng cách bị chặn d*_{−e}, giá trị DP và xác suất đến mục tiêu của chính sách tối ưu theo return được tính lại:

$$ \Delta V(e)=V^{*}(s_0)-V^{*}_{-e}(s_0),\ \ \ \  \Delta P_{\mathrm{goal}}(e)=P^{*}_{\mathrm{goal}}-P^{*}_{\mathrm{goal},-e} $$ (3.15)

$$ \mathrm{class}(e)=\left\{\begin{array}{ll}\text{verified choke} & d^{*}_{-e}>H\\ \text{high impact} & \text{reachable},\ (\Delta P_{\mathrm{goal}}>\epsilon \lor \Delta V>\epsilon \lor d^{*}_{-e}>d^{*})\\ \text{hotspot only} & \text{no effect},\ \mathrm{max}_{\pi}\,\rho_{\pi}(e)>0\\ \text{no effect} & \text{otherwise}\end{array}\right. $$ (3.16)

với ε = 10⁻⁹. Vì các chỉ số được tính trong task đã cắt, mọi phán quyết được kiểm tra lại trên **toàn mô hình không cắt**. Một phán quyết “đến được” được chứng minh bằng cách phát lại bypass witness với cùng tập bị chặn. Một phán quyết “không đến được” được chứng minh bằng một điểm bất động nhỏ nhất: bắt đầu từ các đặc quyền ban đầu, mọi hành động có điều kiện tiên quyết được thỏa đều được áp dụng cho đến khi không còn gì thay đổi,

$$ X_0=\mathrm{init},\ \ \ \  X_{j+1}=X_j\ \cup\bigcup_{a\notin B,\ \mathrm{pre}_a(X_j)}\mathrm{eff}_a,\ \ \ \  X^{\star}=\bigcup_j X_j $$ (3.17)

trong đó B là tập bị chặn. Vì các tác động chỉ thêm đặc quyền, X* xấp xỉ trên mọi thứ mà bất kỳ episode nào, với bất kỳ độ dài nào, có thể đạt được; nếu nó không thỏa Goal A thì mục tiêu không đến được với mọi horizon. Ngược lại, một BFS bị chặn chính xác trong H = 8 trên toàn mô hình đưa ra quyết định (tối đa 20,000 trạng thái). Đây là một bao đóng khả năng đến được đơn điệu, không phải một lập luận Bellman. Tính đơn điệu được kiểm tra lúc chạy, bằng một kiểm thử tính chất trên năm topology và, trên ADSynth, với tối đa 5,000 trạng thái toàn mô hình được lấy mẫu. Một kiểm tra không thể hoàn tất (giới hạn trạng thái, hết thời gian, bất đồng giữa lát cắt và toàn mô hình, chỉ số không hữu hạn, hoặc “không đến được” nhưng P(goal) dương) là INCONCLUSIVE và **không bao giờ** được báo cáo là nút thắt. Figure 3.?cv (sau Table 14) tóm tắt quy trình, bao gồm việc tìm tập cắt tối thiểu hai cạnh.

### 3.10.3. Tập khắc phục và tập cắt tối thiểu

Với mỗi phương pháp, ba cạnh có occupancy cao nhất tạo thành *tập khắc phục* (remediation set) của nó; tập được gỡ cùng lúc, và hệ thống báo cáo ΔV, ΔP(goal) và ΔP(detected) chính xác, mục tiêu có còn đến được không, một bypass đã phát lại nếu có, và tập con hiệu quả tối thiểu. Một tập là **hiệu quả** khi Goal A trở nên không đến được và **tối thiểu** khi không tập con thực sự nào hiệu quả. Tập cắt tối thiểu đến từ các tập con tối thiểu của tập khắc phục hiệu quả và từ một tìm kiếm vét cạn trên mọi cặp ứng viên không phải nút thắt (khi có tối đa 60 ứng viên); các tập lớn hơn không được tìm vét cạn, và điều này được ghi lại. RL-ADPath xác minh các cạnh được đề xuất và không tối ưu một ngân sách chặn, khác với các nghiên cứu chặn cạnh AD [3], [5]. Nút thắt và tập cắt được đếm theo task; Section 4.9.1 cũng báo cáo số cạnh phân biệt. Table 14 liệt kê các lớp.

Table 14: Các lớp cạnh do việc xác minh tạo ra

| Lớp | Ý nghĩa | Báo cáo là nút thắt? |
|---|---|---|
| Nút thắt hành động cấu trúc đã xác minh | gỡ riêng → không đến được trong H = 8, đã chứng minh trên toàn mô hình | có |
| Cạnh khắc phục tác động cao | vẫn đến được sau khi gỡ, nhưng V, P(goal) hoặc d* thay đổi | không |
| Chỉ là policy hotspot | được một chính sách dùng, không có tác động đo được | không |
| Không có tác động đo được | không được dùng cũng không hiệu quả | không |
| Inconclusive | chứng minh chưa hoàn tất | không bao giờ |
| Quan hệ hỗ trợ (MemberOf) | được báo cáo là quan hệ thắt cổ chai hỗ trợ | không bao giờ là nút thắt hành động |

![Figure 3.?cv: Xác minh nút thắt chính xác bằng phản thực tế đơn cạnh và hai cạnh với chứng minh trên toàn mô hình](fig:qa_fig08_exact_choke_verification)

### 3.10.4. Ví dụ minh họa trên Demo1

Demo1 thể hiện chuỗi từ dữ liệu AD tới một nút thắt đã xác minh trên một task nhỏ. Kẻ tấn công bắt đầu bằng việc kiểm soát RLD1.ENTRY; qua tư cách thành viên của GG_RLD1_W01_ADM, nó nắm quyền AdminTo của nhóm đó, nên ở trạng thái ban đầu có hai hành động thật hợp lệ, cộng STOP: GenericAll trên RLD1.SVC và AdminTo trên RLAD-WIN01. MemberOf chỉ quyết định ai nắm một quyền. Đường ngắn nhất có ba hành động (d* = 3): GenericAll trên RLD1.SVC, AdminTo trên RLAD-WIN02 (qua tư cách thành viên của RLD1.SVC trong GG_RLD1_W02_ADM) và bước HasSession tới RLD1.DA, một thành viên của Domain Admins. Khi kết thúc huấn luyện T2, các giá trị học được ở trạng thái ban đầu là 55.96 cho hành động GenericAll, 40.73 cho AdminTo trên RLAD-WIN01 và 0 cho STOP; sau khi hành động đầu tiên thất bại, chính sách đi đường vòng qua RLAD-WIN01 và RLD1.OPS (Q 30.78 so với 0 cho STOP) thay vì dừng. Return chính xác của chính sách là 56.4938, bằng DP, còn giá trị gốc được học chỉ là một ước lượng. Gỡ GG_RLD1_W02_ADM → RLAD-WIN02 làm Goal A không còn đến được (điểm bất động), nên đó là một nút thắt đã xác minh (ΔP(goal) = 0.7160); gỡ RLD1.ENTRY → RLD1.SVC, cạnh mà mọi phương pháp dùng trong mọi episode, vẫn để lại đường vòng đã phát lại (d* 3 → 4, ΔP(goal) = 0.2127), nên đó là cạnh tác động cao, không phải nút thắt; quan hệ MemberOf RLD1.DA → Domain Admins là một quan hệ thắt cổ chai hỗ trợ. Section 4.12.1 báo cáo đầy đủ kết quả Demo1.

## 3.11. Quy trình thực nghiệm và thống kê

### 3.11.1. Chỉ số và đơn vị phân tích

Mọi chỉ số là kỳ vọng chính xác dưới mô hình được đánh giá (Table 15). Trong nghiên cứu 615 lần chạy, mỗi task được chạy dưới 3 manifest × 5 seed Q; 15 lần chạy này không phải các quan sát độc lập của quần thể task, nên **đơn vị phân tích là task**: các lần chạy được lấy trung bình theo task, và mọi kiểm định dùng chênh lệch mức task. C5 và T2 được ghép cặp ở mức task trên cùng 615 cấu hình; 1,230 lần chạy không phải 1,230 mẫu độc lập. FULL chỉ có một task và được báo cáo mô tả. Với 10 task, p-value hai phía nhỏ nhất đạt được là 2/2¹⁰ ≈ 0.00195; khi có nhiều chênh lệch bằng không thì lớn hơn (KERBEROS, 4 chênh lệch C5 − best baseline khác không: 0.125).

Table 15: Các chỉ số đánh giá

| Chỉ số | Định nghĩa | Sử dụng |
|---|---|---|
| Expected return Vπ(s₀) | Eq. (3.7) | càng cao càng có lợi cho kẻ tấn công |
| P(goal), P(detected) | xác suất episode kết thúc ở Goal A / do bị phát hiện; với DP là theo chính sách tối ưu theo return | mức thành công và rủi ro của kẻ tấn công |
| E[actions], P(stop) | số hành động thật kỳ vọng; xác suất kết thúc bằng STOP | chi phí, mức thận trọng |
| Q − Dijkstra, Q − best baseline, T2 − C5, DP − Q | chênh lệch expected return theo task; best baseline = phương pháp tốt hơn trong Dijkstra và Topology Greedy ở mỗi lần chạy; DP − Q ≥ 0 | so sánh |
| Độ lệch chuẩn giữa các seed | SD quần thể của return chính xác qua 5 seed Q của một task và manifest | độ ổn định |
| ΔV, ΔP(goal), ΔP(detected); effective / minimal | thay đổi chính xác và khả năng đến được sau khi gỡ một tập | tác động phòng thủ |

### 3.11.2. Quy trình nghiên cứu và tái lập

| Nghiên cứu | Cấu hình định danh | Cấu hình | Kế hoạch | Vai trò |
|---|---|---|---|---|
| Nghiên cứu C5 gốc | 41 task × 3 manifest × 5 seed Q = 615 | C5, 50,000 episode | kế hoạch V4, khóa trước các lần chạy | khoa học |
| Đánh giá ghép cặp T2 | cùng 615 cấu hình | T2, 200,000 episode | kế hoạch phân tích T2, viết ngày 2026-11-14 trước lần chạy T2 đầu tiên trên các task này | khoa học, bổ sung |
| Các vòng phát triển | 21 task phát triển × 5 seed | K0–K3, K4, T2 | một kế hoạch khóa cho mỗi vòng | lựa chọn (không xác nhận) |
| Kiểm tra ngoài mẫu | 49 task × 3 seed | T2, C5-50k, K1-50k | kế hoạch đã khóa | mô tả |
| Kiểm tra độ nhạy | 15 cấu hình × 5 chế độ | chỉ C5 | các kế hoạch đã khóa | độ ổn định của dấu |

Kế hoạch phân tích T2 cố định, trước các lần chạy, các phép so sánh (T2 − Dijkstra, T2 − best baseline, T2 − C5), các kiểm định và họ Holm, một cổng tái lập (bảng Q của T2 tại episode 50,000 phải bằng digest Q của C5 cùng cấu hình, và DP, Dijkstra, Topology Greedy phải tái hiện các giá trị đã đăng ký) và quy tắc rằng mọi kết quả được báo cáo đúng như đã tính.

Nghiên cứu C5 gốc được thực thi lại toàn bộ vào ngày 2026-11-14: 615/615 lần chạy C5 được thực thi lại, Q SHA khớp ở 615/615 lần chạy, các dòng kết quả giống hệt ở 615/615 lần chạy, và chênh lệch chỉ số lớn nhất là 0.0. Các checkpoint học tồn tại ở hai dạng: một bản tái lập bổ sung 15 trong 615 lần chạy với 51 checkpoint mỗi lần chạy (mỗi lần tái hiện đúng Q SHA và dòng kết quả gốc), và cổng digest tại episode 50,000 của T2, đã đạt trên 615/615 cấu hình. Quỹ đạo Q đầy đủ của 615 lần chạy C5 gốc không được ghi lại và không được khẳng định.

### 3.11.3. Quy trình thống kê

Table 3.?st cố định quy trình của từng lớp bằng chứng. Các quy trình là của các script phân tích đã lưu; không kết quả nào được tính lại bằng một quy trình khác cho báo cáo này.

Table 3.?st: Quy trình thống kê theo lớp bằng chứng

| Lớp bằng chứng | Đơn vị | Kiểm định chính | Hiệu chỉnh bội | Khoảng | Trạng thái khẳng định |
|---|---|---|---|---|---|
| Nghiên cứu C5 gốc, C5 − best baseline (kế hoạch V4) | task (trung bình 15 lần chạy) | kiểm định hoán vị đổi dấu chính xác hai phía cho chênh lệch trung bình mức task; Wilcoxon signed-rank (Pratt) làm thống kê phụ [20] | Holm [21] trên bốn profile có 10 task | khoảng t 95% | đã đăng ký; xác nhận trong mô hình |
| Nghiên cứu C5 gốc, C5 − Dijkstra (phương pháp đối chứng của phiếu đăng ký) | task | cùng kiểm định hoán vị; Wilcoxon chính xác làm thống kê phụ | Holm trên bốn profile | khoảng t 95% | thêm sau kế hoạch V4; báo cáo cạnh kiểm định chính |
| Đánh giá ghép cặp T2 (ba họ so sánh) | task (trung bình 15 lần chạy ghép cặp) | kiểm định hoán vị đổi dấu chính xác hai phía; Wilcoxon chính xác chỉ lưu làm thống kê bổ sung | Holm trên bốn profile, trong từng họ | khoảng t 95% | bổ sung; cấu hình hậu kiểm; không phải holdout bên ngoài |
| Các vòng phát triển (K, K4, T2) | task (trung bình 5 seed) | không có kiểm định xác nhận; Wilcoxon chính xác một phía báo cáo mô tả | không | bootstrap phân vị của trung bình, 10,000 lần lấy mẫu lại, seed 20261110 (cùng script đã lưu với kiểm tra OOS) | mô tả; task đã dùng để lựa chọn |
| Kiểm tra OOS | task (trung bình 3 seed) | không có kiểm định xác nhận; Wilcoxon chính xác một phía báo cáo mô tả | không | bootstrap phân vị của trung bình [22], 10,000 lần lấy mẫu lại, seed 20261110 | mô tả; trong cùng dataset |
| Demo kỹ thuật (Demo1–Demo3) | một job (một cặp, seed Q 1) | không | không | không; giá trị là chính xác | chỉ để minh họa |

Kiểm định hoán vị đổi dấu từng chênh lệch task theo cả 2¹⁰ = 1,024 tổ hợp và đếm số lần trị tuyệt đối của trung bình ít nhất bằng giá trị quan sát; khoảng t là xấp xỉ và giả định các chênh lệch task gần chuẩn.

## 3.12. Cài đặt và tái lập

Khả năng tái lập dựa trên bốn cơ chế kiểm soát. (1) **Tính tất định:** mọi lựa chọn ngẫu nhiên đến từ các luồng có seed và có tên, manifest được lấy mẫu bằng một bộ sinh dựa trên hàm băm và các trường hợp hòa được phân xử bằng định danh ổn định, nên cùng đầu vào cho ra bảng Q giống hệt từng byte, được định danh bằng SHA-256 của dạng tuần tự hóa chuẩn của nó (“Q SHA”). (2) **Khóa và đăng ký trước:** nghiên cứu 615 được ghim bằng một source lock, một kế hoạch, một manifest kết quả và một registry có digest neo trong mã nguồn; mỗi vòng phát triển khóa kế hoạch, task, cổng và digest nguồn trước lần chạy đầu tiên. (3) **Digest toàn vẹn:** 3,113 tệp đã khóa, bao gồm phần thưởng, cấu hình, bộ huấn luyện, bộ đánh giá và mô hình, được băm trước và sau mỗi vòng làm việc. (4) **Tái lập trong môi trường sạch:** một commit phát hành được clone mà không truy cập vùng làm việc, cài đặt từ các tệp khóa và kiểm thử đầu-cuối. Một digest chứng minh nội dung của một kế hoạch hay kết quả, không chứng minh *thời điểm* nó được viết; các khẳng định rằng một kế hoạch có trước các lần chạy dựa trên hồ sơ dự án.

Một job Demo bị từ chối (HTTP 409) trước khi có job nào nếu cặp của nó không đến được hoặc vượt ngân sách tài nguyên. Ngược lại, backend tính định danh bộ đệm (dataset và task, digest cấu hình và nguồn, tham số chạy và mọi định danh hợp đồng) và trả về một kết quả đã lưu được kiểm định lại hoặc khởi động một worker cách ly (giới hạn bộ nhớ 3 GiB, 1,800 s) để kiểm tra lại mọi digest, chạy phân tích (dựng task; DP; Dijkstra, Myopic Greedy và huấn luyện Q; đánh giá chính xác; khắc phục; chẩn đoán; xác minh nút thắt) và ghi bản ghi kết quả kèm digest của nó. Một hợp đồng Q-policy khác cho một khóa khác, nên một kết quả C5 không bao giờ có thể được trả về cho một yêu cầu T2, và không bản xuất nào có thể trình bày một kết quả Demo như một phần của nghiên cứu đã đăng ký. Giao diện hiển thị overview dataset với độ bao phủ và các nút thắt đã gộp, các đại diện của planner với hàng đợi và thanh tiến trình, và các tab kết quả theo từng cặp; đồ thị task chỉ được vẽ lại từ ảnh chụp đã xác minh khi nguồn gốc của nó khớp với kết quả đã lưu, và không vẽ gì trong trường hợp ngược lại. Bộ kiểm thử V4 gồm 414 hàm kiểm thử backend trong 41 module, cộng 31 cho overview và 42 cho planner và hàng đợi, bao gồm các kiểm thử rằng việc xếp hạng đếm số cặp bị ảnh hưởng phân biệt thay vì số lần xuất hiện chứng minh, và rằng một job cũ không bị dùng lại.

Phần mềm được đóng băng ở commit c0dd693 với tag goal-a-v4-demo-freeze-20261115. Bằng chứng của báo cáo là một ảnh chụp riêng: các tệp overview và job của Demo3, được sao chép có kiểm tra SHA-256 và được mô tả bằng manifest riêng, được lưu trong thư mục bằng chứng của dự án, nơi bị loại khỏi quản lý phiên bản, nên chúng không thuộc commit đã đóng băng; chúng là bằng chứng kỹ thuật, không thuộc 615 lần chạy đã đăng ký. Mọi định danh có trong Appendix A.

## 3.13. Giới hạn của phương pháp

Phương pháp trừu tượng hóa mỗi kỹ thuật thành một hành động ngẫu nhiên với ba kết quả loại trừ nhau; dùng các tham số mô phỏng dựa trên tài liệu cho p_f và p_d và trọng số phần thưởng từ một môi trường không phải AD [13]; lấy mọi task nghiên cứu từ một đồ thị tổng hợp có các cạnh bổ sung gắn nhãn; đòi hỏi không gian task nhỏ; tỉa ứng viên của bộ học bằng một bộ lọc cấu trúc; không có bảo đảm hội tụ cho C5 hay T2; không tách lịch học của T2 khỏi ngân sách của nó; chỉ tìm tập cắt tới hai cạnh; ở chế độ Automatic chỉ phân tích các cặp cùng domain với đích Domain Admins dưới FULL_PROFILE; và chỉ huấn luyện các đại diện của planner, mà kết quả chỉ đúng cho cặp của chúng. Section 5.8 thảo luận tác động của từng giới hạn và Chương 6 nêu công việc có thể loại bỏ chúng.

# CHAPTER 2 - TỔNG QUAN TÀI LIỆU

Chương này khảo sát các công trình mà RL-ADPath kế thừa và dựa vào đó các lựa chọn của nó phải được biện minh. Nội dung chia thành năm nhóm:
- đồ thị tấn công AD và BloodHound (Section 2.1);
- tìm đường tấn công và các phương pháp đối chứng dùng trong báo cáo này (Section 2.2);
- học tăng cường cho bài toán đường tấn công và an ninh mạng (Section 2.3);
- nút thắt, chặn cạnh và khắc phục (Section 2.4);
- tổng hợp các nghiên cứu đã khảo sát và khoảng trống nghiên cứu (Section 2.5).

Với mỗi nhóm, phần khảo sát nêu các phương pháp chính, đóng góp và giới hạn liên quan, và mối liên hệ với RL-ADPath; các đóng góp của báo cáo này được nêu ở Section 1.5. Chỉ những tính chất được nêu trong các công trình được trích dẫn mới được báo cáo. Khi dữ liệu của một nghiên cứu không thể được kiểm chứng cho khảo sát này, phần tổng hợp sẽ nói rõ.

## 2.1. Đồ thị tấn công AD và BloodHound

### 2.1.1. Tấn công leo thang danh tính và đồ thị tấn công

Một môi trường Active Directory tự nhiên mô tả một đồ thị tấn công. Các nút là máy tính, tài khoản người dùng và nhóm bảo mật, và một cạnh từ nút này sang nút khác nghĩa là kẻ tấn công có thể giành quyền truy cập nút thứ hai từ nút thứ nhất thông qua một quyền truy cập sẵn có hoặc một khai thác đã biết [3]. Trong một *cuộc tấn công leo thang danh tính*, kẻ tấn công bắt đầu từ một tài khoản đặc quyền thấp, chẳng hạn tài khoản có được qua một e-mail lừa đảo, và di chuyển từ nút này sang nút khác cho đến khi đến tài khoản đặc quyền cao nhất là Domain Admin [3], [18].

Zeng và cộng sự khảo sát phân tích đồ thị tấn công ở mức tổng quát hơn. Họ chia các phương pháp phân tích thành các nhóm dựa trên đồ thị, dựa trên mạng Bayes, dựa trên mô hình Markov, tối ưu chi phí và phân tích bất định [17]. RL-ADPath thuộc nhóm mô hình Markov: nó mô tả kẻ tấn công như một Quá trình Quyết định Markov và so sánh một chính sách được học với nghiệm quy hoạch động chính xác của cùng quá trình.

### 2.1.2. BloodHound và SharpHound

BloodHound, do SpecterOps phát hành [2], được Goel và cộng sự mô tả là công cụ phổ biến nhất để khảo sát đồ thị tấn công AD [18]. Với một nút xuất phát, nó sinh ra một đường tấn công ngắn nhất tới Domain Admin, trong đó độ dài đường là số hop [3]. BloodHound dùng thuật toán Dijkstra cho mục đích này [18]. Tài liệu của nó định nghĩa ý nghĩa của từng loại cạnh như GenericAll, WriteDacl, AdminTo, HasSession và MemberOf [14]. Dữ liệu được thu thập bằng SharpHound, với các phương thức thu thập và quyền cần thiết được tài liệu hóa riêng [15].

Một đường ngắn nhất tính theo hop là một bản tóm tắt tĩnh: nó không cho biết mỗi bước có khả năng thành công hay bị phát hiện đến mức nào. Vì vậy các nghiên cứu được khảo sát ở Section 2.2.1 và 2.4 bổ sung xác suất thất bại và bị phát hiện vào các cạnh và mô hình hóa một kẻ tấn công phản ứng theo chúng.

### 2.1.3. Dữ liệu AD tổng hợp

Dữ liệu AD thật là bí mật, nên phần lớn nghiên cứu dùng đồ thị tổng hợp. Guo và cộng sự đánh giá trên các đồ thị sinh bởi hai bộ sinh mã nguồn mở là DBCreator và ADSimulator [3]. Nguyen và cộng sự chỉ ra rằng các công cụ này gán quyền truy cập ngẫu nhiên và không mô hình hóa mô hình phân tầng mà Microsoft khuyến nghị để tách các đối tượng theo đặc quyền. Bộ sinh của họ, ADSynth, mô hình hóa các nguyên tắc thiết kế tổ chức và bảo mật bằng metagraph và bổ sung cấu hình sai qua một mô hình metagraph ngẫu nhiên. Đầu ra là một đồ thị JSON có thể nạp vào BloodHound [11]. Trong mô hình phân tầng mà ADSynth mô tả, Tier 0 chứa các đối tượng kiểm soát toàn bộ hệ thống AD, Tier 1 chứa các máy chủ doanh nghiệp, còn người dùng, nhóm và máy tính thông thường được đặt từ Tier 2 trở đi. Thông tin xác thực của tầng cao hơn không được để lộ cho các hệ thống ở tầng thấp hơn [11]. Dataset nghiên cứu của dự án là một đồ thị ADSynth (Section 3.3).

### 2.1.4. Kerberoasting và việc phát hiện

Kerberoasting được liệt kê trong MITRE ATT&CK là kỹ thuật con T1558.003: một người dùng domain yêu cầu vé dịch vụ cho các tài khoản có Service Principal Name và tấn công chúng ngoại tuyến [16]. Kotlaba và cộng sự chỉ ra rằng cuộc tấn công có thể được giám sát qua sự kiện Windows 4769, được sinh ra khi một vé dịch vụ Kerberos được yêu cầu [23]. Trong một nghiên cứu sau, họ báo cáo rằng phát hiện Kerberoasting dựa trên chữ ký thường tạo nhiều cảnh báo giả. Họ đánh giá các thuật toán phát hiện bất thường, One-Class SVM và Local Outlier Factor, trên dữ liệu từ một môi trường AD thật [24]. Các nghiên cứu này cho thấy một số kỹ thuật là quan sát được, nhưng không cung cấp xác suất phát hiện tổng quát cho từng kỹ thuật. Đó là lý do xác suất thất bại và bị phát hiện trong RL-ADPath là các tham số mô phỏng dựa trên tài liệu, không phải tỉ lệ đo được (Section 3.5.3).

## 2.2. Tìm đường tấn công và các phương pháp đối chứng

### 2.2.1. Mô hình kẻ tấn công xác suất

Goel và cộng sự mô hình hóa một kẻ tấn công có chiến lược hơn. Mỗi cạnh có một xác suất bị phát hiện, làm kết thúc cuộc tấn công, và một xác suất thất bại, không làm kết thúc. Sau một lần thất bại, kẻ tấn công có thể thử một cạnh khác từ bất kỳ nút nào nó đã kiểm soát [18]. Dưới mô hình này bài toán của kẻ tấn công là #P-hard, và bài toán của bên phòng thủ cũng vậy, kể cả khi ngân sách chặn chỉ là một. Bài toán của kẻ tấn công là một Quá trình Quyết định Markov mà chương trình động chính xác có 3^|E| trạng thái, vì mỗi cạnh có thể ở trạng thái chưa thử, đã thất bại hoặc đã thành công. Các tác giả rút gọn nó bằng kernelization theo đường không phân nhánh (non-splitting path) và xấp xỉ bằng một mạng nơ-ron. Mạng này sau đó làm hàm thích nghi cho một bên phòng thủ Evolutionary Diversity Optimisation (EDO). Trên đồ thị tổng hợp R500 của họ, phương án phòng thủ thu được cách phương án phòng thủ tối ưu chưa tới 1% [18].

### 2.2.2. Nền tảng: MDP, quy hoạch động, Q-learning và Dijkstra

Một Quá trình Quyết định Markov mô tả các quyết định tuần tự, trong đó một hành động thay đổi trạng thái một cách ngẫu nhiên và mang lại một phần thưởng. Khi đã biết mô hình, quy hoạch động tính chính xác các giá trị và chính sách tối ưu [10]. Q-learning học giá trị hành động từ các chuyển trạng thái lấy mẫu mà không cần mô hình của môi trường. Nó hội tụ về các giá trị hành động tối ưu khi mọi cặp trạng thái–hành động được thử lặp lại và bước học giảm phù hợp [12]. Thuật toán Dijkstra tìm một đường có tổng độ dài nhỏ nhất giữa hai nút cho trước của một đồ thị có độ dài nhánh cho trước [19].

Ba công cụ này có vai trò khác nhau trong RL-ADPath. Thuật toán Dijkstra với độ dài cạnh đơn vị cho kế hoạch ít hop nhất mà phân tích kiểu BloodHound dùng; với độ dài cạnh khác, như −ln p_s trong [3], nó cho các kế hoạch tĩnh khác. Quy hoạch động cho tối ưu chính xác của mô hình ngẫu nhiên, là mốc tham chiếu mà một chính sách được học không thể vượt qua. Q-learning cho một chính sách được học từ các episode mô phỏng, mà không được cung cấp xác suất chuyển trạng thái.

Một đường có trọng số tĩnh và một chính sách MDP khác nhau về bản chất. Một đường, kể cả đường có trọng số −ln p_s như trong [3], cố định trước chuỗi hành động. Một chính sách chọn hành động tiếp theo theo trạng thái hiện tại, bao gồm các hành động đã thành công hoặc thất bại. Vì vậy nó có thể chuyển sang đường khác sau một lần thất bại hoặc dừng lại khi rủi ro còn lại quá cao. Mô hình kẻ tấn công của Goel và cộng sự có tính chất này [18], và đây chính là tính chất RL-ADPath đo lường. Section 4.5 so sánh chính sách được học với kế hoạch ít hop nhất cố định trên các task đã đăng ký.

**Liên hệ với các lựa chọn của dự án.**
- **Q-learning dạng bảng, không dùng bộ xấp xỉ hàm.** Các nghiên cứu AD được khảo sát xấp xỉ kẻ tấn công bằng mạng nơ-ron, PPO hoặc GNN vì đồ thị của họ lớn [4], [6], [8], [18]. Dự án này giữ task đủ nhỏ để DP chính xác khả thi, nên một bộ học dạng bảng có thể được so với tối ưu chính xác của cùng mô hình. Một bộ xấp xỉ hàm sẽ thêm sai số xấp xỉ không thể tách khỏi sai số học.
- **DP chính xác là mốc tham chiếu, không phải đối thủ.** DP cần toàn bộ mô hình chuyển trạng thái và chỉ khả thi với không gian task nhỏ (Section 3.9.3). Nó được dùng để đo chính sách được học còn bỏ phí bao nhiêu giá trị, không phải như một sản phẩm thay thế.

## 2.3. Học tăng cường cho phân tích đường tấn công

### 2.3.1. Học tăng cường trên đồ thị AD

Phiên bản tạp chí bổ sung một cách tiếp cận thứ hai. Một chính sách học tăng cường giải trực tiếp bài toán của kẻ tấn công, và mạng critic của nó hỗ trợ bên phòng thủ EDO [4]. Việc lấy độc lập và đều các xác suất thất bại và bị phát hiện từ U(0, 0.2) trong hướng nghiên cứu này được RL-ADPath áp dụng (Section 3.5.2).

Goel và cộng sự mở rộng thiết lập Stackelberg cho đồ thị AD *động*, trong đó các cạnh HasSession xuất hiện khi người dùng đăng nhập và biến mất khi phiên kết thúc. Trong mô hình của họ, mỗi cạnh HasSession hoạt động với xác suất 50% [6]. Kẻ tấn công được huấn luyện bằng Proximal Policy Optimization (PPO). Bên phòng thủ dùng EDO có hỗ trợ học tăng cường, với critic của kẻ tấn công làm hàm thích nghi [6]. Công trình đồng tiến hóa tiếp theo của họ mô hình hóa kẻ tấn công bằng một xấp xỉ mạng nơ-ron đồ thị của chương trình động, dùng EDO cho bên phòng thủ và thêm một phép rút gọn đồ thị khả thi theo tham số cố định. Trên đồ thị tổng hợp r500, kết quả báo cáo nằm trong khoảng 0.1% so với tối ưu [8].

### 2.3.2. Học tăng cường trong các môi trường bảo mật khác

Terranova và cộng sự nghiên cứu học tăng cường sâu cho việc dự đoán đường tấn công mạng và xem xét cách đặt bài toán, khả năng tổng quát hóa và cách đánh giá các tác tử như vậy [9]. Họ cũng thảo luận action masking. Masking có thể cản trở việc học khi tính hợp lệ của một hành động phụ thuộc vào thứ tự các nút được khám phá [9]. Trong RL-ADPath, toàn bộ tập hành động của một task được biết trước khi huấn luyện, nên mặt nạ là chính xác (Section 3.5.3).

Rigaki và cộng sự giới thiệu môi trường NetSecGame và đánh giá các tác tử dựa trên mô hình ngôn ngữ lớn trong NetSecGame và CyberBattleSim. Trong NetSecGame, các phương pháp đối chứng gồm một tác tử Q-learning dạng bảng [13]. NetSecGame cho phần thưởng −1 cho mỗi bước, 100 khi đến mục tiêu và −50 khi bên phòng thủ phát hiện tác tử [13]. RL-ADPath áp dụng các trọng số này (Section 3.6) và kiểm tra các kết luận của mình với các trọng số khác (Section 4.11).

## 2.4. Nút thắt, chặn cạnh và khắc phục

### 2.4.1. Cắt đồ thị tấn công

Dunagan và cộng sự đưa ra cách nhìn này về danh tính doanh nghiệp. Hệ thống Heat-ray của họ kết hợp học máy, tối ưu tổ hợp và đồ thị tấn công để quản lý cấu hình bảo mật. Trong một đánh giá trên một tổ chức có vài trăm nghìn người dùng và máy tính, nó giảm 96% số máy có thể dùng để khởi động một cuộc tấn công leo thang danh tính quy mô lớn [1]. Các công trình phòng thủ trên đồ thị AD vẫn dựa trên ý tưởng cắt đồ thị sao cho kẻ tấn công không thể đến Domain Admin [3], [18].

Guo và cộng sự mô hình hóa phòng thủ AD như một trò chơi Stackelberg: bên phòng thủ chặn một số lượng giới hạn cạnh, sau đó kẻ tấn công, với nút xuất phát được chọn ngẫu nhiên, đi theo đường ngắn nhất chưa bị chặn tới Domain Admin. Bên phòng thủ cực đại hóa độ dài kỳ vọng của đường đó [5]. Bài toán là W[1]-hard theo ngân sách của bên phòng thủ, kể cả khi độ dài đường tối đa là hằng số. Các tác giả đưa ra thuật toán theo tham số cố định cho trường hợp ít nút xuất phát, tree width nhỏ và ít nút phân nhánh, và biến thuật toán cuối thành một heuristic mạng tích chập đồ thị cho đồ thị lớn hơn [5].

Một mô hình sau của Guo và cộng sự gán cho mỗi cạnh một tỉ lệ thất bại. Kẻ tấn công chọn đường có tỉ lệ thành công lớn nhất từ một số nút xuất phát, và bên phòng thủ cực tiểu hóa tỉ lệ thành công đó với một ngân sách cạnh bị chặn [3]. Phiên bản chiến lược thuần quy về bài toán chặn cạnh đường ngắn nhất, là NP-hard, và vẫn NP-hard kể cả khi đường tấn công có độ dài hằng số. Thay vào đó, các tác giả khai thác tính gần giống cây của đồ thị AD:
- một chương trình động trên phân rã cây cho đồ thị có tree width nhỏ;
- chuyển chương trình động đó thành một môi trường học tăng cường, cho một thuật toán anytime nhưng mất bảo đảm tối ưu;
- một kernelization dựa trên *đường không phân nhánh*, tức đường mà mỗi nút chỉ có một cạnh đi ra, được giải bằng quy hoạch nguyên hỗn hợp.

Các thuật toán của họ mở rộng được tới đồ thị AD tổng hợp có hàng chục nghìn nút [3]. Vì xác suất thành công của một đường là tích theo các cạnh, họ chuyển nó thành tổng bằng cách lấy −ln(1 − f(e)) làm khoảng cách của một cạnh có tỉ lệ thất bại f(e). Khi đó đường có khả năng cao nhất trở thành một đường ngắn nhất [3].

### 2.4.2. Khắc phục có quản trị viên tham gia

Ngo và cộng sự giải quyết khía cạnh thực tế của việc gỡ bỏ các cấu hình sai liên tầng. Trong bài toán Adaptive Path Removal của họ, ở mỗi vòng một trình hướng dẫn đề xuất một đường tấn công, và quản trị viên CNTT chọn một cạnh trên đó để gỡ. Quá trình tiếp tục cho đến khi mục tiêu bị ngắt khỏi nguồn hoặc hết ngân sách, và mục tiêu là cực tiểu hóa số lần tương tác kỳ vọng với quản trị viên [7]. Bài toán là #P-hard. Các tác giả đề xuất một thuật toán chính xác, một thuật toán xấp xỉ và các heuristic có khả năng mở rộng, và thử nghiệm trên đồ thị AD tổng hợp và trên đồ thị tấn công AD của một tổ chức thật [7].

### 2.4.3. Nút thắt trong báo cáo này

Các nghiên cứu được khảo sát dùng các khái niệm khác nhau về cạnh quan trọng. Trong [5] đó là cạnh bị chặn để kéo dài đường ngắn nhất; trong [3] và [18] đó là cạnh bị chặn để giảm xác suất thành công của một kẻ tấn công được mô hình hóa; trong [7] đó là cạnh được quản trị viên gỡ cho đến khi mục tiêu bị ngắt. Trong báo cáo này, một *nút thắt đã xác minh* (verified choke point) là một cạnh hành động mà riêng việc gỡ nó đã làm mục tiêu không còn đến được đối với kẻ tấn công được mô hình hóa, được chứng minh trên toàn mô hình (Section 3.10). Các cạnh mà chính sách dùng thường xuyên, các cạnh mà việc gỡ chỉ làm giảm giá trị của kẻ tấn công, và các tập cạnh cần được gỡ cùng nhau được giữ thành các nhóm riêng.

## 2.5. Tổng hợp và khoảng trống nghiên cứu

Table 2.1 so sánh các nghiên cứu AD được khảo sát với RL-ADPath. Các cột dữ liệu và mô hình kẻ tấn công của [4], [5], [6] và [18] đã được đối chiếu với phần mô hình và thực nghiệm trong toàn văn của chúng.

Table 2.1: So sánh các nghiên cứu Active Directory đã khảo sát với RL-ADPath

| Công trình | Dữ liệu | Mô hình kẻ tấn công | Phương pháp | Đầu ra cho bên phòng thủ | Giới hạn liên quan tới dự án |
|---|---|---|---|---|---|
| Dunagan và cs. [1] | Một tổ chức có vài trăm nghìn người dùng và máy tính | Leo thang danh tính trên đồ thị tấn công | Học máy, tối ưu tổ hợp | Thay đổi cấu hình bảo mật | Không có mô hình thất bại hay bị phát hiện ngẫu nhiên |
| Guo và cs. [5] | Một đồ thị DBCreator tổng hợp, R2000 (5,997 nút, 18,795 cạnh; AdminTo, MemberOf, HasSession), và biến thể không chu trình của nó | Đường tấn công ngắn nhất (hop) từ một nút xuất phát chọn ngẫu nhiên | Thuật toán tham số cố định; heuristic GCN | Các cạnh bị chặn theo ngân sách | Kẻ tấn công không phản ứng với thất bại hay bị phát hiện |
| Guo và cs. [3] | Đồ thị tổng hợp (DBCreator, ADSimulator) | Đường có tỉ lệ thành công lớn nhất (tỉ lệ thất bại theo cạnh) | DP trên phân rã cây; thuật toán anytime dựa trên RL; kernelization và MIP | Các cạnh bị chặn (chiến lược thuần và hỗn hợp) | Đường tĩnh; không có kết quả bị phát hiện |
| Goel và cs. [18] | Đồ thị DBCreator tổng hợp (R500, R1000, R2000) | Chính sách thích nghi có thất bại và bị phát hiện; sau một thất bại không bị phát hiện, tiếp tục với các cạnh chưa thử khác (cạnh đã thất bại không được thử lại) | DP xấp xỉ bằng NN; EDO | Các phương án chặn đa dạng | Giá trị kẻ tấn công là xấp xỉ; xác suất mô phỏng |
| Goel và cs. [4] | Đồ thị DBCreator tổng hợp R500 đến R4000 (tới 12,001 nút và 45,780 cạnh; HasSession, MemberOf, AdminTo) | Như trong [18] | DP xấp xỉ bằng NN; chính sách RL có critic; EDO | Các phương án chặn đa dạng | Xác suất mô phỏng: U(0, 0.2) độc lập và các biến thể tương quan |
| Goel và cs. [6] | Đồ thị DBCreator tổng hợp r1000, r2000, r4000 (AdminTo, HasSession, MemberOf) | Kẻ tấn công PPO trên đồ thị động (mỗi cạnh HasSession hoạt động với xác suất 0.5); khám phá các cạnh chưa thử cho đến khi bị phát hiện hoặc hết cạnh | EDO có hỗ trợ RL | Phương án chặn cho AD động | Giả định xác suất hoạt động của phiên |
| Goel và cs. [8] | Đồ thị tổng hợp r500 | DP xấp xỉ bằng GNN | Đồng tiến hóa với EDO; rút gọn đồ thị FPT | Phương án chặn | Kẻ tấn công là xấp xỉ |
| Ngo và cs. [7] | Đồ thị tổng hợp và đồ thị của một tổ chức thật | Đường tấn công được đề xuất cho quản trị viên | Thuật toán APR chính xác, xấp xỉ và heuristic | Các cạnh được gỡ với ít lần tương tác của quản trị viên | Cần quản trị viên tương tác mỗi vòng |
| RL-ADPath (công trình này) | Một đồ thị ADSynth tổng hợp; ba bộ thu thập lab nhỏ để minh họa | Chính sách horizon hữu hạn có thất bại, bị phát hiện và STOP | Q-learning dạng bảng (C5, T2); tham chiếu DP chính xác; phản thực tế đơn cạnh | Nút thắt đã xác minh, tập cắt và bypass witness (không tối ưu ngân sách) | Chỉ không gian task nhỏ; một đồ thị; xác suất mô phỏng |

Các tài liệu đã đi từ liệt kê đường ít hop nhất [2], [3] tới mô hình kẻ tấn công xác suất có thất bại và bị phát hiện [18], và từ các thuật toán chính xác trên cấu trúc đồ thị đặc biệt [3], [5] tới các phương pháp học và tiến hóa mở rộng được cho đồ thị tổng hợp lớn hơn [4], [6], [8]. Trong các mô hình này, bài toán của kẻ tấn công và bên phòng thủ là NP-hard, W[1]-hard hoặc #P-hard [3], [5], [18], nên nghiệm chính xác chỉ khả thi với đồ thị nhỏ hoặc dưới các tham số cấu trúc. Các đánh giá được khảo sát chủ yếu dựa trên đồ thị tổng hợp [3], [11], [18]; Ngo và cộng sự còn dùng đồ thị AD của một tổ chức thật [7]. Xác suất bị phát hiện là giả định mô hình hóa [4], [18].

Các nghiên cứu được khảo sát để lại bốn câu hỏi mở cho RL-ADPath.

1. **Một kẻ tấn công được học tiến gần tới tối ưu đến mức nào?** Trong các nghiên cứu phía phòng thủ, mô hình kẻ tấn công là phương tiện để đánh giá và tối ưu phòng thủ: hành vi của kẻ tấn công được giả định (đường ngắn nhất [5], đường có tỉ lệ thành công lớn nhất [3]) hoặc chính sách tối ưu của nó được xấp xỉ [4], [6], [8], [18]. RL-ADPath lấy chính sách của kẻ tấn công làm đối tượng nghiên cứu và báo cáo, cho từng task, khoảng cách giữa một chính sách dạng bảng học từ các episode lấy mẫu và tối ưu chính xác của cùng mô hình.
2. **Khi nào tính thích nghi có ý nghĩa?** Một chính sách lập lại kế hoạch sau thất bại chỉ có ích khi task có các đường thay thế. Vì vậy RL-ADPath đo chênh lệch so với kế hoạch ít hop nhất cố định riêng cho các profile task một đường và nhiều đường.
3. **Những cạnh nào là cần thiết một cách chứng minh được?** Các nghiên cứu về chặn cạnh trả về các tập cạnh làm giảm cơ hội của kẻ tấn công [3], [5], [18]. Một xếp hạng rút ra từ chính sách được học, chẳng hạn chính sách dùng một cạnh thường xuyên đến mức nào, là một loại đầu ra khác: nó mô tả hành vi, không phải tính cần thiết. Trước khi hành động theo một xếp hạng như vậy, bên phòng thủ cần biết cạnh nào khi gỡ riêng nó đã làm mục tiêu không còn đến được.
4. **Nên xử lý xác suất bị phát hiện bất định thế nào?** Việc bị phát hiện là quan sát được với một số kỹ thuật [23], [24], nhưng xác suất theo từng kỹ thuật chưa được xác lập. Các đánh giá công khai về sản phẩm phát hiện thương mại đo việc một sản phẩm có thấy một bước được giả lập hay không, không phải một xác suất theo từng cạnh AD. Trong MITRE ATT&CK Evaluation năm 2022, mọi sản phẩm tham gia đều có khả năng quan sát bước Kerberoasting [25], và tỉ lệ phát hiện theo từng bước của đánh giá APT3 năm 2018 dao động từ 0.0 đến 0.75 tùy năng lực của bên phòng thủ [26]. Đây là phép đo các sản phẩm trên các bước được giả lập; chúng không thể quy đổi thành xác suất phát hiện theo từng cạnh AD. Vì vậy các kết quả phụ thuộc vào xác suất mô phỏng cần được kiểm tra độ nhạy.

Khoảng trống 4 định hình mô hình của RQ1, khoảng trống 1 và 2 dẫn tới RQ2, và khoảng trống 3 dẫn tới RQ3 (Section 1.4).

# CHAPTER 2 - TỔNG QUAN TÀI LIỆU

## 2.1. Đồ thị tấn công Active Directory

### 2.1.1. Tấn công leo thang danh tính và đồ thị tấn công

Một môi trường Active Directory tự nhiên tạo thành một đồ thị tấn công. Các nút là máy tính, tài khoản người dùng và nhóm bảo mật; một cạnh từ nút này đến nút khác nghĩa là kẻ tấn công có thể giành quyền truy cập vào nút thứ hai từ nút thứ nhất thông qua một quyền truy cập sẵn có hoặc một lỗ hổng đã biết [3]. Trong *tấn công leo thang danh tính* (identity snowball attack), kẻ tấn công bắt đầu từ một tài khoản đặc quyền thấp, chẳng hạn tài khoản chiếm được qua một e-mail lừa đảo, rồi di chuyển từ nút này sang nút khác cho đến khi đạt tài khoản đặc quyền cao nhất là Domain Admin [3], [18].

Dunagan và cộng sự đã đưa ra cách nhìn này về danh tính trong doanh nghiệp. Hệ thống Heat-ray của họ kết hợp học máy, tối ưu tổ hợp và đồ thị tấn công để quản lý cấu hình bảo mật. Trong một đánh giá trên một tổ chức có vài trăm nghìn người dùng và máy tính, hệ thống này giảm 96% số máy có thể được dùng để khởi động một cuộc tấn công leo thang danh tính quy mô lớn [1]. Các công trình phòng thủ trên đồ thị AD vẫn dựa trên ý tưởng cắt đồ thị sao cho kẻ tấn công không thể đến được Domain Admin [3], [18].

Zeng và cộng sự khảo sát việc phân tích đồ thị tấn công một cách tổng quát hơn. Họ chia các phương pháp phân tích thành nhóm dựa trên đồ thị, dựa trên mạng Bayes, dựa trên mô hình Markov, tối ưu chi phí và phân tích bất định [17]. RL-ADPath thuộc nhóm mô hình Markov: nó mô tả kẻ tấn công bằng một Quá trình Quyết định Markov (MDP) và so sánh một chính sách được học với lời giải quy hoạch động chính xác của cùng quá trình đó.

### 2.1.2. BloodHound và SharpHound

BloodHound, do SpecterOps phát hành [2], được Goel và cộng sự mô tả là công cụ phổ biến nhất để khảo sát đồ thị tấn công AD [18]. Với một nút xuất phát, công cụ sinh ra một đường tấn công ngắn nhất đến Domain Admin, trong đó độ dài của đường là số bước nhảy (hop) [3]. BloodHound dùng thuật toán Dijkstra cho mục đích này [18]. Tài liệu của BloodHound định nghĩa ý nghĩa của từng loại cạnh như GenericAll, WriteDacl, AdminTo, HasSession và MemberOf [14]. Dữ liệu được thu thập bằng SharpHound; các phương thức thu thập và quyền cần thiết được mô tả trong một tài liệu riêng [15].

Một đường ngắn nhất theo số hop là một bản tóm tắt tĩnh: nó không cho biết mỗi bước có khả năng thành công hay bị phát hiện đến mức nào. Vì vậy, các nghiên cứu phòng thủ được điểm lại ở Section 2.2 bổ sung xác suất thất bại và xác suất bị phát hiện cho các cạnh, và mô hình hóa một kẻ tấn công phản ứng theo các xác suất đó.

### 2.1.3. Dữ liệu AD tổng hợp

Dữ liệu AD thật là dữ liệu bảo mật, nên phần lớn nghiên cứu dùng đồ thị tổng hợp. Guo và cộng sự đánh giá trên đồ thị do hai bộ sinh mã nguồn mở tạo ra là DBCreator và ADSimulator [3]. Nguyen và cộng sự chỉ ra rằng các công cụ này gán quyền truy cập một cách ngẫu nhiên và không mô hình hóa mô hình phân tầng (tier model) mà Microsoft khuyến nghị để tách các đối tượng theo đặc quyền. Bộ sinh của họ, ADSynth, mô hình hóa các nguyên tắc thiết kế tổ chức và bảo mật bằng metagraph và bổ sung cấu hình sai thông qua một mô hình metagraph ngẫu nhiên. Đầu ra của nó là một đồ thị JSON có thể nạp vào BloodHound [11]. Trong mô hình phân tầng mà ADSynth mô tả, Tier 0 chứa các đối tượng kiểm soát toàn bộ hệ thống AD, Tier 1 chứa máy chủ doanh nghiệp, còn người dùng, nhóm và máy tính thông thường được đặt từ Tier 2 trở đi. Thông tin xác thực của tầng cao hơn không được để lộ cho các hệ thống ở tầng thấp hơn [11]. Tập dữ liệu nghiên cứu của dự án này là một đồ thị ADSynth (Section 5.4.1).

### 2.1.4. Kerberoasting và việc phát hiện

Kerberoasting được MITRE ATT&CK liệt kê là kỹ thuật con T1558.003: một người dùng trong miền yêu cầu vé dịch vụ cho các tài khoản có Service Principal Name rồi bẻ khóa chúng ngoại tuyến [16]. Kotlaba và cộng sự cho thấy cuộc tấn công này có thể được giám sát qua sự kiện Windows 4769, sự kiện được sinh ra khi có yêu cầu vé dịch vụ Kerberos [23]. Trong một nghiên cứu sau đó, họ báo cáo rằng phát hiện Kerberoasting dựa trên chữ ký thường sinh ra nhiều cảnh báo sai. Họ đánh giá các thuật toán phát hiện bất thường One-Class SVM và Local Outlier Factor trên dữ liệu của một môi trường AD thật [24]. Các nghiên cứu này cho thấy một số kỹ thuật có thể quan sát được, nhưng chúng không cung cấp xác suất phát hiện tổng quát cho từng kỹ thuật. Đây là lý do xác suất phát hiện trong RL-ADPath là giả định mô phỏng (Section 3.4.5).

## 2.2. Phòng thủ đồ thị AD bằng chặn cạnh

### 2.2.1. Kẻ tấn công đi theo đường ngắn nhất

Guo và cộng sự mô hình hóa việc phòng thủ AD như một trò chơi Stackelberg: bên phòng thủ chặn một số cạnh giới hạn, sau đó kẻ tấn công, với nút xuất phát được chọn ngẫu nhiên, đi theo đường ngắn nhất chưa bị chặn đến Domain Admin. Bên phòng thủ tối đa hóa độ dài kỳ vọng của đường này [5]. Bài toán là W[1]-hard theo ngân sách của bên phòng thủ, kể cả khi độ dài đường tối đa là hằng số. Các tác giả đưa ra các thuật toán tham số cố định cho trường hợp ít nút xuất phát, tree width nhỏ và ít nút phân nhánh, rồi chuyển thuật toán cuối thành một heuristic dùng mạng nơ-ron tích chập đồ thị cho đồ thị lớn hơn [5].

Một mô hình sau đó của Guo và cộng sự gán cho mỗi cạnh một tỉ lệ thất bại. Kẻ tấn công chọn đường có tỉ lệ thành công cao nhất từ nhiều nút xuất phát, còn bên phòng thủ tối thiểu hóa tỉ lệ thành công đó với một ngân sách cạnh bị chặn [3]. Phiên bản chiến lược thuần quy về bài toán chặn cạnh trên đường ngắn nhất, vốn là NP-hard, và vẫn NP-hard kể cả khi các đường tấn công có độ dài hằng số. Thay vào đó, các tác giả khai thác tính gần giống cây của đồ thị AD:
- một quy hoạch động trên phân rã cây cho đồ thị có tree width nhỏ;
- chuyển quy hoạch động đó thành một môi trường học tăng cường, cho ra một thuật toán anytime nhưng mất bảo đảm tối ưu;
- một kỹ thuật kernelization dựa trên *đường không phân nhánh* (non-splitting path), tức đường mà mỗi nút chỉ có một cạnh đi ra, rồi giải bằng quy hoạch nguyên hỗn hợp.

Các thuật toán của họ mở rộng được tới đồ thị AD tổng hợp có hàng chục nghìn nút [3]. Vì xác suất thành công của một đường là tích qua các cạnh, họ chuyển nó thành tổng bằng cách lấy −ln(1 − f(e)) làm khoảng cách của một cạnh có tỉ lệ thất bại f(e). Khi đó đường có khả năng thành công cao nhất trở thành một đường ngắn nhất [3].

### 2.2.2. Kẻ tấn công phản ứng với thất bại và bị phát hiện

Goel và cộng sự mô hình hóa một kẻ tấn công có tính chiến lược cao hơn. Mỗi cạnh có một xác suất bị phát hiện, làm cuộc tấn công kết thúc, và một xác suất thất bại, không làm cuộc tấn công kết thúc. Sau một thất bại, kẻ tấn công có thể thử một cạnh khác từ bất kỳ nút nào đã kiểm soát [18]. Trong mô hình này, bài toán của kẻ tấn công là #P-hard, và bài toán của bên phòng thủ cũng vậy, kể cả với ngân sách chặn bằng một. Bài toán của kẻ tấn công là một Quá trình Quyết định Markov mà quy hoạch động chính xác có 3^|E| trạng thái, vì mỗi cạnh có thể ở trạng thái chưa thử, đã thất bại hoặc đã thành công. Các tác giả thu gọn bài toán bằng kernelization theo đường không phân nhánh và xấp xỉ nó bằng một mạng nơ-ron. Mạng này sau đó làm hàm thích nghi cho bên phòng thủ dùng Tối ưu Đa dạng Tiến hóa (EDO). Trên đồ thị tổng hợp R500 của họ, phương án phòng thủ thu được cách phương án tối ưu chưa đến 1% [18].

Phiên bản tạp chí bổ sung một cách tiếp cận thứ hai. Một chính sách học tăng cường giải trực tiếp bài toán của kẻ tấn công, và mạng critic của nó hỗ trợ bên phòng thủ EDO [4]. Cách lấy độc lập xác suất thất bại và xác suất bị phát hiện từ phân phối đều U(0, 0.2) trong hướng nghiên cứu này được RL-ADPath sử dụng (Section 3.4.5).

### 2.2.3. Khắc phục có quản trị viên tham gia

Ngo và cộng sự giải quyết khía cạnh thực tế của việc gỡ bỏ cấu hình sai liên tầng. Trong bài toán Adaptive Path Removal của họ, một trình hướng dẫn đề xuất một đường tấn công ở mỗi vòng, và quản trị viên IT chọn một cạnh trên đường đó để gỡ bỏ. Quá trình tiếp tục cho đến khi mục tiêu bị ngắt khỏi nguồn hoặc hết ngân sách, với mục tiêu tối thiểu hóa số lần tương tác kỳ vọng với quản trị viên [7]. Bài toán là #P-hard. Các tác giả đề xuất một thuật toán chính xác, một thuật toán xấp xỉ và các heuristic có khả năng mở rộng, và kiểm thử chúng trên đồ thị AD tổng hợp cũng như trên đồ thị tấn công AD của một tổ chức thật [7].

## 2.3. Kẻ tấn công có khả năng học

### 2.3.1. Học tăng cường trên đồ thị AD

Goel và cộng sự mở rộng thiết lập Stackelberg sang đồ thị AD *động*, trong đó các cạnh HasSession xuất hiện khi người dùng đăng nhập và biến mất khi phiên kết thúc. Trong mô hình của họ, mỗi cạnh HasSession hoạt động với xác suất 50% [6]. Kẻ tấn công được huấn luyện bằng Proximal Policy Optimization (PPO). Bên phòng thủ dùng EDO có hỗ trợ của học tăng cường, với critic của kẻ tấn công làm hàm thích nghi [6]. Công trình tiếp theo theo hướng đồng tiến hóa của họ mô hình hóa kẻ tấn công bằng một xấp xỉ quy hoạch động dùng mạng nơ-ron đồ thị, dùng EDO cho bên phòng thủ và bổ sung một phép thu gọn đồ thị khả thi theo tham số cố định. Trên đồ thị tổng hợp r500, kết quả được báo cáo nằm trong khoảng 0.1% so với tối ưu [8].

### 2.3.2. Học tăng cường trong các môi trường bảo mật khác

Terranova và cộng sự nghiên cứu học tăng cường sâu để dự đoán đường tấn công mạng và xem xét cách đặt bài toán, khả năng tổng quát hóa và cách đánh giá các tác tử như vậy [9]. Họ cũng thảo luận về action masking. Masking có thể cản trở việc học khi tính hợp lệ của một hành động phụ thuộc vào thứ tự các nút được khám phá [9]. Trong RL-ADPath, toàn bộ tập hành động của một task được biết trước khi huấn luyện, nên mask là chính xác (Section 3.4.3).

Rigaki và cộng sự giới thiệu môi trường NetSecGame và đánh giá các tác tử dựa trên mô hình ngôn ngữ lớn trong NetSecGame và CyberBattleSim. Trong NetSecGame, các phương pháp đối chứng gồm một tác tử Q-learning dạng bảng [13]. NetSecGame cho phần thưởng −1 cho mỗi bước, 100 khi đạt mục tiêu và −50 khi bên phòng thủ phát hiện tác tử [13]. RL-ADPath dùng các trọng số này (Section 3.5) và kiểm tra kết luận của mình với các trọng số khác (Section 5.10.3).

## 2.4. Nền tảng: học tăng cường và lập kế hoạch chính xác

Một Quá trình Quyết định Markov mô tả các quyết định tuần tự, trong đó mỗi hành động làm trạng thái thay đổi một cách ngẫu nhiên và mang lại một phần thưởng. Khi biết mô hình, quy hoạch động tính chính xác các giá trị và chính sách tối ưu [10]. Q-learning học giá trị hành động từ các bước chuyển được lấy mẫu mà không cần mô hình của môi trường. Thuật toán hội tụ về giá trị hành động tối ưu khi mọi cặp trạng thái–hành động được thử lặp lại và bước học giảm phù hợp [12]. Thuật toán Dijkstra tìm đường có tổng độ dài nhỏ nhất giữa hai nút cho trước của một đồ thị có độ dài các nhánh đã biết [19].

Ba công cụ này có vai trò khác nhau trong RL-ADPath. Dijkstra cho kế hoạch tĩnh ít hop nhất, theo kiểu phân tích của BloodHound. Quy hoạch động cho tối ưu chính xác của mô hình ngẫu nhiên, là mốc tham chiếu mà một chính sách được học không thể vượt qua. Q-learning cho một chính sách được học từ các episode mô phỏng, giống như cách một kẻ tấn công không biết mô hình phải học.

Một đường tĩnh có trọng số và một chính sách MDP khác nhau về bản chất. Một đường, kể cả đường có trọng số −ln p_s như trong [3], cố định chuỗi hành động từ trước. Một chính sách chọn hành động tiếp theo theo trạng thái hiện tại, trong đó có thông tin các hành động đã thành công hoặc đã thất bại. Vì vậy chính sách có thể chuyển sang đường khác sau một thất bại, hoặc dừng lại khi rủi ro còn lại quá cao. Mô hình kẻ tấn công của Goel và cộng sự có tính chất này [18], và đây chính là tính chất RL-ADPath đo lường. Section 5.6 so sánh chính sách được học với kế hoạch ít bước nhất cố định trên các task đã đăng ký.

## 2.5. So sánh với các công trình liên quan

Table 2.1 so sánh các nghiên cứu AD đã điểm lại với RL-ADPath. Bảng chỉ liệt kê những đặc điểm được nêu trong các công trình được trích dẫn.

Table 2.1: So sánh các nghiên cứu Active Directory đã điểm lại với RL-ADPath

| Công trình | Mô hình kẻ tấn công | Phương pháp chính | Đầu ra cho bên phòng thủ |
|---|---|---|---|
| Dunagan et al. [1] | Leo thang danh tính trên đồ thị tấn công | Học máy, tối ưu tổ hợp | Thay đổi cấu hình bảo mật |
| Guo et al. [5] | Đường ngắn nhất chưa bị chặn (hop), nút xuất phát ngẫu nhiên | Thuật toán tham số cố định; heuristic GCN | Các cạnh bị chặn trong một ngân sách |
| Guo et al. [3] | Đường có tỉ lệ thành công cao nhất (tỉ lệ thất bại của cạnh) | DP trên phân rã cây; thuật toán anytime dựa trên RL; kernelization và MIP | Các cạnh bị chặn (chiến lược thuần và hỗn hợp) |
| Goel et al. [18], [4] | Chính sách thích nghi có thất bại và bị phát hiện; thử lại sau thất bại | DP xấp xỉ bằng NN; chính sách RL có critic; EDO | Các phương án chặn đa dạng |
| Goel et al. [6] | Kẻ tấn công PPO trên đồ thị động (HasSession hoạt động với 50%) | EDO có hỗ trợ RL | Phương án chặn cho AD động |
| Goel et al. [8] | DP xấp xỉ bằng GNN | Đồng tiến hóa với EDO; thu gọn đồ thị FPT | Phương án chặn |
| Ngo et al. [7] | Đường tấn công được đề xuất cho quản trị viên | Các thuật toán APR chính xác, xấp xỉ và heuristic | Các cạnh bị gỡ với ít tương tác của quản trị viên |
| RL-ADPath (công trình này) | Chính sách horizon hữu hạn có thất bại, bị phát hiện và STOP | Q-learning dạng bảng; tham chiếu DP chính xác; phản chứng từng cạnh | Nút thắt đã xác minh, tập cắt và đường vòng minh chứng (không tối ưu ngân sách) |

## 2.6. Khoảng trống nghiên cứu

Các nghiên cứu đã điểm lại để ngỏ bốn câu hỏi cho RL-ADPath.

1. **Kẻ tấn công được học tiến gần tối ưu đến mức nào?** Trong các nghiên cứu phòng thủ, mô hình kẻ tấn công là công cụ để đánh giá và tối ưu phương án phòng thủ: hành vi của kẻ tấn công được giả định (đường ngắn nhất [5], đường có tỉ lệ thành công cao nhất [3]) hoặc chính sách tối ưu của nó được xấp xỉ [4], [6], [8], [18]. RL-ADPath lấy chính chính sách của kẻ tấn công làm đối tượng nghiên cứu và báo cáo, theo từng task, khoảng cách giữa một chính sách dạng bảng không cần mô hình và tối ưu chính xác của cùng mô hình.
2. **Khi nào khả năng thích nghi có ý nghĩa?** Một chính sách lập lại kế hoạch sau thất bại chỉ có ích khi task có các đường thay thế. Vì vậy RL-ADPath đo chênh lệch so với kế hoạch ít hop cố định riêng cho các profile một đường và nhiều đường.
3. **Cạnh nào cần thiết một cách chứng minh được?** Các nghiên cứu chặn cạnh trả về tập cạnh làm giảm cơ hội của kẻ tấn công [3], [5], [18]. Một thứ hạng rút ra từ chính sách được học, chẳng hạn mức độ chính sách dùng một cạnh, là một loại đầu ra khác: nó mô tả hành vi chứ không phải sự cần thiết. Trước khi hành động dựa trên thứ hạng như vậy, bên phòng thủ cần biết cạnh nào khi bị gỡ riêng lẻ làm mục tiêu không còn đến được.
4. **Nên xử lý việc phát hiện không chắc chắn thế nào?** Một số kỹ thuật có thể quan sát được [23], [24], nhưng xác suất theo từng kỹ thuật chưa được xác lập. Các đánh giá công khai về sản phẩm phát hiện thương mại đo việc sản phẩm có nhìn thấy một bước tấn công giả lập hay không, chứ không đo xác suất cho từng cạnh AD. Trong MITRE ATT&CK Evaluation năm 2022, mọi sản phẩm tham gia đều nhìn thấy bước Kerberoasting [25]. Tỉ lệ phát hiện theo bước trong đánh giá APT3 năm 2018 dao động từ 0.0 đến 0.75 tùy năng lực của bên phòng thủ [26]. Vì vậy việc phát hiện phụ thuộc vào hệ thống giám sát được triển khai. Vì vậy các kết quả phụ thuộc vào xác suất mô phỏng cần được kiểm tra độ nhạy.

## 2.7. Tóm tắt tổng quan tài liệu

Các nghiên cứu đã chuyển từ liệt kê đường ít hop nhất [2], [3] sang mô hình kẻ tấn công xác suất có thất bại và bị phát hiện [18], và từ thuật toán chính xác trên các cấu trúc đồ thị đặc biệt [3], [5] sang các phương pháp học và tiến hóa mở rộng được tới đồ thị tổng hợp lớn hơn [4], [6], [8]. Các bài toán của kẻ tấn công và bên phòng thủ là NP-hard, W[1]-hard hoặc #P-hard trong các mô hình này [3], [5], [18], nên lời giải chính xác chỉ khả thi với đồ thị nhỏ hoặc khi có tham số cấu trúc. Các đánh giá được điểm lại ở đây chủ yếu dựa trên đồ thị tổng hợp [3], [11], [18]; Ngo và cộng sự còn dùng đồ thị AD của một tổ chức thật [7]. Xác suất bị phát hiện là giả định mô hình hóa [4], [18].

## 2.8. Đóng góp của nghiên cứu

Dựa trên các khoảng trống này, nghiên cứu có bốn đóng góp.

1. **Mô hình MDP có xét đến việc bị phát hiện.** Một MDP horizon hữu hạn có action mask trên dữ liệu AD định dạng SharpHound, với mười hai loại hành động, các kết quả ngẫu nhiên thành công, thất bại và bị phát hiện, một hành động STOP tự nguyện, và phần thưởng phạt theo số bước và việc bị phát hiện [13], [18]. Nhờ đó một chính sách có thể cân nhắc giữa tiến độ tấn công và rủi ro bị phát hiện.
2. **Đánh giá chính xác thay vì xấp xỉ.** Mỗi task được giữ nhỏ nhờ một lát cắt mục tiêu bảo thủ, một horizon cố định và một cổng tài nguyên vận hành, để mọi chính sách và tối ưu đều được tính chính xác bằng quy hoạch động [10]. Chính sách được học được so với tối ưu thật của cùng mô hình (khoảng trống 1).
3. **So sánh theo cấu trúc task.** Chính sách được học được so với kế hoạch Dijkstra cố định, một chính sách tham lam một bước và tối ưu, trong một nghiên cứu đăng ký trước gồm 615 lần chạy, riêng cho các profile một đường và nhiều đường, với kiểm định ở mức task và hiệu chỉnh đa so sánh [21] (khoảng trống 2).
4. **Khắc phục đã được xác minh.** Mọi cạnh ứng viên được phân loại bằng phân tích phản chứng chính xác từng cạnh thành điểm nóng của chính sách, cạnh tác động cao và nút thắt đã xác minh, kèm tập cắt tối thiểu khi không có cạnh đơn nào đủ (khoảng trống 3). Xác suất mô phỏng được kiểm tra bằng phân tích độ nhạy p_f/p_d và độ nhạy phần thưởng (khoảng trống 4).

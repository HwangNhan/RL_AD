# CHAPTER 5 - THẢO LUẬN

## 5.1. Mức độ hoàn thành mục tiêu

Table 5.?o nêu mức độ đạt được của từng mục tiêu cụ thể ở Section 1.3.2, và Table 6.?p so sánh phiếu đăng ký với những gì báo cáo đã thực hiện.

Table 5.?o: Các mục tiêu cụ thể và mức độ hoàn thành

| Mục tiêu | Trạng thái | Bằng chứng |
|---|---|---|
| 1. Đặt bài toán MDP có action mask | Đạt | Section 3.4–3.5; bất biến Q ≤ DP (Section 4.4) |
| 2. Mô hình chuyển trạng thái và phần thưởng có tính đến việc bị phát hiện | Đạt, với các tham số mô phỏng dựa trên tài liệu | Section 3.5–3.6; kiểm tra độ nhạy với C5 (Section 4.11) |
| 3. Q-learning dạng bảng được đánh giá chính xác so với DP và các phương pháp đối chứng | Đạt cho C5 và T2, mỗi cấu hình trên 615 cấu hình định danh | Section 4.5–4.8 |
| 4. Nút thắt đã xác minh và tập cắt tối thiểu | Đạt trong phạm vi mô hình | Section 4.9–4.10 |
| 5. Phân tích tự động có nhận biết độ bao phủ | Đạt trên các bộ thu thập lab; chỉ là bằng chứng kỹ thuật | Section 3.9 và 4.12.3 |

Table 6.?p: Phiếu đăng ký và kết quả đã thực hiện

| Hạng mục trong phiếu đăng ký | Đã thực hiện | Khác biệt và lý do |
|---|---|---|
| Lab ADDS nhỏ có các cấu hình sai cố ý | Lab có kiểm soát được thu thập bằng SharpHound; Demo1–Demo3 (Section 3.3) | Dùng để minh họa, không phải dataset nghiên cứu |
| Cơ sở dữ liệu đồ thị (Neo4j) | Không dùng | JSON của SharpHound được đọc trực tiếp vào mô hình dữ kiện |
| Dữ liệu AD được chuyển thành đồ thị toán học | Bộ tiếp nhận và mô hình dữ kiện tương thích SharpHound; nghiên cứu trên đồ thị ADSynth V2 | Dữ liệu AD doanh nghiệp thật là bí mật [11]; một đồ thị tổng hợp |
| MDP: trạng thái = đặc quyền, hành động = kỹ thuật | MDP horizon hữu hạn với 12 loại hành động, STOP và H = 8 | — |
| Phần thưởng chấm điểm kỹ thuật theo độ dễ khai thác và khả năng bị phát hiện (MITRE ATT&CK) | p_s và p_d theo từng hành động trong mô hình chuyển trạng thái và phần thưởng; bảng MITRE có nguồn (Table 3.?m); giá trị rủi ro kỹ thuật (Table 5.?r) | MITRE ATT&CK không cho xác suất bằng số, nên không bịa ra xác suất nào; dùng khoảng mô phỏng của [4] kèm kiểm tra độ nhạy |
| Tác tử RL (Q-learning hoặc DQN) | Q-learning dạng bảng với đánh giá chính xác (C5, T2) | Tham chiếu DP chính xác đòi hỏi không gian task nhỏ; không dùng DQN |
| So sánh với Dijkstra | Return, P(goal), P(detected) của C5, T2, Dijkstra, Topology Greedy và DP | Báo cáo P(detected) thay cho một “điểm tàng hình” |
| Nút thắt lặp lại trên các đường giá trị cao; ma trận rủi ro | Đã đo tính lặp lại; nút thắt cạnh đã xác minh, nút thắt theo nút, tập cắt và ma trận rủi ro kỹ thuật (Section 4.9) | Chỉ tính lặp lại thôi cũng chọn cả cạnh không cần thiết, nên mọi nút thắt đều được chứng minh |
| Cải thiện tư thế bảo mật sau khắc phục; chẩn đoán huấn luyện | Giảm khoảng 80% P(goal) với các tập khắc phục top-3 (Section 4.10); bằng chứng checkpoint (Section 4.7.3) | Không lưu quỹ đạo học đầy đủ của 615 lần chạy gốc |

## 5.2. Thảo luận RQ1

RQ1 hỏi liệu một ảnh chụp AD có thể được chuyển thành một MDP horizon hữu hạn tường minh, tái lập được hay không. Trong phạm vi dự án này, câu trả lời là có. Mọi thành phần quyết định một kết quả đều được nêu rõ và cố định: các loại hành động và điều kiện kích hoạt, action mask, STOP, horizon H = 8, ba kết quả loại trừ nhau, manifest xác suất và phần thưởng. Vì không gian task nhỏ, mọi chính sách được đánh giá chính xác, nên kết quả không mang nhiễu lấy mẫu từ việc đánh giá. Việc thực thi lại cả 615 lần chạy C5 với digest Q và dòng kết quả giống hệt, cùng cổng episode 50,000 của đánh giá T2, cho thấy cách dựng là tái lập được trên nền tảng đã được kiểm thử.

Có hai điểm cần lưu ý. Thứ nhất, *tường minh* không có nghĩa là *thực tế*. Xác suất thất bại và bị phát hiện là các tham số mô phỏng dựa trên tài liệu: các nguồn được trích dẫn hỗ trợ cấu trúc kỹ thuật được mô hình hóa và mức độ quan sát được tương đối, nhưng không cung cấp xác suất theo từng kỹ thuật đã hiệu chỉnh cho một môi trường AD. Vì vậy return tuyệt đối và P(detected) là các đại lượng của mô hình, và các kiểm tra độ nhạy chỉ cho thấy những kết luận nào giữ nguyên dấu khi các tham số này thay đổi. Thứ hai, phép trừu tượng hóa là có chủ đích: một hành động cho mỗi kỹ thuật, không thử lại sau thất bại, bị phát hiện là sự kiện kết thúc và không có kết quả vừa thành công vừa gây cảnh báo. Các lựa chọn này làm cho MDP hữu hạn và giải chính xác được; chúng cũng có nghĩa là một số hành vi của kẻ tấn công không được biểu diễn (Section 5.7).

Giá trị của cách đặt bài toán không nằm ở một con số riêng lẻ nào mà ở điều nó cho phép: một chính sách được học, các phương pháp đối chứng đường ngắn nhất và tối ưu có thể được so sánh trong cùng một môi trường, và một cạnh khắc phục có thể được kiểm tra bằng cách gỡ nó khỏi chính môi trường đó.

## 5.3. Thảo luận RQ2

**Lợi thế đến từ đâu.** Các chính sách được học chỉ có lợi so với phương pháp đối chứng đường ngắn nhất chi phí đơn vị cố định ở nơi task có đường thay thế (ACL, MIXED, FULL) hoặc nơi việc dừng là đáng giá (GPO). Một phần lợi ích so với kế hoạch cố định đến từ quy tắc thực thi của phương pháp đối chứng đó, vốn dừng sau thất bại đầu tiên. Phép so sánh với Topology Greedy, phương pháp lập lại kế hoạch sau thất bại, tách được phần còn lại: với C5, lợi thế còn lại trên các profile nhiều đường không có ý nghĩa sau hiệu chỉnh Holm, còn với T2 thì có. Hai cơ chế có thể thấy được trong dữ liệu:
- **Chọn nhánh theo giá trị ước lượng.** Bảng quyết định của Demo1 cho thấy một lựa chọn giữa các nhánh dựa trên giá trị (Section 4.12.1).
- **Dừng lại.** Trên GPO, T2 và DP dừng ở nhiều episode mà kế hoạch cố định tiếp tục và bị phát hiện.

Hai cơ chế này chưa được tách bằng thực nghiệm.

**Lịch học và ngân sách.** Sự cải thiện của T2 so với C5 gộp hai thay đổi: bước học nhỏ hơn ở giai đoạn thứ hai và số episode huấn luyện gấp bốn lần. Trên các task phát triển, C5 với ngân sách lớn hơn không đạt được khoảng cách của T2, gợi ý rằng lịch học có vai trò (Section 4.6). Trên 615 cấu hình, hai tác động chưa được tách, nên sự cải thiện được quy cho cấu hình T2 nói chung. T2 cũng được phát triển sau khi có kết quả C5, đã trượt bốn cổng phát triển và sẵn sàng, và được phát hành hậu kiểm; việc đánh giá nó trên cùng các cấu hình là bổ sung và không phải holdout bên ngoài. Không có khẳng định nào rằng T2 vượt trội một cách phổ quát.

**Task một đường.** Trên KERBEROS, mô hình chính xác chỉ có một đường tối ưu, và cả hai phương pháp đối chứng đều bằng DP. Một chính sách được học chỉ có thể bằng nó. Phần thua còn lại của cả hai cấu hình là sai số ước lượng, mà cấu hình T2 giảm được nhưng không loại bỏ.

**Myopic Greedy.** Chính sách một bước là một đối chứng hữu ích. Nó gần tối ưu trên các task một đường ngắn (Demo1, và 34 trong 49 task OOS, nơi nó bằng DP) và rất kém trên các task đòi hỏi chấp nhận một chi phí ngắn hạn (Demo2; đại diện chính của Demo3). Vì vậy chênh lệch giữa Q và Myopic Greedy là thước đo mức độ một task cần suy luận *tuần tự*. Việc trượt V7 (trung vị Q − Myopic = 0) phản ánh thành phần của tập OOS hơn là một khiếm khuyết của bộ học.

**Giá trị được học so với return chính xác.** Một giá trị Q được học là một ước lượng. Các return ở Chương 4 là đánh giá chính xác của chính sách tham lam suy ra từ các ước lượng đó, và hai đại lượng không nhất thiết trùng nhau (Section 4.12.1). Việc Q không bao giờ vượt DP là điều được kỳ vọng: DP là tối ưu chính xác của cùng mô hình. Thước đo liên quan là chính sách được học thu hồi được bao nhiêu phần giá trị của DP.

**RL đóng góp gì, và không đóng góp gì.** Q-learning tạo ra một chính sách từ tương tác mô phỏng, mà không được cho biết xác suất thành công, thất bại hay bị phát hiện, mặc dù tập ứng viên của nó được tỉa bằng một bộ lọc khả năng đến được mang tính cấu trúc (Section 3.7.1). Vì các task nhỏ, chính sách được học có thể được so với tối ưu chính xác, cho thấy một bộ học loại này còn bỏ phí bao nhiêu giá trị và ổn định thế nào giữa các seed; occupancy của nó cũng mô tả những cạnh mà một kẻ tấn công thích nghi sử dụng. RL không cần thiết để tìm tối ưu trên các task này: DP tính nó chính xác và nhanh, và không có phép đo nào trong dự án cho thấy RL nhanh hơn hay mở rộng tốt hơn DP. RL có thể hữu ích khi việc lập kế hoạch chính xác không khả thi hoặc không có mô hình chuyển trạng thái; chế độ đó chưa được đánh giá (hướng phát triển F7). RL cũng không cần thiết cho các nút thắt, vốn được bộ xác minh chứng minh độc lập với mọi chính sách.

## 5.4. Thảo luận RQ3

**Tính cần thiết khác với tần suất.** Trong mỗi task đã đăng ký, có đúng một cạnh được kẻ tấn công tối ưu theo return thử trong mọi episode, nhưng nó chỉ là nút thắt đã xác minh ở 10 trên 41 task. Ngược lại, mọi nút thắt đã xác minh đều được thử với occupancy ít nhất 0.30. Vì vậy tần suất là một cách hữu ích để xếp hạng ứng viên, nhưng nó không quyết định tính cần thiết; chỉ chứng minh phản thực tế mới quyết định. Các Demo cho cùng bài học ở mức một cặp: trong Demo1, Demo2 và cặp kiểm soát bypass của Demo3, cạnh được dùng trong mọi episode là một cạnh tác động cao có đường vòng, không phải nút thắt.

**Nút thắt đơn và tập cắt đi theo cấu trúc task.** Các profile dạng chuỗi (KERBEROS, GPO và 7 task ACL) có nút thắt đơn cạnh; các profile nhiều đường (MIXED, FULL) không có và cần tập cắt. Trên 14 task không có nút thắt đơn cạnh, tập khắc phục top-3 của không phương pháp nào chặn được mục tiêu, nên ở đó việc gỡ các cạnh được dùng nhiều nhất tạo ra cảm giác sai lầm rằng đường tấn công đã bị đóng.

**Nút thắt theo task và cạnh phân biệt.** 67 nút thắt theo task là 14 cạnh phân biệt, và một cạnh ADD_MEMBER vào Domain Admins là nút thắt cho 20 tài khoản xuất phát. Với bên phòng thủ, gỡ một cạnh dùng chung như vậy đóng đường trong mô hình cho nhiều điểm xuất phát cùng lúc.

**Phân tích tự động có nhận biết độ bao phủ.** Một phân tích sâu trên một cặp trả lời một câu hỏi về cặp đó. Vì vậy chế độ Automatic tách hai loại khẳng định. Các khẳng định cấu trúc ở mức toàn dataset chỉ đến từ overview, vốn xác minh mọi cặp trong phạm vi mà không cần huấn luyện và báo cáo độ bao phủ của nó; một nút thắt chỉ được gọi là common blocker khi độ bao phủ đầy đủ và nó chặn mọi cặp cần leo thang. Kết quả phân tích sâu, với return và phép so sánh bốn phương pháp, chỉ áp dụng cho cặp của nó. Demo3 cho thấy vì sao sự phân biệt này quan trọng: một nhóm khắc phục GPO chặn 30 trong 32 cặp cần leo thang, điều mà một cặp được phân tích đơn lẻ không thể xác nhận cũng không thể bác bỏ, và cặp kiểm soát bypass không có nút thắt đơn cạnh dù cạnh được dùng nhiều nhất của nó được thử trong mọi episode.

**Cặp phân biệt, không phải số lần xuất hiện.** Khi một nhóm khắc phục có hai chứng minh hành động, việc đếm cặp theo từng chứng minh làm phạm vi ảnh hưởng biểu kiến của nhóm tăng gấp đôi (60 lần xuất hiện cho 30 cặp trên Demo3). Planner v2 xếp hạng theo số cặp bị ảnh hưởng phân biệt và chỉ giữ số lần xuất hiện để giải thích. Việc sửa này không làm thay đổi kết quả nào trên Demo3, vì planner v2 chọn đúng hai cặp và vai trò như cũ, nhưng nó loại bỏ một tiêu chí xếp hạng có thể ưu tiên một cặp vì lý do sai.

**Ý nghĩa của các con số khắc phục.** Mức giảm 80% ở Section 4.10 là mức giảm trung bình của xác suất đến mục tiêu của chính sách tối ưu theo return sau khi gỡ top-3 cạnh của một phương pháp. Nó được đo trong mô hình, cho C5 và các phương pháp tham chiếu, và không được đo lại cho T2. Đó là ước lượng tác động bên trong mô hình, không phải mức giảm rủi ro đo được trong một mạng thật.

## 5.5. So sánh với các nghiên cứu trước

Phòng thủ đồ thị tấn công AD bắt đầu từ phân tích leo thang danh tính với tối ưu tổ hợp [1] và được phổ biến bởi BloodHound [2]. Các công trình phòng thủ AD trước đây tối ưu việc chặn cạnh trước một kẻ tấn công đường ngắn nhất hoặc xác suất [3], [5], [18], kết hợp các bộ đánh giá được học với tối ưu đa dạng tiến hóa [4], [8], gỡ bỏ cấu hình sai liên tầng với phản hồi của quản trị viên [7], hoặc đồng huấn luyện một kẻ tấn công học tăng cường và một bên phòng thủ tiến hóa có hỗ trợ RL trên đồ thị AD động [6]; RL sâu cũng đã được dùng để dự đoán đường tấn công trong mạng mô phỏng [9]. RL-ADPath tiếp cận theo một góc bổ sung: nó học một chính sách kẻ tấn công trong một mô hình ngẫu nhiên, đánh giá chính xác chính sách đó so với một tham chiếu tối ưu, và xác minh từng cạnh khắc phục được đề xuất bằng một chứng minh phản thực tế.

Nó không tối ưu một ngân sách chặn, không mở rộng tới kích thước đồ thị của các nghiên cứu được trích dẫn, và kết quả của nó đến từ một họ đồ thị tổng hợp [11].

Table 2.1 tóm tắt phép so sánh. Trong đó, dự án có ba điểm khác biệt:
- **Chính sách kẻ tấn công được đo so với một tối ưu chính xác.** Phần lớn các nghiên cứu được khảo sát xấp xỉ kẻ tấn công [4], [6], [8], [18]; ở đây khoảng cách tới tối ưu được đo chính xác.
- **Các cạnh khắc phục được xác minh thay vì được tối ưu.** Mỗi ứng viên được kiểm tra bằng phân tích phản thực tế thay vì được chọn bởi một ngân sách chặn [3], [5]. Nút thắt đã xác minh có chứng minh tính không đến được, còn các trường hợp vẫn đến được có bypass witness khi có. Các kiểm tra chưa hoàn tất vẫn là inconclusive.
- **Độ bao phủ được nêu rõ.** Overview tự động xác minh mọi cặp trong phạm vi của một ảnh chụp và nêu rõ cặp nào đã có kết luận, nên một khẳng định về dataset không bao giờ được suy ra từ một điểm xuất phát duy nhất.

Các điểm này phải trả giá bằng kích thước đồ thị, nhỏ hơn nhiều so với các nghiên cứu được trích dẫn.

## 5.6. Ý nghĩa thực tiễn

Đọc trong phạm vi giới hạn của nó (một đồ thị tổng hợp, tham số mô phỏng dựa trên tài liệu), công trình gợi ý bốn điểm thực tiễn.

1. **Xác minh trước khi khắc phục.** Một cạnh xuất hiện trên nhiều đường tấn công, hoặc được một kẻ tấn công mô hình dùng thường xuyên, là một ứng viên, không phải một kết luận. Trong các Demo, cạnh được mọi phương pháp dùng trong mọi episode không phải nút thắt, còn nút thắt thật chỉ được tìm ra bằng cách gỡ từng cạnh khỏi mô hình gốc và chứng minh kết quả.
2. **Tìm tập cắt khi không có nút thắt đơn.** Trên các task có họ kỹ thuật thay thế (MIXED, FULL), không việc gỡ cạnh đơn lẻ nào chặn được mục tiêu, và cần gỡ hai cạnh cùng lúc. Một kế hoạch khắc phục chỉ gỡ “cạnh hàng đầu” sẽ tạo cảm giác sai lầm là đã đóng đường trên các task như vậy.
3. **Mô hình hóa kẻ tấn công như một tác nhân thích nghi.** Một đường ngắn nhất cố định, mô hình kẻ tấn công của nhiều nghiên cứu phòng thủ AD [5], đánh giá thấp những kẻ tấn công lập lại kế hoạch sau một bước thất bại. Trên các profile nhiều đường, kẻ tấn công C5 được học đến mục tiêu thường xuyên hơn rõ rệt so với kế hoạch cố định (ví dụ P(goal) 0.829 so với 0.686 ở MIXED, Table 38). Vì vậy một biện pháp khắc phục chỉ được đánh giá với đường ngắn nhất có thể trông hiệu quả hơn thực tế.
4. **Đọc mọi kết quả cùng phạm vi của nó.** Một kết quả cho một tài khoản xuất phát không phải là kết quả cho cả domain. Các khẳng định toàn dataset cần độ bao phủ của mọi cặp trong phạm vi, như overview tự động báo cáo.

Về mặt nghiên cứu, bài học phương pháp chính là báo cáo một chính sách được học so với một tối ưu chính xác, kèm đơn vị thống kê, lớp bằng chứng và lịch sử phát triển. Nếu không, các cải thiện nhỏ hoặc hậu kiểm, như chênh lệch giữa K1 và T2, dễ bị diễn giải quá mức.

## 5.7. Các mối đe dọa đến tính hợp lệ

Table 66: Các mối đe dọa đến tính hợp lệ

| Loại | Mối đe dọa | Biện pháp giảm thiểu trong nghiên cứu |
|---|---|---|
| Bên ngoài | Một dataset tổng hợp (ADSynth V2, 387 nút) và ba bộ thu thập lab nhỏ; không có AD doanh nghiệp [11]; 80 cạnh bổ sung có gắn nhãn định hình số đường theo profile | Nêu rõ cùng mọi kết quả; các cạnh bổ sung được gắn nhãn; holdout thật là hướng phát triển (F1) |
| Bên ngoài / cấu trúc | p_f, p_d ~ U(0, 0.2) là tham số mô phỏng dựa trên tài liệu [18]. Các đánh giá sản phẩm báo cáo khả năng quan sát một số bước (Kerberoasting được mọi sản phẩm được đánh giá thấy [25]; tỉ lệ phát hiện theo bước 0.0–0.75 tùy năng lực [26]) và sự kiện 4769 làm Kerberoasting kiểm toán được [23], với rất ít mẫu độc hại trong các nghiên cứu phát hiện [24]; không điều nào trong số này quy đổi được thành xác suất theo từng cạnh | Độ nhạy p_f/p_d hẹp/rộng; chỉ so sánh dấu |
| Cấu trúc | Trọng số phần thưởng từ một môi trường không phải AD [13]; một hành động cho mỗi kỹ thuật; không thử lại; H = 8 cố định; bộ lọc cấu trúc trong bộ học | Đặc tả tường minh; độ nhạy phần thưởng; cùng H cho mọi phương pháp |
| Bên trong | Dijkstra cố định dừng ở thất bại đầu tiên; Topology Greedy bỏ qua xác suất; các bộ lập kế hoạch có xét xác suất nằm ngoài phạm vi | Q − best baseline là phép so sánh đã đăng ký, thận trọng; báo cáo cả DP và Myopic Greedy |
| Bên trong | T2 được phát triển và phát hành hậu kiểm sau khi trượt các cổng; được đánh giá trên cùng đồ thị; ngân sách gấp bốn C5; độ nhạy và khắc phục chỉ đo với C5 | Kế hoạch cố định trước các lần chạy T2; các trường trạng thái trong hợp đồng, bản xuất và UI; ngân sách được nêu cùng mọi phép so sánh |
| Bên trong | Cơ chế dự phòng theo định danh nhỏ nhất có thể chọn STOP ở trạng thái chưa thấy (tần suất chưa được đo) | Báo cáo tỉ lệ dự phòng theo lần chạy của T2 (tới 0.433); tỉ lệ dự phòng C5 đã đăng ký: Unavailable; 6/56 và 3/42 thuộc về một tệp Demo |
| Bên trong | Chế độ Automatic chỉ huấn luyện các đại diện | Câu phạm vi cặp trên mọi kết quả; khẳng định toàn dataset chỉ từ overview |
| Thống kê | 10 task mỗi profile, một task FULL; lực kiểm định thấp; các kết quả có ý nghĩa của C5 so với Dijkstra và của T2 dựa trên các kiểm định được đặc tả sau kế hoạch V4; thống kê phát triển và OOS đến từ tập lựa chọn hoặc cùng đồ thị | Task là đơn vị; hiệu chỉnh Holm [21]; báo cáo cả kiểm định chính và kiểm định thêm sau; phát triển và OOS được ghi là mô tả (Table 3.?st) |
| Tái lập / quy mô | Chỉ Windows; một số kiểm thử của repository phụ thuộc vào các fixture đã di chuyển; Q dạng bảng và DP chính xác cần không gian nhỏ | Tách việc chấp nhận gói đã đóng băng khỏi kiểm thử hồi quy toàn bộ; cổng tài nguyên; nêu rõ giới hạn |

## 5.8. Các giới hạn

Table 69 gộp các giới hạn của nghiên cứu; mỗi giới hạn được nêu kèm tác động lên các kết luận và hướng phát triển ở Section 6.5 có thể giải quyết nó.

Table 69: Các giới hạn, tác động và hướng phát triển tương ứng

| Giới hạn | Tác động lên kết luận | Hướng phát triển |
|---|---|---|
| Một đồ thị tổng hợp; các bộ thu thập lab chỉ để minh họa | Kết quả học chỉ mang tính mô tả bên ngoài đồ thị này | F1: holdout xác nhận mới |
| Xác suất mô phỏng dựa trên tài liệu; trọng số phần thưởng từ một môi trường không phải AD | Return tuyệt đối và P(detected) là đại lượng của mô hình | F3: mô hình phát hiện đã hiệu chỉnh làm một profile độ nhạy |
| Kiểm định chính của C5 không có ý nghĩa; các kiểm định sau là hậu kiểm; 10 task mỗi profile | Ưu thế so với best baseline chưa được xác nhận | F1; các tập task lớn hơn đăng ký trước |
| T2 hậu kiểm, ngân sách gấp bốn, chưa tách lịch học và ngân sách | Nguyên nhân cải thiện của T2 chưa được tách riêng | F2a: C5 với 200,000 episode trên 615 cấu hình |
| Các phương pháp đối chứng đã đăng ký bỏ qua xác suất cạnh | Q − Dijkstra phóng đại lợi ích so với một bộ lập kế hoạch mạnh hơn | F2: các phương pháp đối chứng Dijkstra có xét xác suất |
| Dự phòng trạng thái chưa thấy theo thứ tự định danh; không có bảo đảm hội tụ | Có thể có sai lệch trên task lớn; không có khẳng định tiệm cận | F4: lịch học hội tụ; F5: suy luận có nhận biết độ bao phủ |
| Không gian task nhỏ; cổng tài nguyên của Demo | Chưa áp dụng được nguyên trạng cho đồ thị AD thật lớn | F7: xấp xỉ hàm được kiểm định so với DP |
| Tập cắt chỉ tới hai cạnh; chứng minh chỉ đúng trong mô hình | Có thể bỏ sót một số phương án phòng thủ tối thiểu | F6: tập cắt lớn hơn |
| Chỉ Windows; bộ kiểm thử repository chưa xanh hoàn toàn | Chưa biết hành vi trên nền tảng khác | F8: môi trường sạch trên Linux và fixture di động |

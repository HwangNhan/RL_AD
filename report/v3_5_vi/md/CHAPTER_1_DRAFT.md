# CHAPTER 1 - GIỚI THIỆU

## 1.1. Bối cảnh

Microsoft Active Directory (AD) là xương sống quản lý danh tính và truy cập của hạ tầng CNTT doanh nghiệp, kiểm soát việc xác thực người dùng, phân quyền và quyền quản trị trên toàn mạng doanh nghiệp [1]. Microsoft khuyến nghị một mô hình phân tầng (tier) tách các đối tượng theo đặc quyền: Tier 0 chứa các đối tượng kiểm soát toàn bộ hệ thống AD, Tier 1 chứa các máy chủ doanh nghiệp, còn người dùng, nhóm và máy tính thông thường được đặt từ Tier 2 trở đi. Thông tin xác thực của tầng cao hơn không được để lộ cho các hệ thống ở tầng thấp hơn [11].

Các môi trường AD thực tế tích lũy dần các ngoại lệ bảo mật và cấu hình sai liên tầng theo thời gian [7]. Những hoạt động vận hành thường ngày tạo ra các cạnh cấu hình sai liên tầng [6], [7]:
- Domain Admin đăng nhập vào máy trạm để xử lý sự cố;
- Group Policy Object (GPO) bị cấu hình sai;
- Access Control List (ACL) cấp quyền quá mức;
- quyền của tài khoản dịch vụ không được giám sát.

**Đường tấn công hình thành như thế nào.** Một đường tấn công AD là một chuỗi các quan hệ như trên, trong đó mỗi bước cho kẻ tấn công một đặc quyền mới để thực hiện bước tiếp theo. BloodHound mô tả các quan hệ này thành các cạnh có hướng, có kiểu, nối giữa người dùng, nhóm, máy tính, GPO và đơn vị tổ chức (OU) [2], [14]. Ví dụ:
- GenericAll hoặc WriteDacl trên một đối tượng;
- tư cách thành viên của một nhóm (MemberOf);
- quyền quản trị cục bộ trên một máy tính (AdminTo);
- phiên đăng nhập của một người dùng đặc quyền (HasSession).

Một *cuộc tấn công leo thang danh tính* (identity snowball attack) điển hình bắt đầu từ một tài khoản đặc quyền thấp, chẳng hạn tài khoản bị chiếm qua lừa đảo (phishing) [1], [3]. Kẻ tấn công tận dụng đặc quyền và thông tin xác thực mà mỗi bước để lộ ra, và tiếp tục cho đến khi kiểm soát được một thành viên của Domain Admins [4], [6].

## 1.2. Phát biểu vấn đề

Để phòng thủ trước các cuộc tấn công leo thang danh tính, đội ngũ bảo mật dùng các công cụ liệt kê như SharpHound và BloodHound để ánh xạ môi trường AD thành đồ thị tấn công có hướng [2]. BloodHound giúp tìm đường tấn công dễ dàng, nhưng việc tìm đường của nó dùng đường ngắn nhất đo bằng số bước nhảy (hop) [4], [18]. Cách nhìn này có ba hạn chế.

1. **Không thể hiện sự đánh đổi của kẻ tấn công.** Kẻ tấn công không chọn đường chỉ theo số hop. Độ dễ của kỹ thuật và rủi ro kích hoạt cảnh báo cũng quan trọng [4]. Một đường ngắn đi qua một kỹ thuật bị giám sát chặt có thể kém hấp dẫn hơn một đường dài hơn đi qua các bước ít bị giám sát.
2. **Chỉ là một ảnh chụp tĩnh.** Đồ thị AD thực thay đổi khi người dùng đăng nhập và đăng xuất, làm xuất hiện và mất đi các cạnh HasSession. Các biện pháp khắc phục rút ra từ một ảnh chụp có thể trở nên lỗi thời khi trạng thái phiên thay đổi [6].
3. **Khó ưu tiên.** Đồ thị AD doanh nghiệp có thể gồm hàng chục nghìn nút [3], và đã có báo cáo về một đồ thị thu thập từ một tổ chức thật với 125,444 nút và 1,195,432 cạnh [7]. Các danh sách phát hiện dài không cho biết cạnh nào là *cần thiết* để đến được mục tiêu. Gỡ bỏ chính những cạnh đó là biện pháp khắc phục trực tiếp nhất [7].

Các hạn chế này dẫn tới ba câu hỏi nghiên cứu ở Section 1.4. Câu thứ nhất liên quan tới mô hình: liệu một ảnh chụp có thể được chuyển thành một mô hình quyết định tường minh, tái lập được, trong đó thất bại, bị phát hiện và dừng lại đều được biểu diễn hay không. Câu thứ hai liên quan tới kẻ tấn công: một chính sách tuần tự được học so sánh thế nào với các cách nhìn theo đường ngắn nhất và với tối ưu chính xác của cùng mô hình. Câu thứ ba liên quan tới bên phòng thủ: những cạnh nào là cần thiết một cách chứng minh được, và làm thế nào một phân tích bao phủ nhiều điểm xuất phát có thể nêu rõ độ bao phủ của nó và tách các cạnh cần thiết khỏi các cạnh được dùng thường xuyên hoặc có đường vòng.

## 1.3. Mục tiêu nghiên cứu

### 1.3.1. Mục tiêu tổng quát

Mục tiêu tổng quát là xây dựng và đánh giá một khung Học tăng cường (Reinforcement Learning, RL) mô hình hóa một kẻ tấn công tuần tự, có tính đến khả năng bị phát hiện, trong một mô hình ngẫu nhiên của Active Directory. Khung này phục vụ hai mục đích:
- dự đoán đường tấn công mà một kẻ tấn công như vậy sẽ đi *trong mô hình đó*;
- xác định các nút thắt bảo mật (security choke point) được xác minh bằng phân tích chính xác, thay vì suy ra từ tần suất một cạnh được dùng.

### 1.3.2. Mục tiêu cụ thể

1. Đặt bài toán khám phá đường tấn công AD thành một bài toán quyết định tuần tự trong khung Quá trình Quyết định Markov (MDP) [10]:
   - trạng thái tương ứng với các đặc quyền đã tích lũy;
   - hành động tương ứng với các kỹ thuật khai thác được mô hình hóa, ánh xạ sang MITRE ATT&CK [16];
   - một mặt nạ hành động (action mask) chỉ cho phép các hành động có điều kiện tiên quyết được thỏa với các principal đã kiểm soát.
2. Xây dựng mô hình chuyển trạng thái và phần thưởng có tính đến việc bị phát hiện:
   - mọi hành động có thể thành công, thất bại hoặc bị phát hiện;
   - có chi phí bước, phần thưởng mục tiêu và phạt bị phát hiện, theo thiết kế NetSecGame [13];
   - xác suất thất bại và bị phát hiện là các tham số mô phỏng dựa trên tài liệu, được lấy theo mô hình kẻ tấn công của Goel và cộng sự [18]; chúng không phải tỉ lệ đo được.
3. Huấn luyện các kẻ tấn công Q-learning dạng bảng trong mô hình này và đánh giá chính xác so với:
   - tối ưu quy hoạch động (dynamic programming, DP);
   - phương pháp đối chứng đường ngắn nhất chi phí đơn vị cố định;
   - một bộ lập kế hoạch đường ngắn nhất lập lại kế hoạch sau mỗi lần thất bại;
   - một chính sách tham lam một bước.
4. Xác định nút thắt bảo mật bằng phân tích phản thực tế (counterfactual) đơn cạnh chính xác về khả năng đến được, kèm chứng minh trên toàn mô hình; tách chúng khỏi các cạnh được dùng thường xuyên (hotspot) và các cạnh tác động cao nhưng có đường vòng; và báo cáo các tập cắt tối thiểu khi không tồn tại nút thắt đơn cạnh.
5. Cung cấp một phân tích tự động có nhận biết độ bao phủ: xác minh cấu trúc mọi cặp (điểm vào, Domain Admins) trong phạm vi của một ảnh chụp, nêu rõ độ bao phủ, và chọn các cặp đại diện cho phân tích sâu từng cặp chỉ dựa trên bằng chứng cấu trúc.

## 1.4. Câu hỏi nghiên cứu

Nghiên cứu đặt ra ba câu hỏi nghiên cứu. Table 1.?q liên kết mỗi câu hỏi với thước đo vận hành và bằng chứng trả lời nó. Phát biểu gốc bằng tiếng Anh được giữ nguyên trong ngoặc.

- **RQ1.** Liệu một ảnh chụp Active Directory có thể được chuyển thành một Quá trình Quyết định Markov horizon hữu hạn, tường minh và tái lập được, phục vụ phân tích đường tấn công hay không? (*Can an Active Directory snapshot be transformed into an explicit, reproducible finite-horizon Markov Decision Process for attack-path analysis?*)
- **RQ2.** Q-learning dạng bảng so sánh thế nào với các phương pháp đối chứng đường ngắn nhất và tối ưu quy hoạch động chính xác, dưới cùng mô hình, phần thưởng và horizon? (*How does tabular Q-learning compare with shortest-path baselines and the exact dynamic-programming optimum under the same model, reward and horizon?*)
- **RQ3.** Những cạnh hành động nào trong mô hình là nút thắt bảo mật đã được xác minh, và làm thế nào một phân tích tự động có nhận biết độ bao phủ có thể phân biệt chúng với hotspot của chính sách và các cạnh tác động cao có đường vòng? (*Which modeled action edges are verified security choke points, and how can a coverage-aware automatic analysis distinguish them from policy hotspots and bypassable high-impact edges?*)

Table 1.?q: Câu hỏi nghiên cứu và thước đo vận hành

| RQ | Thước đo vận hành | Bằng chứng |
|---|---|---|
| RQ1 | Các thành phần MDP trong mã nguồn (trạng thái, action mask, STOP, H = 8, mô hình chuyển trạng thái, phần thưởng C5 Frozen); digest của dataset, manifest và mô hình; bộ đánh giá chính xác; bất biến Q ≤ DP; chạy lại cho kết quả trùng từng byte | Chương 3 (Section 3.3–3.6 và 3.12); kiểm định và tái lập (Section 4.3–4.4) |
| RQ2 | Expected return, P(goal) và P(detected) của C5 và T2 so với Dijkstra, Topology Greedy và DP; DP − Q; độ lệch chuẩn giữa các seed; kiểm định mức task có hiệu chỉnh Holm | Nghiên cứu C5 gốc (Section 4.5 và 4.8.1–4.8.2); đánh giá ghép cặp T2 (Section 4.6 và 4.8.3); chẩn đoán (Section 4.7); độ nhạy (Section 4.11) |
| RQ3 | Khả năng đến được phản thực tế đơn cạnh trong H = 8 kèm chứng minh trên toàn mô hình; ΔV và ΔP(goal); tập cắt tối thiểu hai cạnh; occupancy của từng chính sách; độ bao phủ của overview và số cặp bị ảnh hưởng phân biệt | Xác minh trên 41 task đã đăng ký (Section 4.9–4.10); phân tích tự động và phân tích sâu trên các bộ thu thập lab (Section 4.12) |

**Các câu hỏi được trả lời bên trong mô hình.** "Dự đoán một đường tấn công" nghĩa là tính đường đi hoặc chính sách mà một kẻ tấn công được mô hình hóa sẽ đi theo, dưới MDP, xác suất và phần thưởng đã nêu. Dự án không có quan sát về kẻ tấn công thật, nên không đưa ra khẳng định nào về cách kẻ tấn công thật hành xử trong mạng sản xuất.

## 1.5. Ý nghĩa và đóng góp

Nghiên cứu kết nối phân tích AD dựa trên đồ thị với ra quyết định tuần tự. Thay vì một đường cố định theo số hop, nó mô hình hóa một kẻ tấn công có thể thử nhánh khác sau một bước thất bại và có thể dừng khi rủi ro bị phát hiện còn lại quá cao. Sau đó nó đo chính xác một chính sách được học tiến gần tới tối ưu của cùng mô hình đến mức nào [10], [12]. Điều này cho một câu trả lời định lượng cho câu hỏi mà một đường ngắn nhất duy nhất không trả lời được: trong một task cụ thể, một kẻ tấn công thích nghi được lợi bao nhiêu từ các đường thay thế.

Khung này cũng tách các cạnh được dùng thường xuyên khỏi các cạnh cần thiết một cách chứng minh được để đến Domain Admins. Nhờ đó quản trị viên có thể tập trung khắc phục vào các nút thắt đã xác minh và các tập cắt tối thiểu, mỗi cái kèm ước lượng chính xác về tác động trong mô hình, thay vì chỉ dựa vào xếp hạng theo tần suất cạnh [3], [5].

Nghiên cứu có bốn đóng góp. Không đóng góp nào tự nhận là ứng dụng đầu tiên của RL cho AD; các nghiên cứu đã khảo sát đều đã áp dụng RL cho đồ thị tấn công AD [3], [4], [6].
1. **Mô hình MDP có tính đến việc bị phát hiện.** Một MDP horizon hữu hạn, có action mask, trên dữ liệu AD định dạng SharpHound với mười hai loại hành động, các kết quả ngẫu nhiên thành công, thất bại và bị phát hiện, một hành động STOP tự nguyện và phần thưởng phạt theo bước và theo việc bị phát hiện [13], [18] (RQ1).
2. **Đánh giá chính xác thay vì xấp xỉ.** Không gian của mỗi task được giữ nhỏ nhờ một lát cắt mục tiêu bảo thủ (goal slice), horizon cố định và một cổng tài nguyên, nên mọi chính sách và tối ưu đều được tính chính xác bằng quy hoạch động [10] (RQ2).
3. **So sánh phụ thuộc cấu trúc.** Hai cấu hình Q-learning được so với một phương pháp đối chứng đường ngắn nhất cố định và một phương pháp lập lại kế hoạch, một chính sách một bước và tối ưu, trên cùng 615 cấu hình task, với kiểm định mức task và hiệu chỉnh so sánh bội [21] (RQ2).
4. **Khắc phục đã xác minh, có nêu độ bao phủ.** Mọi cạnh ứng viên được phân loại bằng phân tích phản thực tế chính xác thành hotspot, cạnh tác động cao và nút thắt đã xác minh, kèm tập cắt tối thiểu khi không có cạnh đơn nào đủ; một overview tự động áp dụng xác minh cấu trúc cho mọi cặp trong phạm vi của một ảnh chụp và nêu rõ độ bao phủ (RQ3).

## 1.6. Phạm vi và giới hạn

### 1.6.1. Phạm vi nghiên cứu

- **Mô hình hóa đồ thị AD.** Mô hình được dựng từ các bộ thu thập JSON định dạng SharpHound: người dùng, nhóm, máy tính, ACL, phiên, GPO và các liên kết của chúng [2], [14], [15]. Mô hình bao gồm lạm dụng ACL, AdminTo, HasSession, Kerberoasting và lạm dụng GPO. MemberOf được coi là quan hệ hỗ trợ, không phải hành động.
- **Dữ liệu.** Dataset nghiên cứu là một đồ thị tổng hợp được sinh bằng ADSynth [11] (ADSynth V2). Ba bộ thu thập SharpHound nhỏ từ lab có kiểm soát của nhóm (Demo1, Demo2 và Demo3) minh họa ứng dụng và phân tích tự động của nó. Đây là dữ liệu lab, không phải dữ liệu doanh nghiệp.
- **Phương pháp.** Q-learning dạng bảng với hai cấu hình (C5 và T2 Staged) trong một MDP horizon hữu hạn có action mask, so sánh với các phương pháp sau:
  - quy hoạch động chính xác;
  - phương pháp đối chứng đường ngắn nhất chi phí đơn vị cố định;
  - Topology Greedy;
  - Myopic Greedy.
- **Xác minh.** Các cạnh khắc phục ứng viên được xác minh bằng chứng minh phản thực tế chính xác, độc lập với chính sách được học [10], [12]. Ở chế độ Automatic, mọi cặp trong phạm vi của một ảnh chụp tải lên đều được xác minh cấu trúc trước khi huấn luyện.
- **An toàn.** Toàn bộ huấn luyện và đánh giá chạy ngoại tuyến trên một mô hình toán học của dữ liệu đã thu thập. Không có thao tác nào tác động lên domain controller đang chạy hay máy sản xuất.

### 1.6.2. Giới hạn nghiên cứu

- **Kỹ thuật được đơn giản hóa.** Mỗi kỹ thuật được trừu tượng hóa thành một hành động ngẫu nhiên với ba kết quả.
- **Xác suất mô phỏng.** Xác suất thất bại và bị phát hiện là các tham số mô phỏng dựa trên tài liệu, lấy theo thiết lập của [18]. Chúng không phải tỉ lệ đo được.
- **Một đồ thị.** Kết quả nghiên cứu đến từ một đồ thị tổng hợp, không có tập holdout bên ngoài mới.
- **Task nhỏ.** Học dạng bảng và DP chính xác giới hạn phân tích ở các không gian task nhỏ.
- **Ảnh chụp tĩnh.** Mô hình phân tích một ảnh chụp và không biểu diễn sự thay đổi phiên theo thời gian [6].

Section 5.7 thảo luận các mối đe dọa đến tính hợp lệ phát sinh từ đó.

## 1.7. Cấu trúc báo cáo

Table 1.?s tóm tắt các chương còn lại.

Table 1.?s: Cấu trúc báo cáo và nội dung các chương

| Chương | Nội dung |
|---|---|
| 2. Tổng quan tài liệu | Đồ thị tấn công AD và BloodHound; tìm đường tấn công và các phương pháp đối chứng; RL cho phân tích đường tấn công; nút thắt, chặn cạnh và khắc phục; tổng hợp và khoảng trống nghiên cứu |
| 3. Phương pháp nghiên cứu | Thiết kế nghiên cứu và các lớp bằng chứng; kiến trúc hệ thống; thu thập dữ liệu và dựng dataset; mô hình hóa hành động AD; MDP và phần thưởng; Q-learning dạng bảng với C5 và T2; các phương pháp đối chứng và tham chiếu chính xác; khảo sát task và phân tích tự động; xác minh nút thắt; quy trình thực nghiệm và thống kê; cài đặt và tái lập; giới hạn của phương pháp |
| 4. Thực nghiệm và kết quả | Môi trường; thống kê dataset và task; kiểm định và tái lập; nghiên cứu C5 gốc; đánh giá ghép cặp T2; chẩn đoán huấn luyện; kết quả thống kê, nút thắt, khắc phục và độ nhạy; Demo kỹ thuật, gồm phân tích tự động trên Demo3; tổng kết theo câu hỏi nghiên cứu |
| 5. Thảo luận | Mức độ hoàn thành mục tiêu; thảo luận RQ1, RQ2 và RQ3; so sánh với các nghiên cứu trước; ý nghĩa thực tiễn; mối đe dọa đến tính hợp lệ; các giới hạn và hướng phát triển tương ứng |
| 6. Kết luận và hướng phát triển | Trả lời RQ1–RQ3; đóng góp chính; hướng phát triển ưu tiên; kết luận cuối |
| Tài liệu tham khảo và Phụ lục | Tài liệu học thuật; đóng băng mã nguồn, hợp đồng (contract), tái lập và tổng quan kiến trúc kỹ thuật (Appendix A); lịch sử phát triển chính sách (Appendix B); kết quả thống kê chi tiết (Appendix C); chi tiết nút thắt và khắc phục (Appendix D); nguồn gốc Demo3 (Appendix E) |

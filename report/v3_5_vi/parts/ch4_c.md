
## 4.9. Kết quả nút thắt

### 4.9.1. Xác minh trên 41 task đã đăng ký

Hợp đồng xác minh được áp dụng cho cả 41 task đã đăng ký mà không cần huấn luyện, dùng các tập khắc phục Q đã đăng ký của các seed 101–105.

Table 62: Kết quả nút thắt đã xác minh trên 41 task đã đăng ký

| Profile | Task | Ứng viên | Số task có nút thắt đơn cạnh | Nút thắt đã xác minh | Tập cắt tối thiểu (kích thước 2) |
|---|---|---|---|---|---|
| ACL | 10 | 100 | 7 | 7 | 7 |
| KERBEROS | 10 | 40 | 10 | 30 | 0 |
| GPO | 10 | 38 | 10 | 30 | 0 |
| MIXED | 10 | 101 | 0 | 0 | 10 |
| FULL | 1 | 11 | 0 | 0 | 1 |
| Tổng | 41 | 290 | 27 | 67 | 18 |

Cả 290 cạnh đủ điều kiện đều được kiểm tra, 0 bị loại và 0 inconclusive; cả 67 nút thắt và 18 tập cắt đều có chứng minh điểm bất động trên toàn mô hình, không cái nào chỉ dựa vào tìm kiếm bị chặn hay chỉ dựa vào lát cắt, và các tập khắc phục có 243 chứng minh điểm bất động về tính không đến được và 126 đường vòng đã phát lại. Mẫu hình đi theo cấu trúc task: task KERBEROS và GPO về cơ bản là các chuỗi với khoảng ba nút thắt mỗi task, còn task MIXED và FULL không có cạnh đơn nào là cần thiết và cần một tập cắt. 67 nút thắt theo task là **14 cạnh phân biệt** (10 KERBEROAST, 2 ADD_MEMBER, 1 GRANT_RIGHT, 1 SESSION_CREDENTIAL_ACCESS); một cạnh ADD_MEMBER vào Domain Admins là nút thắt ở 20 task, và 18 tập cắt là 18 cặp cạnh phân biệt gồm 26 cạnh phân biệt (Appendix D).

### 4.9.2. Hotspot so với nút thắt

Phiếu đăng ký định nghĩa nút thắt là các cạnh *lặp lại* trên các đường có giá trị cao. Đo bằng occupancy chính xác của kẻ tấn công tối ưu theo DP, mỗi task có đúng một cạnh được thử trong mọi episode, nhưng nó chỉ là nút thắt đã xác minh ở 10 trên 41 task; ở 14 task không có nút thắt, cạnh được dùng nhiều nhất luôn là một cạnh tác động cao có đường vòng. Ngược lại, mỗi cạnh trong 67 nút thắt đã xác minh đều được thử với occupancy ít nhất 0.30. Vì vậy tính lặp lại tìm được các cạnh cần thiết trong số các cạnh được dùng nhưng cũng chọn cả các cạnh không cần thiết; occupancy hữu ích để *xếp hạng* ứng viên, và chỉ chứng minh phản thực tế mới xác lập một nút thắt. Các Demo cho phản ví dụ cụ thể (Section 4.12). Figure 4.?hc thể hiện sự phân biệt này trên một ví dụ khái niệm không có giá trị đo: một cạnh có occupancy cao nhưng có đường vòng, và một cạnh nằm trên mọi đường mà riêng việc gỡ nó đã làm đích không còn đến được.

![Figure 4.?hc: Policy hotspot so với nút thắt đã xác minh (ví dụ khái niệm; không có giá trị đo)](fig:qa_fig09_hotspot_vs_choke)

### 4.9.3. Nút thắt theo nút và ma trận rủi ro kỹ thuật

Phân tích bổ sung, mang tính mô tả này (phương pháp cố định trước khi tính) chỉ dùng mô hình và bộ xác minh đã đăng ký; cả 67 nút thắt đều được chứng minh lại trước khi dùng. Trong 129 nút là đích của hành động, 47 là nút thắt theo nút đã xác minh (27 người dùng, 10 máy tính, 10 GPO), tất cả nằm trong 27 task vốn đã có nút thắt đơn cạnh; ở 14 task nhiều đường, không một cạnh hay một nút đơn lẻ nào tách được kẻ tấn công khỏi mục tiêu. Table 5.?r gom các hành động theo loại: khả năng xảy ra là số lần thử kỳ vọng của kẻ tấn công tối ưu theo DP, và tác động là mức giảm trung bình của P(goal) khi mọi hành động thuộc loại đó bị chặn. p_s và p_d trung bình tương tự nhau giữa các loại vì chúng đến từ cùng một khoảng phân phối đều, nên chênh lệch đến từ cấu trúc task, không phải từ xác suất.

Table 5.?r: Ma trận rủi ro kỹ thuật trên 41 task đã đăng ký (manifest 20261104 cho số lần thử và tác động; p_s và p_d lấy trung bình trên 3 manifest)

| Loại hành động | Task | p_s TB | p_d TB | Số lần thử của DP | ΔP(goal) nếu bị chặn | Số task không đến được nếu bị chặn | Nút thắt đã xác minh |
|---|---|---|---|---|---|---|---|
| ADD_MEMBER | 41 | 0.821 | 0.100 | 0.737 | 0.559* | 27 | 27 |
| CONTROL_OBJECT | 21 | 0.826 | 0.089 | 1.030 | 0.449 | 7 | 0 |
| KERBEROAST | 21 | 0.789 | 0.109 | 0.514 | 0.312 | 10 | 10 |
| GRANT_RIGHT | 36 | 0.819 | 0.112 | 0.334 | 0.268 | 20 | 20 |
| CONTROL_GPO | 21 | 0.810 | 0.090 | 0.479 | 0.135 | 10 | 0 |
| GPO_APPLY_HOST | 21 | 0.735 | 0.101 | 0.312 | 0.135 | 10 | 0 |
| MODIFY_GPO | 21 | 0.777 | 0.064 | 0.399 | 0.135 | 10 | 0 |
| SESSION_CREDENTIAL_ACCESS | 24 | 0.782 | 0.108 | 0.200 | 0.121 | 10 | 10 |
| ADMIN_ACCESS | 3 | 0.798 | 0.090 | 0.041 | 0.026 | 0 | 0 |
| TAKE_OWNERSHIP | 3 | 0.764 | 0.111 | 0.000 | 0.000 | 0 | 0 |

Việc chặn mọi hành động ADD_MEMBER là inconclusive ở 14 task (đánh dấu *); trung bình được tính trên các task còn lại. Thay đổi tư cách thành viên nhóm và kiểm soát tài khoản có khả năng xảy ra và tác động cao nhất; truy cập thông tin xác thực qua phiên có tác động trung bình thấp hơn nhưng chứa nút thắt ở 10 task. Ma trận xếp hạng *loại* cấu hình sai nào nên kiểm toán trước; các nút thắt và tập cắt đã xác minh cho biết *trường hợp cụ thể* nào cần gỡ. Figure 5.?r vẽ khả năng xảy ra theo tác động.

![Figure 5.?r: Ma trận rủi ro kỹ thuật trên 41 task đã đăng ký: số lần thử kỳ vọng của kẻ tấn công tối ưu theo DP so với mức giảm P(goal) khi kỹ thuật bị chặn](fig:fig5_8_technique_risk)

## 4.10. Kết quả trước–sau khắc phục

Các kết quả khắc phục thuộc nghiên cứu C5 gốc (năm seed C5 và các phương pháp tham chiếu; không đo lại cho T2). Trên 41 task, tập khắc phục top-3 của mọi phương pháp hiệu quả ở đúng 27 task có nút thắt đơn cạnh, và không hiệu quả ở 14 task còn lại; không tập nào là tối thiểu, vì mỗi tập đều chứa các cạnh thừa ngoài nút thắt.

Table 64: Tác động trung bình của việc gỡ top-3 cạnh của mỗi phương pháp, nghiên cứu C5 gốc (615 lần chạy); ΔP(goal) là thay đổi của xác suất đến mục tiêu của chính sách tối ưu theo return

| Phương pháp | ΔV TB | ΔP(goal) TB | ΔP(detected) TB | Mục tiêu vẫn đến được | Độ bao phủ cạnh thay thế TB |
|---|---|---|---|---|---|
| Q (C5) | 42.107 | 0.4809 | −0.0940 | 34.0% | 0.795 |
| DP | 42.752 | 0.4854 | −0.0914 | 34.1% | 0.834 |
| Dijkstra | 34.767 | 0.4084 | −0.0950 | 34.1% | 0.736 |
| Topology Greedy | 40.796 | 0.4658 | −0.0915 | 34.1% | 0.807 |

Gỡ top-3 cạnh của chính sách C5 làm xác suất đến mục tiêu của chính sách tối ưu theo return giảm từ 0.6042 đi trung bình 0.4809 (khoảng 80%), gần với việc gỡ các cạnh của DP và nhiều hơn việc gỡ các cạnh của Dijkstra. Phép so sánh đo những cạnh mà mỗi chính sách dùng; nó không xác nhận chúng là nút thắt.

## 4.11. Phân tích độ nhạy

Hai kiểm tra bổ sung chạy lại 15 cấu hình của bản tái lập quá trình học chỉ với C5 (T2 không được chạy dưới các chế độ này) và so sánh dấu: khoảng p_f/p_d (hẹp [0, 0.1], rộng [0, 0.3]) và trọng số phần thưởng (bị phát hiện −25 hoặc −100, hoặc bước −5). Cột cơ sở là kết quả đã đăng ký của 15 cấu hình này, không phải trung bình profile của Table 37.

Table 61: C5 − Dijkstra / DP − C5 theo chế độ cho 15 cấu hình độ nhạy; trung bình trên 3 manifest

| Profile | Cơ sở | p_f/p_d hẹp | p_f/p_d rộng | Bị phát hiện −25 | Bị phát hiện −100 | Bước −5 |
|---|---|---|---|---|---|---|
| ACL | 6.689 / 0.292 | 2.552 / 1.743 | 7.646 / 0.617 | 5.887 / 1.128 | 6.910 / 0.000 | 6.267 / 0.000 |
| KERBEROS | 0.000 / 0.000 | 0.000 / 0.000 | 1.548 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| GPO | −1.784 / 2.478 | −1.272 / 1.272 | 12.299 / 0.000 | −1.936 / 1.936 | 13.353 / 0.000 | 10.583 / 0.000 |
| MIXED | 4.878 / 1.142 | 3.351 / 1.524 | 3.503 / 0.874 | 5.732 / 1.200 | 2.392 / 1.881 | 3.342 / 1.578 |
| FULL | 16.835 / 0.676 | 8.998 / 1.400 | 19.546 / 2.044 | 15.829 / 1.313 | 15.790 / 2.520 | 15.889 / 0.886 |

Lợi thế của C5 so với kế hoạch cố định trên ACL, MIXED và FULL giữ nguyên dấu ở mọi chế độ; KERBEROS vẫn bằng không trừ chế độ rộng. Dấu của GPO đổi ở chế độ rộng và dưới các mức phạt mạnh hơn, nơi mọi phương pháp trừ STOP đều có giá trị âm: DP và Q dừng trong khi kế hoạch cố định tiếp tục và thua. Vì vậy phép so sánh trên GPO bị chi phối bởi việc tấn công có đáng làm hay không, điều phụ thuộc vào các trọng số mô phỏng [13].

## 4.12. Demo kỹ thuật và kiểm định hệ thống

Các job Demo dùng T2 với 200,000 episode, seed Q 1 và manifest 20261104. Chúng minh họa ứng dụng trên ba bộ thu thập lab và không phải bằng chứng ở mức quần thể; mỗi kết quả phân tích sâu áp dụng cho một cặp điểm vào → đích.

### 4.12.1. Demo1 và Demo2

Table 4.?dm tóm tắt hai phân tích sâu của các kiểm thử phát hành (Demo1: RLD1.ENTRY, được selector v2 chọn lúc phát hành và cũng được planner v2 chọn làm đại diện chính; Demo2: RLD2.ENTRY, được selector v2 chọn trước khi có planner).

Table 4.?dm: Demo1 và Demo2, các chỉ số chính xác của bốn phương pháp trong các job T2 (return / P(goal) / P(detected))

| Phương pháp | Demo1 (d* = 3, 5 hành động) | Demo2 (d* = 3, 7 hành động) |
|---|---|---|
| Q-learning (T2) | 56.4938 / 0.7160 / 0.2430 | 27.2155 / 0.4802 / 0.3579 |
| Dijkstra | 50.3272 / 0.6169 / 0.1795 | 24.3299 / 0.4237 / 0.3114 |
| Myopic Greedy | 56.4031 / 0.7160 / 0.2446 | 10.4185 / 0.3960 / 0.4807 |
| DP | 56.4938 / 0.7160 / 0.2430 | 27.3943 / 0.4855 / 0.3638 |
| Xác minh | 5/5 cạnh, 0 inconclusive: 2 nút thắt, 3 tác động cao, 2 tập cắt tối thiểu | 7/7 cạnh, 0 inconclusive: 2 nút thắt, 5 tác động cao, 1 tập cắt tối thiểu |

Figure 4.?dd so sánh expected return của bốn phương pháp trên hai Demo, và Table 51 liệt kê kết quả xác minh mọi cạnh ứng viên của Demo1.

![Figure 4.?dd: Expected return của bốn phương pháp trên Demo1 và Demo2 (các job T2)](fig:fig5_5_demo_methods)

Table 51: Demo1, xác minh cả 5 cạnh ứng viên

| Cạnh (nguồn → đích) | Quan hệ | Lớp | ΔP(goal) | ΔV | Còn đến được sau khi gỡ | Occupancy Q / Dijkstra |
|---|---|---|---|---|---|---|
| RLAD-WIN02 → RLD1.DA | HasSession | nút thắt đã xác minh | 0.7160 | 56.4938 | không (điểm bất động) | 0.764 / 0.658 |
| GG_RLD1_W02_ADM → RLAD-WIN02 | AdminTo | nút thắt đã xác minh | 0.7160 | 56.4938 | không (điểm bất động) | 0.851 / 0.733 |
| RLD1.ENTRY → RLD1.SVC | GenericAll | tác động cao | 0.2127 | 25.1523 | có, d* 3 → 4 | 1.000 / 1.000 |
| GG_RLD1_W01_ADM → RLAD-WIN01 | AdminTo | tác động cao | 0.0990 | 6.1666 | có | 0.197 / 0.000 |
| RLAD-WIN01 → RLD1.OPS | HasSession | tác động cao | 0.0990 | 6.1666 | có | 0.142 / 0.000 |

Trên Demo1, T2 bằng DP và hơn Dijkstra 6.17 nhờ tiếp tục qua nhánh thay thế sau khi hành động đầu tiên thất bại (xác suất đến 0.197) thay vì dừng; Myopic Greedy chỉ thấp hơn DP 0.091 trên task nhỏ này. Demo2 là task mà sự bất ổn của C5 đã được phát hiện: với cùng task, H, manifest và seed, C5 đạt 13.8781 và T2 đạt 27.2155 (DP − Q 13.52 so với 0.18), và Myopic Greedy cho kết quả kém (10.42) vì đi theo phần thưởng tức thời tốt nhất vào các chuỗi dài hơn, rủi ro hơn. Trên cả hai Demo, các nút thắt đã xác minh là cạnh AdminTo vào RLAD-WIN02 và cạnh HasSession tới Domain Admin, được chứng minh bằng điểm bất động, trong khi cạnh mà mọi phương pháp dùng trong mọi episode (occupancy 1.0) là một cạnh tác động cao có đường vòng, không phải nút thắt (Figure 4.?cf).

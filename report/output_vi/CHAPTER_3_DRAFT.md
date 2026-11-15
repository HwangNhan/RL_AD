# CHAPTER 3 - PHƯƠNG PHÁP NGHIÊN CỨU VÀ CÁCH TIẾP CẬN ĐỀ XUẤT

## 3.1. Giới thiệu

Chương này đặc tả phương pháp mà RL-ADPath cài đặt, gồm bốn chủ đề:
- cách một bản chụp Active Directory (AD) được chuyển thành một Quá trình Quyết định Markov (MDP) horizon hữu hạn;
- cách một chính sách tấn công Q-learning dạng bảng được huấn luyện trên MDP đó và so sánh với ba phương pháp tham chiếu;
- cách các nút thắt bảo mật ứng viên được đề xuất rồi được xác minh bằng phân tích phản chứng chính xác;
- cách các thí nghiệm được bảo đảm tái lập.

Mọi thành phần thiết kế được mô tả theo bản cài đặt hiện tại và theo bằng chứng thực nghiệm đã khóa của dự án; Appendix A liệt kê hồ sơ tái lập. Trừ khi có ghi chú khác, các hình và bảng trong báo cáo này do nhóm tác giả tạo ra. Chapter 4 trình bày chi tiết cài đặt và Chapter 5 trình bày các kết quả đo được.

Thiết kế nghiên cứu có ba tầng, được giữ tách biệt trong toàn bộ báo cáo:

1. **Nghiên cứu khoa học (C5/615).** Một thí nghiệm đăng ký trước gồm 615 lần huấn luyện trên tập dữ liệu tổng hợp ADSynth [11], với cấu hình Q-learning C5 đã đóng băng. Kết quả của nó là các phát hiện khoa học của dự án, và thí nghiệm không được huấn luyện lại hay chỉnh sửa sau khi đăng ký.
2. **Phát triển chính sách (K1, K4, T2).** Các vòng phát triển đăng ký trước nhằm tìm một lịch bước học có phương sai thấp hơn. Mục đích của chúng là kỹ thuật: tìm một chính sách hoạt động ổn định hơn trong ứng dụng Demo. Không vòng nào có holdout xác nhận mới.
3. **Demo kỹ thuật (T2 Staged).** Ứng dụng tương tác phân tích một file ZIP SharpHound được tải lên. Các job Demo mới huấn luyện chính sách T2 Staged. Kết quả Demo minh họa phương pháp trên các tập dữ liệu đã biết và không phải là xác nhận khoa học.

Figure 1 trình bày quy trình từ đầu đến cuối. Một bản chụp được tải lên sẽ được kiểm tra và chuyển thành các dữ kiện AD. Một task (tài khoản xuất phát, nhóm đích Domain Admins) được chọn tự động hoặc thủ công, sau đó môi trường được dựng với horizon H = 8. Bốn phương pháp được đánh giá chính xác trong cùng môi trường. Các cạnh được mỗi chính sách dùng nhiều nhất được báo cáo là ứng viên khắc phục, và mọi cạnh hành động được mô hình hóa đều được kiểm tra riêng bằng phép gỡ bỏ phản chứng chính xác.

![Figure 1: Quy trình phương pháp đầy đủ của RL-ADPath (nghiên cứu khoa học, phát triển và Demo dùng chung môi trường, phần thưởng và bộ đánh giá)](fig:fig3_1_pipeline)

**Phạm vi so với các nghiên cứu đã tổng quan.** Chapter 2 đã tổng quan một họ kỹ thuật rộng, gồm học tăng cường với Proximal Policy Optimization, quy hoạch động xấp xỉ bằng mạng nơ-ron và GNN, Tối ưu Đa dạng Tiến hóa và kernelization theo đường không phân nhánh [3]–[8]. Hệ thống được cài đặt hẹp hơn và phải được mô tả đúng như vậy:
- bộ học là **Q-learning dạng bảng** [10], [12];
- tối ưu tham chiếu là **quy hoạch động horizon hữu hạn chính xác**, không phải xấp xỉ bằng mạng nơ-ron;
- các ứng viên khắc phục được **xác minh bằng phản chứng chính xác từng cạnh**, không được tối ưu bằng tìm kiếm tiến hóa;
- không cài đặt kernelization NSP; sự tăng của không gian trạng thái được kiểm soát bằng một lát cắt mục tiêu bảo thủ, một horizon cố định và một cổng tài nguyên vận hành (Section 3.9);
- phần thưởng có ba thành phần (chi phí bước, thưởng mục tiêu, phạt bị phát hiện), lấy từ thiết kế NetSecGame của Rigaki và cộng sự [13]; nó không phải điểm kín đáo suy ra từ MITRE.

## 3.2. Mục tiêu và câu hỏi nghiên cứu

Mục tiêu chung là ước lượng, bên trong một mô hình ngẫu nhiên của môi trường AD, cách một kẻ tấn công ra quyết định tuần tự di chuyển từ một tài khoản đặc quyền thấp đến Domain Admins. Mục tiêu thứ hai là xác định những cạnh đặc quyền được mô hình hóa nào là cần thiết một cách chứng minh được cho sự di chuyển đó. Nghiên cứu đặt ra bốn câu hỏi. Table 1 liên kết mỗi câu hỏi với thước đo vận hành và với bằng chứng dùng để trả lời.

Table 1: Các câu hỏi nghiên cứu và thước đo vận hành

| RQ | Câu hỏi | Thước đo vận hành | Tầng bằng chứng |
|---|---|---|---|
| RQ1 | Có thể đặt một bản chụp AD thành một MDP horizon hữu hạn có bước chuyển và phần thưởng tường minh, tái lập được và kiểm tra được không? | Các thành phần MDP được định nghĩa trong bản cài đặt; digest của manifest; bộ đánh giá chính xác; bất biến Q ≤ DP | Bản cài đặt, kiểm tra toàn vẹn |
| RQ2 | Chính sách tấn công Q-learning dạng bảng có đạt lợi nhuận kỳ vọng cao hơn một kế hoạch đường ngắn nhất cố định trong cùng mô hình và horizon không? | Lợi nhuận kỳ vọng, P(goal), P(detected) của Q so với Dijkstra, Myopic Greedy và DP | Nghiên cứu 615 C5 (khoa học); phát triển và Demo (kỹ thuật) |
| RQ3 | Chính sách được học gần tối ưu chính xác đến mức nào, và ổn định ra sao giữa các seed? | DP − Q, độ lệch chuẩn giữa các seed, tỉ lệ fallback ở trạng thái chưa gặp | Nghiên cứu 615; phát triển K1/K4/T2; các Demo |
| RQ4 | Cạnh nào là nút thắt bảo mật đã xác minh, và chúng khác các cạnh được dùng thường xuyên (điểm nóng) thế nào? | Phản chứng từng cạnh: khả năng đến được trong H = 8, ΔP(goal), ΔV, chứng minh trên toàn mô hình | Nghiên cứu nút thắt đã xác minh (41 task) và các Demo |

Các câu hỏi được trả lời hoàn toàn bên trong mô hình. Mô hình là một trừu tượng hóa đơn giản, mô phỏng của quá trình leo thang đặc quyền trong AD; nó không phải phép đo trên một mạng vận hành thực (Section 5.14).

## 3.3. Biểu diễn đồ thị tấn công Active Directory

### 3.3.1. Đối tượng và quan hệ

BloodHound biểu diễn một môi trường Active Directory bằng một đồ thị có hướng, trong đó các nút gồm người dùng, nhóm, máy tính, miền, đơn vị tổ chức và Group Policy Object, còn các cạnh biểu diễn quan hệ thành viên, đặc quyền và phiên đăng nhập [2], [14]. RL-ADPath nhận các bộ thu thập tương thích SharpHound [15] và chuyển các quan hệ liên quan thành một mô hình tấn công horizon hữu hạn.

Mô hình phân biệt hai lớp quan hệ. **Quan hệ hành động**, như GenericAll, WriteDacl, AddMember, AdminTo và HasSession, biểu diễn các đặc quyền mà kẻ tấn công có thể sử dụng và vì vậy trở thành hành động của MDP. **Quan hệ hỗ trợ**, chủ yếu là MemberOf, mô tả quan hệ thành viên nhóm được kế thừa và quyết định một hành động có được phép hay không, nhưng bản thân kẻ tấn công không thực thi chúng [14].

Do đó các quan hệ MemberOf bị loại khỏi tập hành động, bảng Q, khoảng cách hành động ngắn nhất d*, occupancy của chính sách và các ứng viên nút thắt. Chúng vẫn hiển thị trong đồ thị task vì chúng giải thích cách một chủ thể có được các quyền cần thiết cho một hành động.

Figure 2 minh họa sự phân biệt này trên Demo1, một bộ thu thập SharpHound từ lab có kiểm soát của dự án (Section 5.4.3). Cạnh nét liền là hành động được mô hình hóa, còn cạnh MemberOf nét đứt cung cấp bối cảnh đặc quyền hỗ trợ. Hai đường hội tụ trước các hành động AdminTo và HasSession cuối cùng dẫn đến nhóm đích.

![Figure 2: Ngữ nghĩa đồ thị tấn công trên task Demo1: các hành động được mô hình hóa và quan hệ hỗ trợ MemberOf](fig:fig3_0_attack_graph)

### 3.3.2. Họ kỹ thuật và loại hành động

Mô hình hành động của hệ thống sinh ra 12 loại hành động, chia thành ba họ kỹ thuật: lạm dụng ACL, Kerberos và truy cập thông tin xác thực trên máy, và lạm dụng GPO. Table 2 liệt kê từng loại kèm họ, điều kiện kích hoạt và hiệu ứng mà nó thêm vào trạng thái.

Table 2: Các loại hành động của mô hình V4 cùng điều kiện kích hoạt (giản lược) và hiệu ứng

| Loại hành động | Họ | Điều kiện kích hoạt (chủ thể nằm trong tập hiệu lực) | Hiệu ứng thêm vào trạng thái |
|---|---|---|---|
| ADD_MEMBER | ACL | AddMember, GenericAll, GenericWrite hoặc AddSelf trên một nhóm | quan hệ thành viên (thành viên, nhóm) |
| CONTROL_OBJECT (user) | ACL | GenericAll, ForceChangePassword hoặc AllExtendedRights trên một người dùng đang bật, chưa bị kiểm soát | tài khoản bị kiểm soát |
| CONTROL_OBJECT (computer, LAPS) | ACL / máy | ReadLAPSPassword, AllExtendedRights hoặc GenericAll trên một máy tính có LAPS | máy được quản trị |
| KEY_CREDENTIAL_ACCESS | ACL | AddKeyCredentialLink trên một người dùng hoặc máy tính đang bật | tài khoản bị kiểm soát |
| GRANT_RIGHT | ACL | WriteDacl hoặc Owns, hoặc quyền chủ sở hữu sau khi chiếm quyền sở hữu | quyền tương đương GenericAll trên đích |
| TAKE_OWNERSHIP | ACL | WriteOwner trên một đối tượng chưa được sở hữu hoặc cấp quyền | đối tượng được sở hữu |
| ADMIN_ACCESS | máy | AdminTo (quản trị viên cục bộ) | máy được quản trị |
| HOST_IDENTITY | máy | quản trị viên của một máy tính đang bật | tài khoản máy tính bị kiểm soát |
| SESSION_CREDENTIAL_ACCESS | máy / thông tin xác thực | quản trị viên của một máy tính có phiên đăng nhập của một người dùng đang bật (HasSession) | tài khoản bị kiểm soát |
| KERBEROAST | Kerberos | người dùng đích đang bật và có SPN đã xác minh; nguồn là tài khoản xuất phát [16] | tài khoản bị kiểm soát |
| CONTROL_GPO | GPO | GenericAll hoặc GenericWrite trên một GPO, hoặc một GPO đã được cấp quyền | GPO bị kiểm soát |
| MODIFY_GPO | GPO | một GPO đã bị kiểm soát nhưng chưa bị sửa (trừu tượng hóa restricted groups) | GPO bị sửa |
| GPO_APPLY_HOST | GPO | một GPO đã bị sửa có phạm vi liên kết hiệu lực chứa một máy tính đang bật | máy được quản trị |

Một quyền được tính khi chủ thể nắm quyền nằm trong tập hiệu lực: các tài khoản đã bị kiểm soát, bao đóng thành viên của chúng, và chủ thể tổng hợp đại diện cho các quyền do kẻ tấn công tự cấp. Liên kết GPO tôn trọng việc chặn kế thừa trừ khi liên kết được enforce, và các liên kết bị tắt được bỏ qua.

**Điểm khác biệt.** Một bản tóm tắt nội bộ trước đây liệt kê mười loại kỹ thuật. Bản cài đặt có mười hai: KEY_CREDENTIAL_ACCESS và HOST_IDENTITY là các loại riêng, và kiểm soát LAPS là một biến thể của CONTROL_OBJECT. Báo cáo này theo bản cài đặt.

Ngữ nghĩa theo ý nghĩa đã công bố của các cạnh BloodHound [14]:
- GenericAll cho toàn quyền kiểm soát đối tượng;
- WriteDacl cho phép sửa DACL;
- WriteOwner cho phép đổi chủ sở hữu;
- AddMember cho phép thêm một chủ thể vào nhóm;
- AdminTo biểu thị quyền quản trị viên cục bộ;
- HasSession biểu thị một phiên đăng nhập mà thông tin xác thực có thể bị một quản trị viên cục bộ thu thập.

Kerberoasting được mô hình hóa theo MITRE ATT&CK T1558.003: một người dùng trong miền yêu cầu vé dịch vụ cho các tài khoản có SPN rồi bẻ khóa chúng ngoại tuyến [16]. Mô hình trừu tượng hóa mỗi kỹ thuật thành một hành động duy nhất có kết quả ngẫu nhiên. Nó không mô phỏng các thông điệp giao thức bên dưới.

Table 3.?m liên hệ các loại hành động với MITRE ATT&CK. Một kỹ thuật chỉ được liệt kê khi trang ATT&CK của nó bao quát rõ ràng thao tác đó; nếu không, bảng ghi rằng chưa có ánh xạ được xác minh. Cột cuối liệt kê các sự kiện audit mà tài liệu BloodHound nêu cho từng cạnh [14], và sự kiện 4769 cho Kerberoasting (Section 2.1.4). Các nguồn này cho thấy phần lớn kỹ thuật để lại dấu vết trên domain controller, nhưng không nguồn nào cho xác suất bị phát hiện. Vì vậy mô hình không gán xác suất riêng cho từng kỹ thuật (Section 3.4.5).

Table 3.?m: Các loại hành động, kỹ thuật MITRE ATT&CK bao quát rõ ràng chúng [16], và bằng chứng audit được ghi nhận cho các cạnh BloodHound tương ứng [14]

| Loại hành động | Quan hệ | Kỹ thuật MITRE ATT&CK | Bằng chứng audit được ghi nhận |
|---|---|---|---|
| ADD_MEMBER | AddMember, GenericAll | T1098.007 Additional Local or Domain Groups | sự kiện 4728 trên DC |
| CONTROL_OBJECT | ForceChangePassword | T1098 Account Manipulation (sửa thông tin xác thực) | sự kiện 4724 trên DC |
| CONTROL_OBJECT | GenericAll | chưa có ánh xạ được xác minh | tùy cuộc tấn công được thực hiện |
| GRANT_RIGHT | WriteDacl, quyền chủ sở hữu | chưa có ánh xạ được xác minh | WriteDacl: sự kiện 4670 và 4662 trên DC |
| TAKE_OWNERSHIP | WriteOwner | chưa có ánh xạ được xác minh | sự kiện 4670 và 4662 trên DC |
| KEY_CREDENTIAL_ACCESS | AddKeyCredentialLink | chưa có ánh xạ được xác minh | sự kiện 5136 (khi có SACL) và 4768 |
| ADMIN_ACCESS | AdminTo | T1021.002 SMB/Windows Admin Shares | sự kiện 4697 trên máy đích khi dùng PsExec |
| SESSION_CREDENTIAL_ACCESS | HasSession | T1003.001 LSASS Memory | EDR có thể phát hiện việc chèn vào LSASS (không nêu event ID) |
| KERBEROAST | SPN trên người dùng đích | T1558.003 Kerberoasting | sự kiện 4769 (yêu cầu vé dịch vụ; Section 2.1.4) |
| CONTROL_GPO, MODIFY_GPO, GPO_APPLY_HOST | GenericWrite trên một GPO; restricted groups | T1484.001 Group Policy Modification | không được nêu trong các nguồn đã trích |


### 3.3.3. Các profile task

Nghiên cứu 615 lần chạy đánh giá năm profile task. Một profile che các họ kỹ thuật trước khi manifest xác suất được lấy, nhờ đó cùng một đồ thị có thể được nghiên cứu với các năng lực tấn công khác nhau. Table 3 liệt kê các profile. Các job Demo luôn dùng FULL_PROFILE.

Table 3: Các profile task

| Profile | Họ kỹ thuật được bật | Sử dụng |
|---|---|---|
| ACL_PROFILE | Lạm dụng ACL (ADD_MEMBER, CONTROL_OBJECT, GRANT_RIGHT, TAKE_OWNERSHIP, KEY_CREDENTIAL_ACCESS) cùng truy cập máy/phiên | nghiên cứu 615 (10 task) |
| KERBEROS_PROFILE | Kerberoasting cùng các hành động cần để dùng tài khoản thu được | nghiên cứu 615 (10 task) |
| GPO_PROFILE | Kiểm soát, sửa và áp dụng GPO cùng truy cập máy/phiên | nghiên cứu 615 (10 task) |
| MIXED_PROFILE | Các họ ACL, Kerberos và GPO cùng nhau | nghiên cứu 615 (10 task) |
| FULL_PROFILE | cả 12 loại hành động | nghiên cứu 615 (1 task); mọi job Demo |

### 3.3.4. Goal A

Mục tiêu của kẻ tấn công, gọi là *Goal A*, là đặc quyền Domain Admin. Mục tiêu đạt được khi kẻ tấn công kiểm soát một **tài khoản người dùng đang bật** của miền đích có bao đóng thành viên chạm tới nhóm Domain Admins của miền (RID 512). Bao đóng gồm cả quan hệ thành viên trong bản chụp và quan hệ thành viên được thêm trong episode.

Mục tiêu được biểu diễn qua quan hệ MemberOf, mà trong BloodHound biểu thị thành viên của một nhóm bảo mật [14]. Hai định nghĩa mục tiêu đơn giản hơn được cố ý không dùng. Kiểm soát chính đối tượng nhóm Domain Admins không phải là mục tiêu. Kiểm soát một đối tượng máy tính là thành viên của Domain Admins cũng chưa đủ, vì một danh tính Domain Admin tương tác cần một tài khoản người dùng. Nhóm đích phải là một nhóm RID-512 hợp lệ của miền, điều mà bộ dựng task kiểm tra.

## 3.4. Đặt bài toán MDP

### 3.4.1. Định nghĩa

Task phân tích được mô hình hóa thành một MDP horizon hữu hạn (S, A, P, R, H). Q-learning và quy hoạch động là các phương pháp tiêu chuẩn cho MDP hữu hạn [10], và cách đặt bài toán MDP là một trong các họ mô hình Markov đã được dùng để phân tích đồ thị tấn công [17]. Các thành phần là:

$$ \mathcal{M}=(\mathcal{S},\mathcal{A},P,R,H),\ \ \  H=8 $$ (3.1)

Table 4 cố định ký hiệu. Các ký hiệu này được dùng thống nhất trong Chapters 3 đến 5.

Table 4: Ký hiệu dùng trong Chapters 3–5

| Ký hiệu | Ý nghĩa |
|---|---|
| S, s = (x, F, δ) | không gian trạng thái hữu hạn; một trạng thái gồm trạng thái AD x, tập hành động thất bại F và cờ bị phát hiện δ |
| x, h | trạng thái AD (các đặc quyền kẻ tấn công đang nắm); h là số bước còn lại, h = H lúc bắt đầu |
| F | tập các hành động thực đã thất bại trong episode hiện tại |
| δ ∈ {0, 1} | cờ bị phát hiện; δ = 1 là trạng thái kết thúc |
| κ(s) | khóa quyết định: dạng chuẩn tắc, băm được của s, dùng cho Q-learning và DP |
| A_{task} | tập hành động của task: mọi hành động được mô hình hóa hợp lệ ở một trạng thái nào đó đến được trong H |
| A_{real}(s) | các hành động thực hợp lệ trong s (action mask) |
| C(s) | tập ứng viên: A_{real}(s) đã lọc theo mục tiêu, cộng STOP |
| P(s′ ∣ s, a) | xác suất chuyển trạng thái |
| p_s(a), p_f(a), p_d(a) | xác suất thành công, thất bại và bị phát hiện của hành động a; p_s + p_f + p_d = 1 |
| R(s, a, s′) | phần thưởng của một bước chuyển |
| H, γ | horizon (H = 8) và hệ số chiết khấu (γ = 1) |
| π(s), V^{π}(s) | chính sách tất định và lợi nhuận kỳ vọng của nó |
| V^{*}(s) | giá trị tối ưu, tính bằng DP chính xác |
| Q(κ, a) | giá trị hành động được học |
| α_n, n(κ, a), c | bước học, số lần cập nhật của một cặp và hệ số bước học (α_n = c/√n) |
| ε_{k}, k | xác suất khám phá trong episode huấn luyện thứ k |
| d^{*} | độ dài chuỗi hành động ngắn nhất (witness) đạt Goal A |
| P(goal), P(detected) | xác suất một episode kết thúc ở Goal A hoặc do bị phát hiện |
| ρ_{π}(e) | occupancy: xác suất chính sách π thử cạnh e trong một episode |
| ΔV(e), ΔP_{goal}(e), d^{*}_{−e} | thay đổi của giá trị tối ưu và của xác suất đạt mục tiêu tối ưu, và khoảng cách ngắn nhất, khi chỉ gỡ cạnh e |
| B, X^{⋆} | tập cạnh bị chặn; điểm bất động nhỏ nhất của hiệu ứng các hành động (Eq. 3.17) |

### 3.4.2. Trạng thái và khóa quyết định

Một trạng thái s ∈ S là bộ ba s = (x, F, δ):
- x là trạng thái AD;
- F là tập các hành động đã thất bại trong episode hiện tại;
- δ ∈ {0, 1} cho biết kẻ tấn công đã bị phát hiện hay chưa.

Trạng thái AD x ghi lại mọi thứ kẻ tấn công đã đạt được: tài khoản bị kiểm soát, máy có quyền quản trị, quan hệ thành viên nhóm đã thêm, đối tượng đã được cấp quyền, đối tượng đã sở hữu, GPO đã kiểm soát và đã sửa, và số bước còn lại h (Table 14).

Vì số bước còn lại là một phần của x, MDP được đánh chỉ số theo thời gian: cùng các đặc quyền nhưng còn ít bước hơn là một trạng thái khác, theo cách xử lý tiêu chuẩn của bài toán horizon hữu hạn [10]. Để học và quy hoạch động, trạng thái được rút gọn thành một *khóa quyết định* chuẩn tắc, băm được:

$$ \kappa(s)=\big(\mathrm{sort}(x),\ \mathrm{sort}(F),\ \delta\big) $$ (3.2)

Ở đây sort(x) bắt đầu bằng số bước còn lại. Giữ các hành động thất bại trong khóa là cần thiết: nó làm cho quy tắc "không thử lại" (Section 3.4.5) có tính Markov, tức trạng thái tiếp theo chỉ phụ thuộc vào trạng thái và hành động hiện tại như khung MDP yêu cầu [10]; vì vậy một trạng thái đạt được sau thất bại khác với cùng các đặc quyền nhưng không có thất bại.

Trạng thái ban đầu chỉ chứa tài khoản xuất phát, với H bước còn lại và không có thất bại.

### 3.4.3. Hành động, mask và STOP

Trong trạng thái s, các hành động thực hợp lệ là các hành động được mô hình hóa có thể thực thi từ x, chưa nằm trong F, và được áp dụng khi episode vẫn đang chạy:

$$ A_{\mathrm{real}}(s)=\{a\in A_{\mathrm{task}}:\ \mathrm{pre}_a(x)\}\setminus F\ \ \ \  \text{if}\ \delta=0,\ h>0,\ \neg\mathrm{goal}(x) $$ (3.3)

Ngược lại tập này rỗng. Đây là một *action mask*: các hành động không thỏa điều kiện tiên quyết không bao giờ được đưa ra cho bất kỳ phương pháp nào. Action masking đã được thảo luận trong các công trình học tăng cường sâu về dự đoán đường tấn công, nơi nó có thể cản trở việc học khi tính hợp lệ của một hành động phụ thuộc vào thứ tự khám phá các nút [9]. Trong RL-ADPath, toàn bộ tập hành động của một task được biết trước khi huấn luyện, nên mask là chính xác.

Ngoài các hành động thực, kẻ tấn công có thể chọn hành động tự nguyện **STOP**. STOP được phép khi kẻ tấn công chưa bị phát hiện, còn bước và chưa đạt mục tiêu. Nó kết thúc episode với phần thưởng 0. STOP cho phép một kẻ tấn công hợp lý bỏ một lần thử có giá trị tiếp tục kỳ vọng âm, chẳng hạn khi mọi hành động còn lại đều có rủi ro bị phát hiện cao.

STOP là một quyết định, không phải một cạnh đặc quyền. Nó không có xác suất, không bao giờ là một phần của đường đi, và không thể bị gỡ bỏ hay được đề xuất làm nút thắt. Bản cài đặt từ chối nó cả trong việc gỡ cạnh lẫn trong việc liệt kê ứng viên nút thắt.

### 3.4.4. Horizon

Cả bốn phương pháp được đánh giá với cùng một horizon cố định **H = 8**. Bộ dựng task cố định giá trị này, và phân tích Demo từ chối mọi giá trị khác. H giới hạn số hành động thực trong một episode. Một hành động thất bại tiêu tốn một bước; STOP không tiêu tốn bước nào và kết thúc episode.

Giá trị 8 là một hằng số thiết kế nội bộ, không phải con số lấy từ tài liệu. Nó chừa chỗ cho nhiều thất bại và đường vòng trên các task có witness ngắn nhất d* từ 2 đến 5 hành động, đồng thời giữ cho DP chính xác và phép xác minh phản chứng khả thi trên một máy tính xách tay.

Một giao thức trước đây dùng H = d* + 1. Nó chỉ được giữ lại để mở lại các job lịch sử. Giao thức hiện tại dùng H cố định để mọi phương pháp có cùng ngân sách bất kể task.

### 3.4.5. Mô hình chuyển trạng thái

Mỗi hành động được mô hình hóa a có ba xác suất kết quả, theo mô hình kẻ tấn công của Goel và cộng sự [18]:
- xác suất **bị phát hiện** p_d(a), làm cuộc tấn công kết thúc;
- xác suất **thất bại** p_f(a), tiêu tốn một bước nhưng cho phép kẻ tấn công tiếp tục;
- xác suất **thành công** p_s(a) = 1 − p_f(a) − p_d(a).

Trong mô hình đã đăng ký, p_f và p_d được lấy độc lập và đều trên [0, 0.2] cho mỗi cạnh ổn định, tức thiết lập "độc lập" của Goel và cộng sự [4].

$$ p_f(a),\ p_d(a)\sim\mathcal{U}(0,\,0.2),\ \ \ \  p_s(a)=1-p_f(a)-p_d(a)\ \ge 0.6 $$ (3.4)

Việc lấy mẫu là tất định khi biết seed của manifest: một bộ sinh dựa trên hàm băm ánh xạ seed, tên thành phần và khóa cạnh ổn định của hành động (Section 4.3.3) thành một số đều 53-bit. Vì vậy cùng một task với cùng seed manifest luôn có cùng các xác suất. Nghiên cứu sử dụng ba seed manifest (20261104, 20261105, 20261106); các job Demo dùng 20261104.

Các xác suất này là **giả định mô phỏng**. Chúng không phải tỉ lệ thành công hay bị phát hiện đo được của bất kỳ kỹ thuật thật nào (Section 5.14).

Khi kẻ tấn công thực hiện a ở trạng thái s, một số đều u quyết định kết quả [18]:

$$ s'=\left\{\begin{array}{ll}(\mathrm{succ}_a(x),\ F,\ 0) & u<p_s(a)\\ (x^{-},\ F\cup\{a\},\ 0) & p_s(a)\le u<p_s(a)+p_f(a)\\ (x^{-},\ F,\ 1)\ \text{(terminal)} & \text{otherwise}\end{array}\right. $$ (3.5)

Ở đây x⁻ là x với ít hơn một bước, và succ_a(x) thêm hiệu ứng của a (Table 2) đồng thời cũng tiêu tốn một bước. Hiệu ứng kế tiếp chỉ *thêm* đặc quyền; không có gì bị gỡ bỏ. Tính đơn điệu này được dùng sau đó để chứng minh không đến được (Section 3.10.4).

Một hành động thất bại được thêm vào F và không thể thử lại trong cùng episode. Trong mô hình của [18], một cạnh thất bại cũng không thể đi qua được, và kẻ tấn công tiếp tục với các cạnh khác. Giả định thận trọng này giữ không gian trạng thái hữu hạn và ngăn một chính sách thử lặp lại một cạnh có xác suất thấp.

Một episode kết thúc theo một trong năm cách:
- đạt mục tiêu;
- kẻ tấn công bị phát hiện;
- hết horizon;
- không còn hành động thực hợp lệ (ngõ cụt);
- kẻ tấn công chọn STOP.

Ba thuật ngữ dễ bị nhầm lẫn. *Thất bại* (failure) là một hành động đã thử nhưng không thành công và không bị phát hiện: episode tiếp tục, nhưng hành động đó không thể thử lại. *Ngõ cụt* (dead end) là trạng thái không còn hành động thực hợp lệ nào, nên episode kết thúc và không cộng thêm phần thưởng. Cạnh *bị chặn* (blocked) chỉ xuất hiện trong phép xác minh ở Section 3.10: cạnh được gỡ khỏi một bản sao của môi trường để đo hiệu quả của một biện pháp khắc phục, và việc chặn không bao giờ xảy ra khi huấn luyện hay đánh giá chính sách.

![Figure 3: Một bước quyết định của MDP: ba kết quả ngẫu nhiên của một hành động thực và quyết định STOP tự nguyện](fig:fig3_2_transition)

## 3.5. Thiết kế phần thưởng

### 3.5.1. Hàm phần thưởng

Profile phần thưởng, gọi là *C5 Frozen* trong báo cáo này, gán:
- −1 cho mỗi hành động thực được thực thi;
- +100 khi hành động đạt mục tiêu;
- −50 khi hành động bị phát hiện.

Các trọng số này tái tạo phần thưởng ba thành phần của môi trường NetSecGame, vốn cho −1 cho mỗi bước, 100 khi đạt mục tiêu và −50 khi bên phòng thủ phát hiện tác tử [13]. Trong RL-ADPath chúng là các trọng số mô phỏng thể hiện một thứ tự ưu tiên. Chúng không phải chi phí đo được trong một mạng AD.

$$ R(s,a,s') = -1 + 100\cdot\mathbb{1}[\mathrm{goal}(s')] \,-\, 50\cdot\mathbb{1}[\mathrm{detected}(s')] $$ (3.6)

Phương trình (3.6) áp dụng cho các hành động thực. STOP, hết horizon và ngõ cụt không cộng thêm phần thưởng. Table 5 cho phần thưởng ròng của từng loại bước chuyển. Đạt mục tiêu và bị phát hiện là hai kết quả loại trừ nhau của một bước. Nếu một bên gọi báo cáo cả hai, việc bị phát hiện được ưu tiên.

Table 5: Phần thưởng ròng theo bước chuyển với phần thưởng C5 Frozen

| Bước chuyển | Phần theo bước | Phần kết thúc | Phần thưởng ròng | Episode kết thúc? |
|---|---|---|---|---|
| Thành công, chưa đạt mục tiêu | −1 | 0 | −1 | Không |
| Thành công, đạt mục tiêu | −1 | +100 | +99 | Có |
| Thất bại (không bị phát hiện) | −1 | 0 | −1 | Không (hành động bị khóa) |
| Bị phát hiện | −1 | −50 | −51 | Có |
| Hết horizon / ngõ cụt | – | 0 | 0 (không có thành phần thêm) | Có |
| STOP tự nguyện | 0 | 0 | 0 | Có |

Mục tiêu là lợi nhuận kỳ vọng không chiết khấu trên horizon hữu hạn (γ = 1):

$$ V^{\pi}(s_0)=\mathbb{E}_{\pi}\Big[\sum_{t=0}^{T-1}R(s_t,a_t,s_{t+1})\Big],\ \ \ \  T\le H $$ (3.7)

Ở đây T là số ngẫu nhiên các hành động thực cho đến khi episode kết thúc. γ = 1 là hợp lệ vì mọi episode đều kết thúc trong H bước.

Đây là cách mỗi kỹ thuật được chấm điểm theo độ dễ khai thác và rủi ro bị phát hiện. Mỗi hành động a mang xác suất thành công p_s(a) và xác suất bị phát hiện p_d(a) riêng, và phần thưởng kỳ vọng một bước của nó là p_s(a)·(thành phần mục tiêu) − p_d(a)·50 − 1. Vì vậy một hành động rủi ro hơn bị phạt tỉ lệ với xác suất bị phát hiện của nó, và chính sách ưu tiên các đường ít bị phát hiện hơn khi những đường đó tồn tại. Không có nguồn công bố nào cho các xác suất này theo từng kỹ thuật MITRE (Table 3.?m), nên chúng được lấy theo từng cạnh từ thiết lập mô phỏng của [4]. Section 5.11.4 báo cáo, theo từng kỹ thuật, các giá trị thu được trên các task đã đăng ký.

### 3.5.2. Diễn giải và sự tách biệt với quy tắc học

Phần thưởng tạo ra một sự đánh đổi rõ ràng.
- Đường ngắn được ưu tiên vì mỗi hành động tốn 1.
- Đường đi qua các cạnh ít bị phát hiện được ưu tiên vì bị phát hiện tốn 51 theo giá trị ròng.
- Một lần thử chỉ đáng bắt đầu khi xác suất thành công đủ cao để phần thưởng mục tiêu kỳ vọng vượt qua chi phí bước và chi phí bị phát hiện kỳ vọng. Nếu không, STOP (giá trị 0) là tối ưu.

**Hợp đồng phần thưởng tách biệt với hợp đồng huấn luyện Q.** Profile phần thưởng được khóa theo từng byte: phần thưởng, cấu hình C5, các bộ huấn luyện và bộ đánh giá dùng chung một digest toàn vẹn (Appendix A). C5, K1, K4 và T2 đều dùng đúng phần thưởng này; chúng chỉ khác nhau ở lịch bước học và số episode huấn luyện. Mỗi bản export ghi riêng hai thứ: hợp đồng phần thưởng (C5 Frozen) và hợp đồng chính sách Q (T2 Staged cho các job Demo mới).

Vì vậy kết quả của các chính sách khác nhau so sánh được trên cùng đơn vị phần thưởng. Kết quả của các lần chạy độ nhạy phần thưởng (Section 5.10.3) có đơn vị khác và chỉ được so sánh theo dấu.

## 3.6. Q-learning dạng bảng

### 3.6.1. Quy tắc cập nhật

Q-learning là một phương pháp điều khiển sai phân thời gian off-policy. Hàm giá trị hành động mà nó học xấp xỉ q* tối ưu, độc lập với chính sách hành vi sinh ra dữ liệu [10], [12]. RL-ADPath giữ một ô Q(κ, a) cho mỗi khóa quyết định κ và mỗi hành động ứng viên a; bảng là thưa và chỉ chứa các cặp đã được thăm. Sau mỗi bước chuyển (s, a, r, s′), với κ = κ(s) và κ′ = κ(s′):

$$ Q(\kappa,a)\leftarrow Q(\kappa,a)+\alpha_n\Big[r+\gamma\mathrm{max}_{a'\in C(s')}Q(\kappa',a')-Q(\kappa,a)\Big] $$ (3.8)

C(s′) là tập ứng viên của s′: các hành động thực hợp lệ đã lọc theo mục tiêu, cộng STOP. Thành phần bootstrap bằng 0 khi s′ là trạng thái kết thúc, nên phần thưởng kết thúc chỉ được tính một lần. γ = 1, và n = n(κ, a) là số lần cập nhật của cặp sau lần cập nhật này. Chọn STOP cho r = 0 và s′ là trạng thái kết thúc.

### 3.6.2. Bộ lọc ứng viên theo mục tiêu

Cả huấn luyện lẫn suy luận đều dùng một góc nhìn môi trường đã lọc theo mục tiêu. Bộ lọc loại các hành động không thể góp phần đạt Goal A trong horizon còn lại. Nó chỉ thay đổi những hành động được đưa ra cho bộ học; bộ đánh giá luôn dùng môi trường đầy đủ.

### 3.6.3. Khám phá

Bộ huấn luyện dùng khám phá *dựa trên số đếm*. Ở mỗi trạng thái:
- với xác suất ε_{k} (episode k), nó chọn hành động ứng viên được cập nhật ít nhất (hòa thì chọn ngẫu nhiên có seed);
- ngược lại, nó chọn argmax Q, hòa thì ưu tiên hành động được cập nhật ít nhất.

ε bắt đầu từ 1.0 và giảm theo cấp số nhân theo từng episode đến mức sàn 0.4:

$$ \varepsilon_{k+1}=\mathrm{max}\big(0.4,\ 0.9999389158169231\cdot\varepsilon_k\big),\ \ \ \  \varepsilon_1=1.0 $$ (3.9)

Mức sàn đạt được sau khoảng 15,000 episode. Vì vậy chính sách hành vi khám phá đáng kể trong suốt quá trình huấn luyện, còn lựa chọn tham lam khai thác các ước lượng hiện tại [10]. Giá trị Q bắt đầu từ 0. Vì phần thưởng mỗi bước là −1, các hành động chưa thử trông lạc quan hơn so với các hành động đã thử có ước lượng âm.

### 3.6.4. Phát lại episode theo chiều ngược

Sau mỗi episode, các bước chuyển của episode đó được phát lại một lần theo thứ tự ngược với cùng quy tắc cập nhật. Việc phát lại lan truyền phần thưởng kết thúc về các trạng thái trước đó ngay trong một episode. Mỗi lần cập nhật, trực tuyến hay phát lại, đều tăng số lần cập nhật n(κ, a) của cặp.

### 3.6.5. Lịch bước học và điều kiện hội tụ

Bước học phụ thuộc vào số lần cập nhật của cặp:

$$ \alpha_n(\kappa,a)=\frac{c}{\sqrt{n(\kappa,a)}} $$ (3.10)

c = 0.5 với C5 và c = 0.1 với K1. Kết quả hội tụ kinh điển của Q-learning dạng bảng yêu cầu mọi cặp được cập nhật vô hạn lần, với bước học thỏa các điều kiện xấp xỉ ngẫu nhiên (Robbins–Monro) Σ α_n = ∞ và Σ αₙ² < ∞ [10], [12]. Lịch c/√n thỏa điều kiện thứ nhất nhưng **không thỏa điều kiện thứ hai**, vì Σ c²/n phân kỳ.

Dự án không khẳng định hội tụ tiệm cận. Lịch bước học là một lựa chọn thiết kế đã đóng băng từ các vòng tinh chỉnh trước. Phân tích nguyên nhân gốc của vòng khép lại kỹ thuật (Appendix B.1) cho thấy đây là nguồn chính của phương sai giữa các seed: độ lệch chuẩn của một ước lượng chỉ giảm xấp xỉ theo nghịch đảo căn bậc bốn của n, nên các trạng thái sâu ít được thăm giữ sai số vài điểm phần thưởng, và các sai số này lan truyền về gốc qua bootstrap. Phát hiện này dẫn đến các vòng phát triển K1, K4 và T2 (Section 3.7).

Algorithm 1 tóm tắt bộ huấn luyện.

Algorithm 1: Q-learning dạng bảng dựa trên số đếm với phát lại ngược (họ C5)

```
Input: goal-filtered environment E, number of episodes N, coefficient schedule c(k), seed
Output: Q-table Q
 1: Q(κ, a) ← 0 for every pair (default value); n(κ, a) ← 0; ε ← 1.0
 2: for k ← 1 to N do
 3:     s ← initial state of E; τ ← empty trace
 4:     while s is not terminal do
 5:         C ← goal-filtered legal real actions of s, plus STOP if STOP is allowed
 6:         with probability ε: a ← arg min { n(κ(s), b) : b ∈ C } ▷ ties: seeded random choice
 7:         otherwise: a ← arg max { Q(κ(s), b) : b ∈ C } ▷ ties: smallest n(κ(s), b)
 8:         if a = STOP then r ← 0 and s′ is terminal
 9:         else sample the outcome of a (success, failure or detection) and obtain (r, s′)
10:         UPDATE(s, a, r, s′, c(k)); append (s, a, r, s′) to τ
11:         s ← s′
12:     for each (s, a, r, s′) in τ, in reverse order, do UPDATE(s, a, r, s′, c(k)) ▷ one replay pass
13:     ε ← max(0.4, 0.9999389158169231 · ε)
14: return Q

procedure UPDATE(s, a, r, s′, c)
15:     n(κ(s), a) ← n(κ(s), a) + 1; α ← c / √n(κ(s), a)
16:     y ← r if s′ is terminal, else r + max { Q(κ(s′), b) : b ∈ C(s′) } ▷ γ = 1
17:     Q(κ(s), a) ← Q(κ(s), a) + α · (y − Q(κ(s), a))
```

### 3.6.6. Chính sách suy luận tham lam

Sau khi huấn luyện, chính sách là chính sách tham lam theo bảng Q, cách thông thường để rút một chính sách từ các giá trị hành động đã học [10], [12]:
- các ứng viên là các hành động hợp lệ đã lọc theo mục tiêu cộng STOP;
- một hành động chưa thử có giá trị mặc định 0;
- hòa thì chọn định danh hành động nhỏ nhất;
- nếu khóa quyết định chưa từng được thăm khi huấn luyện (một *trạng thái chưa gặp*), chính sách quay về định danh hành động nhỏ nhất trong cùng tập ứng viên.

*Tỉ lệ fallback ở trạng thái chưa gặp*, tức tỉ lệ các quyết định của chính sách gặp trong đánh giá chính xác phải dùng fallback này, được báo cáo như một chỉ số chẩn đoán độ phủ (Section 3.11).

Table 6: Siêu tham số C5 đã đóng băng

| Tham số | Giá trị |
|---|---|
| Hệ số chiết khấu γ | 1.0 |
| Bước học | 0.5/√n (n = số lần cập nhật trực tuyến cộng phát lại của cặp) |
| Khám phá | dựa trên số đếm; ε 1.0 → 0.4, hệ số giảm 0.9999389158169231 mỗi episode |
| Phát lại ngược | có, 1 lượt |
| Số episode | 50,000 |
| Khởi tạo Q | 0 |
| Phá hòa khi suy luận / trạng thái chưa gặp | định danh hành động nhỏ nhất / định danh nhỏ nhất của tập ứng viên |
| Số ngẫu nhiên | các luồng có tên và có seed; Q seed nghiên cứu 101–105, Q seed Demo 1 |

## 3.7. Chính sách Q T2 Staged

### 3.7.1. Động cơ

Lịch C5 tạo ra chênh lệch lớn giữa các seed trên một số task. Trên 21 task phát triển, độ lệch chuẩn trung vị giữa các seed của lợi nhuận học được là 0.319 với C5 và 0.076 với K1, vốn dùng c = 0.1 (Appendix B.2). Một hệ số nhỏ hơn làm giảm nhiễu của các lần cập nhật muộn, nhưng cũng làm chậm việc học ban đầu, vì ước lượng chỉ dịch chuyển 0.1/√n về phía đích.

T2 kết hợp hai cách này theo trình tự: học nhanh với hệ số của C5 trước, rồi tinh chỉnh với hệ số của K1.

### 3.7.2. Định nghĩa

T2 Staged là một lần huấn luyện duy nhất gồm 200,000 episode:

$$ \alpha_n(\kappa,a;k)=\frac{c(k)}{\sqrt{n(\kappa,a)}},\ \ \ \  c(k)=\left\{\begin{array}{ll}0.5, & 1\le k\le 50{,}000\\ 0.1, & 50{,}001\le k\le 200{,}000\end{array}\right. $$ (3.11)

Ở đây k là chỉ số của episode đã hoàn thành. Pha là một hàm thuần của k, và bốn đại lượng **không được đặt lại** tại ranh giới:
- bảng Q;
- các số lần cập nhật n;
- ε;
- các luồng số ngẫu nhiên.

Mọi thứ khác là cấu hình C5 đã đóng băng: phần thưởng, khám phá, phát lại, γ, bộ lọc và suy luận.

Một hệ quả trực tiếp là bảng Q của T2 tại episode 50,000 *trùng khớp từng bit* với một lần chạy C5 cùng seed. Điều này được dùng làm kiểm tra hồi quy: SHA-256 của Q tại checkpoint phải bằng SHA của Q trong C5 (Appendix B.3).

Figure 4 cho thấy (a) hệ số c(k) với ranh giới pha tại episode 50,000 và (b) bước học c/√n tương ứng. Lịch sử phát triển (K1 và họ K4) được trình bày ở Appendix B.

![Figure 4: Lịch bước học của C5 và T2 Staged](fig:fig3_3_schedules)

Lịch T2 vẫn có dạng c/√n trong mỗi pha. Vì vậy nó vẫn không thỏa điều kiện Robbins–Monro thứ hai. T2 là một thỏa hiệp kỹ thuật làm giảm phương sai trên các task phát triển; nó không phải một thuật toán hội tụ.

### 3.7.3. Hợp đồng, trạng thái và giới hạn khẳng định

Hợp đồng chính sách Q đang dùng mang các trường trạng thái riêng, được sao vào mọi kết quả job và bản export. Các trường của hợp đồng được liệt kê trong Table 16 (Section 4.5.2). Chúng ghi lịch bước học, hợp đồng phần thưởng không đổi, trạng thái kiểm chứng ("đóng băng trên tập phát triển, không có holdout xác nhận mới"), quyết định phát hành hậu kiểm và hạn chế đã biết.

T2 được chọn qua các bước phát triển và kiểm chứng đăng ký trước, và nó đã trượt ba ngưỡng đã khóa trong các bước đó:
- **G5** trong phát triển (Section 5.7);
- **V1** và **V7** trong kiểm chứng (Section 5.7);
- **D4** trong đánh giá sẵn sàng Demo (Section 5.7).

Sau đó T2 được phát hành cho các job Demo bằng một quyết định hậu kiểm tường minh, có ghi nhận, của chủ dự án. Vì vậy báo cáo này gọi T2 là một **bản phát hành kỹ thuật** (engineering release). Nó không được gọi là đã xác nhận về mặt khoa học, và báo cáo không khẳng định rằng T2 luôn vượt các phương pháp đối chứng.

Nghiên cứu khoa học 615 lần chạy vẫn là một nghiên cứu C5.

## 3.8. Các phương pháp đối chứng và tham chiếu

Mọi phương pháp hoạt động trong cùng một môi trường: cùng task, H = 8, manifest, phần thưởng và bộ đánh giá. Chúng chỉ khác nhau ở thông tin được sử dụng. Table 7 tóm tắt các phương pháp.

Table 7: Các phương pháp được so sánh trong job Demo và Topology Greedy lịch sử

| Phương pháp | Thông tin sử dụng | Quy tắc quyết định | Hành vi sau thất bại | Vai trò |
|---|---|---|---|---|
| Q-learning (T2 trong Demo, C5 trong nghiên cứu 615) | kết quả lấy mẫu khi huấn luyện; bảng Q khi suy luận | tham lam theo Q trên các ứng viên cộng STOP | quyết định lại ở trạng thái mới | chính sách được học |
| Dijkstra (kế hoạch cố định) | chỉ cấu trúc đồ thị; chi phí đơn vị cho mỗi hành động | witness ít hop nhất, tính một lần từ trạng thái ban đầu | dừng ở thất bại đầu tiên | đối chứng đường ngắn nhất truyền thống |
| Myopic Greedy v1 | chỉ xác suất kết quả và phần thưởng của bước kế tiếp | argmax phần thưởng tức thời kỳ vọng | quyết định lại; hành động thất bại không còn hợp lệ | đối chứng xác suất một bước |
| DP (chính xác) | toàn bộ mô hình | tối ưu Bellman horizon hữu hạn có STOP | tối ưu | tối ưu chính xác / cận trên |
| Topology Greedy (lịch sử) | chỉ cấu trúc đồ thị | hành động đầu của đường ít bước nhất được tính lại ở mọi trạng thái | lập lại kế hoạch không dùng các hành động đã thất bại; STOP khi hết đường | phương pháp "greedy" chỉ của nghiên cứu 615 và các job lịch sử |

### 3.8.1. Kế hoạch đường ngắn nhất cố định Dijkstra

Thuật toán Dijkstra tìm đường có tổng độ dài nhỏ nhất giữa hai nút cho trước của một đồ thị có độ dài các nhánh đã biết [19]. Kẻ tấn công đi theo đường ngắn nhất là giả định tiêu chuẩn của các nghiên cứu chặn cạnh AD dựa trên BloodHound [5].

Khi mỗi hành động tốn một đơn vị, đường ngắn nhất là witness ít hop nhất. Phương pháp đối chứng tính nó một lần từ trạng thái ban đầu, phá hòa tất định theo khóa cạnh, rồi đi theo kế hoạch. Ngay khi có hành động thất bại, kế hoạch bị bỏ (STOP), vì một kế hoạch cố định không có nhánh thay thế.

Vì vậy phương pháp đối chứng này đại diện cho một kẻ tấn công tĩnh bỏ qua xác suất. Trong tài liệu có một biến thể có xét xác suất: Dijkstra với khoảng cách cạnh −ln p_s tối đa hóa tích các xác suất thành công [3]. Biến thể này không thuộc nghiên cứu này.

$$ \pi_{\mathrm{Dij}}=\mathrm{arg\,min}_{p\in\mathcal{P}(s_0)}|p|\ \ \ \text{(unit cost, fixed from } s_0) $$ (3.12)

### 3.8.2. Myopic Greedy v1

Myopic Greedy v1 là một phương pháp đối chứng xác suất một bước. Ở mỗi trạng thái, nó chọn hành động thực hợp lệ có phần thưởng tức thời kỳ vọng cao nhất, dùng phân phối kết quả và phần thưởng của môi trường:

$$ \pi_{\mathrm{My}}(s)=\mathrm{arg\,max}_{a\in A_{\mathrm{real}}(s)}\ \sum_{o\in\{\mathrm{succ},\mathrm{fail},\mathrm{det}\}}P(o\mid s,a)\,R(s,a,s'_o) $$ (3.13)

Ở đây s′_o là trạng thái kế tiếp của kết quả o.

Hòa thì chọn khóa cạnh nhỏ nhất. Nếu không còn hành động hợp lệ, bộ đánh giá áp dụng STOP.

Chính sách không dùng giá trị tương lai, bảng Q, giá trị DP, khoảng cách đường ngắn nhất hay thông tin khả năng đến được. Các kiểm thử tĩnh và lúc chạy tự động xác minh ràng buộc này. Lựa chọn tham lam chỉ khai thác phần thưởng tức thời là hành vi thiển cận kinh điển [10].

Myopic Greedy mạnh khi hành động kế tiếp đã dẫn đến mục tiêu hoặc tránh được việc bị phát hiện. Nó yếu khi cần một hành động tạm thời tốn kém để đến được một nhánh tốt hơn về sau.

### 3.8.3. Quy hoạch động chính xác (DP)

DP đánh giá phương trình tối ưu Bellman horizon hữu hạn bằng đệ quy có ghi nhớ trên các khóa quyết định:

$$ V^{*}(s)=\mathrm{max}\left\{0,\ \mathrm{max}_{a\in A_{\mathrm{real}}(s)}\sum_{s'}P(s'\mid s,a)\left[R(s,a,s')+V^{*}(s')\right]\right\} $$ (3.14)

với V*(s) = 0 cho mọi trạng thái kết thúc s. Thành phần thứ nhất, 0, là giá trị của STOP và có mặt khi STOP được phép; một trạng thái không có hành động thực hợp lệ và không có STOP có giá trị 0.

STOP được đánh giá trước và chỉ bị thay thế bởi một giá trị lớn hơn ngặt. Đệ quy bị giới hạn ở 3,000,000 trạng thái. Vì MDP hữu hạn và horizon cố định, DP trả về tối ưu chính xác *trong mô hình và lát cắt được đánh giá*.

Vì vậy DP không phải đối thủ mà Q-learning cần "đánh bại". Nó là cận trên đo phần lợi nhuận còn bị bỏ lỡ. Phân tích báo lỗi nếu Q hoặc Myopic Greedy vượt DP quá 10⁻⁹. Tính giá trị tối ưu của kẻ tấn công trong thiết lập AD tổng quát có xác suất bị phát hiện và thất bại là bài toán #P-hard [18]. DP chính xác khả thi ở đây chỉ vì lát cắt mục tiêu, profile và H = 8 giữ tập hành động của task nhỏ, và cổng tài nguyên (Section 3.9.3) từ chối các task quá lớn.

### 3.8.4. Topology Greedy (lịch sử)

Nghiên cứu 615 lần chạy dùng một phương pháp thứ tư, Topology Greedy. Ở mọi trạng thái, nó tính lại đường ít bước nhất tới đích từ các quyền đã có, không dùng các hành động đã thất bại và trong số bước còn lại, rồi thực hiện hành động đầu tiên của đường đó (hòa thì chọn khóa cạnh nhỏ nhất). Khi không còn đường, nó dừng. Vì vậy đây là một bộ lập kế hoạch đường ngắn nhất có lập lại kế hoạch nhưng bỏ qua xác suất. Các job Demo mới không còn tính phương pháp này; nó chỉ hiển thị khi mở một job lịch sử. Trong Chapter 5, kết quả 615 báo cáo Topology Greedy, còn kết quả Demo báo cáo Myopic Greedy. Hai phương pháp không bao giờ được trộn trong cùng một bảng.

### 3.8.5. Đánh giá chính sách chính xác

Mọi chính sách, kể cả chính sách Q đã học, được đánh giá *chính xác* thay vì bằng lấy mẫu Monte Carlo. Bộ đánh giá liệt kê mọi nhánh kết quả của chính sách đến hết horizon và tính:
- lợi nhuận kỳ vọng;
- P(goal) và P(detected);
- số hành động thực kỳ vọng;
- P(stop).

Vì vậy các phép so sánh không có nhiễu lấy mẫu khi đánh giá. Nguồn ngẫu nhiên duy nhất trong một kết quả đến từ việc huấn luyện Q-learning (seed) và từ việc lấy mẫu manifest.

Thuật toán đánh giá được trình bày trong Algorithm 4 (Section 4.6).

## 3.9. Khảo sát task và chọn task tự động

### 3.9.1. Khảo sát các cặp

Một bản chụp được tải lên có thể chứa nhiều cặp (xuất phát, đích). Trước mọi lần huấn luyện, bước khảo sát kiểm tra từng cặp ứng viên, tối đa 10,000 cặp, bằng tìm kiếm theo chiều rộng để tìm witness ngắn nhất trong H = 8 (tối đa 50,000 trạng thái mỗi cặp). Nó gán cho mỗi cặp một trạng thái (Section 4.7).

Bước khảo sát chỉ đọc cấu trúc đồ thị. Nó không bao giờ đọc giá trị Q, lợi nhuận, giá trị DP hay kết quả.

Các trạng thái và cách cài đặt chúng được mô tả ở Section 4.7. Một cặp chỉ huấn luyện được khi trạng thái của nó là *reachable* (đến được); các cặp vượt giới hạn khảo sát được đếm riêng là chưa khảo sát.

### 3.9.2. Chọn tự động (selector v2)

Ở chế độ Automatic, bộ đề xuất (selector v2) xếp hạng các cặp đến được theo một khóa thứ tự từ điển ưu tiên các task *có tính minh họa*: task có đường thay thế và điểm rẽ nhánh, nơi một chính sách tuần tự có thể khác một kế hoạch cố định.

Khóa xếp hạng đầy đủ (tiêu chí A–I) được cho trong Table 21. Các tiêu chí đầu yêu cầu ít nhất hai đường đại diện và ít nhất hai hành động đầu tiên khác nhau hoặc một điểm rẽ nhánh. Các tiêu chí sau ưu tiên nhiều loại kỹ thuật hơn, d* ≥ 3 và nhiều hành động được mô hình hóa hơn; sau đó là ước lượng tài nguyên nhỏ hơn; và cuối cùng là một định danh ổn định để phá hòa.

Đề xuất là ứng viên xếp hạng đầu tiên có bản dựng đầy đủ vượt qua cổng tài nguyên. Tối đa 8 ứng viên được kiểm tra.

Bộ chọn không đọc giá trị Q, lợi nhuận, giá trị DP, P(goal) hay kết quả nút thắt. Điều này ngăn việc chọn vòng tròn, tức chọn task vì Q làm tốt trên task đó.

Ở chế độ Manual, người dùng chọn cặp; vẫn áp dụng cùng bước kiểm tra trước và cổng tài nguyên.

### 3.9.3. Cổng tài nguyên

DP chính xác và phép xác minh phản chứng chính xác tăng theo kích thước tập hành động của task. Một job Demo phải hoàn tất trong vài phút trên máy tính xách tay, nên cổng tài nguyên dựng tập hành động của task trong một ngân sách vận hành:
- tối đa 2,000 trạng thái;
- tối đa 200 hành động;
- 20 giây;
- 512 MiB.

Một task vượt ngân sách bị từ chối trước khi có job nào được tạo (HTTP 409). Ngân sách là giới hạn vận hành của Demo tương tác; nó không phải giới hạn khoa học, và mô hình, H cùng mã nghiên cứu không thay đổi. Phần hiệu chỉnh ngân sách ghi nhận rằng 41 task ADSynth đã đăng ký có tập hành động FULL_PROFILE từ 5 đến 1,340 trạng thái, trong khi các cặp xuất phát từ máy tính của một bản tải lên lớn vượt 100,000 trạng thái chỉ trong vài giây.

Đây là dạng thực tế của hiện tượng bùng nổ không gian trạng thái, vốn giới hạn RL dạng bảng và DP chính xác trên đồ thị tấn công (Section 5.14); trong thiết lập AD tổng quát có xác suất thất bại và bị phát hiện, ngay cả việc tính giá trị tối ưu của kẻ tấn công cũng là #P-hard [18].

## 3.10. Phương pháp xác minh nút thắt bảo mật

### 3.10.1. Thuật ngữ

Ba khái niệm khác nhau dễ bị nhầm lẫn, và hệ thống tách bạch chúng rõ ràng:

1. **Điểm nóng của chính sách (policy hotspot).** Một cạnh mà chính sách cho trước thử với xác suất dương. *Occupancy* ρ_{π}(e) của cạnh e là xác suất chính xác để chính sách π thử cạnh đó trong một episode. Occupancy mô tả hành vi của chính sách, có tinh thần tương tự phân phối on-policy [10]. Nó không nói gì về việc cạnh có *cần thiết* hay không.
2. **Cạnh khắc phục tác động cao (high-impact remediation edge).** Một cạnh mà việc gỡ bỏ làm thay đổi giá trị của kẻ tấn công: ΔP(goal) > 10⁻⁹, ΔV > 10⁻⁹, hoặc d* tăng. Tuy vậy mục tiêu vẫn đến được qua một đường vòng.
3. **Nút thắt hành động cấu trúc đã xác minh (verified structural action choke).** Một cạnh mà chỉ riêng việc gỡ bỏ nó làm Goal A không còn đến được trong H = 8, được chứng minh trên toàn mô hình.

Nút thắt được định nghĩa trên các cạnh hành động chứ không trên các nút, vì một biện pháp khắc phục gỡ bỏ một đặc quyền, chẳng hạn một mục ACL, một quyền thành viên nhóm, một phân quyền quản trị viên cục bộ hay một phiên đăng nhập, chứ không xóa một chủ thể hay một máy tính. Cùng phép thử phản chứng cũng được áp dụng cho các nút. Một nút là *nút thắt mức nút đã xác minh* khi việc chặn mọi hành động được mô hình hóa có đích là nút đó làm Goal A không còn đến được trong H = 8, được chứng minh trên toàn mô hình. Section 5.11.4 báo cáo các kết quả này cùng với mức độ lặp lại của các cạnh trên các đường của kẻ tấn công tối ưu.

Giao diện và các bản export kèm cảnh báo: "Điểm nóng của chính sách là các cạnh được chính sách dùng thường xuyên. Chúng không phải nút thắt bảo mật trừ khi phép xác minh phản chứng chính xác xác nhận."

### 3.10.2. Tập ứng viên

Tập ứng viên của một task là sổ đăng ký hành động của nó: mọi hành động được mô hình hóa hợp lệ ở một trạng thái nào đó đến được trong H = 8. Mọi hành động khác không bao giờ được dùng trong horizon. Bộ liệt kê loại trừ các trường hợp sau, mỗi trường hợp kèm lý do được ghi lại:
- STOP (không phải cạnh);
- các quan hệ hỗ trợ như MemberOf (không phải hành động);
- các cạnh chỉ dùng để hiển thị;
- các đầu mút không hợp lệ, như chủ thể tổng hợp đại diện cho quyền do kẻ tấn công tự cấp;
- các đối tượng bị tắt hoặc liên miền;
- các hành động bị profile cấm;
- các định danh trùng lặp.

### 3.10.3. Phản chứng từng cạnh

Với mỗi cạnh e đủ điều kiện, một bản sao mới của môi trường *gốc* được dựng với e bị gỡ bỏ. Việc gỡ bỏ không bao giờ áp dụng lên một môi trường đã bị sửa. Sau đó ba đại lượng được tính trên bản sao:
- khoảng cách ngắn nhất có giới hạn sau khi gỡ, ký hiệu d^{*}_{−e};
- giá trị DP chính xác sau khi gỡ, V^{*}_{−e};
- xác suất tối ưu đạt mục tiêu sau khi gỡ, P^{*}_{goal,−e}.

Chênh lệch so với trường hợp gốc là:

$$ \Delta V(e)=V^{*}(s_0)-V^{*}_{-e}(s_0),\ \ \ \  \Delta P_{\mathrm{goal}}(e)=P^{*}_{\mathrm{goal}}-P^{*}_{\mathrm{goal},-e} $$ (3.15)

Phân loại (tên các lớp trong Table 25) là:

$$ \mathrm{class}(e)=\left\{\begin{array}{ll}\text{verified choke} & d^{*}_{-e}>H\\ \text{high impact} & \text{reachable},\ (\Delta P_{\mathrm{goal}}>\epsilon \lor \Delta V>\epsilon \lor d^{*}_{-e}>d^{*})\\ \text{hotspot only} & \text{no effect},\ \mathrm{max}_{\pi}\,\rho_{\pi}(e)>0\\ \text{no effect} & \text{otherwise}\end{array}\right. $$ (3.16)

với ε = 10⁻⁹. Ở đây d^{*}_{−e} > H nghĩa là Goal A không còn đến được trong H sau khi gỡ, điều phải được chứng minh trên toàn mô hình (Section 3.10.4). Mọi kiểm tra không thể hoàn tất được phân loại là INCONCLUSIVE (không kết luận) và **không bao giờ** được báo cáo là nút thắt. Các lý do gồm giới hạn trạng thái, hết thời gian, bất đồng giữa lát cắt và toàn mô hình, chỉ số không hữu hạn, và kết quả "không đến được" nhưng P(goal) vẫn dương.

### 3.10.4. Chứng minh trên toàn mô hình

Các chỉ số được tính trong môi trường task đã đăng ký, vốn áp dụng một lát cắt mục tiêu bảo thủ. Về nguyên tắc, một lát cắt có thể che giấu một đường vòng. Vì vậy mọi phán quyết được kiểm tra lại trên **toàn mô hình chưa cắt lát**:

- Phán quyết **đến được** được chứng minh bằng cách phát lại witness đường vòng trên toàn mô hình với cùng tập bị chặn.
- Phán quyết **không đến được** được chứng minh bằng phép tính điểm bất động nhỏ nhất:
  1. cố định tập bị chặn;
  2. bắt đầu từ các đặc quyền ban đầu;
  3. lặp lại việc áp dụng mọi hành động thỏa điều kiện tiên quyết và thêm hiệu ứng của nó, cho đến khi không còn gì thay đổi.

Vì mọi hiệu ứng chỉ thêm đặc quyền và mọi điều kiện phủ định đều có dạng "hiệu ứng chưa đạt được", bao đóng này xấp xỉ trên mọi thứ mà bất kỳ episode nào, với *bất kỳ* độ dài nào, có thể đạt được. Nếu điểm bất động không thỏa Goal A, mục tiêu không đến được với mọi horizon. Nếu điểm bất động thỏa Goal A, một phép BFS chính xác có giới hạn trong H = 8 trên toàn mô hình sẽ quyết định, giới hạn ở 20,000 trạng thái.

Chứng minh này là một bao đóng khả năng đến được đơn điệu trên một tập hữu hạn các dữ kiện. Nó không phải lập luận co Bellman; không có hàm giá trị nào tham gia.

$$ X_0=\mathrm{init},\ \ \ \  X_{j+1}=X_j\ \cup\bigcup_{a\notin B,\ \mathrm{pre}_a(X_j)}\mathrm{eff}_a,\ \ \ \  X^{\star}=\bigcup_j X_j $$ (3.17)

Ở đây B là tập cạnh bị chặn, pre_{a} là điều kiện tiên quyết và eff_{a} là hiệu ứng của hành động a.

Tính đơn điệu được kiểm tra theo ba cách:
- mọi trạng thái kế tiếp được kiểm tra tính đơn điệu lúc chạy;
- một kiểm thử thuộc tính liệt kê mọi trạng thái cho từng phép chặn đơn trên năm cấu trúc đồ thị;
- trên ADSynth, mỗi chứng minh được đối chiếu với tối đa 5,000 trạng thái toàn mô hình được lấy mẫu.

Algorithm 5 (Section 4.9) cho quy trình với một cạnh ứng viên, và Figure 5 tóm tắt cách quyết định.

![Figure 5: Phân loại một cạnh ứng viên (điểm nóng của chính sách, cạnh tác động cao, nút thắt đã xác minh, không kết luận)](fig:fig3_4_classification)

### 3.10.5. Bộ khắc phục và tập cắt tối thiểu

Với mỗi phương pháp, ba cạnh có occupancy cao nhất tạo thành *bộ khắc phục* của nó (top-3, được bổ sung nếu dùng ít cạnh hơn). Cả bộ được gỡ cùng lúc, và hệ thống báo cáo:
- hiệu quả chính xác: ΔV, ΔP(goal), ΔP(detected);
- mục tiêu có còn đến được trong H hay không;
- một witness đường vòng được phát lại nếu tồn tại;
- tập con hiệu quả tối thiểu.

Một bộ là **hiệu quả** khi Goal A không còn đến được sau khi gỡ nó, và **tối thiểu** khi không có tập con thực sự nào hiệu quả.

Một **tập cắt tối thiểu đã xác minh** là tập gồm hai cạnh trở lên mà cùng nhau làm mục tiêu không còn đến được trong khi không thành viên đơn lẻ nào làm được. Tập cắt tối thiểu đến từ hai nguồn:
- các tập con tối thiểu của các bộ khắc phục hiệu quả;
- một tìm kiếm vét cạn trên mọi *cặp* ứng viên không phải nút thắt, chạy khi có tối đa 60 ứng viên như vậy.

Các tập lớn hơn hai cạnh không được tìm kiếm vét cạn, và kết quả xác minh ghi rõ hạn chế này.

Một nút thắt đơn cạnh là một tập cắt cỡ một; một task không có nút thắt đơn cạnh cần một tập cắt. RL-ADPath xác minh các cạnh được đề xuất và không tối ưu ngân sách chặn, khác với các nghiên cứu chặn cạnh AD [3], [5].


## 3.11. Chỉ số đánh giá và phương pháp thống kê

### 3.11.1. Chỉ số

Mọi chỉ số đều là kỳ vọng chính xác trong mô hình được đánh giá (Section 3.8.5). Table 8 liệt kê các chỉ số.

Table 8: Các chỉ số đánh giá

| Chỉ số | Định nghĩa | Chiều |
|---|---|---|
| Lợi nhuận kỳ vọng Vπ(s₀) | Eq. (3.7) | càng cao càng có lợi cho kẻ tấn công |
| P(goal) | xác suất episode kết thúc ở Goal A | kẻ tấn công thành công |
| P(detected) | xác suất episode kết thúc do bị phát hiện | rủi ro của kẻ tấn công |
| E[actions] | số hành động thực kỳ vọng | chi phí |
| P(stop) | xác suất chính sách kết thúc bằng STOP | mức thận trọng |
| Q − Dijkstra, Q − Myopic, DP − Q | chênh lệch lợi nhuận kỳ vọng theo từng task | DP − Q ≥ 0 luôn đúng |
| Độ lệch chuẩn giữa các seed | độ lệch chuẩn lợi nhuận Q qua các Q seed của một task | độ ổn định |
| Tỉ lệ fallback ở trạng thái chưa gặp | tỉ lệ quyết định được đánh giá không có dòng Q | độ phủ |
| ΔV, ΔP(goal), ΔP(detected) của bộ khắc phục | thay đổi chính xác sau khi gỡ | hiệu quả phòng thủ |
| Bộ hiệu quả / tối thiểu; đường vòng | khả năng đến được sau khi gỡ | độ đầy đủ của phòng thủ |

### 3.11.2. Đơn vị phân tích và kiểm định

Trong nghiên cứu 615 lần chạy, mỗi task được chạy với 3 manifest × 5 Q seed. 15 lần chạy này không phải các quan sát độc lập về quần thể task, nên **đơn vị phân tích là task**. Phân tích đã hiệu chỉnh tiến hành như sau:

- **Gộp:** các lần chạy được lấy trung bình theo từng task.
- **Kiểm định chính, theo từng profile:** kiểm định hoán vị đổi dấu hai phía chính xác cho chênh lệch trung bình theo task Q − best baseline, bằng liệt kê đầy đủ. Best baseline là giá trị lớn hơn giữa Dijkstra và Topology Greedy ở mỗi lần chạy.
- **Kiểm định phụ:** kiểm định hạng có dấu Wilcoxon [20].
- **Đa so sánh:** thủ tục loại bỏ tuần tự của Holm [21] trên bốn profile có ít nhất hai task.
- **T2 trên cùng các cấu hình:** cùng các kiểm định áp dụng cho T2 − Dijkstra, T2 − best baseline và T2 − C5, theo một kế hoạch băm ngày 2026-11-14 trước các lần chạy T2 (Section 5.6.6).
- **Phương pháp đối chứng của phiếu đăng ký (thêm sau kế hoạch V4):** cùng kiểm định áp dụng cho Q − Dijkstra, vì phiếu đăng ký đồ án nêu Dijkstra là phương pháp đối chứng. Kết quả được báo cáo bên cạnh kiểm định chính, không thay thế nó (Section 5.10.1).
- **Khoảng tin cậy:** khoảng t trên các chênh lệch theo task. Với các phân tích phát triển và OOS, dùng bootstrap phân vị [22] với 10,000 lần lấy mẫu lại và một seed cố định.

Một kiểm định với 10 task có p-value hai phía nhỏ nhất đạt được là 2/2¹⁰ ≈ 0.00195. Khi nhiều chênh lệch theo task bằng 0, p-value nhỏ nhất đạt được lớn hơn; KERBEROS chỉ có 4 task có chênh lệch khác 0 nên p nhỏ nhất là 0.125.

Các phân tích phát triển và kiểm chứng của K1, K4 và T2 báo cáo p-value Wilcoxon một phía và khoảng bootstrap như các thống kê **mô tả**, vì các task đã được dùng để lựa chọn. Đây không phải các kiểm định xác nhận.

## 3.12. Phương pháp bảo đảm tái lập

Khả năng tái lập dựa trên bốn biện pháp kiểm soát.

1. **Tính tất định.** Mọi lựa chọn ngẫu nhiên đến từ các luồng số ngẫu nhiên có tên và có seed. Manifest được lấy bằng một bộ sinh đều dựa trên hàm băm. Hòa được phá bằng các định danh ổn định. Vì vậy cùng đầu vào cho ra các bảng Q giống hệt từng byte, được định danh bằng SHA-256 của dạng tuần tự hóa chuẩn tắc (gọi là "Q SHA").
2. **Khóa và đăng ký trước.** Nghiên cứu 615 được cố định bằng một khóa mã nguồn, một kế hoạch đầy đủ, một manifest kết quả và một sổ đăng ký có SHA được neo trong mã, tất cả được kiểm tra lại bằng một bước xác minh phát hành tự động. Mỗi vòng phát triển (K1, K4, T2, OOS, sẵn sàng Demo) khóa kế hoạch, danh sách task, các ngưỡng và SHA mã nguồn trước lần chạy đầu tiên, và các bộ chạy từ chối khởi động nếu một digest đã khóa thay đổi.
3. **Digest toàn vẹn.** 3,113 file đã khóa, gồm phần thưởng, cấu hình C5, các bộ huấn luyện, bộ đánh giá và mô hình, được băm trước và sau mỗi vòng làm việc, cùng với digest của mô hình, của tập dữ liệu và của các ZIP Demo (Appendix A).
4. **Tái lập trong môi trường sạch (clean-room).** Một commit phát hành được clone mà không truy cập không gian làm việc, các phụ thuộc được cài từ các file khóa, rồi các kiểm thử và một job smoke đầu-cuối được chạy trong bản clone.

Trạng thái đo được của các biện pháp này được báo cáo ở Section 5.12.

## 3.13. Tóm tắt chương

RL-ADPath mô hình hóa việc leo thang đặc quyền đến Domain Admins thành một MDP horizon hữu hạn với H = 8:
- 12 loại hành động; MemberOf chỉ đóng vai trò quan hệ hỗ trợ;
- ba kết quả cho mỗi hành động, với xác suất mô phỏng lấy từ U(0, 0.2);
- phần thưởng −1/+100/−50 đã đóng băng.

Q-learning dạng bảng (C5 trong nghiên cứu khoa học [10], [12], T2 Staged như một bản phát hành kỹ thuật hậu kiểm trong các job Demo) được so sánh trong cùng môi trường với kế hoạch Dijkstra cố định, chính sách Myopic Greedy một bước và cận trên DP chính xác. Một nút thắt chỉ được chấp nhận khi việc gỡ riêng cạnh đó khỏi mô hình gốc làm mục tiêu không còn đến được trong H một cách chứng minh được. Chapter 4 mô tả phần cài đặt.

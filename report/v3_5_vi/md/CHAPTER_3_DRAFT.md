# CHAPTER 3 - PHƯƠNG PHÁP NGHIÊN CỨU

## 3.1. Thiết kế nghiên cứu và các lớp bằng chứng

Chương này đặc tả phương pháp mà RL-ADPath cài đặt: một ảnh chụp Active Directory (AD) trở thành một Quá trình Quyết định Markov (MDP) horizon hữu hạn như thế nào, các chính sách Q-learning dạng bảng được huấn luyện và so sánh với các phương pháp tham chiếu ra sao, các nút thắt bảo mật ứng viên được xác minh bằng phân tích phản thực tế chính xác như thế nào, và các thực nghiệm được làm cho tái lập được ra sao. Mọi thành phần được mô tả theo bản cài đặt đã đóng băng và các hồ sơ bằng chứng của dự án (Appendix A). Trừ khi có ghi chú khác, các hình và bảng do nhóm tác giả thực hiện.

Bằng chứng đến từ bốn lớp, được giữ tách biệt trong toàn bộ báo cáo:

1. **Nghiên cứu C5 gốc.** 615 lần huấn luyện (41 task × 3 manifest xác suất × 5 seed Q) trên dataset tổng hợp ADSynth V2 [11] với cấu hình C5 đã đóng băng, theo kế hoạch V4 đã đăng ký trước. Nó được chạy đầu tiên và không bị sửa đổi sau khi đã biết kết quả.
2. **Đánh giá ghép cặp T2.** Cấu hình T2 Staged, được phát triển sau nghiên cứu C5, được chạy trên đúng 615 cấu hình đó theo một kế hoạch phân tích cố định trước các lần chạy. Đây là một đánh giá bổ sung, ghép cặp, trên cùng đồ thị, không phải một tập holdout bên ngoài.
3. **Phát triển chính sách.** Các vòng phát triển đã đăng ký trước (K1, K4, T2), một kiểm tra ngoài mẫu (out-of-sample, OOS) trong cùng dataset và một kiểm tra sẵn sàng cho Demo, dùng để chọn chính sách cho ứng dụng Demo. Đây là bằng chứng phát triển; các task đã được dùng để lựa chọn. Các vòng phát triển và kiểm tra OOS được báo cáo riêng.
4. **Demo kỹ thuật.** Ứng dụng tương tác, phân tích một tệp ZIP SharpHound được tải lên và huấn luyện T2 cho các job mới. Kết quả trên ba bộ thu thập lab (Demo1, Demo2 và Demo3) minh họa phương pháp và phân tích tự động; chúng không phải bằng chứng ở mức quần thể.

615 lần chạy C5, việc xác minh nút thắt trên 41 task, cả hai phân tích độ nhạy và 615 lần chạy T2 đã được thực thi hoặc thực thi lại vào ngày 2026-11-14, và mọi con số của các bảng tương ứng đã được tính lại từ các kết quả đó (Section 4.4). Các con số về phát triển, OOS, Demo và kiểm thử được đối chiếu với các tệp kết quả đã lưu; các lần chạy đó không được lặp lại cho báo cáo này. Figure 3.?ev tóm tắt các lớp và các khẳng định mà mỗi lớp hỗ trợ; Section 3.11.3 cố định quy trình thống kê của từng lớp.

![Figure 3.?ev: Bốn lớp bằng chứng của nghiên cứu và các khẳng định mà mỗi lớp hỗ trợ](fig:qa_fig06_experimental_evidence_design)

**Phạm vi so với các tài liệu đã khảo sát.** Chương 2 đã khảo sát một họ kỹ thuật rộng, gồm học tăng cường với Proximal Policy Optimization, quy hoạch động xấp xỉ bằng mạng nơ-ron và GNN, Evolutionary Diversity Optimization và kernelization theo Non-Splitting-Path [3]–[8]. Hệ thống được cài đặt hẹp hơn:
- bộ học là **Q-learning dạng bảng** [10], [12];
- tối ưu tham chiếu là **một chương trình động horizon hữu hạn chính xác**, không phải một xấp xỉ nơ-ron;
- các ứng viên khắc phục được **xác minh bằng phản thực tế chính xác**, không được tối ưu bằng tìm kiếm tiến hóa;
- sự tăng trưởng không gian trạng thái được kiểm soát bằng một lát cắt mục tiêu bảo thủ, một horizon cố định và một cổng tài nguyên vận hành (Section 3.9), không bằng kernelization;
- phần thưởng có ba thành phần (chi phí bước, phần thưởng mục tiêu, phạt bị phát hiện), lấy từ thiết kế NetSecGame của Rigaki và cộng sự [13]; nó không phải một điểm tàng hình suy ra từ MITRE.

## 3.2. Kiến trúc hệ thống

### 3.2.1. Kiến trúc vật lý

Việc triển khai được tách thành một môi trường thu thập AD có kiểm soát và một môi trường phân tích ngoại tuyến. SharpHound thu thập thông tin thư mục và phiên từ lab được ủy quyền và xuất ra một ảnh chụp ZIP. RL-ADPath chỉ nhận ảnh chụp này; việc dựng đồ thị, huấn luyện chính sách, đánh giá chính xác và xác minh nút thắt được thực hiện ngoại tuyến. Hệ thống không thực thi kỹ thuật tấn công hay áp dụng khắc phục lên thư mục đang chạy. Mọi khắc phục và việc thu thập lại sau đó đều do quản trị viên thực hiện thủ công.

Figure 3.?ph thể hiện việc triển khai theo vai trò. Mạng lab có kiểm soát gồm một domain controller Windows Server (AD DS) và các máy khách Windows đã gia nhập domain được ủy quyền, cùng các đối tượng thư mục, tư cách thành viên nhóm, ACL, GPO và phiên của chúng. SharpHound chạy trên một máy thu thập Windows đã gia nhập domain, dưới một tài khoản domain được ủy quyền, truy vấn domain controller và các máy khách được ủy quyền, và tạo ra ảnh chụp ZIP. Tệp ZIP được tải lên máy trạm phân tích chỉ dưới dạng dữ liệu; không có hành động nào được chạy trên domain đang hoạt động. Máy trạm phân tích là một máy duy nhất: trên đó, frontend, backend FastAPI và một worker cách ly, có giám sát dựng đồ thị NetworkX và MDP horizon hữu hạn, chạy Q-learning T2, Dijkstra, Myopic Greedy và DP, và thực hiện overview cấu trúc cùng xác minh nút thắt chính xác; dataset và kết quả được lưu kèm digest SHA-256 và xuất ra JSON, CSV hoặc Markdown. Mũi tên nét liền là luồng dữ liệu; mũi tên nét đứt là việc khắc phục và thu thập lại thủ công của quản trị viên, nằm ngoài RL-ADPath. Tên máy, địa chỉ hay số lượng máy không thuộc về phương pháp.

![Figure 3.?ph: Triển khai vật lý và luồng dữ liệu của RL-ADPath. Việc thu thập bằng SharpHound diễn ra trong lab AD có kiểm soát; dựng đồ thị, đánh giá chính sách và xác minh nút thắt chạy ngoại tuyến trên máy trạm phân tích. Khắc phục và thu thập lại là các hoạt động quản trị thủ công](fig:qa_fig11_physical_architecture)

### 3.2.2. Kiến trúc logic

Figure 3.?la thể hiện kiến trúc logic gồm năm tầng: trình bày, API và điều phối, dịch vụ phân tích, lõi khoa học, và lưu trữ cùng bằng chứng. Ứng dụng gồm một web backend, một web frontend và một worker phân tích cách ly; phân tích nặng không bao giờ chạy trong tiến trình web, và backend giám sát mỗi worker bằng giới hạn bộ nhớ và thời gian. Backend dùng Python 3.14, FastAPI và networkx; frontend dùng React, TypeScript và Cytoscape.js (phiên bản trong Table 34).

Luồng đầu-cuối có sáu giai đoạn: tiếp nhận và trích xuất dữ kiện AD; khảo sát cấu trúc toàn dataset và chọn task; dựng MDP và bốn chính sách; hotspot của chính sách và các ứng viên khắc phục; xác minh nút thắt chính xác; và lưu trữ, hiển thị và xuất kết quả. Hai loại đầu ra dễ bị nhầm. Phân tích occupancy và khắc phục xếp hạng các cạnh mà mỗi chính sách dùng; đây chỉ là ứng viên. Chỉ bộ xác minh nút thắt, vốn gỡ từng cạnh hành động trong mô hình trên một bản sao mới của mô hình, mới có thể tuyên bố một nút thắt. Kiến trúc logic đầy đủ được trình bày ở Appendix A, Figure 9.?ov, với các góc nhìn phóng to sáu giai đoạn ở Figures 9.?oc(a)–(c); tệp PNG độ phân giải đầy đủ và tệp Draw.io có thể chỉnh sửa được bàn giao cùng báo cáo.

![Figure 3.?la: Kiến trúc logic năm tầng của RL-ADPath](fig:qa_fig02_logical_system_architecture)

## 3.3. Thu thập dữ liệu và dựng dataset

**Các bộ thu thập lab.** Demo1 và Demo2 được thu thập từ lab AD có kiểm soát của nhóm (domain AD.RLADPATH.COM) bằng SharpHound 2.17.1.0 (phương thức thu thập Default và LoggedOn, tháng 11/2026); các đối tượng lab được cấp phát sao cho mỗi bộ đều có đường thay thế và nút thắt. Demo3 là bộ thu thập thứ ba của cùng domain với cùng phiên bản bộ thu thập (định dạng dữ liệu 6; dấu thời gian tệp 2026-11-14), gồm 29 người dùng, 11 máy tính, 90 nhóm, 16 GPO, 15 OU và 206 container; đây là bộ thu thập mà phân tích Automatic đã được chạy đầu-cuối. Một tệp định dạng SharpHound khác, VerifiedChoke v2, chỉ xuất hiện trong kết quả đã ghi của cổng sẵn sàng Demo; hồ sơ dựng nó không còn, nên nó không phải dataset của báo cáo này. Các bộ thu thập lab nhỏ, đã được xem nhiều lần trong quá trình phát triển và **không** phải là holdout.

**Dataset nghiên cứu (ADSynth V2).** ADSynth sinh đồ thị tấn công AD tuân theo mô hình quản trị phân tầng của Microsoft ở định dạng JSON tương thích BloodHound [11]. Dataset nghiên cứu được dựng từ một đồ thị ADSynth đã đóng băng (seed 20261107) với 387 nút và 1,702 cạnh. 80 cạnh trong số đó là các cạnh bổ sung có gắn nhãn, do bộ dựng dataset của dự án thêm vào để tạo các đường xuất phát của năm profile task (30 ACL, 30 MIXED, 15 GPO, 2 FULL và 3 cạnh nối tiếp), và một tài khoản dịch vụ được gán một service principal name tổng hợp cho đường KERBEROS. Vì vậy số đường thay thế theo profile một phần là sản phẩm của cách dựng này (Section 5.7). Dataset là **một đồ thị tổng hợp**: 41 task đã đăng ký, 21 task phát triển và 49 task OOS đều được lấy từ nó, và ba manifest xác suất của nó là ba lần lấy mẫu trên cùng các task, không phải ba môi trường.

**Tiếp nhận.** Bộ tiếp nhận chấp nhận một tệp nén ZIP do SharpHound hoặc một bộ sinh tương thích BloodHound tạo ra; SharpHound ghi các bộ thu thập thành các tệp JSON mà BloodHound nạp vào [15]. Dữ liệu tải lên được coi là không tin cậy: tệp nén phải là ZIP tối đa 128 MiB với tối đa 512 thành phần JSON thông thường, không mã hóa, và các bộ thu thập phải vượt qua kiểm tra lược đồ; nếu không, không có gì được lưu. Hai digest định danh một dataset (byte ZIP thô và nội dung chuẩn hóa), và cả hai được tính lại ở mỗi lần đọc. Các dữ kiện tuân theo ngữ nghĩa cạnh của BloodHound [14]: các principal với cờ enabled, SPN và LAPS, tư cách thành viên nhóm, ACE, phân quyền quản trị cục bộ, phiên, và GPO cùng các liên kết của chúng.

## 3.4. Tiền xử lý và mô hình hóa hành động AD

### 3.4.1. Đối tượng, quan hệ và loại hành động

BloodHound biểu diễn một môi trường AD thành một đồ thị có hướng gồm người dùng, nhóm, máy tính, domain, OU và GPO, với các cạnh cho quan hệ thành viên, đặc quyền và phiên [2], [14]. RL-ADPath phân biệt hai lớp quan hệ. **Quan hệ hành động**, như GenericAll, WriteDacl, AddMember, AdminTo và HasSession, là các đặc quyền mà kẻ tấn công có thể sử dụng và trở thành hành động của MDP. **Quan hệ hỗ trợ**, chủ yếu là MemberOf, quyết định một hành động có được bật hay không nhưng không bao giờ được thực thi; chúng bị loại khỏi tập hành động, bảng Q, d*, occupancy và các ứng viên nút thắt, và chỉ xuất hiện trong đồ thị task như ngữ cảnh. Figure 3.?mp (ở cuối mục này) minh họa sự phân biệt này và cách ánh xạ một ảnh chụp sang các thành phần MDP của Section 3.5 và 3.6.

Mô hình hành động sinh ra 12 loại hành động trong ba họ kỹ thuật (Table 2). Một quyền được tính khi người nắm giữ nó thuộc tập hiệu lực: các tài khoản đã kiểm soát, bao đóng thành viên của chúng, và người nắm giữ tổng hợp của các quyền do kẻ tấn công cấp. Liên kết GPO tôn trọng việc chặn kế thừa trừ khi được enforce. Mỗi kỹ thuật được trừu tượng hóa thành một hành động có kết quả ngẫu nhiên; các thông điệp giao thức không được mô phỏng.

Table 2: Các loại hành động của mô hình V4 với điều kiện kích hoạt (đã đơn giản hóa) và tác động

| Loại hành động | Họ | Điều kiện kích hoạt (người nắm giữ thuộc tập hiệu lực) | Tác động thêm vào trạng thái |
|---|---|---|---|
| ADD_MEMBER | ACL | AddMember, GenericAll, GenericWrite hoặc AddSelf trên một nhóm | quan hệ thành viên (member, group) |
| CONTROL_OBJECT (user) | ACL | GenericAll, ForceChangePassword hoặc AllExtendedRights trên một người dùng đang bật | tài khoản đã kiểm soát |
| CONTROL_OBJECT (computer, LAPS) | ACL / host | ReadLAPSPassword, AllExtendedRights hoặc GenericAll trên một máy tính có LAPS | máy được quản trị |
| KEY_CREDENTIAL_ACCESS | ACL | AddKeyCredentialLink trên một người dùng hoặc máy tính đang bật | tài khoản đã kiểm soát |
| GRANT_RIGHT | ACL | WriteDacl hoặc Owns, hoặc quyền chủ sở hữu sau khi chiếm quyền sở hữu | quyền tương đương GenericAll |
| TAKE_OWNERSHIP | ACL | WriteOwner trên một đối tượng chưa được sở hữu hoặc cấp quyền | đối tượng đã sở hữu |
| ADMIN_ACCESS | host | AdminTo (quản trị viên cục bộ) | máy được quản trị |
| HOST_IDENTITY | host | quản trị viên của một máy tính đang bật | tài khoản máy tính đã kiểm soát |
| SESSION_CREDENTIAL_ACCESS | host / credential | quản trị viên của một máy tính có phiên của một người dùng đang bật (HasSession) | tài khoản đã kiểm soát |
| KERBEROAST | Kerberos | người dùng đích đang bật với SPN đã xác minh; nguồn là tài khoản xuất phát [16] | tài khoản đã kiểm soát |
| CONTROL_GPO | GPO | GenericAll hoặc GenericWrite trên một GPO, hoặc một GPO đã được cấp quyền | GPO đã kiểm soát |
| MODIFY_GPO | GPO | một GPO đã kiểm soát nhưng chưa sửa đổi (trừu tượng hóa restricted groups) | GPO đã sửa đổi |
| GPO_APPLY_HOST | GPO | một GPO đã sửa đổi có phạm vi liên kết hiệu lực chứa một máy tính đang bật | máy được quản trị |

Table 3.?m liên hệ các loại hành động với MITRE ATT&CK. Một kỹ thuật chỉ được liệt kê khi trang ATT&CK của nó bao quát rõ ràng thao tác đó, và cột cuối liệt kê các sự kiện kiểm toán mà tài liệu BloodHound nêu cho từng cạnh [14]. Các nguồn này cho thấy phần lớn kỹ thuật để lại dấu vết, nhưng không nguồn nào cho xác suất bị phát hiện; MITRE ATT&CK mô tả kỹ thuật và nguồn dữ liệu phát hiện, không phải xác suất bằng số. Vì vậy mô hình không gán xác suất riêng theo kỹ thuật (Section 3.5.3).

Table 3.?m: Các loại hành động, kỹ thuật MITRE ATT&CK bao quát rõ ràng chúng [16], và bằng chứng kiểm toán được tài liệu hóa cho các cạnh BloodHound tương ứng [14]

| Loại hành động | Quan hệ | Kỹ thuật MITRE ATT&CK | Bằng chứng kiểm toán được tài liệu hóa |
|---|---|---|---|
| ADD_MEMBER | AddMember, GenericAll | T1098.007 Additional Local or Domain Groups | sự kiện 4728 trên DC |
| CONTROL_OBJECT | ForceChangePassword / GenericAll | T1098 Account Manipulation / chưa có ánh xạ đã xác minh | sự kiện 4724 / tùy cuộc tấn công |
| GRANT_RIGHT, TAKE_OWNERSHIP | WriteDacl, quyền chủ sở hữu, WriteOwner | chưa có ánh xạ đã xác minh | sự kiện 4670 và 4662 trên DC |
| KEY_CREDENTIAL_ACCESS | AddKeyCredentialLink | chưa có ánh xạ đã xác minh | sự kiện 5136 (cần SACL) và 4768 |
| ADMIN_ACCESS | AdminTo | T1021.002 SMB/Windows Admin Shares | sự kiện 4697 trên máy đích khi dùng PsExec |
| SESSION_CREDENTIAL_ACCESS | HasSession | T1003.001 LSASS Memory | EDR có thể phát hiện truy cập LSASS (không nêu mã sự kiện) |
| KERBEROAST | SPN trên người dùng đích | T1558.003 Kerberoasting | sự kiện 4769 (Section 2.1.4) |
| CONTROL_GPO, MODIFY_GPO, GPO_APPLY_HOST | GenericWrite trên một GPO; restricted groups | T1484.001 Group Policy Modification | không được nêu trong các nguồn đã trích dẫn |

![Figure 3.?mp: Ánh xạ một ảnh chụp AD sang MDP horizon hữu hạn (đồ thị minh họa; tên là giả định)](fig:qa_fig03_ad_graph_to_mdp_mapping)

### 3.4.2. Profile task, Goal A và việc dựng task

Nghiên cứu 615 lần chạy đánh giá năm profile task, mỗi profile che (mask) các họ kỹ thuật trước khi lấy mẫu manifest xác suất (Table 3). Các job Demo luôn dùng FULL_PROFILE.

Table 3: Các profile task

| Profile | Các họ kỹ thuật được bật | Sử dụng |
|---|---|---|
| ACL_PROFILE | Lạm dụng ACL cùng truy cập host/phiên | nghiên cứu 615 (10 task) |
| KERBEROS_PROFILE | Kerberoasting cùng các hành động cần để dùng tài khoản thu được | nghiên cứu 615 (10 task) |
| GPO_PROFILE | Kiểm soát, sửa đổi và áp dụng GPO cùng truy cập host/phiên | nghiên cứu 615 (10 task) |
| MIXED_PROFILE | Các họ ACL, Kerberos và GPO cùng lúc | nghiên cứu 615 (10 task) |
| FULL_PROFILE | cả 12 loại hành động | nghiên cứu 615 (1 task); mọi job Demo |

Mục tiêu của kẻ tấn công, *Goal A*, đạt được khi kẻ tấn công kiểm soát một **tài khoản người dùng đang bật** của domain đích mà bao đóng thành viên của nó (ảnh chụp cộng các quan hệ thành viên đã thêm) đến được nhóm Domain Admins của domain (RID 512). Chỉ kiểm soát bản thân đối tượng nhóm, hoặc một máy tính là thành viên của nhóm, là chưa đủ.

Bộ dựng task nhận các dữ kiện, tài khoản xuất phát, nhóm đích, digest của dataset, profile và seed của manifest. Nó cố định H = 8, dựng một lát cắt mục tiêu bảo thủ kèm chứng chỉ, che các họ ngoài profile, tìm witness ít hop nhất của Goal A trong H và phát lại nó trên mô hình không cắt. Sau đó nó liệt kê không gian hành động (mọi hành động hợp lệ ở một trạng thái nào đó đến được trong H) và lấy xác suất của chúng từ seed của manifest. Mọi lỗi đều trả về một trạng thái (“no path within horizon”, “goal already satisfied”) thay vì một task. Mỗi hành động có một định danh ổn định (một digest SHA-1 của nguồn, đích, loại và năng lực), nên cùng một hành động nhận cùng xác suất trong mọi lần chạy của một manifest và các trường hợp hòa được phân xử một cách tất định.

## 3.5. Đặt bài toán MDP

### 3.5.1. Trạng thái, hành động và horizon

Task là một MDP horizon hữu hạn; Q-learning và quy hoạch động là các phương pháp chuẩn cho MDP hữu hạn [10], và cách đặt bài toán MDP là một trong các họ mô hình Markov dùng cho phân tích đồ thị tấn công [17]:

$$ \mathcal{M}=(\mathcal{S},\mathcal{A},P,R,H),\ \ \  H=8 $$ (3.1)

Table 4 cố định ký hiệu dùng trong Chương 3–5.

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

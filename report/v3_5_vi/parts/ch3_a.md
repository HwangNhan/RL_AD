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

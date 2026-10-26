# KỊCH BẢN TRÌNH DIỄN LIVE DEMO NGHIỆM THU REVIEW 2 (RL-ADPath)

Tài liệu này cung cấp hướng dẫn thao tác, lệnh khởi động hệ thống và lời thoại thuyết trình chuẩn mực gồm 15 bước tuần tự phục vụ buổi báo cáo nghiệm thu Review 2 của đồ án:
**"Ứng dụng học tăng cường trong xác định nút thắt bảo mật môi trường Active Directory"** (RL-ADPath).

---

## 1. Lệnh Khởi Động Hệ Thống

Để chuẩn bị môi trường demo trước hội đồng, mở 2 cửa sổ terminal độc lập:

### Terminal 1: Khởi Động Backend API Server
```powershell
cd C:\Users\NguyenNhan\Desktop\A1
python -m uvicorn rladpath.api.service:app --host 127.0.0.1 --port 8000
```
- Xác nhận: Server phản hồi tại `http://127.0.0.1:8000/docs` với tiêu đề *RL-ADPath local research API*.

### Terminal 2: Khởi Động Frontend Live UI
```powershell
cd C:\Users\NguyenNhan\Desktop\A1\frontend
npm.cmd run dev
```
- Xác nhận: Ứng dụng Vite sẵn sàng tại `http://localhost:5173`. Mở trình duyệt Chrome/Edge truy cập địa chỉ này.

### Lưu ý: kiểm tra process/port cũ còn sót trước khi demo
`vite.config.ts` đặt `server.strictPort = true`: nếu cổng 5173 đang bị chiếm (ví dụ một dev server cũ còn sót từ phiên trước), `npm run dev` sẽ **báo lỗi rõ ràng và dừng** thay vì tự âm thầm chuyển sang 5174+ — vì backend chỉ cho CORS từ đúng `localhost:5173`/`127.0.0.1:5173`. Nếu gặp lỗi "Port 5173 is in use":
1. Kiểm tra process nào đang giữ cổng (PowerShell): `Get-NetTCPConnection -LocalPort 5173 -State Listen | Select-Object OwningProcess` rồi `Get-Process -Id <PID>`.
2. Tương tự với backend ở cổng 8000.
3. Tự đóng cửa sổ terminal cũ đó (hoặc dừng tiến trình đó) trước khi mở lại — tài liệu này **không** khuyến nghị chạy script tự động kill process, vì có thể dừng nhầm một tiến trình khác của người dùng.

---

## 2. Kịch Bản 15 Bước Demo Chi Tiết

### Bước 1: Giới Thiệu Cấu Trúc Đồ Thị AD Và Hai Kịch Bản Nghiên Cứu
- **Thao tác**: Trên giao diện, mở trang **Tổng quan** (`/overview`).
- **Lời thuyết trình**:
  > *"Kính thưa Hội đồng, hệ thống RL-ADPath của nhóm xây dựng nhằm giải quyết bài toán mô hình hóa dữ liệu trích xuất từ Active Directory thực tế (thu thập bởi SharpHound) sang môi trường học tăng cường (RL) để phân tích đường tấn công và xác định các nút thắt bảo mật then chốt. Thực nghiệm tập trung vào 2 kịch bản chính: (1) Lạm dụng quyền điều khiển danh mục qua ACE AddMember và (2) Khai thác yêu cầu vé dịch vụ Kerberos TGS (Kerberoasting)."*

### Bước 2: Chọn Snapshot Mốc Cơ Sở (A3 Baseline)
- **Thao tác**: Vào trang **Nguồn dữ liệu** (`/data-sources`), tìm bộ dữ liệu `A3 – Baseline` và nhấn nút **Chọn bộ dữ liệu**.
- **Lời thuyết trình**:
  > *"Đầu tiên, chúng em nạp snapshot mốc cơ sở A3 Baseline với mã băm SHA-256 đã được kiểm tra tính toàn vẹn tuyệt đối. Đây là trạng thái mạng lab ban đầu khi chưa cấu hình các quyền leo thang đặc quyền thử nghiệm."*

### Bước 3: Chỉ Ra Baseline Chưa Có ACE / SPN Thử Nghiệm
- **Thao tác**: Chuyển sang trang **Đường tấn công** (`/path-analysis`). Điểm bắt đầu chọn `NHAN2.USER`, mục tiêu chọn `GG_A3_ACL_TARGET`. Nhấn **Tải kết quả**.
- **Lời thuyết trình**:
  > *"Như Hội đồng có thể quan sát, trên snapshot Baseline, thuật toán tìm kiếm báo trạng thái `unreachable` (không thể tiếp cận). Tài khoản người dùng nhan2.user hoàn toàn không có quyền ghi thành viên vào nhóm đích, và tài khoản dịch vụ sql cũng chưa hề được đăng ký SPN."*

### Bước 4: Chọn Snapshot ACL Abuse
- **Thao tác**: Quay lại **Nguồn dữ liệu**, chọn bộ dữ liệu `A3 – ACL Abuse`.
- **Lời thuyết trình**:
  > *"Tiếp theo, chúng em chuyển sang snapshot A3 ACL Abuse, nơi quản trị viên đã cấu hình một quyền bất thường trong thực tế."*

### Bước 5: Giải Thích Quyền AddMember Quan Sát Được
- **Thao tác**: Chuyển sang **Đồ thị tấn công** (`/attack-graph`), nhấp vào liên kết quan hệ giữa `nhan2.user` và `GG_A3_ACL_Target`.
- **Lời thuyết trình**:
  > *"Hệ thống bóc tách chính xác từ tệp groups.json bản ghi thể hiện quyền AddMember của nhan2.user trên nhóm GG_A3_ACL_Target. Dữ liệu này được chuyển hóa thành hành động mô hình ADD_MEMBER với tiền điều kiện và hiệu ứng rõ ràng."*

### Bước 6: Thiết Lập Tác Vụ Mục Tiêu Thành Viên (`MEMBERSHIP_REACHED`)
- **Thao tác**: Mở trang **Huấn luyện RL** (`/rl-training`). Chọn Entry: `NHAN2.USER`, Target: `GG_A3_ACL_TARGET`, Mục tiêu: `MEMBERSHIP_REACHED`.
- **Lời thuyết trình**:
  > *"Điểm mấu chốt ở đây là hệ thống phân định rạch ròi giữa quyền thành viên và quyền kiểm soát đối tượng. Mục tiêu ở đây là MEMBERSHIP_REACHED, không chấp nhận OBJECT_CONTROL vì người dùng chỉ được thêm vào nhóm chứ không có quyền xóa hay sửa cấu trúc đối tượng nhóm."*

### Bước 7: Chạy Huấn Luyện RL, So Sánh BFS Và Replay Kiểm Chứng
- **Thao tác**: Nhấn nút **Bắt đầu phân tích**. Đợi tiến trình chạy xong (khoảng vài giây) và xem bảng kết quả.
- **Lời thuyết trình**:
  > *"Sau khi chạy, cả Q-learning và BFS đều tìm ra đường đi 1 bước đạt mục tiêu. Chuỗi hành động này được kiểm chứng thành công 100% bằng bộ diễn tập Replay độc lập trên transition engine."*

### Bước 8: Xem Ứng Viên Nút Thắt Và Mô Phỏng Can Thiệp Khắc Phục
- **Thao tác**: Chuyển sang mục **Ứng viên nút thắt** và **Mô phỏng khắc phục** (`/remediation`).
- **Lời thuyết trình**:
  > *"Hệ thống tự động trích xuất ứng viên nút thắt là quyền AddMember. Khi mô phỏng can thiệp gỡ bỏ quyền này trên bản sao đồ thị in-memory, đồ thị gốc giữ nguyên 100% và trạng thái tìm kiếm sau can thiệp chuyển ngay sang unreachable (bị chặn hoàn toàn), xác nhận đây là nút thắt then chốt của kịch bản."*

### Bước 9: Chọn Snapshot Kerberoast
- **Thao tác**: Quay lại **Nguồn dữ liệu**, chọn bộ dữ liệu `A3 – Kerberoast/TGS`.
- **Lời thuyết trình**:
  > *"Chúng em chuyển sang kịch bản thứ hai: A3 Kerberoast."*

### Bước 10: Giải Thích SPN Và Mục Tiêu `TGS_ACQUIRED`
- **Thao tác**: Vào **Đường tấn công**, chọn Entry: `NHAN2.USER` (hoặc `DUNG.ADMIN`), Target: `SVC_SQL`.
- **Lời thuyết trình**:
  > *"Dữ liệu SharpHound users.json ghi nhận thuộc tính hasspn=true với SPN của dịch vụ MSSQL. Hành động mô hình KERBEROAST được kích hoạt với mục tiêu TGS_ACQUIRED."*

### Bước 11: Chạy Tác Vụ Lấy Vé Kerberos TGS
- **Thao tác**: Nhấn tải/chạy phân tích kịch bản Kerberoasting. Xem chuỗi hành động được tìm thấy.
- **Lời thuyết trình**:
  > *"Agent thực hiện yêu cầu vé dịch vụ TGS thành công, và vé được lưu trữ vào tập obtained_tickets của trạng thái."*

### Bước 12: Nhấn Mạnh Ranh Giới Ngữ Nghĩa: Không Tự Ý Suy Diễn Chiếm Quyền Tài Khoản
- **Thao tác**: Chỉ vào phần giải thích trạng thái (`ResultContext`).
- **Lời thuyết trình**:
  > *"Chúng em đặc biệt nhấn mạnh ranh giới ngữ nghĩa: Việc lấy được vé TGS tuyệt đối không đồng nghĩa với việc chiếm đoạt tài khoản svc_sql. Hệ thống kiên quyết không tự ý suy diễn việc bẻ khóa mật khẩu offline từ snapshot tĩnh, bảo đảm tính trung thực học thuật."*

### Bước 13: So Sánh Snapshot Restored Với Baseline (Đánh Giá Hoàn Nguyên Hai Lớp)
- **Thao tác**: Mở trang **Báo cáo thực nghiệm** (`/reports`), xem phần đánh giá Rollback.
- **Lời thuyết trình**:
  > *"Khi chuyển sang snapshot A3 Restored, hệ thống đối chiếu qua hai lớp độc lập: Lớp ngữ nghĩa xác nhận cả quyền AddMember lẫn thuộc tính SPN thử nghiệm đều đã bị loại bỏ hoàn toàn trong phạm vi khảo sát (probes_restored_in_scope). Về mặt bằng chứng vận hành, toàn bộ dữ liệu sinh bằng code trước đây đã được thu hồi sang thư mục test với nhãn synthetic fixture và production importer từ chối tiếp nhận; hệ thống ghi nhận đúng trạng thái là not_independently_verified. Do có sự sai khác trong tập người dùng và máy tính giữa các lần thu thập SharpHound, hệ thống ghi nhận trạng thái hoàn nguyên chính thức là inconclusive_collection_mismatch và từ chối tuyên bố hoàn nguyên toàn miền (global_rollback_claim = false) nhằm bảo đảm liêm chính khoa học cao nhất."*

### Bước 14: Trình Diễn Benchmark Security-Aware: Q-Learning Thắng Có Căn Cứ Khoa Học
- **Thao tác**: Mở trang **Thực nghiệm và Bằng chứng** (`/research?focus=So sánh thuật toán`) hoặc mở tệp `outputs/review2_final/FINAL_ACCEPTANCE.json`.
- **Lời thuyết trình**:
  > *"Do dữ liệu A3 thật chỉ là bài toán 1 bước dùng để xác thực đường ống, để chứng minh Q-learning thực sự học được chính sách thích nghi, chúng em đã xây dựng mô hình MDP Security-Aware V2 độc lập với hàm thưởng R3_SECURITY_AWARE_V1 và đánh giá trên 30 seeds final test đã khóa.
  >
  > Kết quả đạt 100% cả 9 tiêu chí nghiệm thu (9 Acceptance Gates):
  > 1. Q-learning đạt Mean Return 93.00, vượt trội so với baseline tốt nhất BFS-hop (85.03).
  > 2. Khoảng tin cậy 95% của chênh lệch đi cặp là [+5.61, +10.33], hoàn toàn dương và loại trừ giá trị 0.
  > 3. Tỷ lệ thắng đạt 27/30 seeds (90%).
  > 4. Điểm tổng hợp Composite Score của Q-learning đạt 0.6489, cao nhất toàn bảng so với 0.5163 của Dijkstra và 0.4989 của BFS.
  >
  > Cơ chế thắng ở đây có căn cứ khoa học rõ ràng: BFS và Dijkstra chọn Đường A vì ngắn hơn (2 bước) và chi phí tĩnh thấp hơn (2.0), nhưng trong môi trường có giám sát, Đường A có xác suất phát hiện cao (50%) và dễ thất bại, kéo return của planner xuống 85.0. Q-learning học được rằng đi theo Đường B (3 bước, chi phí 3.6) bí mật hơn (phát hiện chỉ 3%, thành công 99%) mang lại lợi nhuận kỳ vọng cao hơn nhiều (93.0). Nhóm xin khẳng định rõ: BFS vẫn toán học tối ưu số bước, Dijkstra vẫn tối ưu chi phí tĩnh, và Q-learning vượt trội về khả năng tối ưu hóa an toàn và sống sót."*

### Bước 15: Trình Bày Giới Hạn Của Đồ Án Và Hướng Phát Triển
- **Thao tác**: Chuyển về trang **Thông tin hệ thống** (`/architecture`).
- **Lời thuyết trình**:
  > *"Cuối cùng, nhóm xin báo cáo trung thực các giới hạn hiện tại: Đồ án tập trung vào phân tích cấu trúc quan quyền AD tĩnh, các tham số bảo mật của benchmark là giả định thứ tự được thiết kế kiểm soát chứ chưa phải đo đạc từ SIEM doanh nghiệp thực tế; bảng Q dạng bảng gắn với SID cụ thể và cần huấn luyện lại khi sang đồ thị mới; và mô phỏng can thiệp diễn ra an toàn trên bộ nhớ RAM chứ không can thiệp trực tiếp vào Domain Controller thật. Chúng em xin chân thành cảm ơn quý Thầy Cô trong Hội đồng và sẵn sàng lắng nghe câu hỏi đóng góp!"*

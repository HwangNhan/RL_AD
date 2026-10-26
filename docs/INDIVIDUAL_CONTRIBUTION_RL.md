# BÁO CÁO ĐÓNG GÓP CÁ NHÂN: PHỤ TRÁCH PHẦN HỌC TĂNG CƯỜNG (RL) VÀ PHÂN TÍCH NÚT THẮT BẢO MẬT

- **Họ và tên sinh viên**: [Tên sinh viên phụ trách phần RL]
- **Đề tài**: *“Ứng dụng học tăng cường trong xác định nút thắt bảo mật môi trường Active Directory”* (RL-ADPath)
- **Phạm vi trách nhiệm trong nhóm**: Phụ trách toàn bộ phần Học tăng cường (Reinforcement Learning), chuyển đổi mô hình dữ liệu đồ thị, kiểm chứng thuật toán, phân tích nút thắt, mô phỏng can thiệp, backend API và giao diện hiển thị kết quả nghiên cứu.

---

## 1. Tóm Tắt Các Hạng Mục Công Việc Đã Thực Hiện Độc Lập

Tôi chịu trách nhiệm thiết kế, lập trình, kiểm thử và viết tài liệu kỹ thuật cho toàn bộ chu trình xử lý lõi (Core Pipeline) của đồ án:

```
SharpHound ZIP
  → Kiểm tra toàn vẹn và chuẩn hóa dữ liệu
  → Xây dựng Attack Graph (NetworkX MultiDiGraph)
  → Trích xuất Action Catalog
  → Thiết kế môi trường mô phỏng RL (ADState & AttackPathEnv)
  → Huấn luyện Q-Learning dạng bảng
  → Đánh giá chính sách tham lam (Greedy Policy Evaluation)
  → Kiểm chứng độc lập bằng Replay
  → Đối chiếu chuẩn mực với Bounded BFS và Dijkstra
  → Trích xuất ứng viên nút thắt bảo mật (Choke Point Extraction)
  → Mô phỏng can thiệp khắc phục và tìm đường thay thế (Remediation & Alternative Paths)
  → Xây dựng RESTful API và giao diện người dùng tương tác Live UI
```

---

## 2. Chi Tiết Các Đóng Góp Kỹ Thuật Chính

### 2.1. Chuẩn Hóa Dữ Liệu SharpHound Và Xây Dựng Đồ Thị Năng Lực
- **Module phụ trách**: `src/rladpath/data/`, `src/rladpath/graph/`.
- **Đóng góp**:
  - Viết bộ nạp và kiểm tra mã băm SHA-256 đối chiếu với `manifest.yaml` của 4 snapshot A3 và các file upload từ SharpHound.
  - Xây dựng đồ thị đa cạnh `NetworkX MultiDiGraph` biểu diễn đầy đủ các quan hệ bảo mật thực tế: `MemberOf`, `AdminTo`, `ACLCapability`, `DCSyncCapability`, `HasSPN`.
  - Bảo toàn 100% tính nguyên vẹn của dữ liệu gốc, không sửa đổi bất kỳ tệp JSON/ZIP nào của Active Directory.

### 2.2. Mô Hình Hóa Trạng Thái (`ADState`) Và Ngữ Nghĩa Bảo Mật AD
- **Module phụ trách**: `src/rladpath/env/attack_path_env.py`.
- **Đóng góp**:
  - Thiết kế cấu trúc trạng thái 4 thành phần bất biến: `ADState(controlled_principals, obtained_tickets, added_memberships, remaining_steps)`.
  - **Thiết lập hai ranh giới ngữ nghĩa bảo mật quan trọng**:
    1. `ADD_MEMBER`: Chỉ thêm quan hệ vào `added_memberships` để kế thừa quyền bắc cầu; tuyệt đối không coi là chiếm quyền đối tượng nhóm (`Membership != Object Control`).
    2. `KERBEROAST`: Chỉ ghi nhận vé TGS vào `obtained_tickets`; tuyệt đối không coi là chiếm quyền tài khoản dịch vụ (`Ticket != Account Control`). Loại trừ việc tự ý suy diễn bẻ khóa mật khẩu offline từ snapshot tĩnh.
  - Cung cấp hàm chuyển trạng thái thuần túy (`pure transition`) phục vụ lập kế hoạch và suy luận mà không làm biến đổi môi trường.

### 2.3. Thiết Kế Hợp Đồng Phần Thưởng `R1_GOAL_STEP_V1`
- **Module phụ trách**: `src/rladpath/rewards.py`.
- **Đóng góp**:
  - Chuẩn hóa hợp đồng thưởng với các trọng số: Goal (+100.0), Step (-1.0), Dead End (-10.0), Invalid Action (-5.0).
  - Cài đặt cơ chế phân nhánh độc quyền (exclusive branching) và hàm kiểm toán `reward_breakdown()` tách bạch các thành phần thưởng phạt.
  - Phân định rõ ràng: Hàm thưởng chỉ là mục tiêu thiết kế toán học định hướng policy, không tự tiện đánh đồng với xác suất bị phát hiện của SIEM hay mức độ rủi ro đo lường từ log thực tế.

### 2.4. Thuật Toán Q-Learning Và Thí Nghiệm Đa Seed
- **Module phụ trách**: `src/rladpath/agents/qlearning.py`, `scripts/run_review2_experiments.py`.
- **Đóng góp**:
  - Cài đặt thuật toán Tabular Q-learning với bảng Q thưa dạng băm, chiến lược $\epsilon$-greedy suy giảm.
  - Thiết kế cơ chế đánh giá chính sách đóng băng (Frozen-Q read-only greedy evaluation với $\epsilon = 0$).
  - Triển khai thí nghiệm kiểm định đa seed (5 seeds độc lập: 42, 43, 44, 45, 46) chứng minh Q-learning học cách tránh ngõ cụt và ưu tiên đường ngắn nhất với độ ổn định tuyệt đối (100% thành công, độ lệch chuẩn chiều dài bằng 0).

### 2.5. Đối Chuẩn Công Bằng Với BFS Và Dijkstra
- **Module phụ trách**: `src/rladpath/planning.py`.
- **Đóng góp**:
  - Xây dựng giải thuật BFS và Dijkstra có giới hạn tài nguyên (`max_states=2000`, 1.0s timeout) chạy trên cùng không gian trạng thái `ADState`.
  - Thiết lập cơ chế kiểm tra lỗi nhất quán (`consistency_error`) đảm bảo Q-learning không bao giờ cho đường ngắn hơn mốc tối ưu toán học của BFS.
  - Phân tích khách quan hai góc nhìn: One-shot analysis (BFS/Dijkstra nhanh hơn) và Repeated policy inference (Q-table suy luận nhanh hơn).

### 2.6. Phân Tích Nút Thắt Bảo Mật Và Mô Phỏng Can Thiệp Khắc Phục
- **Module phụ trách**: `src/rladpath/review2.py`.
- **Đóng góp**:
  - Xây dựng pipeline đánh giá ứng viên nút thắt độc lập cho mọi đường đi.
  - Triển khai mô phỏng can thiệp trên bản sao đồ thị in-memory (`graph clone`), bảo đảm đồ thị gốc bất biến 100%.
  - Phát hiện và phân tích hiện tượng đường tấn công vòng thay thế (`alternative paths`), làm rõ ranh giới giữa một can thiệp chặn cục bộ trong horizon hẹp với một vết cắt toàn domain.

### 2.7. Xây Dựng RESTful API Và Giao Diện Trực Quan Hóa (Live UI)
- **Module phụ trách**: `src/rladpath/api/`, `frontend/src/`.
- **Đóng góp**:
  - Xây dựng API FastAPI hỗ trợ quản lý tác vụ bất đồng bộ, xử lý tự động khi tiến trình bị gián đoạn (marked as `interrupted`), cơ chế tải artifact bảo mật theo allowlist.
  - Phát triển giao diện React + Cytoscape hỗ trợ trực quan hóa đồ thị tấn công theo lớp, hiển thị chi tiết tiền điều kiện/hiệu ứng của từng hành động, và tách biệt minh bạch giữa kết quả Live API với kết quả đã lưu.

---

## 3. Danh Mục Các Tệp Mã Nguồn Và Tài Liệu Đã Trực Tiếp Tạo/Hoàn Thiện

### Mã Nguồn Backend & Thuật Toán
1. `src/rladpath/env/attack_path_env.py`: Môi trường `AttackPathEnv` và cấu trúc `ADState`.
2. `src/rladpath/rewards.py`: Hợp đồng thưởng `R1_GOAL_STEP_V1` và kiểm toán phân rã.
3. `src/rladpath/review2.py`: Giải thích chuyển đổi dữ liệu và đánh giá ứng viên nút thắt.
4. `src/rladpath/planning.py`: Bounded BFS và Dijkstra planners.
5. `src/rladpath/agents/qlearning.py`: Tabular Q-learning agent.
6. `src/rladpath/api/service.py`: RESTful API backend và quản lý job.
7. `scripts/survey_a3_tasks.py`: Script khảo sát định lượng độ khó 4 snapshot A3.
8. `scripts/run_review2_experiments.py`: Script thực nghiệm đa seed hai lớp A/B.
9. `scripts/compare_review2_snapshots.py`: Script so sánh ngữ nghĩa và kiểm tra hoàn nguyên.

### Giao Diện Frontend
1. `frontend/src/state/LiveProvider.tsx`: Context quản lý phiên làm việc Live thống nhất.
2. `frontend/src/components/UploadWorkspace.tsx`: Giao diện cấu hình và hiển thị Reward R1.
3. `frontend/src/pages/PathAnalysisPage.tsx`: Giao diện đọc chuỗi hành động và giải thích ngữ nghĩa.
4. `frontend/src/pages/AttackGraphPage.tsx`: Giao diện đồ thị tấn công Cytoscape.

### Tài Liệu Khoa Học & Nghiên Cứu
1. `docs/REVIEW2_DATA_TO_RL.md`: Bản giải thích chuyển đổi dữ liệu SharpHound sang RL.
2. `docs/A3_TASK_SURVEY.md`: Báo cáo khảo sát định lượng độ khó tác vụ A3.
3. `docs/REWARD_AUDIT_A3.md`: Kiểm định hợp đồng hàm thưởng R1.
4. `docs/QL_LEARNING_EVIDENCE.md`: Bằng chứng thực nghiệm Q-learning học lựa chọn.
5. `docs/ALGORITHM_COMPARISON_REVIEW2.md`: So sánh công bằng Q-learning, BFS, Dijkstra.
6. `docs/RL_CHOKE_POINT_CONTRIBUTION.md`: Đánh giá đóng góp riêng của RL cho nút thắt.
7. `docs/REVIEW1_FEEDBACK_CLOSURE.md`: Ma trận đối chiếu đóng nhận xét Review 1.
8. `docs/CHAPTER_3_TECHNICAL_INPUT.md`: Nội dung kỹ thuật cho Chương 3 báo cáo.
9. `docs/CHAPTER_4_EXPERIMENTAL_INPUT.md`: Nội dung thực nghiệm cho Chương 4 báo cáo.
10. `docs/REVIEW2_DEMO_SCRIPT.md`: Kịch bản trình diễn Live Demo Review 2.

---

## 4. Cam Kết Về Tính Liêm Chính Học Thuật

Tôi cam kết toàn bộ dữ liệu, bảng biểu và kết quả phân tích trong báo cáo đều được trích xuất từ các lần chạy thực tế của hệ thống phần mềm (được lưu tại thư mục `outputs/review2_current/`). Không có bất kỳ số liệu nào được làm giả, không có quyền hay cạnh ảo nào được thêm vào dữ liệu Active Directory thực tế của A3, và mọi nhận định khoa học đều phản ánh đúng bản chất toán học và phạm vi thực nghiệm.

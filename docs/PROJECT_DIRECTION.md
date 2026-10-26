# TÀI LIỆU ĐỊNH HƯỚNG KỸ THUẬT VÀ KIỂM SOÁT TIẾN ĐỘ: DỰ ÁN RL-ADPATH

> Cập nhật: 2026-10-20 (A1-7 Learnability & Amortized Benchmark Direction)  
> Vai trò: Kênh CHAT giữ định hướng kỹ thuật & QA; Kênh IDE triển khai code & chạy test.  
> Phiên bản gốc tham chiếu: A1(7)

---

## 1. MỤC TIÊU CỐT LÕI VÀ BÀI TOÁN KHOA HỌC

1. **Bản chất bài toán**:
   - Q-learning học chuỗi hành động có điều kiện (conditional action sequence) để đạt mục tiêu với chi phí tối thiểu trên không gian trạng thái đầy đủ.
   - Tuyệt đối **không chuyển thành bài toán né EDR/giám sát** khi chưa có dữ liệu xác suất phát hiện thực tế có kiểm chứng.
   - Không gian trạng thái $S_t$ phải phản ánh đầy đủ: quyền kiểm soát (`controlled_principals`), quan hệ thành viên thay đổi (`added_memberships`), vé Kerberos/khả năng (`obtained_tickets`) và số bước còn lại (`remaining_steps`).
   - BFS và Dijkstra chạy trên **chính xác cùng không gian trạng thái MDP**, không dùng đồ thị đơn giản hóa để tạo chiến thắng giả tạo cho RL.

2. **Cấu trúc phần thưởng khoa học (Reward Formulation)**:
   $$r_t = R_g \mathbf{1}_{\text{đạt mục tiêu lần đầu}} - \lambda_c c(s_t, a_t) + \gamma\Phi(s_{t+1}) - \Phi(s_t)$$
   - Thưởng mục tiêu $R_g$: Chỉ cấp khi bộ kiểm tra mục tiêu (goal validator) xác nhận hợp lệ.
   - Chi phí hành động $c(s_t, a_t)$: Mặc định 1 cho mỗi hành động (unit cost) nếu chưa có dữ liệu đo lường chi phí phân biệt.
   - Tín hiệu định hình tiềm năng $\Phi$ (*Potential-based reward shaping*): Giảm độ thưa của phần thưởng nhưng bắt buộc tuân thủ định lý bảo toàn chính sách tối ưu (Ng et al., 1999). Nếu dùng thông tin tính toán trước (precomputed), phải công khai và tính cả chi phí vào preprocessing.
   - **Đánh giá cuối cùng**: Luôn đo bằng chi phí/mục tiêu gốc, không dùng điểm thưởng đã định hình ($\Phi$) để tuyên bố chất lượng cao hơn.

3. **Ưu thế kiểm chứng được: Chi phí truy vấn sau huấn luyện (Amortized Query Cost)**:
   - Công thức đo đạc so sánh:
     $$T_{\text{RL}}(N) = T_{\text{train}} + N \cdot T_{\text{eval}}$$
     so với chi phí tìm kiếm lặp lại của baseline:
     $$T_{\text{baseline}}(N) = \sum_{i=1}^N T_{\text{search}, i}$$
   - Báo cáo rõ điểm hòa vốn $N^*$ (số truy vấn cần thiết để bù đắp chi phí huấn luyện $T_{\text{train}}$ ban đầu).
   - Không so sánh 1 lần inference của RL với toàn bộ thời gian tìm kiếm của BFS/Dijkstra khi bỏ qua $T_{\text{train}}$.

4. **Kiểm chứng nút thắt an ninh (Choke Points)**:
   - Các đường đi do RL sinh ra chỉ đóng vai trò **đề xuất (proposal)** ứng viên.
   - **Kết luận an ninh** bắt buộc phải đến từ việc can thiệp ngữ nghĩa trên **bản sao đồ thị (graph clone)**: kiểm tra xem mục tiêu có bị chặn thật không, còn đường thay thế không, ảnh hưởng bao nhiêu cặp entry–target.

5. **Phân định dữ liệu**:
   - **A3**: Giữ nguyên 4 snapshot thực nghiệm lab (100% hash SHA-256) để kiểm chứng semantics và rollback.
   - **ADSynth**: Bộ dữ liệu tổng hợp lớn dùng để phát triển, tối ưu thực thi và benchmark quy mô.

---

## 2. LỘ TRÌNH 5 GIAI ĐOẠN CỐ ĐỊNH

- [x] **Giai đoạn 1 — Correctness**: Import/provenance, state/action/goal contract, replay, nullable oracle, clone intervention. (PASS)
- [x] **Giai đoạn 2 — Hiệu năng thực thi ADSynth**: Profile, index `_actions_by_source`, bounded cache, early break greedy reduction. Pipeline tăng tốc 3.44x. (PASS)
- [ ] **Giai đoạn 3 — Khả năng học (Learnability & Exploration)**: Cải thiện chiến lược thăm dò, giảm epsilon theo tiến độ học, xử lý action no-op / chuỗi lặp, thử nghiệm potential shaping $\Phi$.
- [ ] **Giai đoạn 4 — Benchmark khấu hao & Nghiên cứu**: Đo $T_{\text{RL}}(N)$, xác định điểm hòa vốn $N^*$, tổng hợp đa hạt giống (seed matrix), kiểm chứng nút thắt trên clone.
- [ ] **Giai đoạn 5 — UI và Demo hoàn chỉnh**: Demo trọn vẹn luồng từ Upload ZIP SharpHound đến trực quan hóa Kill-Chain, so sánh hiệu năng và đề xuất nút thắt.

---

## 3. QUY TẮC PHỐI HỢP CHAT VÀ IDE

- **Phiên CHAT**: Giữ vững định hướng phương pháp luận, phản biện khoa học, kiểm tra artifact, ban hành acceptance gate, giao đúng 1 gói việc mỗi lượt. Mặc định không can thiệp code khi IDE đang triển khai.
- **Phiên IDE**: Thực thi gói việc, thay đổi code có đối chứng (ablation), đo đạc số liệu thô, sinh test tương đương và lập báo cáo bàn giao.

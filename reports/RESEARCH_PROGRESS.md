# Kết quả nghiên cứu sau Progress Check

## 1. Huấn luyện và đánh giá đã chạy

Hai model được huấn luyện riêng với seed 42, 30.000 bước yêu cầu,
30.720 bước thực tế. Đánh giá mỗi chính sách trên 1.000 episode,
seed 10000–10999. Đây là một training seed, chưa phải đánh giá độ ổn định
qua nhiều lần huấn luyện độc lập.

| Dataset | Chính sách | Tỷ lệ thắng | CI 95% | Reward trung bình | Bước trung bình khi thắng |
|---|---|---:|---|---:|---:|
| synthetic | PPO / random / Dijkstra | 90,2% | 88,20–91,89% | +75,89 | 5 |
| scored | PPO / random / Dijkstra | 0,5% | 0,214–1,165% | -103,11 | 5 |

Không có timeout; số lần Phishing tối đa bằng 1. Các chính sách cho kết quả
giống nhau vì mỗi trạng thái trên chuỗi tiến triển chỉ có một hành động hợp lệ.
Thắng trên synthetic nhận +95; trung bình thấp hơn vì Phishing có xác suất
phát hiện 0,10. Scored có xác suất sống sót lý thuyết
`0.9 * 0.84 * 0.36 * 0.04 * 0.32 = 0.003483648` (0,348%).
Exploitability chỉ điều chỉnh reward, không được nhân vào xác suất này.

Kết luận: lỗi đứng yên đã được khắc phục bởi mask, chưa có bằng chứng PPO
vượt random/Dijkstra hoặc học được lựa chọn tàng hình trên graph này.

## 2. Dijkstra và choke point

Đường node tĩnh Internet → Workstation → Server → Domain_Controller thiếu
các bước tự nối để thu credential và nâng quyền. Vì vậy benchmark chính dùng
Dijkstra chi phí mỗi hành động bằng 1 trên graph trạng thái MDP, giữ nguyên
prerequisite. Không gọi đường node tĩnh là một tấn công khả thi.

Đường khả thi: Phishing → Kerberoasting → Service Account Logon →
Credential Access → DCSync. Không tối ưu rủi ro trong baseline Dijkstra.

Đã loại thử từng cặp cạnh và hai nút trung gian Workstation, Server rồi tìm lại
đường trên toàn bộ không gian trạng thái có thể đạt. Trong graph nhỏ này, loại
bất kỳ một trong năm cặp cạnh hoặc một trong hai nút trung gian đều chặn mục tiêu.
Loại một cặp cạnh chặn mọi kỹ thuật trên cặp đó, đúng semantics của active_edges.

Mức giảm khả năng đạt mục tiêu theo cấu trúc là 100% cho **một kịch bản entry/goal
này**; không phải cải thiện 100% an ninh doanh nghiệp. Các cut không cộng dồn.
Việc tìm lại đường cho phép mọi chính sách đổi hướng; mạnh hơn chỉ thử model cũ.
Giới hạn 50.000 trạng thái: nếu vượt thì báo lỗi, không khẳng định đã tìm cut.
Reachability cấu trúc không áp dụng giới hạn 50 lượt; trên graph hiện tại đường
dài 5 bước nên không có khác biệt. Cần bổ sung horizon khi phân tích graph lớn.

## 3. Pipeline AD lớn và phần còn chờ

`prepare_ad_graph.py` chuẩn hóa sample hiện có thành NetworkX MultiDiGraph:
241 đối tượng, 188 quan hệ, 57 đối tượng cô lập. ANY_DOMAIN_USER được mở rộng
thành 176 user Enabled, là giả định công khai. Quan hệ MemberOf giữ đúng chiều
user → group; không suy ngược group → chiếm mọi member. Không tự sinh cạnh.

Entry chẩn đoán j.nguyen@CORP.LOCAL chưa có đường node tới cả hai DC.
Entry này chưa được chọn làm cấu hình huấn luyện. File nguồn là sample giả lập,
không phải bằng chứng đã tích hợp một AD lab thực tế.

Chưa xuất `datasets/ad_graph_expanded.json` chạy RL vì còn thiếu:

- Entry, quyền/credential ban đầu, goal semantics được thống nhất.
- Mapping prerequisite/effect của mỗi quan hệ, nhất là HasSPN và delegation.
- Bằng chứng replication rights để mô hình DCSync; AdminTo không đủ để suy ra.
- GPO scope và quan hệ ACL/session/admin để xác lập các đường thay thế.
- Credential gắn với identity; các flag credential toàn cục hiện tại có thể
  cấp quá rộng khi chuyển sang graph nhiều tài khoản.

Đã xuất graph chuẩn hóa và audit bàn giao; không liên hệ Thành viên 2 tự động.
Chưa đánh giá scalability RL hoặc tạo kết quả giả cho graph lớn.

## Chạy lại

```bash
python train_maskable_ppo.py --output-dir runs/synthetic_progress
python train_maskable_ppo.py --dataset datasets/ad_graph_scored.json --output-dir runs/scored_progress
python research_benchmark.py --dataset datasets/ad_graph_scored.json --model runs/scored_progress/models/maskable_ppo_ad_agent.zip --output-dir runs/scored_progress/research
python prepare_ad_graph.py
python -m unittest -v
```

Output benchmark gồm episode CSV, JSON tổng hợp, CI và kết quả loại cạnh/nút.
Snapshot trong reports/ phục vụ bàn giao; kết quả đầy đủ nằm trong runs/.
Pipeline node-link JSON và audit nằm trong artifacts/graph_pipeline/.

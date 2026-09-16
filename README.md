# Đồ án Capstone: RL-ADPath (Dự đoán và Chặn đứng Đường dẫn Tấn công Active Directory)

Dự án này sử dụng mô hình **Học tăng cường (Reinforcement Learning - RL)** để mô phỏng và tối ưu hóa các đường dẫn tấn công (Attack Paths) tàng hình trong môi trường mạng Active Directory (AD). Mục tiêu cốt lõi là vượt qua hạn chế của các thuật toán tìm đường truyền thống (như Dijkstra trong BloodHound) bằng cách dạy cho AI biết cách cân nhắc giữa **Phần thưởng (thành công)** và **Rủi ro (bị hệ thống phòng thủ SOC phát hiện)**.

## 🌟 Tính năng Cốt lõi (Core Features)

- **Môi trường MDP (Markov Decision Process):** Giả lập mạng AD hoàn chỉnh bằng thư viện Gymnasium, hỗ trợ chuẩn hóa thời gian (`remaining_steps`), trạng thái xâm nhập (`controlled_nodes`, `node_privileges`), và túi đồ (`credentials_held`).
- **Action Masking Chuyên sâu:** Tích hợp logic ràng buộc (Prerequisites) chặt chẽ. AI không thể thực hiện các bước đi phi logic (như chạy DCSync khi chỉ có quyền GUEST) hoặc rơi vào vòng lặp vô hạn.
- **Thuật toán Maskable PPO:** Sử dụng mô hình Proximal Policy Optimization tiên tiến nhất từ thư viện `sb3-contrib` để đảm bảo tác nhân hội tụ nhanh và ổn định trong không gian hành động biến thiên liên tục.
- **Hàm Phần Thưởng Rủi Ro (Risk-Aware Reward):** Công thức phạt nặng các hành vi ồn ào ($p_d$ - Detection Probability) và thưởng nhẹ các kỹ thuật dễ khai thác ($s_e$ - Exploitability), ép AI phải đi đường "tàng hình".
- **Dashboard Trực Quan (React & FastAPI):** Giao diện Web cung cấp biểu đồ hội tụ thời gian thực và phân tích đa chiều về Win Rate, số bước, và điểm nghẽn (Choke points).

## 🛠 Cài đặt và Chạy hệ thống

1. **Cài đặt thư viện:**
   ```bash
   python -m pip install -r requirements.txt
   ```

2. **Chạy Unit Test để kiểm tra sự ổn định:**
   ```bash
   python -m unittest -v
   ```

3. **Khởi chạy Dashboard (UI & Backend):**
   Chạy file batch để mở tự động cả React Frontend và FastAPI Backend:
   ```cmd
   run_dashboard.bat
   ```
   *Dashboard sẽ hiển thị tại: `http://localhost:5173`*

4. **Huấn luyện AI (Training):**
   ```bash
   python train_maskable_ppo.py --dataset datasets/ad_graph_multipath.json --output-dir runs/member3_multipath
   ```

5. **Chạy Benchmark Đối chiếu (AI vs Greedy vs Dijkstra):**
   ```bash
   python research_benchmark.py --dataset datasets/ad_graph_multipath.json --output-dir runs/member3_multipath/research
   ```

## 📁 Cấu trúc Thư mục

- `ad_attack_env.py`: Chứa lõi môi trường Gymnasium, quy định luật chơi (Action Masking) và hàm chuyển trạng thái.
- `train_maskable_ppo.py`: Script huấn luyện mô hình PPO, lưu file `.zip` và xuất kết quả Evaluation JSON.
- `research_benchmark.py`: Mô đun thi đấu nội bộ giữa PPO Agent với các thuật toán tĩnh (Dijkstra, Greedy) để chứng minh độ thông minh.
- `dashboard/` & `api/`: Mã nguồn của giao diện Web trực quan hóa.
- `datasets/`: Các file JSON đồ thị giả lập đa nhánh và dữ liệu tính điểm rủi ro.

## 🧑‍💻 Thông tin Đóng góp (Thành viên 3 - Nguyễn Hoàng Nhân)
Cấu trúc Môi trường MDP, Action Masking, thiết lập hàm Reward và tích hợp thuật toán Maskable PPO được thiết kế và triển khai chuyên sâu trong phạm vi công việc của Thành viên 3.

*Mô hình sử dụng các trọng số rủi ro dựa trên khung MITRE ATT&CK và hoàn toàn không thực thi mã khai thác lên máy thật.*

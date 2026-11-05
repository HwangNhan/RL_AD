# Thông tin mỗi phương pháp được dùng khi ra quyết định

| Phương pháp | Graph / topology | Goal | Action hợp lệ, edge đã fail | ps / pf / pd | Reward | Huấn luyện | Lập lại kế hoạch |
|---|---|---|---|---|---|---|---|
| Q-learning C5 (goal-aware filtered) | qua filter khả năng tới goal | có | có | không (chỉ học qua mẫu outcome) | có (mẫu reward) | 50.000 episode / task / seed | policy phản ứng theo state |
| Dijkstra ít hop truyền thống | có (cost = 1) | có | không (lập một lần) | không | không | không | không (static-abort) |
| Greedy topology truyền thống | có (hop tới goal) | có | có | không | không | không | chọn lại sau failure |

Đối chứng mạnh bổ sung (không thuộc bảng chính): Dijkstra −ln(ps) và Greedy theo ps đọc ps của toàn graph; DP oracle biết toàn bộ mô hình.

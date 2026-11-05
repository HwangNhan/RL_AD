# Kết quả choke-point (counterfactual top-3, holdout)

Mỗi phương pháp xếp hạng edge bằng occupancy chính xác của policy của nó; gỡ 3 edge trên bản sao graph; DP chính xác đo attacker tối ưu. Không có thao tác nào trên AD thật.

| Chỉ số | Q-learning | Dijkstra ít hop | Greedy topology | Q so với Dijkstra | Q so với Greedy |
|---|---|---|---|---|---|
| Choke top-3 ΔV | 22,79 | 18,30 | 18,30 | Q thắng: 4,50 [1,93; 7,07], 8/2/0 | Q thắng: 4,50 [1,93; 7,07], 8/2/0 |
| Choke top-3 ΔP(goal) | 0,234 | 0,208 | 0,208 | Q thắng: 0,026 [0,008; 0,045], 6/3/1 | Q thắng: 0,026 [0,008; 0,045], 6/3/1 |
| Alternative-edge coverage | 0,538 | 0,300 | 0,300 | Q thắng: 0,238 [0,119; 0,357], 10/0/0 | Q thắng: 0,238 [0,119; 0,357], 10/0/0 |
| Tỷ lệ entry mất đường tới goal | 0,301 | 0,300 | 0,300 | chưa xác nhận: 0,001 [-0,001; 0,003], 1/9/0 | chưa xác nhận: 0,001 [-0,001; 0,003], 1/9/0 |

Top-3 của Greedy topology trùng Dijkstra ít hop ở 123/123 task × manifest (Greedy đi đúng đường fewest-hop từ state đầu). Padding top-3: 0 ở cả hai baseline.

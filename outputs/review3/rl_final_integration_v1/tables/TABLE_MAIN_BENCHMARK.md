# Bảng benchmark chính (holdout 41 entry, 3 manifest, 10 nhóm)

Nguồn: `baseline_alignment_v1/main_benchmark.csv`. Số = trung bình không trọng số 10 nhóm. Ô Winner: chênh lệch nghiêng về Q [KTC 95%], số nhóm Q thắng/hòa/thua. "Q thắng" chỉ khi KTC không chứa 0 và ≥ 6/10 nhóm; với chỉ số ↓ (thấp tốt), chênh lệch dương nghĩa là Q thấp hơn.

| Metric | Q-learning | Dijkstra ít hop | Greedy topology | Winner |
|---|---|---|---|---|
| Expected return ↑ | 50,56 | 37,79 | 42,81 | vs Dijkstra — Q thắng: 12,77 [3,92; 21,63], 10/0/0<br>vs Greedy — chưa xác nhận: 7,75 [-0,42; 15,92], 8/0/2 |
| P(goal) ↑ | 0,643 | 0,527 | 0,601 | vs Dijkstra — Q thắng: 0,116 [0,044; 0,188], 10/0/0<br>vs Greedy — chưa xác nhận: 0,042 [-0,019; 0,103], 7/0/3 |
| P(detected) ↓ | 0,204 | 0,250 | 0,289 | vs Dijkstra — Q thắng: 0,046 [0,007; 0,085], 9/0/1<br>vs Greedy — Q thắng: 0,085 [0,039; 0,131], 10/0/0 |
| Số action kỳ vọng ↓ | 3,53 | 2,42 | 2,82 | vs Dijkstra — Q thua: -1,11 [-1,41; -0,82], 0/0/10<br>vs Greedy — Q thua: -0,71 [-0,87; -0,55], 0/0/10 |
| Cold latency (s) ↓ | 0,0095 | 0,2510 | 0,0970 | vs Dijkstra — Q thắng: 0,2418 [0,0228; 0,4608], 10/0/0<br>vs Greedy — chưa xác nhận: 0,0876 [-0,0140; 0,1892], 8/0/2 |
| Warm / cached latency (µs/quyết định) ↓ | 65,000 | 0,035 | 36.000,000 | vs Dijkstra — Q thua: -64,000 [-104,000; -25,000], 0/0/10<br>vs Greedy — Q thắng: 35.693,000 [4.700,000; 66.686,000], 10/0/0 |
| Serving RAM lạnh (MiB) ↓ | 5,92 | 17,70 | 0,25 | vs Dijkstra — chưa xác nhận: 11,78 [-2,10; 25,67], 8/0/2<br>vs Greedy — Q thua: -5,66 [-9,62; -1,70], 0/0/10 |
| Thời gian train (s) ↓ | 40,0 | 0,0 | 0,0 | vs Dijkstra — Q thua: -40,0 [-54,8; -25,2], 0/0/10<br>vs Greedy — Q thua: -40,0 [-54,8; -25,2], 0/0/10 |
| Choke top-3 ΔV ↑ | 22,79 | 18,30 | 18,30 | vs Dijkstra — Q thắng: 4,50 [1,93; 7,07], 8/2/0<br>vs Greedy — Q thắng: 4,50 [1,93; 7,07], 8/2/0 |
| Choke top-3 ΔP(goal) ↑ | 0,234 | 0,208 | 0,208 | vs Dijkstra — Q thắng: 0,026 [0,008; 0,045], 6/3/1<br>vs Greedy — Q thắng: 0,026 [0,008; 0,045], 6/3/1 |
| Alternative-edge coverage ↑ | 0,538 | 0,300 | 0,300 | vs Dijkstra — Q thắng: 0,238 [0,119; 0,357], 10/0/0<br>vs Greedy — Q thắng: 0,238 [0,119; 0,357], 10/0/0 |
| Tỷ lệ entry mất đường tới goal ↑ | 0,301 | 0,300 | 0,300 | vs Dijkstra — chưa xác nhận: 0,001 [-0,001; 0,003], 1/9/0<br>vs Greedy — chưa xác nhận: 0,001 [-0,001; 0,003], 1/9/0 |

**Điều kiện áp dụng từng dòng:**

- **Expected return:** reward grounded-v2; holdout 41 entry × 3 manifest
- **P(goal):** như trên
- **P(detected):** mô hình phát hiện U(0;0,2) theo edge
- **Số action kỳ vọng:** Q đi tiếp sau failure, không dừng chủ động
- **Cold latency (s):** Q: nạp Q-table + quyết định đầu; Dijkstra: lập đường; Greedy: quyết định đầu
- **Warm / cached latency (µs/quyết định):** Q: bảng đã nạp; Dijkstra: đọc đường đã lưu; Greedy: mỗi quyết định
- **Serving RAM lạnh (MiB):** tracemalloc; không gồm RAM train. Đường Dijkstra đã lưu = 145 byte
- **Thời gian train (s):** Q: mỗi task × seed; baseline không cần train
- **Choke top-3 ΔV:** counterfactual trên bản sao graph, budget 3 edge
- **Choke top-3 ΔP(goal):** như trên
- **Alternative-edge coverage:** tỷ lệ occupancy tuyến tối ưu gốc nằm trên edge bị gỡ
- **Tỷ lệ entry mất đường tới goal:** sau gỡ top-3

Serving RAM khi Dijkstra đã lưu đường: Q 5,92 MiB so với Dijkstra 145 byte (pickle của đường, giống nhau ở 123/123 task × manifest) — Dijkstra thắng (0/0/10). Warm latency của Dijkstra (0,035 µs) là thời gian đọc một đường đã lưu; main_benchmark.csv làm tròn thành 0.

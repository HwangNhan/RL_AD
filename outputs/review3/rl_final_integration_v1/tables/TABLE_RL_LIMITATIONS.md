# Metric Q thua hoặc chưa xác nhận (holdout)

Nguồn: `limitations_traditional.csv`. Mọi dòng không đạt luật thắng: Q thua (KTC nằm phía đối thủ) hoặc chưa xác nhận (KTC chứa 0).

| Metric | Đối thủ | Q | Đối thủ | Chênh lệch nghiêng về Q | KTC 95% | Nhóm thắng/hòa/thua |
|---|---|---|---|---|---|---|
| Expected return | Greedy topology | 50.5648 | 42.8133 | 7.751533 | [-0.417105, 15.920171] | [8, 0, 2] |
| P(goal) | Greedy topology | 0.6430 | 0.6010 | 0.042049 | [-0.019387, 0.103486] | [7, 0, 3] |
| Expected actions | Dijkstra fewest hop | 3.5331 | 2.4207 | -1.1124 | [-1.407366, -0.817433] | [0, 0, 10] |
| Expected actions | Greedy topology | 3.5331 | 2.8213 | -0.711797 | [-0.868966, -0.554628] | [0, 0, 10] |
| Cold inference latency (s) | Greedy topology | 0.009527 | 0.097 | 0.087595 | [-0.013976, 0.189166] | [8, 0, 2] |
| Warm / cached latency per decision (s) | Dijkstra fewest hop | 0.000065 | 0.000000 | -6.4e-05 | [-0.000104, -2.5e-05] | [0, 0, 10] |
| Peak serving RAM, cold (bytes) | Dijkstra fewest hop | 5.915 MiB | 17.696 MiB | 12353456.296944 | [-2207107.407321, 26914020.00121] | [8, 0, 2] |
| Peak serving RAM, cold (bytes) | Greedy topology | 5.915 MiB | 0.254 MiB | -5935198.183889 | [-10087929.205013, -1782467.162765] | [0, 0, 10] |
| Serving RAM with a stored path (bytes) | Dijkstra fewest hop | 5.915 MiB | 0.000 MiB | -6201797.450556 | [-10586442.0118, -1817152.889312] | [0, 0, 10] |
| Training time (s) | Dijkstra fewest hop | 39.990 | 0.000000 | -39.990366 | [-54.795321, -25.185412] | [0, 0, 10] |
| Training time (s) | Greedy topology | 39.990 | 0.000000 | -39.990366 | [-54.795321, -25.185412] | [0, 0, 10] |
| Share of entries with no path to goal (top-3) | Dijkstra fewest hop | 0.3008 | 0.3000 | 0.000833 | [-0.001052, 0.002718] | [1, 9, 0] |
| Share of entries with no path to goal (top-3) | Greedy topology | 0.3008 | 0.3000 | 0.000833 | [-0.001052, 0.002718] | [1, 9, 0] |

Không được viết "Q thắng Greedy về expected return": +7,75 có KTC [−0,42; 15,92] chứa 0.

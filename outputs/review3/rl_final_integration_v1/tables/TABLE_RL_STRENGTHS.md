# Metric Q thắng thật (holdout)

Nguồn: `rl_strengths_traditional.csv`. Luật: chênh lệch nghiêng về Q, KTC 95% không chứa 0, Q tốt hơn ≥ 6/10 nhóm.

| Metric | Đối thủ | Q | Đối thủ | Chênh lệch nghiêng về Q | KTC 95% | Nhóm thắng/hòa/thua |
|---|---|---|---|---|---|---|
| Expected return | Dijkstra fewest hop | 50.5648 | 37.7915 | 12.773308 | [3.917665, 21.628952] | [10, 0, 0] |
| P(goal) | Dijkstra fewest hop | 0.6430 | 0.5271 | 0.115913 | [0.043573, 0.188252] | [10, 0, 0] |
| P(detected) | Dijkstra fewest hop | 0.2041 | 0.2500 | 0.045889 | [0.007053, 0.084725] | [9, 0, 1] |
| P(detected) | Greedy topology | 0.2041 | 0.2893 | 0.085168 | [0.039033, 0.131303] | [10, 0, 0] |
| Cold inference latency (s) | Dijkstra fewest hop | 0.009527 | 0.251 | 0.241822 | [0.022837, 0.460807] | [10, 0, 0] |
| Warm / cached latency per decision (s) | Greedy topology | 0.000065 | 0.036 | 0.035693 | [0.0047, 0.066686] | [10, 0, 0] |
| Choke top-3 delta_V | Dijkstra fewest hop | 22.7920 | 18.2959 | 4.496179 | [1.926471, 7.065887] | [8, 2, 0] |
| Choke top-3 delta_V | Greedy topology | 22.7920 | 18.2959 | 4.496179 | [1.926471, 7.065887] | [8, 2, 0] |
| Choke top-3 delta_P_goal | Dijkstra fewest hop | 0.2339 | 0.2075 | 0.026333 | [0.00808, 0.044587] | [6, 3, 1] |
| Choke top-3 delta_P_goal | Greedy topology | 0.2339 | 0.2075 | 0.026333 | [0.00808, 0.044587] | [6, 3, 1] |
| Alternative-edge coverage | Dijkstra fewest hop | 0.5380 | 0.2998 | 0.238151 | [0.118912, 0.357391] | [10, 0, 0] |
| Alternative-edge coverage | Greedy topology | 0.5380 | 0.2998 | 0.238151 | [0.118912, 0.357391] | [10, 0, 0] |

Ghi chú: cold latency chỉ đúng khi Dijkstra phải lập đường; Q cần khoảng 40 s train mỗi task. Ba chỉ số choke của Greedy topology trùng Dijkstra ít hop vì top-3 của hai baseline trùng nhau ở 123/123 task × manifest.

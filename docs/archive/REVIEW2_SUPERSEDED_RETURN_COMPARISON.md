# Historical Review 2 return comparison (superseded)

Phụ lục này lưu dấu kết quả trước audit `93.0000` so với `85.0333`. Dijkstra-risk
trong phép đo cũ chưa được đánh giá theo objective đã sửa, nên bảng cũ không còn
là bằng chứng hiện hành và không được dùng để tuyên bố Q-learning vượt Dijkstra.

Kết quả audit thay thế:

| Phương pháp | Mean return | Win / Tie / Loss so với Q-learning |
|---|---:|---:|
| `Trained-QLearning-R3` | 93.0000 | — |
| `Dijkstra-risk-static` (corrected) | 93.0000 | 0 / 30 / 0 |

Các artifact lịch sử trong `outputs/review2_final/` được giữ nguyên để truy vết.

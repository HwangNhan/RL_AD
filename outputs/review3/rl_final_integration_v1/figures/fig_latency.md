# Hình: Độ trễ suy luận

Hai panel tách cold và warm/cached, thang log. Cold: Q 0,0095 s, Dijkstra ít hop 0,25 s (lập đường), Greedy 0,097 s — Q thắng Dijkstra (10/10), chưa xác nhận với Greedy. Warm/cached: Q 65 µs, Dijkstra 0,035 µs (đọc đường đã lưu), Greedy 36 ms — Dijkstra thắng Q, Q thắng Greedy (10/10). Không được viết "Q luôn nhanh hơn"; Q cần ≈ 40 s train mỗi task.

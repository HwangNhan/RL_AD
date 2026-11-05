# Đánh đổi thực tiễn

| Tình huống triển khai | Phù hợp hơn | Lý do (số holdout) |
|---|---|---|
| Xác suất từng bước không biết trước, cần policy phản ứng theo failure | Q-learning | return 50,56 so với 37,79 (Dijkstra ít hop); P(goal) 0,643 so với 0,527 |
| Cần xếp hạng choke point để kiểm chứng phản thực tế | Q-learning | ΔV 22,79 so với 18,30; coverage 0,538 so với 0,300 |
| Ưu tiên ít bước nhất | Dijkstra ít hop | 2,42 action so với 3,53 |
| Không muốn chi phí train | Dijkstra / Greedy | Q cần ≈ 40 s train mỗi task × seed |
| Đường có thể lưu sẵn, cần latency/RAM tối thiểu mỗi quyết định | Dijkstra (đường đã lưu) | 0,035 µs và 145 byte |
| RAM phục vụ cực thấp | Greedy topology | 0,25 MiB so với 5,92 MiB |
| Xác suất từng edge đã biết đầy đủ | Dijkstra −ln(ps) (đối chứng mạnh) | return 54,07 so với Q 50,56; Q thua cả choke point |

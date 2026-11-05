# Hình: Expected return (holdout)

Q-learning 50,56; Dijkstra ít hop 37,79; Greedy topology 42,81. Q thắng Dijkstra ít hop (+12,77, KTC [3,92; 21,63], 10/10 nhóm). So với Greedy topology +7,75 nhưng KTC [−0,42; 15,92] chứa 0 nên **chưa xác nhận** — không được viết Q thắng Greedy về return. Thanh lỗi: KTC 95% của trung bình 10 nhóm (t-interval, từ traditional_group_summary.csv). Kết luận thắng/thua dùng KTC của chênh lệch ghép cặp theo nhóm (bảng chính), không dùng mức chồng lấn thanh lỗi.

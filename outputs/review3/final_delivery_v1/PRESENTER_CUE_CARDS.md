# Thẻ nhắc khi thuyết trình

**1. Tên đề tài**
- Q-learning cho đường tấn công AD
- Graph mô phỏng; nguyên mẫu nghiên cứu
- Không thay đổi gì trên AD thật

→ *"Trước hết là bối cảnh."*

**2. Bối cảnh AD**
- Leo quyền qua chuỗi quan hệ
- Mỗi bước: thành công, thất bại, bị phát hiện
- Nên ưu tiên quan hệ nào?

→ *"Công cụ truyền thống trả lời thế nào?"*

**3. Đường ngắn nhất**
- Lập một lần, không phản ứng
- Thất bại thì kế hoạch dừng
- Q: có phạt phát hiện, chọn lại được

→ *"Từ đó có hai câu hỏi."*

**4. Mục tiêu**
- RQ1: tốt hơn baseline truyền thống?
- RQ2: choke point tốt hơn?
- Holdout tách biệt, luật khóa trước

→ *"Pipeline như sau."*

**5. Pipeline**
- ZIP → graph → MDP/Q → paths/choke → report
- Ba phương pháp, một evaluator
- Kết quả so được, tái lập được

→ *"Cụ thể về MDP."*

**6. Graph và MDP**
- State: quyền, edge đã thất bại, bước còn lại
- Ba kết quả; thất bại thì chặn edge
- H = d* + 1 = 4

→ *"Reward lấy từ đâu?"*

**7. Reward**
- −1, +100, −50 theo Rigaki; NetSecGame không phải AD
- +99, −51 là suy ra
- U(0; 0,2) là giả định chung, không phải đo được

→ *"Phương pháp chính."*

**8. Q-learning C5**
- 50.000 episode, đã freeze
- Filter theo topology: không phải Q thuần
- 13/15 nếu bỏ filter

→ *"Đối thủ là gì?"*

**9. Hai baseline**
- Dijkstra: cost 1, dừng khi thất bại
- Greedy: gần goal nhất, chọn lại được
- Static-abort là quy ước, có thể bất lợi

→ *"Đánh giá thế nào cho công bằng?"*

**10. Thiết kế**
- 41 entry × 3 manifest, 615 run, 10 nhóm
- Ba điều kiện để gọi là thắng
- Không đạt: chưa xác nhận

→ *"Kết quả chính."*

**11. Kết quả**
- Dijkstra: Q thắng cả ba chỉ số; 10/10 nhóm về return
- Greedy: chỉ P(detected)
- **Return so với Greedy: chưa xác nhận**
- Q dùng nhiều action hơn

→ *"Câu hỏi thứ hai: choke point."*

**12. Choke point**
- Top-3 occupancy, gỡ trên bản sao graph
- Q thắng ΔV, ΔP(goal), coverage so với cả hai
- **Phản thực tế, không sửa AD thật**

→ *"Học hội tụ đến đâu?"*

**13. Hội tụ**
- 38,0 → 50,6
- Vẫn tăng: chưa bão hòa
- Không tăng episode sau holdout

→ *"Còn chi phí?"*

**14. Hiệu năng**
- Q nhanh hơn Dijkstra chỉ khi phải lập đường
- Đường lưu: Dijkstra thắng, 145 byte
- Greedy ít RAM; Q cần train

→ *"Em chủ động nói phần tiếp theo."*

**15. Đối chứng mạnh**
- Dijkstra −ln(ps): 54,07 so với 50,56
- **Q không thắng; thua cả choke**
- Amendment sau holdout, đã công khai

→ *"Em đã tích hợp thành sản phẩm mẫu."*

**16. Giao diện**
- Hai trang: bằng chứng và minh họa
- **Một task không phải kết luận**
- UAT 120/120, 50/50, sửa 15 lỗi

→ *"Hạn chế, em xin nêu trước."*

**17. Hạn chế**
- Dữ liệu tổng hợp, giả định mô phỏng
- Thiên lệch amendment; không hiệu chỉnh đa so sánh
- **Chưa UAT trên SharpHound thật ngoài A3**

→ *"Xin tóm lại."*

**18. Kết luận**
- Không biết xác suất: hơn Dijkstra ít hop
- Choke tốt hơn hai baseline truyền thống
- Có chi phí; biết xác suất thì planner tốt hơn

→ *"Xin cảm ơn hội đồng. Em xin nhận câu hỏi."*

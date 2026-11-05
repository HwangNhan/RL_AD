# Bài nói bảo vệ (khoảng 12–15 phút)

Đọc tốc độ vừa phải. Không đọc từng dòng bảng. Ngoặc vuông là thao tác, không đọc.

---

**[Slide 1–2. Khoảng 1 phút]**

Kính chào hội đồng. Em xin trình bày đồ án về việc dùng Q-learning để phân tích đường tấn công trong Active Directory.

Trong Active Directory, kẻ tấn công thường không chiếm ngay quyền cao nhất. Họ đi qua một chuỗi quan hệ: một tài khoản có quyền trên một nhóm, nhóm đó dẫn tới một quyền khác, và cứ thế. Mỗi bước không chắc chắn: có thể thành công, có thể thất bại, có thể bị phát hiện và kết thúc luôn.

Với người phòng thủ, câu hỏi thực tế là: nếu chỉ xử lý được vài quan hệ, nên ưu tiên quan hệ nào?

Em xin nói ngay về phạm vi. Toàn bộ thí nghiệm chạy trên graph mô phỏng. Hệ thống dự đoán và xếp hạng choke point. Nó không khuyến nghị và không thực hiện thay đổi nào trên một Active Directory thật.

**[Slide 3–4. Khoảng 1 phút]**

Các công cụ truyền thống tìm đường ít bước nhất. Đường đó được lập một lần và giữ nguyên. Nếu một bước thất bại thì kế hoạch dừng lại, và nó cũng không phân biệt bước dễ bị phát hiện với bước an toàn.

Từ đó em đặt hai câu hỏi. Một: một policy học từ trải nghiệm có đạt kết quả tốt hơn các baseline truyền thống không, khi không biết trước xác suất? Hai: policy đó có giúp xếp hạng choke point tốt hơn không?

**[Slide 5–7. Khoảng 2,5 phút]**

Về pipeline, đầu vào là file SharpHound, được kiểm tra an toàn rồi chuyển thành graph và tập action. Ba phương pháp chạy trên cùng một bài toán và được đánh giá bằng cùng một evaluator chính xác, nên kết quả so được và tái lập được.

Em mô hình bài toán thành MDP. State gồm các quyền đang có, các edge đã thất bại và số bước còn lại. Mỗi action cho một trong ba kết quả. Thất bại thì episode đi tiếp nhưng edge đó bị chặn. Bị phát hiện thì kết thúc ngay. Horizon bằng khoảng cách ngắn nhất cộng một.

Về reward, em dùng công thức: trừ một mỗi bước, cộng một trăm khi tới mục tiêu, trừ năm mươi khi bị phát hiện. Hệ số này lấy từ Rigaki và cộng sự, trong môi trường an ninh mạng NetSecGame. Cộng lại, bước tới mục tiêu có giá trị ròng 99, bước bị phát hiện có giá trị ròng âm 51. Đó là giá trị suy ra từ công thức, không phải số đo.

Về xác suất, em theo mô hình của Goel và cộng sự cho graph Active Directory: mỗi edge có xác suất thất bại và xác suất bị phát hiện, lấy theo phân phối đều từ 0 đến 0,2.

Em nói rõ một điều: đây là giả định mô phỏng đã công bố. Nó không phải chi phí hay xác suất thực nghiệm của từng kỹ thuật tấn công.

**[Slide 8–9. Khoảng 2 phút]**

Phương pháp chính là Q-learning dạng bảng, cấu hình C5, 50.000 episode cho mỗi task, kèm một goal-aware filter.

Filter chỉ giữ các action mà sau đó vẫn còn đường tới mục tiêu theo topology. Nó không đọc xác suất. Nhưng nó có đưa kiến thức topology vào quá trình học, nên em gọi phương pháp này là Q có filter, không gọi là Q thuần. Trên development, nếu bỏ filter thì ở 13 trên 15 task, policy cuối không tới được mục tiêu.

Về cải tiến, em đã thử sửa TD, afterstate và Dyna-Q. Không hướng nào qua được tiêu chí khóa trước, nên em giữ C5 và freeze trước khi chạy holdout.

Hai baseline là những gì đề cương đăng ký. Dijkstra ít hop có mỗi edge cost bằng một, lập đường một lần, gặp thất bại thì dừng. Greedy topology chọn bước gần mục tiêu nhất và có thể chọn lại sau thất bại. Cả hai chỉ dùng topology.

**[Slide 10. Khoảng 1 phút]**

Về đánh giá, em tách development và holdout, không có entry chung. Holdout gồm 41 entry, 3 manifest, 5 seed cho Q, tổng 615 run, gộp theo 10 nhóm cấu trúc.

Một chỉ số chỉ được gọi là Q thắng khi đủ ba điều kiện: trung bình nghiêng về Q, khoảng tin cậy 95% không chứa 0, và Q tốt hơn ở ít nhất 6 trên 10 nhóm. Không đạt thì em ghi là chưa xác nhận, kể cả khi trung bình đang đẹp.

**[Slide 11. Khoảng 1,5 phút]**

[Mở ma trận thắng/thua.]

So với Dijkstra ít hop, Q thắng về expected return, xác suất tới mục tiêu và xác suất bị phát hiện. Return là 50,56 so với 37,79, và Q tốt hơn ở cả mười nhóm. Điểm khác biệt về cách hoạt động là Q còn đi tiếp được sau thất bại.

So với Greedy topology, Q có xác suất bị phát hiện thấp hơn, được xác nhận ở cả mười nhóm.

Nhưng em phải nói rõ: return so với Greedy cao hơn 7,75 điểm, song khoảng tin cậy vẫn chứa 0. Xác suất tới mục tiêu cũng vậy. Theo luật đã khóa, hai chỉ số này là chưa xác nhận, và em không kết luận Q hơn Greedy về chúng.

Cái giá là Q dùng nhiều action hơn cả hai baseline.

**[Slide 12. Khoảng 1,5 phút]**

Với câu hỏi thứ hai, mỗi phương pháp chọn ba edge mà policy của nó đi qua nhiều nhất. Em gỡ ba edge đó trên bản sao graph, rồi dùng DP chính xác đo lại attacker tối ưu.

Top-3 của Q làm giảm giá trị của attacker nhiều hơn và trúng tuyến tấn công tối ưu nhiều hơn cả hai baseline. Đây là kết quả rõ nhất về phía Q: độ phủ 0,538 so với 0,300, tốt hơn ở cả mười nhóm.

Hai baseline có top-3 trùng nhau, vì Greedy đi đúng đường ít hop từ đầu. Và em nhắc lại: đây là kiểm chứng phản thực tế trên graph mô phỏng, không phải đã sửa AD thật.

**[Slide 13. Khoảng 1 phút]**

Về hiệu năng, câu trả lời phụ thuộc điều kiện. Q chỉ nhanh hơn Dijkstra khi Dijkstra phải lập đường từ đầu. Khi đường đã lưu, Dijkstra nhanh hơn và nhẹ hơn rõ rệt: chỉ 145 byte. Greedy dùng ít RAM hơn Q. Q nhanh hơn Greedy ở mỗi quyết định sau khi đã nạp bảng. Và Q phải train trước, khoảng 40 giây cho mỗi task.

**[Slide 14. Khoảng 1,5 phút]**

Phần tiếp theo em chủ động trình bày, vì nó quan trọng để đọc đúng kết quả.

Ban đầu, đánh giá cuối của em so với Dijkstra trọng số xác suất, một baseline biết xác suất của toàn graph. Kết quả là Q thua: return 50,56 so với 54,07, và thua cả về choke point. Sau đó em nhận ra baseline này mạnh hơn và không khớp baseline đề cương đã đăng ký, nên em bổ sung hai baseline truyền thống.

Việc này diễn ra **sau** khi đã thấy kết quả holdout, nên có rủi ro thiên lệch. Để giảm rủi ro, em khóa định nghĩa baseline và luật thắng trước kết quả mới đầu tiên, không train lại Q, và giữ nguyên kết quả cũ để hội đồng cùng xem.

Điều đó dẫn tới cách đọc đúng: khi xác suất đã biết đầy đủ, planner dùng xác suất vẫn tốt hơn Q. Q có ý nghĩa ở trường hợp không biết trước xác suất. Còn DP chỉ là cận trên để tham chiếu: Q còn cách DP khoảng 9,8 điểm.

**[Slide 15. Khoảng 1 phút, chưa tính demo]**

Em đã tích hợp kết quả thành hai trang. Một trang hiển thị bằng chứng đã khóa, kiểm mã băm trước khi trả dữ liệu. Một trang chạy pipeline trên dataset ADSynth, có cache, lịch sử và xuất file.

Số trên trang phân tích là minh họa một task, không phải kết luận nghiên cứu. Em đã kiểm thử bằng HTTP thật và trình duyệt thật, đạt toàn bộ các kiểm tra, sau khi sửa 15 lỗi tích hợp phát hiện trong lúc kiểm thử.

**[Slide 16. Khoảng 1 phút]**

Về hạn chế, em xin nêu trước. Dữ liệu là tổng hợp, một graph, một mục tiêu, nên không suy rộng sang AD thật. Reward và xác suất là giả định mô phỏng. Kết quả có thể đổi theo manifest. Luật thắng không hiệu chỉnh đa so sánh, nên các kết quả có khoảng tin cậy sát 0 cần đọc thận trọng. UAT cuối dùng ADSynth, em chưa kiểm thử trên SharpHound thật ngoài lab A3. Đây là nguyên mẫu nghiên cứu, chưa phải sản phẩm vận hành.

**[Slide 17. Khoảng 45 giây]**

Tóm lại: khi không biết trước xác suất, Q-learning có filter cho kết quả tốt hơn Dijkstra ít hop trên holdout, và xếp hạng choke point tốt hơn cả hai baseline truyền thống. So với Greedy topology, xác suất bị phát hiện được xác nhận, còn return thì chưa. Đổi lại, Q tốn nhiều action hơn và cần train. Khi xác suất đã biết, planner dùng xác suất vẫn tốt hơn.

Em xin hết phần trình bày. Xin cảm ơn hội đồng, và em xin nhận câu hỏi.

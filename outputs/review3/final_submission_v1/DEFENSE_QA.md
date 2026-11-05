# Câu hỏi khó khi bảo vệ

Trả lời ngắn, nói ý chính trước. Không biết thì nói "em chưa đo", đừng suy đoán.

**Không dùng** `docs/RL_ADPATH_DEFENSE_QA.md`: file đó là của giai đoạn V2.2, số liệu và mô hình reward đều khác.

## Động cơ và phương pháp

**1. Vì sao dùng Q-learning?**
Khi không biết trước xác suất, Q-learning học được cách phản ứng theo state từ mẫu kết quả, kể cả sau thất bại. Dạng bảng cũng cho phép đánh giá chính xác từng policy và kiểm tra lại được.

**2. Vì sao không dùng DQN?**
Bài toán có không gian state rời rạc, nhỏ, horizon 4, và em cần đánh giá chính xác policy. Dạng bảng đủ cho mục tiêu này và dễ kiểm chứng. Em không thử DQN, nên không kết luận DQN tốt hay kém hơn. Điểm trừ của dạng bảng là không chuyển giao được giữa các task.

**3. Q-learning có ưu điểm thực tiễn nào?**
Ba điểm, đều có điều kiện: không cần biết trước xác suất; khi đã train thì quyết định nhanh hơn Greedy topology (65 µs so với 36 ms); occupancy của policy cho top-3 choke point tốt hơn hai baseline truyền thống. Đổi lại phải train khoảng 40 giây mỗi task, và tốn nhiều action hơn.

**4. Goal-aware filter có làm Q không còn thuần không?**
Có. Filter đưa kiến thức topology vào quá trình học, nên em gọi là Q có filter. Nó không đọc xác suất hay DP. Trên development, bỏ filter thì 13/15 task có P(goal) = 0. Filter cũng không làm mất tối ưu: DP có filter bằng DP đầy đủ ở 45/45 task × manifest.

**5. Sao không tăng số episode, vì return còn đang tăng?**
Vì 50.000 episode đã freeze trước holdout. Tăng sau khi xem kết quả là tuning trên holdout. Return còn tăng là một hạn chế em ghi rõ.

**6. Q có tối ưu không?**
Không. Q đạt 50,56, DP đạt 60,39. Chẩn đoán trên development cho thấy phần mất chủ yếu do sai số ước lượng và thiếu khám phá ở state nhiều action.

## Reward và xác suất

**7. Tại sao reward là +99 và −51?**
Công thức là −1 + 100·I(goal) − 50·I(detected). Bước tới goal: −1 + 100 = +99. Bước bị phát hiện: −1 − 50 = −51. Hai số này suy ra từ công thức, không phải tham số riêng.

**8. Nguồn của reward là gì?**
Rigaki, Lukáš, Catania và Garcia, ICAART 2024, môi trường NetSecGame. Bài đó dùng −1 mỗi bước, 100 khi tới goal, −50 khi bị phát hiện. Đó là môi trường an ninh mạng, không phải AD; áp cho AD là lựa chọn của em.

**9. Bài báo có một chỗ viết −1 cho "bước chưa tới goal". Vậy sao không phải +100?**
Bài báo có hai cách diễn đạt. Em theo phần mô tả reward: "−1 cho bất kỳ bước nào", nên ròng là +99. Chênh một điểm trên một mức thưởng 100; em ghi rõ lựa chọn này.

**10. Reward có phải chi phí thực tế không?**
Không. Đây là trọng số mô phỏng có tiền lệ công bố, không đo từ tấn công thật.

**11. Uniform(0; 0,2) có thực tế không?**
Không được đo thực nghiệm. Đây là giả định mô phỏng trong Goel và cộng sự, GECCO 2022, ở trường hợp pf và pd độc lập; bài báo còn xét trường hợp có tương quan. Áp chung cho mọi loại edge là quy ước của em. Vì vậy kết quả chỉ có giá trị trong mô hình này.

**12. Vì sao xác suất lấy một lần theo manifest, không theo episode?**
Mỗi manifest là một "môi trường" với xác suất cố định. Q phải học chúng qua mẫu. Em dùng 3 manifest để không phụ thuộc một lần lấy mẫu.

## Baseline và amendment

**13. Vì sao đổi baseline sau holdout?**
Đề cương đăng ký Dijkstra đường ngắn nhất truyền thống. Đánh giá cuối ban đầu lại dùng Dijkstra −ln(ps), đọc xác suất của toàn graph, tức mạnh hơn và không khớp đề cương. Em **bổ sung** baseline đúng đề cương, không xóa kết quả cũ.

**14. Amendment sau holdout có gây thiên lệch không?**
Có rủi ro, em không phủ nhận: em đã thấy Q thua baseline cũ trước khi thêm baseline mới. Để giảm rủi ro, em khóa định nghĩa, tie-break và luật thắng trước kết quả mới đầu tiên, không train lại Q, công khai thời điểm, và giữ kết quả cũ. Rủi ro giảm chứ không hết; hội đồng nên đọc hai phần cùng nhau.

**15. Trước amendment, em đã biết kết quả với fewest-hop chưa?**
Trên development thì đã có một chẩn đoán: Q hơn +12,50. Trên holdout thì chưa từng tính. Điều này được ghi trong `AMENDMENT.md`.

**16. Vì sao Q-learning không thắng weighted Dijkstra?**
Vì Dijkstra −ln(ps) đọc trực tiếp xác suất của toàn graph, còn Q chỉ học qua mẫu trong 50.000 episode và chưa bão hòa. Return là 50,56 so với 54,07, KTC của chênh lệch [−6,73; −0,27], Q chỉ hơn 1/10 nhóm. Khi xác suất đã biết đầy đủ, nên dùng planner.

**17. Static-abort có bất công với Dijkstra ít hop không?**
Một phần lợi thế của Q đến từ đó. Đây là định nghĩa baseline khóa trong plan. Em không đánh giá biến thể ít hop có fallback. Greedy topology có chọn lại sau failure, và so với nó return của Q chưa được xác nhận. Đó là cách đọc công bằng.

## Thống kê

**18. Vì sao expected return so với Greedy chưa xác nhận?**
Chênh lệch +7,75 nhưng KTC 95% là [−0,42; 15,92], chứa 0, dù Q tốt hơn 8/10 nhóm. Luật yêu cầu đủ cả hai điều kiện. Không đạt thì em không gọi là thắng.

**19. KTC tính thế nào, tại sao theo nhóm?**
Chênh lệch ghép cặp theo 10 nhóm, t-interval với t = 2,262. Các entry cùng nhóm có cấu trúc giống nhau nên không độc lập; lấy theo nhóm tránh thổi phồng số mẫu.

**20. 10 nhóm có ít không? Có hiệu chỉnh đa so sánh không?**
Ít, kích thước còn không đều, 3 nhóm chỉ có 1 entry. Và em không hiệu chỉnh đa so sánh. Các kết quả có KTC sát 0, như ΔP(goal) [0,008; 0,045], cần đọc thận trọng. Coverage và return so với Dijkstra thì vững hơn.

**21. Thanh lỗi trên hình choke chồng lên nhau, sao vẫn nói Q thắng?**
Thanh lỗi đó là của từng phương pháp, rộng vì các nhóm khác nhau nhiều. Kết luận dựa trên chênh lệch **ghép cặp** theo nhóm: ΔV +4,50 [1,93; 7,07].

**22. Kết quả có phụ thuộc lần lấy mẫu xác suất không?**
Có. Trên development, so với Dijkstra −ln(ps), Q dương ở cả 8/8 nhóm với một manifest và âm ở cả 8/8 nhóm với manifest khác. Em dùng 3 manifest đăng ký trước, nhưng đây vẫn là một hạn chế.

## Choke point

**23. Choke point được tính thế nào?**
Tính occupancy chính xác của policy, lấy 3 edge cao nhất, gỡ trên bản sao graph, rồi đo lại attacker tối ưu bằng DP. ΔV và ΔP(goal) là mức giảm so với trước khi gỡ.

**24. Có sửa AD thật không?**
Không. Đây là kiểm chứng phản thực tế trên bản sao graph mô phỏng. Hệ thống không khuyến nghị và không thực hiện thay đổi nào trên AD thật.

**25. Vì sao hai baseline có cùng kết quả choke?**
Top-3 của chúng trùng ở 123/123 task × manifest, vì Greedy đi đúng đường ít hop từ state đầu. Hai baseline chỉ khác nhau sau khi có failure.

**26. Vì sao top-3 của Q tốt hơn?**
Em đo được kết quả, còn nguyên nhân là giả thuyết: Q có occupancy trên cả các nhánh sau failure, nên top-3 trải rộng hơn một đường duy nhất. Em chưa kiểm định riêng giả thuyết này.

**27. DP dùng để làm gì?**
Hai việc: làm cận trên để tham chiếu, và làm bộ đo sau khi gỡ edge trong choke point. DP không phải đối thủ, Q không đọc DP khi train.

**28. Có chỗ baseline vượt DP là sao?**
Ở 3 dòng holdout, Dijkstra −ln(ps) đạt 58,807, cao hơn DP 58,724, vì static-abort được dừng giữa chừng còn DP thì không. DP có quyền dừng đạt 60,405. Em giữ nguyên và công khai các dòng này.

## Sản phẩm và kiểm thử

**29. Vì sao UAT dùng ADSynth?**
A3 đã retire khỏi demo. ZIP SharpHound thật duy nhất còn lại cũng thuộc lab A3 (329/340 đối tượng trùng), nên bị loại. ADSynth là dữ liệu tổng hợp ở định dạng SharpHound. Em ghi rõ hạn chế: chưa UAT trên SharpHound thật ngoài A3.

**30. 198 test lỗi có ảnh hưởng gì?**
Chúng là lỗi lịch sử: đúng 198 test ID này cũng lỗi khi chạy trên code trước khi tích hợp, và không có test ID mới hỏng. Phần lớn đến từ hash gate của V2.2 và registry A3 không còn trong workspace. Chúng không thuộc hai trang mới, vốn có test và UAT riêng. Nhưng luồng V2.2 vì thế không xanh; em không che điều này.

**31. Sản phẩm đã sẵn sàng vận hành thật chưa?**
Chưa. Đây là nguyên mẫu nghiên cứu. Chưa thử trên dữ liệu thật ngoài lab, chưa có xác thực người dùng cho triển khai thật, và mô hình xác suất là giả định.

**32. Kết quả 3 phương pháp trên trang demo có phải kết quả nghiên cứu không?**
Không. Đó là mô tả một task, không có KTC. Kết luận chỉ lấy từ holdout.

**33. Sao em dám chắc số liệu không bị sửa?**
Có manifest SHA-256 cho 26 file bằng chứng; trang kết quả kiểm SHA trước khi hiển thị và trả 409 nếu sai. Integrity được chụp trước và sau mỗi giai đoạn. Chỉ số chất lượng là kỳ vọng chính xác, và tái lập từ seed.

**34. Có sai sót nào trong báo cáo của em không?**
Có một lỗi em đã tìm ra: hai báo cáo ghi đường Dijkstra ít hop đã lưu là khoảng 159 byte. Dữ liệu gốc là 145 byte; 159 là của Dijkstra −ln(ps). Em giữ báo cáo cũ làm lịch sử và ghi đính chính; kết luận không đổi. Chi tiết trong `FINAL_AUDIT.md`.

**35. Nếu làm tiếp, em sẽ làm gì?**
Thử trên SharpHound thật ngoài lab A3; dùng xác suất hiệu chỉnh theo từng kỹ thuật; thử phương pháp chuyển giao được giữa các task. Em chưa có dữ liệu để nói các hướng đó sẽ tốt hơn.

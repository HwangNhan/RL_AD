# RL-ADPath Rules

## Khối quy tắc chung
1. Đọc code liên quan trước khi sửa, tóm tắt hiểu biết trong 5-10 dòng rồi mới làm.
2. Không đổi hành vi mặc định hoặc kết quả R1 hiện có trừ khi tôi yêu cầu. Nếu buộc phải đổi, nêu rõ lý do và thêm test.
3. Viết test thất bại trước, sau đó sửa, sau đó chạy: `python -m pytest -q ; cd frontend && npm run typecheck && npm run lint && npm run test && npm run build`.
4. Mọi thành phần ngẫu nhiên dùng seed cố định và RNG riêng, không dùng RNG toàn cục.
5. Không sửa file trong `datasets/`, không xóa output cũ, không thực thi tấn công thật. Action chỉ là chuyển trạng thái trong mô hình.
6. Không tuyên bố vượt phạm vi dữ liệu (A1 không chứng minh Q-learning vượt trội, không chứng minh exploit thành công).
7. Mỗi commit một ý. Cuối cùng báo cáo: file đã sửa, test đã thêm, lệnh đã chạy kèm kết quả thật, rủi ro còn lại. Lệnh nào không chạy được thì nói rõ, không suy đoán kết quả.

## Quy tắc bổ sung
11. Không thêm khóa mới vào `shortest_path_result.json`, `learned_path.json` hay entries của `q_table.json` cho R1: golden test băm canonical các file này. Chỉ thêm khóa khi giai đoạn nói rõ và cập nhật baseline có chủ đích.
12. Không tự bịa số liệu khoa học (xác suất phát hiện, độ khai thác). Chỉ tạo schema, trình nạp, validator và file mẫu đánh dấu `placeholder_unreviewed`. Giá trị thật do tôi điền kèm nguồn.
13. Không thêm thư viện mới (kể cả hypothesis, recharts, jest-axe) khi chưa nêu lý do trong plan và được tôi duyệt.
14. Quy trình: Implementation Plan -> chờ tôi duyệt -> Task List -> test-first -> Walkthrough -> dừng. Một giai đoạn mỗi conversation.
15. Không sửa `datasets/` hiện có. Fixture mới chỉ được tạo trong thư mục mới `datasets/fixtures/<tên>/` và gắn nhãn synthetic.

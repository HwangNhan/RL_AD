# Triển khai bộ giao diện toàn dự án

Phạm vi đã được người dùng yêu cầu triển khai sau khi xem 3 bộ mẫu: tích hợp vào
ứng dụng React hiện có, không thay thuật toán, reward, schema hoặc dữ liệu.

Kế hoạch thực hiện:

1. Áp dụng bố cục mẫu 1 trên toàn bộ 11 trang, dùng biến màu chung; cho phép chọn
   nền tối và tông nghiên cứu, lưu lựa chọn trình bày trên trình duyệt.
2. Thay thao tác kết nối kỹ thuật bằng tải cặp nguồn–đích hợp lệ tự động, chọn
   điểm đầu/mục tiêu và nút chạy. Giữ nguyên ràng buộc backend, không cho chạy
   cặp không được chuẩn bị hoặc risk profile chưa sẵn sàng.
3. Duy trì phiên chạy và báo cáo mới ở cấp ứng dụng; chuyển trang không làm mất
   tác vụ. Phân biệt dữ liệu đã xuất với kết quả chạy mới, giữ mọi seed thất bại.
4. Hoàn thiện cách trình bày tổng quan, huấn luyện, so sánh, điểm nghẽn, khắc phục,
   báo cáo, cấu hình và đồ thị; dùng dữ liệu thật đã lưu, không lấy số từ bản mẫu.
5. Viết kiểm chứng hành vi mới trước, chạy regression Python/React, typecheck,
   lint/build, kiểm tra browser thật với một tác vụ Python và chụp ảnh toàn bộ trang.

Không thêm dependency. Các mẫu HTML tiếp tục ở thư mục outputs riêng. Không chạy
legacy scripts, không sửa datasets hoặc golden. API vẫn cần được khởi động cùng
giao diện khi chạy thực nghiệm mới; giao diện đọc kết quả đã xuất hoạt động độc lập.

# Kiểm tra hình thức — Chương 3–4

**Giới hạn:** máy không có Microsoft Word. Mọi kiểm tra dưới đây dựa trên bản render bằng LibreOffice 26.2.7, nên bố cục trong Word có thể lệch, nhất là ngắt trang. Cần mở lại bằng Word.

## Thông số

| Mục | Giá trị |
|---|---|
| File | `THESIS_CHAPTER_3_4_IMPORT_READY.docx`, kèm `.pdf` |
| Khổ giấy, số trang | A4, 18 trang (gồm 1 trang ghi chú nhập liệu cần xóa) |
| Font | Times New Roman; đoạn mã dùng Courier New; font được nhúng thật trong PDF, không bị thay thế |
| Bảng, hình | 12 bảng, 9 hình; caption có trường tự đánh số |
| Mẫu của trường | Không có; dùng định dạng trung tính |

## Đã kiểm

| Kiểm tra | Cách làm | Kết quả |
|---|---|---|
| Đọc từng trang | Xem ảnh render của cả 18 trang | Không có chữ đè, bảng tràn lề, hình vỡ |
| Từ hoặc số bị ngắt giữa chừng | Dò tự động trên PDF, xem lại bảng đã sửa | 0 trường hợp |
| Số trong bảng | So từng ô với CSV khóa | 110/110 phép so khớp, tính chung với slide |
| Ảnh | So SHA-256 ảnh nhúng với hình gốc | 9/9 trùng khớp |
| Nguồn của hình | Đọc dòng dưới mỗi hình | 9/9 có nguồn |

## Lỗi đã sửa

| Lỗi | Sửa |
|---|---|
| Tiêu đề bảng hẹp, vỡ giữa từ | Rút gọn tiêu đề, thêm mục quy ước đầu Chương 4 |
| Bảng 4.2: "Dijkstr/a", "Greed/y", rồi "22,7/9" sau lần nới cột đầu | Chia lại độ rộng cột; đã xem lại |
| Dòng nguồn tách khỏi caption | Giữ cùng trang |

## Còn lại, không chặn việc nộp

- Trang 6 và 7 còn nhiều chỗ trống do hình sang trang sau. Bố cục sẽ đổi khi đưa vào mẫu của trường.
- Số caption là trường tự động; nhấn Ctrl+A rồi F9 trong Word để cập nhật.
- Chữ trong hình nhỏ khi in khổ 12,8 cm. Có thể đọc được ở 100%; cần xem lại trên bản in.

## Khác biệt có chủ đích so với `THESIS_CHAPTER_3_4_FINAL.md`

Không đổi số liệu nào. Bản Markdown nguồn giữ nguyên.

| Thay đổi | Lý do |
|---|---|
| "Static-abort bất lợi…" → "là quy ước triển khai và **có thể** bất lợi…"; "đến từ" → "**có thể** đến từ" | Đúng câu bắt buộc; chưa có phép đo tách riêng phần lợi thế này |
| "không phải sản phẩm vận hành thật" → "(research prototype), không phải hệ thống vận hành thật (production system)" | Đúng câu bắt buộc |
| Chi tiết trích dẫn reward và transition chuyển sang [1], [2] | Dùng danh mục tài liệu tham khảo |
| Bỏ dòng "Chi tiết: `TABLE_METHOD_INFORMATION.md`" | Bảng đã có ngay phía trên |
| Rút gọn ghi chú đường dẫn | Dễ đọc hơn |
| Đánh lại số mục 3.1–3.8, 4.1–4.9 và số bảng, hình | Theo cấu trúc chương |
| Tiêu đề cột ngắn, thêm mục quy ước | Tránh vỡ chữ |

## Placeholder còn lại

`[TÊN ĐỀ TÀI CHÍNH THỨC]`, `[TÊN TRƯỜNG]`, `[HỌ TÊN SINH VIÊN]`, `[MSSV]`, `[GVHD]` chỉ có ở trang ghi chú. `[CẦN ĐỐI CHIẾU BẢN NHÀ XUẤT BẢN]` ở [1], [2]. Tất cả được tô vàng.

Nội dung [1], [2] mới đối chiếu trên preprint arXiv. DOI, số trang và tên tác giả chưa đối chiếu với bản nhà xuất bản.

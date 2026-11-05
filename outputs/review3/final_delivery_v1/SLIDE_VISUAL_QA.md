# Kiểm tra hình thức — Slide bảo vệ

**Giới hạn:** máy không có PowerPoint. Mọi kiểm tra dưới đây dựa trên bản render bằng LibreOffice 26.2.7. Cần mở lại bằng PowerPoint trước khi bảo vệ.

## Thông số

| Mục | Giá trị |
|---|---|
| File | `RL_ADPath_Defense_Final.pptx`, `RL_ADPath_Defense_Final.pdf` |
| Số slide, kích thước | 18 slide, 13,33 × 7,5 in (16:9) |
| Kiểm tra cấu trúc file | `validate.py`: "All validations PASSED!" |
| Font | Cambria (tiêu đề), Calibri (nội dung); nhúng thật trong PDF, không bị thay thế |

## Cỡ chữ (đo từ XML của slide)

| Cỡ | Dùng cho |
|---:|---|
| 11 pt | Dòng nguồn ở chân slide và số trang, slide 2–18 |
| 13 pt | Khoảng tin cậy trong bảng slide 12 |
| ≥ 14 pt | Mọi nội dung còn lại |
| 30 pt | Tiêu đề; slide bìa 40 pt |

Chữ bên trong 8 ảnh hình và ảnh chụp giao diện nhỏ hơn 11 pt sau khi co. Con số chính của từng hình đều được nhắc lại bằng chữ lớn trên slide hoặc trong bảng.

## Slide đã kiểm

Đã xem ảnh render của **cả 18 slide**: không có chữ đè, chữ tràn khung, số bị ngắt; không có slide trống.

| Kiểm tra | Kết quả |
|---|---|
| Số trong bảng slide 11, 12, 15 so với CSV khóa | Khớp; 110/110 phép so, tính chung với DOCX |
| Nhãn slide 14 so với bảng latency | Khớp |
| Từ hoặc số bị ngắt trong PDF, dò tự động | 0 |
| Ảnh so với file gốc, SHA-256 | 8/8 ảnh trùng khớp |
| Slide có ảnh mà thiếu dòng nguồn | 0 |
| Ảnh thiếu alt text | 0 |
| Số một task trong slide và ghi chú | 0 |

## Lỗi đã sửa

| Slide | Lỗi | Sửa |
|---|---|---|
| 1, 16 | Chữ màu placeholder và cảnh báo tối, gần như không đọc được | Đổi sang màu vàng hổ phách |
| 7 | Tiêu đề xuống dòng đè lên công thức | Rút ngắn tiêu đề |
| 11, 12 | Số bị ngắt ("50,5/6") sau khi đổi độ rộng cột | Khôi phục độ rộng |
| 14 | Quá chật | Hai hình cạnh nhau và ba thẻ trạng thái |
| 16 | Ảnh chụp có số của một task | Đổi sang ảnh không có số một task |
| 7, 11, 15 | Ghi chú nói quá 60 giây | Cắt ngắn |

## Còn lại, không chặn việc bảo vệ

- Slide 16: ảnh chụp để trống khoảng 1,3 in bên phải.
- Thử trên máy chiếu thật: chữ 11 pt ở chân slide có thể khó đọc từ xa; đây chỉ là dòng nguồn.
- Tiêu đề, nội dung chính và số trang dùng placeholder của layout; thẻ, bảng và hình đặt trực tiếp trên từng slide. Nếu chuyển sang mẫu của trường, các phần đặt trực tiếp phải căn lại.

## Slide người dùng phải điền

Chỉ **slide 1**: `[TÊN ĐỀ TÀI CHÍNH THỨC]`, `[TÊN TRƯỜNG]`, `[HỌ TÊN SINH VIÊN]`, `[MSSV]`, `[GVHD]`, `[NGÀY BẢO VỆ]`. Xóa dòng không dùng và xuất lại PDF. Slide 2–18 không có placeholder cá nhân.

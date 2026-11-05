# Checklist cuối trước khi nộp và bảo vệ

Mục đánh dấu sẵn là việc đã kiểm trong `final_delivery_v1`. Thay thế cho `final_submission_v1/SUBMISSION_CHECKLIST.md`.

## Đã xong

- [x] Số liệu DOCX và PPTX khớp nguồn (`FINAL_DELIVERY_AUDIT.md`).
- [x] Integrity đạt (`integrity_after.json`).
- [x] README và R3_LOG đã cập nhật đúng phạm vi.
- [x] DOCX, PPTX và PDF đã render và kiểm bằng LibreOffice.

## Phải tự làm

**Luận văn**
- [ ] Mở `THESIS_CHAPTER_3_4_IMPORT_READY.docx` bằng Word, kiểm tra hiển thị.
- [ ] Xóa trang "Ghi chú nhập liệu" ở đầu file.
- [ ] Nhập vào mẫu của trường; áp style; đổi số chương nếu cần; không đổi số liệu.
- [ ] Đối chiếu DOI và số trang của [1], [2] trên bản nhà xuất bản, rồi bỏ nhãn `[CẦN ĐỐI CHIẾU BẢN NHÀ XUẤT BẢN]`.
- [ ] Đối chiếu tên hai baseline với đề cương gốc.
- [ ] Trong Word: chọn hết (Ctrl+A), nhấn F9 để cập nhật số caption.

**Slide**
- [ ] Mở `RL_ADPath_Defense_Final.pptx` bằng PowerPoint, xem từng slide. Chỉ mới kiểm bằng LibreOffice.
- [ ] Slide 1: điền tên đề tài chính thức, trường, họ tên, MSSV, GVHD, ngày bảo vệ. Xóa các dòng không dùng.
- [ ] Nếu trường có mẫu slide: chuyển nội dung sang mẫu.
- [ ] Xuất lại PDF sau khi điền.

**Diễn tập**
- [ ] Bấm giờ bài nói; điền `DEFENSE_TIMING_SHEET.md`.
- [ ] Chạy `DEMO_REHEARSAL.md` trên máy bảo vệ, đo thời gian thật.
- [ ] Luyện `outputs/review3/final_submission_v1/DEFENSE_QA.md`, nhất là câu 13, 14, 16, 18, 24, 29, 30, 31.
- [ ] Thử máy chiếu, độ phân giải; có sẵn PDF và USB dự phòng.

**Nộp mã nguồn, nếu trường yêu cầu**
- [ ] Tự commit và đặt tag khi đã duyệt. Lượt này không commit, không tag.
- [ ] Nếu đóng gói: loại `node_modules`, dữ liệu lớn trong `outputs/`, `outputs/review3/rl_final_integration_v1/demo/_retired_a3/`, trừ khi trường yêu cầu.

## Ngay trước khi vào phòng

- [ ] `python run_app.py --check` báo `Ready`.
- [ ] Đã có sẵn 2 ZIP ADSynth; không dùng ZIP lab A3.
- [ ] Mở sẵn thư mục fallback `figures/`, `tables/`, `release_uat_v1/screenshots/`.
- [ ] Nhớ ba câu: "Return so với Greedy là chưa xác nhận"; "Choke point là phản thực tế trên graph mô phỏng"; "Đây là nguyên mẫu nghiên cứu".

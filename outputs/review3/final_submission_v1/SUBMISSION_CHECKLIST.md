# Checklist nộp bài và bảo vệ

Đánh dấu khi đã làm. Mục tôi đã kiểm trong lượt này được đánh dấu sẵn.

## Bằng chứng

- [x] Integrity: bằng chứng 26/26, file khóa cũ 32/32, lõi C5/baseline, dữ liệu final, bảng/hình không đổi (`integrity_after.json`).
- [x] Số liệu tài liệu final khớp nguồn (`FINAL_AUDIT.md`).
- [x] Không train, không chạy episode, không chạy UAT mới trong lượt này.
- [ ] Không chỉnh sửa số liệu khi đưa vào file luận văn Word/LaTeX.

## Luận văn

- [ ] Chuyển `THESIS_CHAPTER_3_4_FINAL.md` vào file luận văn theo mẫu của trường.
- [ ] Đối chiếu tên hai baseline với **đề cương gốc** (đề cương không có trong repo).
- [ ] Đối chiếu DOI và số trang của Rigaki 2024, Goel 2022 trên bản xuất bản chính thức.
- [ ] Chèn hình từ `outputs/review3/rl_final_integration_v1/figures/`, kèm chú thích trong file `.md` cùng tên.
- [ ] Giữ nguyên mục M (đối chứng mạnh), N (UAT), O (threats) và P (hạn chế).
- [ ] Giữ công khai amendment sau holdout.
- [ ] Không dùng số liệu từ `docs/RL_ADPATH_DEFENSE_QA.md`.
- [ ] Không dùng số demo một task trong luận văn.

## Slide và bài nói

- [ ] Dựng slide theo `SLIDE_DECK_CONTENT.md`; thay `[Tên đề tài chính thức]`, họ tên, GVHD.
- [ ] Tự vẽ sơ đồ cho slide 2, 3, 5.
- [ ] Diễn tập `DEFENSE_SCRIPT.md` có bấm giờ; mục tiêu 12–15 phút.
- [ ] Luyện `DEFENSE_QA.md`, nhất là câu 13, 14, 16, 18, 24, 29, 30, 31.

## Demo

- [ ] Làm `PRE_DEMO_CHECKLIST.md` (trong `outputs/review3/rl_final_integration_v1/release_uat_v1/`) trên chính máy bảo vệ.
- [ ] Diễn tập `DEMO_PRESENTATION_SCRIPT.md`, đo thời gian thực.
- [ ] Có sẵn 2 ZIP ADSynth.
- [ ] Mở sẵn thư mục fallback: `figures/`, `tables/`, `release_uat_v1/screenshots/`.
- [ ] Không có bước nào dùng A3.
- [ ] Sau demo, làm `POST_DEMO_CLEANUP.md`.

## Mã nguồn, nếu trường yêu cầu nộp

- [ ] Cập nhật `README.md`: đoạn mở đầu còn ghi "current A3 workspace".
- [ ] Tự commit và đặt tag khi đã duyệt (lượt này không commit, không tag).
- [ ] Nếu cần đóng gói, loại `node_modules`, `outputs/` lớn, `demo/_retired_a3/`, trừ khi trường yêu cầu.

## Trước khi vào phòng

- [ ] Có sẵn bản PDF của slide và luận văn.
- [ ] Máy demo đã sạc, đã thử máy chiếu và độ phân giải.
- [ ] Nhớ ba câu: "Return so với Greedy là chưa xác nhận"; "Choke point là phản thực tế trên graph mô phỏng"; "Đây là nguyên mẫu nghiên cứu".

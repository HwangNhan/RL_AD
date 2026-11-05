# Bàn giao — final_submission_v1

## Trạng thái: `FINAL_SUBMISSION_READY_WITH_LIMITATIONS`

Bộ tài liệu đã đủ để viết luận văn, làm slide và diễn tập. Không có sai lệch bằng chứng. Chưa ghi `FINAL_SUBMISSION_READY` vì còn các vấn đề không chặn nộp bài, mục "Hạn chế còn lại".

## Đối chiếu tiêu chí

| # | Tiêu chí | Kết quả |
|---:|---|---|
| 1 | Tất cả tài liệu được tạo | Đạt: 12/12 |
| 2 | Không có số liệu mâu thuẫn chưa ghi chú | Đạt: 5 khác biệt đã ghi trong `FINAL_AUDIT.md` |
| 3 | Câu thắng/thua đúng luật | Đạt: 22/22 nhóm giá trị |
| 4 | Hình/bảng tham chiếu tồn tại | Đạt |
| 5 | Integrity | Đạt: `integrity_after.json` |
| 6 | Không train, không chạy episode | Đạt |
| 7 | Không sửa bằng chứng lịch sử | Đạt |
| 8 | A3 không có trong active demo | Đạt |
| 9 | Known limitations được trình bày rõ | Đạt |
| 10 | Checklist nộp bài và demo | Đạt |

## File

| File | Dùng để |
|---|---|
| `THESIS_CHAPTER_3_4_FINAL.md` | Chương 3–4, mục A–Q |
| `SLIDE_DECK_CONTENT.md` | Nội dung 18 slide, kèm hình và lời nói |
| `DEFENSE_SCRIPT.md` | Bài nói liền mạch |
| `DEFENSE_QA.md` | 35 câu hỏi khó |
| `DEMO_PRESENTATION_SCRIPT.md` | Kịch bản demo, fallback |
| `SUBMISSION_CHECKLIST.md` | Việc cần làm trước khi nộp và bảo vệ |
| `FINAL_AUDIT.md` | Kết quả kiểm toán, các xung đột nguồn |
| `RELEASE_CANDIDATE_MANIFEST.json` | SHA-256 của toàn bộ release candidate |
| `PRE_FLIGHT.md`, `integrity_before.json`, `integrity_after.json` | Trạng thái trước và sau |

Bảng, hình và dữ liệu gốc không được sao chép; các tài liệu chỉ tham chiếu đường dẫn, và manifest ghi SHA.

## Điểm mới phát hiện trong lượt này

1. **Nguồn gốc 159 byte:** đó là của Dijkstra −ln(ps) (trung bình 145 và 188 byte), không phải Dijkstra ít hop (145 byte). `R3_FINAL_RL_RESULTS.md` đúng; hai báo cáo sau chép nhầm.
2. **Trích dẫn đã được đối chiếu với preprint.** Ba sắc thái mới được đưa vào luận văn: NetSecGame không phải AD; Rigaki có hai cách diễn đạt −1; Goel xét ba kiểu phân phối.
3. **Threats mới được nêu rõ:** static-abort bất lợi cho Dijkstra ít hop; không hiệu chỉnh đa so sánh; latency của Q và baseline đo ở hai đợt khác nhau.

## Hạn chế còn lại (không chặn nộp bài)

- UAT cuối dùng ADSynth, chưa UAT trên SharpHound thật ngoài A3.
- Đề cương gốc không có trong repo, nên tên baseline chỉ đối chiếu được qua `AMENDMENT.md`.
- DOI và số trang chưa đối chiếu trên bản của nhà xuất bản.
- Thời lượng bài nói là ước tính, chưa diễn tập.
- `README.md` còn mở đầu "current A3 workspace".
- Sơ đồ cho slide 2, 3, 5 chưa có.

## `R3_LOG.md`

Lượt này **không** ghi thêm vào `R3_LOG.md`, vì brief chỉ cho tạo tài liệu mới. Nếu muốn giữ nhật ký liền mạch, có thể thêm dòng sau:

> rl final_submission_v1 (2026-11-05): tạo tài liệu luận văn, slide, Q&A, demo, audit trong `outputs/review3/final_submission_v1/`. Không train, không chạy UAT. Integrity đạt. Trạng thái `FINAL_SUBMISSION_READY_WITH_LIMITATIONS`.

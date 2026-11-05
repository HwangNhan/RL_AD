# Pre-flight — final_delivery_v1

## File đã đọc

`final_submission_v1/`: `FINAL_HANDOFF.md`, `FINAL_AUDIT.md`, `THESIS_CHAPTER_3_4_FINAL.md`, `SLIDE_DECK_CONTENT.md`, `DEFENSE_SCRIPT.md`, `DEFENSE_QA.md`, `DEMO_PRESENTATION_SCRIPT.md`, `SUBMISSION_CHECKLIST.md`, `RELEASE_CANDIDATE_MANIFEST.json`.

Cùng với: `R3_FINAL_RL_RESULTS_ALIGNED.md`, `release_uat_v1/DEMO_RUNBOOK.md`, `PRE_DEMO_CHECKLIST.md`, `RELEASE_READINESS.md`, `README.md`, `R3_LOG.md`.

## Mẫu của trường

| Tìm | Kết quả |
|---|---|
| Mẫu luận văn `.docx`, `.dotx` | **Không có.** File duy nhất `outputs/presentation_20261028/RL_ADPath_Chapters_3_4_Methodology_Results.docx` là bản xuất cũ của dự án, không phải mẫu; không dùng |
| Mẫu slide `.pptx`, `.potx` | **Không có** |
| Quy định trích dẫn, định dạng của trường | **Không có** |
| Tên trường, sinh viên, MSSV, GVHD, tên đề tài chính thức | **Không có.** Để placeholder, không suy đoán |

## Công cụ

| Công cụ | Trạng thái |
|---|---|
| Word, PowerPoint | **Không có** trên máy |
| `python-docx` 1.2.0 | Có sẵn |
| `pptxgenjs` 4.0.1, `python-pptx` 1.0.2 | Cài vào scratchpad của phiên, không cài vào hệ thống hay repo |
| LibreOffice 26.2.7 | Tải về scratchpad và giải nén (`msiexec /a`), không cài vào hệ thống. Đã kiểm SHA-256 với file công bố và chữ ký số The Document Foundation. Xóa khi xong |
| PyMuPDF | Có sẵn; dùng để render PDF thành ảnh |
| Font Times New Roman, Cambria, Calibri | Có trên máy; render thật, không bị thay thế |

## Integrity đã chụp (`integrity_before.json`)

| Nhóm | Số file | Kết quả |
|---|---:|---|
| Bằng chứng | 26 | Khớp manifest |
| File khóa cũ | 32 | Khớp bản ghi |
| Lõi C5, baseline | 10 | Chụp mới |
| Dữ liệu final | 19 | Chụp mới |
| Bảng và hình | 35 | Chụp mới |
| `final_submission_v1` | 12 | Chụp mới |
| Báo cáo lịch sử | 36 | Chụp mới |
| Source backend | 178 | Chụp mới |
| Source frontend | 155 | Chụp mới |
| Test backend | 225 | Chụp mới |
| ZIP A3 | 6 | Chụp mới |
| `README.md`, `R3_LOG.md` | 2 | Chụp mới |

Cổng 8000 và 5173 trống khi kiểm tra lúc viết báo cáo này. Lượt này không khởi động ứng dụng.

## Dự kiến sửa

Chỉ hai file có sẵn: `README.md` (phần mô tả) và `outputs/review3/R3_LOG.md` (append). Mọi thứ khác là file mới trong `outputs/review3/final_delivery_v1/`.

## Tuyệt đối không sửa

File bằng chứng; file khóa hash; C5, reward, transition, horizon, filter; baseline; dữ liệu final; bảng và hình; `final_submission_v1/`; báo cáo lịch sử; source backend và frontend; test; dữ liệu A3.

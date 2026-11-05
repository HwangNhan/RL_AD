# Kiểm toán cuối — final_submission_v1

**Kết quả:** không có sai lệch bằng chứng. Có 5 chỗ khác biệt giữa các báo cáo cũ (đã ghi và xử lý ở mục 1) và 6 vấn đề không chặn nộp bài (mục 8).

**Cách kiểm:** script chỉ đọc so các tài liệu final với `main_benchmark.csv`, `complete_benchmark.csv` và các nguồn khác. Việc đối chiếu các câu chữ còn lại, và các nhận định ở mục 2–3, được làm bằng cách đọc.

## 1. Xung đột giữa các nguồn

Báo cáo lịch sử giữ nguyên. Tài liệu final dùng cột "Giá trị dùng".

| # | Xung đột | Vị trí | Dữ liệu gốc cho thấy | Giá trị dùng |
|---:|---|---|---|---|
| 1 | Đường Dijkstra ít hop đã lưu ghi "≈ 159 byte" | `R3_FINAL_RL_RESULTS_ALIGNED.md:76`, `BASELINE_ALIGNMENT_REPORT.md:32` | `traditional_baseline_results.csv`: 145 byte ở 123/123 dòng. 159,33 là của **Dijkstra −ln(ps)**, trung bình nhóm của các giá trị 145 và 188. Vậy `R3_FINAL_RL_RESULTS.md:69` đúng; hai báo cáo sau chép nhầm | **145 byte** |
| 2 | Cached latency "≈ 0,04 µs" và "0,035 µs" | `R3_FINAL_RL_RESULTS_ALIGNED.md:51` và `tables/TABLE_MAIN_BENCHMARK.md` | Dijkstra ít hop: 3,50 × 10⁻⁸ s. Hai cách ghi khác nhau do làm tròn, không phải mâu thuẫn | **0,035 µs** |
| 3 | `main_benchmark.csv` ghi cached latency `0.000000`, cached RAM `0.000 MiB` | Cột Dijkstra | CSV làm tròn. Giá trị thật lấy từ `traditional_baseline_results.csv` với cùng cách gộp | 0,035 µs; 145 byte |
| 4 | `P(detected)` có chênh lệch ghi −0,046 kèm KTC dương | `BASELINE_ALIGNMENT_REPORT.md` | CSV ghi +0,045889 theo hướng có lợi cho Q | **+0,046** với KTC [0,007; 0,085] |
| 5 | Nguyên nhân Q có top-3 tốt hơn được viết như sự thật đã đo | `THESIS_RL_METHOD_AND_RESULTS.md`, mục K | Không có phép đo riêng | Chỉ ghi kết quả; nguyên nhân ghi là **giả thuyết** (`DEFENSE_QA.md`, câu 26) |

Bản chương cũ còn được sửa ở hai chỗ khác:
- Chẩn đoán "khoảng cách tới DP" nay ghi rõ là đo trên 6 run development.
- Thêm mục threats to validity đầy đủ: static-abort, đa so sánh, thời điểm đo latency.

## 2. Số liệu

| Kiểm tra | Kết quả |
|---|---|
| Nhóm giá trị (giá trị, chênh lệch, KTC, W/T/L, nhãn) của bảng I, J, L, M trong `THESIS_CHAPTER_3_4_FINAL.md` so với CSV | **22/22 khớp** |
| Số thập phân trong 5 tài liệu final có truy được về nguồn không | **0 số không rõ nguồn** |
| Số liệu mục 4 của brief | Khớp hoàn toàn |
| Hội tụ 38,0 / 45,3 / 47,2 / 49,0 / 50,6 | Khớp `final_runs.jsonl.gz` (tính lại ở giai đoạn trước: 38,02 / 45,25 / 47,22 / 48,99 / 50,57) |
| 41 entry, d* = 3 | 123/123 dòng có đường dài 3 |
| 615 run | 123 dòng × 5 seed |
| Dev và holdout không trùng entry | Đã kiểm trên plan: giao rỗng |
| Khoảng train 14,6–104,6 s | Đọc từ `final_runs.jsonl.gz` |
| Khoảng cách tới DP 9,83 | 60,3905 − 50,5648 |
| Ngưỡng làm tròn 0,2075 → 0,208 | Làm tròn nửa lên, khớp các báo cáo |

Các con số không nằm trong hai CSV đều được script truy tới một danh sách nguồn có tên: tham số C5, t = 2,262, hội tụ, Dyna-Q trên dev, ba giá trị DP / static-abort, chẩn đoán +12,50 trong `AMENDMENT.md`, 2.308 action từ telemetry.

## 3. Các câu "Q thắng"

Mọi nhãn trong bảng được kiểm tự động với cột `winner` của CSV.

| So với | Q thắng (đúng luật) | Đối thủ thắng | Chưa xác nhận |
|---|---|---|---|
| Dijkstra ít hop | return, P(goal), P(detected), cold latency, ΔV, ΔP(goal), coverage | số action, cached latency, RAM khi lưu đường, train | RAM lạnh, tỷ lệ mất đường |
| Greedy topology | P(detected), warm latency, ΔV, ΔP(goal), coverage | số action, RAM lạnh, train | **return, P(goal)**, cold latency, tỷ lệ mất đường |
| Dijkstra −ln(ps) (bổ sung) | cold latency, RAM lạnh | return, P(detected), số action, ΔV, ΔP(goal), coverage | P(goal) |
| Greedy theo ps (bổ sung) | ΔP(goal), coverage | RAM lạnh | return, P(goal), P(detected), số action, ΔV, cold latency |

Lời nói và Q&A không có câu "Q thắng" nào vượt quá các ô trên (đọc lại toàn bộ).

## 4. Tên baseline, reward và trích dẫn

| Kiểm tra | Kết quả |
|---|---|
| Tên baseline thống nhất | Đạt. Ba phương pháp chính đúng định nghĩa của brief. Dijkstra −ln(ps), Greedy theo ps và DP chỉ ở phần bổ sung/oracle |
| Công thức reward và giá trị ròng | Đạt: khớp `configs/reward_profile_rigaki_goel_v1.yaml` |
| Rigaki et al. | **Đã đối chiếu preprint arXiv 2308.12086:** −1 mỗi bước, 100 tới goal, −50 bị phát hiện, môi trường NetSecGame |
| Goel et al. | **Đã đối chiếu preprint arXiv 2204.03397v3:** ps = 1 − pd − pf; phân phối đều độc lập từ 0 tới 0,2 là một trong ba kiểu phân phối |

**Sắc thái mới phát hiện, đã đưa vào tài liệu:**
1. NetSecGame không phải môi trường AD.
2. Rigaki có hai cách diễn đạt về −1. Cách đồ án theo cho ra +99.
3. Goel xét ba kiểu phân phối; đồ án chỉ dùng kiểu độc lập.

**Chưa đối chiếu:** số trang và DOI trên bản chính thức của nhà xuất bản (lấy từ cấu hình, không có trong preprint). Tên đầu đủ của tác giả cần ghi theo quy định trích dẫn của trường.

## 5. Quét cụm từ rủi ro

Quét 5 tài liệu final và 5 báo cáo nguồn. Có 17 kết quả, đều là câu cấm hoặc câu phủ định, không phải khẳng định. **Không cần sửa.**

| File | Dòng | Cụm từ | Bối cảnh |
|---|---:|---|---|
| `DEMO_PRESENTATION_SCRIPT.md` | 60 | Q thắng toàn diện, thắng toàn diện, Q luôn tốt hơn, Q tối ưu | Danh sách "Câu không được nói" |
| `DEMO_PRESENTATION_SCRIPT.md` | 61 | thắng Greedy về return | như trên |
| `DEMO_PRESENTATION_SCRIPT.md` | 62 | tốt hơn Dijkstra trọng số | như trên |
| `DEMO_PRESENTATION_SCRIPT.md` | 63 | luôn nhanh hơn | như trên |
| `DEMO_PRESENTATION_SCRIPT.md` | 66 | remediation đã áp dụng | như trên |
| `rl_final_integration_v1/THESIS_RL_METHOD_AND_RESULTS.md` | 174 | remediation đã áp dụng | Câu phủ định |
| `rl_final_integration_v1/THESIS_RL_METHOD_AND_RESULTS.md` | 233 | 6 cụm từ cấm | Danh sách "Không được viết" |
| `outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md` | 127 | tốt hơn Greedy về return | Danh sách "Không được viết" |

`production-ready`, `optimal Q`, `real-world detection probability`, `remediation AD thật`: **0 kết quả**.

## 6. Phạm vi

| Kiểm tra | Kết quả |
|---|---|
| A3 không nằm trong active demo | Đạt. 15 lần nhắc trong tài liệu final đều là: tên action model, nêu hạn chế, lệnh "không dùng A3", hoặc câu trả lời khi được hỏi. Không có bước demo hay fallback nào dùng A3. `GroundedAnalysisPage`, `RlFinalResultsPage` và `GroundedResultView` không có chữ A3 |
| Không dùng kết quả một task để kết luận | Đạt. Số một task không xuất hiện trong chương luận văn, slide, bài nói hay kịch bản demo; có cảnh báo ở các chỗ liên quan |
| Không gọi hệ thống production-ready | Đạt; ghi là nguyên mẫu nghiên cứu |
| Không nói remediation đã áp dụng thật | Đạt |
| Không giấu Dijkstra trọng số xác suất | Đạt: chương mục M, slide 14, bài nói, câu 13–16 |
| Công khai amendment sau holdout | Đạt: mục O, slide 14 và 16, câu 13–15 |

## 7. Đường dẫn và số lượng

| Kiểm tra | Kết quả |
|---|---|
| Đường dẫn hình/bảng/file trong tài liệu | 80 đường dẫn được quét, tất cả tồn tại |
| Bảng và hình | 8 bảng; 9 hình × (PNG, SVG, MD) |
| Câu hỏi Q&A | 35 (yêu cầu ≥ 30), đủ 17 chủ đề bắt buộc |
| Slide | 18 |
| Bài nói | Khoảng 1.500 từ. Thời lượng 12–15 phút là **ước tính**, chưa đo; cần diễn tập |

## 8. Vấn đề không chặn nộp bài

| # | Vấn đề | Đề xuất |
|---:|---|---|
| 1 | `README.md` vẫn mở đầu "current A3 workspace" | Không sửa trong lượt này vì brief chỉ cho tạo tài liệu mới. Cần sửa nếu nộp kèm mã nguồn |
| 2 | `docs/RL_ADPATH_DEFENSE_QA.md` là Q&A cũ của V2.2, số liệu khác | Không dùng; dùng `DEFENSE_QA.md` |
| 3 | Đề cương không có trong repo | Tôi chỉ dựa vào mô tả trong `AMENDMENT.md`. Cần tự đối chiếu tên baseline với đề cương gốc |
| 4 | UAT cuối dùng ADSynth, chưa UAT trên SharpHound thật ngoài A3 | Đã nêu trong luận văn, slide, bài nói |
| 5 | Lịch sử `FINAL_INTEGRATION_HANDOFF.md` còn nhắc đường dẫn demo A3 cũ | Đúng về lịch sử; có `demo/RETIRED_A3.md` giải thích |
| 6 | Không có sơ đồ pipeline hay sơ đồ bài toán có sẵn cho slide 2, 3, 5 | Cần tự vẽ theo mô tả |

**Kết luận integrity:** xem `integrity_after.json`.

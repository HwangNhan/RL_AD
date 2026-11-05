# Bằng chứng RL cuối cùng — rl_final_integration_v1

Khóa ngày 2026-11-04 22:09 (+0700). Giai đoạn này chỉ **đọc và trình bày** bằng chứng đã có:
- Không train lại Q, không chạy episode mới, không tuning.
- Không đổi reward, transition, C5, baseline, holdout hay luật thắng.
- Không ghi đè hay xóa artifact lịch sử nào.

## Thiết lập được khóa

| Hạng mục | Giá trị |
|---|---|
| Phương pháp cuối | Goal-aware filtered Q-learning, cấu hình C5 (`configs/grounded_v2_c5_freeze.yaml`) |
| Baseline bảng chính | Dijkstra ít hop truyền thống (static, cost = 1); Greedy topology truyền thống (chỉ dùng hop tới goal) |
| Đối chứng mạnh (chỉ ở mục phụ) | Dijkstra −ln(ps) static-abort và fallback; Greedy theo xác suất; DP oracle |
| Holdout | 41 entry × 3 manifest (20261111/12/13) × 5 seed Q (101–105) = 615 run Q; 123 lần đánh giá mỗi baseline; 10 nhóm cấu trúc |
| Cách gộp | seed → task → nhóm (trong mỗi manifest) → trung bình manifest → trung bình không trọng số 10 nhóm |
| Luật thắng (khóa trước kết quả) | chênh lệch nghiêng về Q **và** KTC 95% (t, 9 bậc tự do, t = 2,262) không chứa 0 **và** Q tốt hơn ở ≥ 6/10 nhóm |
| Amendment | `baseline_alignment_v1` (plan `7efe5f11…`) lập **sau** holdout để đưa về đúng baseline của đề cương; Q không train lại |

## Nguồn sự thật

Hash SHA-256 và kích thước đầy đủ nằm trong `FINAL_EVIDENCE_MANIFEST.json` (26 file). Không sao chép file dữ liệu lớn nào.

| Vai trò | File |
|---|---|
| Báo cáo luận văn cuối | `outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md` |
| Benchmark chính | `baseline_alignment_v1/main_benchmark.csv` |
| Kết quả baseline theo task × manifest | `baseline_alignment_v1/traditional_baseline_results.csv` |
| Tổng hợp 10 nhóm | `baseline_alignment_v1/traditional_group_summary.csv` |
| Metric Q thắng / Q thua hoặc chưa xác nhận | `rl_strengths_traditional.csv` / `limitations_traditional.csv` |
| Dữ liệu run Q holdout | `final_evaluation_v1/final_runs.jsonl.gz` (123 dòng `hold` × 5 seed, cộng 18 dòng smoke Dyna) |
| Đối chứng mạnh (phụ) | `outputs/review3/R3_FINAL_RL_RESULTS.md`, `final_evaluation_v1/complete_benchmark.csv` |

## Integrity

`integrity_before.json` ghi lại hash của 26 file bằng chứng và 32 dependency khóa cũ trong `plan_smoke_v1.yaml`. **Đo:** 32/32 dependency khóa cũ khớp hash đã ghi.

## Sản phẩm của giai đoạn này

| Thư mục / file | Nội dung |
|---|---|
| `tables/` | 8 file bảng; bảng chính có cả `.md` và `.csv` |
| `figures/` | 9 hình, mỗi hình gồm `.svg`, `.png` (2×) và `.md` (caption + diễn giải) |
| `THESIS_RL_METHOD_AND_RESULTS.md` | nội dung chương 3–4 (mục A–O) |
| `BACKEND_UI_AUDIT.md` | audit backend/UI, chỉ đọc |

Bảng và hình được sinh bằng `scripts/rl_final_integration_build.py`. Script chỉ đọc nguồn chính thức. PNG được render bằng Edge headless từ SVG, vì máy không có matplotlib.

## Ghi chú về số liệu (phát hiện khi tính lại từ dữ liệu gốc)

1. **RAM phục vụ khi Dijkstra đã lưu đường là 145 byte, không phải "≈ 159 byte".** `traditional_baseline_results.csv` ghi đúng 145 byte (pickle của đường) ở cả 123/123 dòng.
   - Con số "≈ 159 byte" trong `R3_FINAL_RL_RESULTS_ALIGNED.md` (dòng 76) và `BASELINE_ALIGNMENT_REPORT.md` (dòng 32) không khớp với dữ liệu.
   - Theo luật không ghi đè artifact lịch sử, hai file đó **giữ nguyên**. Mọi bảng và hình mới dùng 145 byte.
   - Kết luận không đổi: Dijkstra vẫn thắng Q ở chỉ số này (0/0/10).
2. **`main_benchmark.csv` làm tròn tới 6 chữ số thập phân.** Vì vậy cached latency của Dijkstra hiện thành `0.000000`, và cached RAM thành `0.000 MiB`.
   - Bảng mới tính lại hai giá trị này từ `traditional_baseline_results.csv` bằng đúng cách gộp nhóm: 0,035 µs và 145 byte.
   - Warm latency của Q (65 µs) và Greedy (36 ms) giữ nguyên độ chính xác như trong CSV.
3. **Hội tụ được tính lại từ `final_runs.jsonl.gz`:** 38,02 / 45,25 / 47,22 / 48,99 / 50,57. Sau khi làm tròn, các giá trị khớp với báo cáo (38,0 / 45,3 / 47,2 / 49,0 / 50,6).
4. **Thanh lỗi trong hình là KTC 95% của trung bình từng phương pháp qua 10 nhóm.** Chúng được tính bằng cùng t-interval từ `traditional_group_summary.csv`; không có KTC nào bịa ra.
   - Kết luận thắng/thua luôn dùng **KTC của chênh lệch ghép cặp** trong `main_benchmark.csv`, không dùng mức chồng lấn thanh lỗi.
   - Latency và RAM không có giá trị theo nhóm trong file tổng hợp, nên hai hình này không có thanh lỗi.

## Những câu không được viết

"Q thắng toàn diện", "Q luôn nhanh hơn", "Q tối ưu", "Q thắng Greedy về return", "Q tốt hơn weighted Dijkstra", "remediation đã áp dụng trên AD thật".

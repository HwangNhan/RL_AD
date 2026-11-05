# Pre-flight — final_submission_v1

Làm trước khi viết tài liệu.

## Process và cổng

- Không có worker, uvicorn, vite hay training nào của dự án đang chạy.
- Cổng 8000, 8001, 5173, 4173, 9333 đều trống.
- Đang chạy nhưng không thuộc dự án, nên không đụng tới: Edge của người dùng, một node thuộc runtime Codex.

## Hash đã chụp (`integrity_before.json`)

| Nhóm | Số file | Kết quả |
|---|---:|---|
| Bằng chứng RL | 26 | Khớp `FINAL_EVIDENCE_MANIFEST.json` |
| File khóa cũ | 32 | Khớp `plan_smoke_v1.yaml` |
| Lõi C5, reward, transition, baseline, choke | 10 | Chụp mới |
| Dữ liệu final (`final_evaluation_v1`, `baseline_alignment_v1`) | 19 | Chụp mới |
| Bảng và hình | 35 | Chụp mới |
| Báo cáo aligned, strong comparator, tài liệu integration | 13 | Chụp mới |
| Tài liệu và dữ liệu UAT | 22 | Chụp mới |
| ZIP A3 lịch sử | 6 | Chụp mới |
| Source grounded-v2 và frontend | 11 | Chụp mới |

## Nguồn đã đọc

- `outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md`, `outputs/review3/R3_FINAL_RL_RESULTS.md`
- `outputs/reward_reference_v2_grounded/baseline_alignment_v1/`: báo cáo, `AMENDMENT.md`, `main_benchmark.csv`, `rl_strengths_traditional.csv`, `limitations_traditional.csv`, `traditional_group_summary.csv`
- `outputs/reward_reference_v2_grounded/final_evaluation_v1/`: `complete_benchmark.csv`, `final_runs.jsonl.gz`, `plan.yaml`
- `outputs/review3/rl_final_integration_v1/`: `THESIS_RL_METHOD_AND_RESULTS.md`, `tables/`, `figures/`, `FINAL_EVIDENCE_MANIFEST.json`
- `outputs/review3/rl_final_integration_v1/release_uat_v1/`: `FINAL_HANDOFF.md`, `DEMO_RUNBOOK.md`, `UAT_REPORT.md`, `RELEASE_READINESS.md`, `A3_RETIREMENT_REPORT.md`
- `configs/reward_profile_rigaki_goel_v1.yaml`, `configs/reward_profile_rigaki_goel_v1_pilot.yaml`, `configs/grounded_v2_c5_freeze.yaml`
- Bản preprint arXiv của hai bài báo reward và transition, để đối chiếu trích dẫn.

## Ràng buộc của lượt này

Không train, không chạy episode, không tuning, không chạy UAT, không mở dataset mới, không sửa file bằng chứng hay báo cáo lịch sử, không commit/push, không tạo ZIP dự án.

Công cụ kiểm tra (integrity, đối chiếu số) chỉ đọc và nằm ngoài repo.

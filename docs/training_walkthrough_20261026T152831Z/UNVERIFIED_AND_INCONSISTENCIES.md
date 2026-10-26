# Điểm chưa xác minh, tài liệu cũ lệch, và giới hạn

## A. Chưa xác minh (không được suy đoán thành sự thật)

| Mã | Nội dung | Vì sao chưa xác minh |
|---|---|---|
| U-1 | Hệ điều hành "Windows Server 2022" của DC; tên DC (`DC01` hay `rlad-dc-fsiu`); collector là `PC01` Windows 10 | `CHAPTER_4_EXPERIMENTAL_INPUT.md` nói `DC01.ad.rladpath.com` (Windows Server 2022) và `PC01` (Windows 10); `A3/…/manifests/source-inventory.json` ghi DC `rlad-dc-fsiu`, endpoint `NHAN2`, assembler `PC01`. Không có artifact nào ghi phiên bản hệ điều hành. Nguồn có thẩm quyền cho tên máy là các manifest trong chính bộ A3 |
| U-2 | Máy nào chạy SharpHound cho từng snapshot A3; cách ZIP chuyển từ AD Lab sang máy phân tích | manifest chỉ ghi `assembler_host`/`assembler_account` và đường dẫn nguồn tại thời điểm lắp ráp |
| U-3 | Deployment "Windows Server analysis node" riêng | không có bằng chứng; mọi run nằm trong `C:\Users\NguyenNhan\Desktop\A1` |
| U-4 | ADSynth chạy trên cùng máy vật lý với backend | chỉ suy từ đường dẫn `C:\Users\NguyenNhan\Downloads\ADSynth-main` (cùng profile người dùng) |
| U-5 | Nguyên nhân hai run không có `result.json` (`bf83b754` — ZIP `20261016011739_BloodHound.zip`; `85dc5129`) | không đọc `progress.json`/`worker.log` của chúng trong audit này |
| U-6 | Nguyên nhân hai run `7dc4a3c6`/`a4937761` (06:42Z, 06:48Z) ra `path_and_choke_point` trên ZIP có run khác ra `adaptive_comparison` | chỉ có ghi chép phiên làm việc (ngân sách gate trước `A1_screening_budget_v1`), chưa kiểm lại bằng artifact |
| U-7 | Cách ghi chi tiết effect của từng loại action trong `transition` (ADD_MEMBER → `added_memberships`, roast → `obtained_tickets`) | không đọc từng dòng `attack_path_env.py` trong lần audit này |
| U-8 | Hành vi UI thật (bộ lọc đồ thị, click, nhãn hiển thị) | chỉ đọc code component, không chạy giao diện |
| U-9 | Chi tiết các amendment ngoài các file đã liệt kê (vd. `choke_point_sealed.py`, `qfreeze_v22.py` bên trong) | chỉ đọc `amendment.yaml` |
| U-10 | Dữ liệu và kết quả của các run/choke-point test **trước** `RESET_NOTE.md` (2026-10-24) | artifact đã bị xóa; chỉ còn ghi chú tóm tắt |
| U-11 | `outputs/p1_snapshot_20261017/historical_A1_intake` và `outputs/persistence_performance/…/synthetic-source` | ACL chặn truy cập; không đọc |
| U-12 | `outputs/uploads/UP_d562065190294e79/snapshot` | cần phiên có quyền nâng cao (đã ghi trong phiên trước); không đọc |
| U-13 | Hiệu lực thống kê của các so sánh seed (5/0/0, Hit@k) | không có kiểm định trong artifact |

## B. Tài liệu cũ khác code/config hiện tại

| Mã | Tài liệu cũ | Điều thực tế (nguồn có thẩm quyền) |
|---|---|---|
| I-1 | `docs/CHAPTER_4_EXPERIMENTAL_INPUT.md`: DC = `DC01`, collector `PC01` | `source-inventory.json`: DC `rlad-dc-fsiu` (xem U-1) |
| I-2 | `docs/KAP_INTEGRATION_REPORT.md`: SharpHound 2.17.0, `Default` methods, collector `RLAD-WIN03`, 316 node/919 edge | dataset **KAP-demo-01 (2026-10-08)**, khác dataset A3; A3 dùng 2.16.0.0 `DCOnly` — không dùng lẫn |
| I-3 | `docs/V22_UNIFIED_CONTRACT.md` | cũ hơn code (gate ba trạng thái, `timings.json`, tái dùng bằng chứng trong run) |
| I-4 | `CURRENT_STATE_HANDOFF.md` (2026-10-24; chỉ đọc 80 dòng đầu) mô tả cây thư mục và entry point của thời A3 (`run_pipeline.py`, `scripts/train_adsynth_qlearning.py`…) | code hiện tại có thêm luồng V2.2 hợp nhất (`/api/analysis/*`, `auto_analysis`); handoff không phản ánh luồng này trong phần đã đọc |
| I-5 | `docs/CURRENT_RUN_INDEX.json` | trỏ vào `outputs/A3_current/…` đã bị xóa (đã được `CURRENT_STATE_HANDOFF.md` ghi nhận là dangling) |
| I-6 | `README.md` mô tả A3 mặc định seed 42/43/44, 30 episode, horizon 10 | khác hoàn toàn cấu hình V2.2 (10.000 episode, seed 21–25, horizon 8) |
| I-7 | `configs/v2_2_risk_freeze.yaml` ghi hash `v22.py = 9a65611a…` | file hiện tại `a25cb57b…`; khớp amendment `A1_screening_budget_v1` (`new_sha256`) |
| I-8 | `V2_2_VERDICT.json` nêu `q_configuration.sha256 = 56b4205c…` | đây là **content hash** nằm trong file; **hash file** hiện tại là `bfb69c8e…` (V2.3 plan dùng hash file này) — hai loại hash khác nhau |
| I-9 | `rl_development.py` mô tả V2.3 là "ablation" | `ARCHIVE_MANIFEST.json`: `preserved_experimental`, `not_promoted`; V2.3 từng có tuning + confirmation chính thức (`v2_3_confirmation_failed`) |
| I-10 | Walkthrough trước của tôi (`docs/RL_ADPATH_COMPLETE_WALKTHROUGH.md`) | mô tả V2.3 chỉ là "ablation"; mô tả reverse replay chưa nêu việc tăng `visits`; tie-break chưa phân biệt train/eval. Tài liệu **này** là bản chính xác hơn |
| I-11 | `.agents/rules/rl-adpath.md` quy tắc 14 ("một giai đoạn mỗi conversation, chờ duyệt plan") | nhiệm vụ này là tài liệu hóa, không phải giai đoạn phát triển; không vi phạm nhưng nên ghi nhận |
| I-12 | Kết quả cũ "baseline_advantage" (ADSynth choke test `20261024T021427Z`) | artifact đã xóa (U-10); chỉ còn tóm tắt trong `RESET_NOTE.md` |

## C. Giới hạn khoa học (được ghi trong chính artifact/config)
- Xác suất thành công/phát hiện là giả định thiết kế (`calibrated: false`).
- Dữ liệu V2.2 là `adsynth_derived_controlled`, synthetic, non-empirical.
- t4–t6 đã bị "nhìn thấy" sau V2.2; V2.3 chưa vượt gate.
- Mỗi lần train bắt đầu từ Q-table rỗng; không có chứng minh hội tụ/tổng quát hóa.
- Giá trị `training_success_rate` là có ε-khám phá, không bằng `goal_probability` chính xác.
- Q-table **không** được lưu lại ở luồng hợp nhất (`unified_v22.py:196–198`), nên không thể kiểm bảng Q sau run.

## D. Không làm
Không train, tuning, sinh graph/dataset, benchmark hay restart server; không sửa source/config/hash/artifact; không chạy collector, không tiếp cận AD thật; không chạy lại test (không có kết quả test mới trong tài liệu này; các log "passed" cũ không được dùng làm kết quả).

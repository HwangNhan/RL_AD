# Nhật ký R3: làm lại RL trên dữ liệu ADSynth (2026-10-31 → 2026-11-01)

Mỗi bước gồm: làm gì, vì sao, số liệu, file bằng chứng. Số liệu đo được ghi kèm file; giả định ghi rõ là giả định. Chi tiết từng chủ đề nằm trong các tài liệu riêng ở cuối file.

## A. Dọn dữ liệu cũ (2026-10-31, người dùng duyệt)
- Đã xóa: `outputs/uploads`, `analysis_runs`, `graph_cache`, `dataset_trash` (nội dung); `configs/datasets/UP_*.yaml`; 47/64 file trong `docs/`; `outputs/a3_real_v2` và `configs/datasets/A3_REAL_V2_*.yaml`. Người dùng tự sao lưu trước khi xóa.
- Giữ lại: V2.2/V2.3 và `outputs/review2_release` (bằng chứng Review 2); toàn bộ `src/` (140 module, đều đang được tham chiếu).
- Hệ quả đã biết: test `test_a3_registry_labels_follow_the_contract` hỏng vì đọc `outputs/a3_real_v2` (đã xóa).
- Giao diện: ẩn các dataset hệ thống khỏi danh sách (`frontend/src/pages/DataPage.tsx`; frontend 374 test pass).

## B. Hai dataset ADSynth đầu tiên do người dùng sinh: ad_easy / ad_hard (đã gỡ)
- `ad_easy.jsonl`: 50.141 node / 377.581 quan hệ, SHA-256 `489c597a…ee26a`. `ad_hard.jsonl`: 48.286 / 236.431, SHA-256 `18d68de9…41e92e`.
- **Bộ chuyển đổi** JSONL → dạng SharpHound mà code đang đọc: `src/rladpath/data/neo4j_jsonl.py` (7 test). Không thêm ngữ nghĩa mới; mọi quan hệ không hỗ trợ được đếm và báo cáo.
- **Catalog gốc quá lớn:** ad_easy có 25.316.396 action, trong đó KERBEROAST user × tài khoản là 25.163.930; build mất 236 s. ad_hard có 20.759.872 action, mất 192 s.
  → `src/rladpath/actions/scaled_catalog.py`: với goal OBJECT_CONTROL, các cặp này không bao giờ được dùng (dependency_slice loại hết), nên bỏ đi mà kết quả không đổi (16 test). Kết quả: ad_easy còn 154.064 action / 0,5 s / 950 MiB; ad_hard còn 89.200 / 0,3 s / 685 MiB. File: `ad_easy_build.json`, `ad_hard_build.json`.
- **Tập cặp entry × đích đầy đủ quá lớn:** ad_hard có 14.835 × 48.286 = 716.307.975 cặp; dựng mất 226 s; sắp thứ tự cấu trúc mất 42 s / 6,7 GiB. File: `ad_hard_analysis_profile.json`, `logs/measure_ad_hard.log`.
  → `src/rladpath/experiment_v2/scoped_universe.py` (giả định đã bị chiếm, đích theo SID; người dùng duyệt) và tùy chọn `scope` trong `lazy_universe.py`.
- **Luật chọn entry theo membership** (`membership_aware_entry_v1`, người dùng duyệt): ad_easy có 84% user bật (13.269/15.757) đặc quyền sẵn qua lồng nhóm, nên 0 entry hợp lệ. ad_hard có 58% đặc quyền sẵn, 10 entry hợp lệ (24 sau khi thêm quyền mở rộng).
- **Quyền mở rộng** ReadLAPSPassword (Computer) và AllExtendedRights (User) thành CONTROL_OBJECT, kèm counterfactual theo catalog cho phân tích choke point (`resumable_choke.py`, `candidate_analysis.py`; 8 test).
- Kết quả ad_hard: 264 cặp, **cả 264 chứng minh không tới được**; phân tích 362 s. File: `ad_hard_assumed_breach.json`, `logs/breach_ad_hard.log`.
- Kết luận: easy bão hòa, hard chết. Cả hai đã gỡ khỏi `datasets/`.

## C. ad_medium (tham số do trợ lý soạn, người dùng sinh)
- 8.643 node / 26.753 quan hệ. 37,7% user đặc quyền sẵn; 30 entry hợp lệ; chỉ 7/1.776 user thường tới được đích. Cả 4 user `Compromised` đều không dùng làm entry được.
- Đọc mã ADSynth tìm ra nguyên nhân: lồng nhóm sai cấu hình biến cả nhóm thành đặc quyền; lỗi quyền chỉ dùng được 2/8 loại; lỗi quyền của nhóm nhắm vào OU; nhãn `Compromised` gán cho user Kerberoastable, **không** do `user_comp` quyết định (giả định ban đầu của trợ lý là sai).
- File: `AD_MEDIUM_CHECK.md`, `ad_medium_*.json`. Đã xóa file dữ liệu; số liệu giữ lại.

## D. Kế thừa ACL qua OU, sửa luật entry, quét tham số
- `neo4j_jsonl.py` thêm `inherit_ou_aces` (5 test). Đây là xấp xỉ trên: coi mọi ACE trên OU là kế thừa được.
- Luật entry v2: ADD_MEMBER cấp qua nhóm tính nguồn là nhóm giữ quyền. Phép đo xấp xỉ đầu tiên cho "100% tới được" là kết quả **ảo** do bỏ sót điều kiện này; sau khi sửa còn 76%.
- Quét 24 bộ tham số ADSynth (`scripts/r3_adsynth_sweep.py`, `sweep/sweep.jsonl`): lồng nhóm 2% gây bão hòa (58–83%), 0% đạt tiêu chí; `permissions_on_groups` không có tác dụng.
- Chi tiết: `sweep/SWEEP_RESULT.md`.

## E. Hiệu năng (chứng minh không đổi kết quả)
| Thay đổi | Trước → sau | Test |
|---|---|---|
| Lọc ADD_MEMBER không bao giờ khả dụng (`scaled_catalog.prune_add_member`) | 3.657.434 → 98.948 action; 4,2 GB → 186 MB | `test_add_member_pruning.py`: 3.132 state có cùng tập action |
| Chỉ mục MemberOf (`env/membership_index.py`) | +46% transition/s ở bước liệt kê route | `test_membership_index.py` |
| Cache `legal_actions` (`env/legal_cache.py`) | DP 123 s → 29,7 s (dưới profiler) | `test_legal_cache.py`: DP trùng khớp |

Lỗi của trợ lý trong quá trình làm, đã sửa:
- kiểm tra độ mới của chỉ mục bằng `number_of_edges()` cũng tốn O(E), nên không nhanh hơn;
- một script đo bị O(n²);
- đếm sai số trường trong `FEATURES.md`.

## F. Chọn dataset và horizon
- Dataset chính: `datasets/ad_r3.jsonl` (SHA-256 `bc93fb05…028d14aed`), báo cáo `outputs/review3/R3_DATASET.md` (chuyển từ `datasets/` ngày 2026-11-01).
- Horizon phân tích choke point H = d\* (k = 0), có nguồn tài liệu (`HORIZON_POLICY.md`):
  - horizon 8: 0/20 cặp phân tích xong;
  - k = 0: 15/20 cặp xong;
  - k = 1: 0/10 cặp xong.

## G. Đặc tả MDP, sổ tham số, Features
- `MDP_SPEC.md`, `PARAMETER_REGISTER.md`, `FEATURES.md`.
- Bảng rủi ro `configs/r3_action_risk.yaml`: 3 dòng mới chép số của GenericAll, nhãn MITRE và event có nguồn.
- Horizon RL = d\*: DP với H = 4 không xong trong 30 phút (`dp_h4_probe.jsonl`); cả 11 đích có lát cắt 4,36–4,40 nghìn action.

## H. Tập task
- 100 entry chọn ngẫu nhiên, seed 20261103 (`training/reach_scan_s20261103.json`):
  - 673 cặp tới được (d\* = 3: 618; d\* = 4: 55); 418 cặp không tới được; 9 cặp chưa biết;
  - 99/100 entry cho cùng kết quả với cả 11 đích.
- Phân tích choke point (`training/task_analysis_s20261103.json`): 16 cặp xong. Có choke point là lỗi cấu hình sửa được: ACL của Print Operators trên máy S-00310, và phiên đăng nhập của một Domain Admin trên máy đó.

## I. Thử train: vấn đề khám phá
- Q-learning cấu hình V2.2 không học được: 0 lần thắng sau 10.000 và 100.000 episode.
- Với 1.000.000 episode count-based thì học được: Q/DP 0,9923, nhưng lần thắng đầu ở episode 477.012 và train mất 1.044 s.
- Agent ngẫu nhiên tới đích với xác suất 1,003 × 10⁻⁶. File: `training/EXPLORATION_PROBE.md`.
- **Người dùng quyết (2026-11-01):** duyệt loại action vô ích; Print Operators giữ nguyên, ghi chú là hạn chế (sổ tham số T5, Q7).

## J. Bộ lọc action khi train (`src/rladpath/env/goal_filter.py`)
- Chỉ khi train: tại state còn đường, bỏ action mà ngay cả khi thành công cũng không thể tới đích trong số bước còn lại. Kiểm bằng cấu trúc graph, không dùng xác suất, reward hay DP. Tại state đã hết đường thì giữ nguyên toàn bộ action.
- Phát hiện khi thiết kế: DP (`adaptive_gate.solve_with_action_values`) không có lựa chọn "dừng" khi còn action. Vì vậy lọc thô có thể đổi giá trị ở các state đã hết đường. Lời hứa ban đầu "giá trị tối ưu không đổi" là chưa chính xác, nên thiết kế được sửa: **đánh giá luôn trên env gốc so với DP gốc**.
- Test `tests/test_goal_filter.py` (9 test): danh sách lọc là tập con; rỗng đúng khi bản gốc rỗng; tập action bị bỏ đúng bằng tập vô ích tính bằng vét cạn độc lập; transition và reward không đổi.
- Lỗi phát hiện khi chạy và đã sửa: trainer gọi `legal_actions` trên state kết thúc nên bộ lọc phải trả nguyên danh sách ở đó; một điều kiện test quá chặt cho từng seed.

## Danh sách thay đổi code
- **Module mới:** `data/neo4j_jsonl.py`, `actions/scaled_catalog.py`, `experiment_v2/scoped_universe.py`, `env/membership_index.py`, `env/legal_cache.py`, `env/goal_filter.py`.
- **Module sửa (không thuộc nhóm khóa hash):** `experiment_v2/lazy_universe.py` (scope), `experiment_v2/resumable_choke.py` và `candidate_analysis.py` (counterfactual và catalog truyền vào).
- File khóa hash **không bị sửa**. Các thay đổi hành vi lúc chạy dùng context manager và đều có test so khớp với bản gốc.
- **Script:** `scripts/r3_build_graph.py`, `r3_measure_analysis.py`, `r3_assumed_breach.py`, `r3_dataset_metrics.py`, `r3_adsynth_sweep.py`; script thử nghiệm ở `scripts/r3_probes/` (chuyển từ thư mục tạm ngày 2026-11-01).
- **Test mới:** `test_neo4j_jsonl.py`, `test_scaled_catalog.py`, `test_extended_catalog.py`, `test_scoped_universe.py`, `test_ou_inheritance.py`, `test_add_member_pruning.py`, `test_membership_index.py`, `test_legal_cache.py`, `test_goal_filter.py`.
- **Config mới:** `configs/r3_action_risk.yaml`.

## Chưa ghi đủ / giới hạn của nhật ký
- Lệnh chạy cụ thể của từng bước nằm trong phần đầu các script và trong file kết quả (các trường `budgets`, `catalog`, `sample_seed`…), chưa được liệt kê lại ở đây.
- Không xem được `git status` (repo thuộc user Windows khác), nên danh sách thay đổi ở trên được tổng hợp theo nhật ký làm việc, không phải theo diff của git.

### J2. Đo bộ lọc khi train (task entry …1026 → Domain Admins, H = 3)
- Tại state đầu: 78 → **6** action được giữ. Tính chính xác mất 11,9 s cho 87.898 state AD (`scripts/r3_probes/r3_reach_cost.py`).
- Có bộ lọc: thắng ngay **episode 1**; tỷ lệ thắng khi train 75% (20 episode) và 70,5% (200 episode). Không lọc: 0 lần thắng sau 100.000 episode.
- Lần chạy chính thức đầu tiên **không in ra kết quả** vì bị giới hạn 25 phút cắt. Profile (`scripts/r3_probes/r3_profile_filtered_train.py`) cho thấy mỗi lượt gọi phải chạy transition cho khoảng 800 action mà không nhớ kết quả. Sửa: cache theo state AD, tính trên mọi action khả dụng chứ không trên `legal`, vì `legal` đã thiếu action thất bại của episode hiện tại; bản cache đầu tiên tôi viết mắc đúng lỗi này. Sau khi sửa, 200 episode mất 209 s, phần lớn là khởi động.
- Lượt thử chính thức (`training/filtered_probe_1026.jsonl`). DP: 19.364 state, 209 s, giá trị tối ưu 55,158. Policy được đánh giá **trên env gốc** so với DP gốc. Seed 1.

| Cấu hình | Train | Lần thắng đầu | Tỷ lệ thắng khi train | State trong bảng Q | Giá trị (env gốc) | Xác suất tới đích | **Q/DP** | State fallback |
|---|---|---|---|---|---|---|---|---|
| Không lọc, 1.000.000 episode count-based (mốc) | 1.044 s | 477.012 | 31,3% | 16.480 | 54,732 | 0,704 | 0,9923 | — |
| Lọc, 10.000 episode ε-greedy | 36,6 s | 1 | 70,0% | 499 | 51,717 | 0,689 | **0,9376** | 6 |
| Lọc, 10.000 episode count-based | 36,2 s | 1 | 69,3% | 618 | 52,531 | 0,689 | **0,9524** | 3 |
| Lọc, 100.000 episode ε-greedy | 141,2 s | 1 | 70,1% | 945 | 54,402 | 0,704 | **0,9863** | 0 |

- Số action trung bình được xét mỗi lượt: khoảng 12, so với khoảng 790 ở env gốc (giảm khoảng 98,5%).
- Mới chạy 1 seed trên 1 task, nên chưa đủ để kết luận về độ ổn định.

## K. Chọn cấu hình (đang chạy từ 2026-11-01)
- Kế hoạch khóa: `training/tuning_plan_v1.yaml` (SHA-256 `5893aff7…4d01ee`), bản giải thích `training/TUNING_PLAN.md`. Script `scripts/r3_tuning.py` (từ chối chạy nếu input đổi hash; chạy tiếp được nếu bị ngắt).
- Chia tập bằng seed 20261104: 15 entry chọn cấu hình / 41 entry báo cáo (d\* = 3); 5 entry d\* = 4 chỉ so với baseline; 38 entry không có đường; 1 entry chưa biết.
- Smoke test (1 task, 1 seed, không tính): Q/DP 0,980 ở 1.000 episode, 0,945 ở 2.000 episode, tức không tăng đều. Đây là lý do dùng 5 seed và lấy task tệ nhất làm chuẩn.
- Lưu ý đo đạc: trong lúc chạy chọn cấu hình, máy có thể chạy thêm việc khác, nên thời gian mỗi lần train trong `runs.jsonl` có thể bị nhiễu do tranh CPU. Thời gian không nằm trong luật chọn.

## L. Yêu cầu mới: upload bất kỳ file SharpHound nào cũng phân tích được (2026-11-01)
- Hiện trạng: đường upload (`api/service.py:252-269`) dựng catalog đầy đủ bằng `build_action_candidates`. Với dữ liệu cỡ 50k node, mức đã đo là khoảng 25 triệu action, 236 s, nhiều GB RAM. Các cải tiến R3 chưa áp vào đường này.
- Không còn file SharpHound nào để thử (bộ A3 và uploads đã xóa). `bloodhound_exporter.py` của ADSynth ghi quan hệ ở dạng "rels" chung, không đúng định dạng SharpHound thật, nên không dùng làm dữ liệu thử.

## M. Lỗi đọc kiểu dữ liệu ADSynth, phát hiện qua đường SharpHound (2026-11-01)
- Công cụ thử: `scripts/r3_make_sharphound_zip.py` ghi ad_r3 thành ZIP theo bố cục SharpHound (dữ liệu tổng hợp, không phải SharpHound thật): 563 KB nén, 20,4 MB giải nén, file lớn nhất 7,3 MB. Nhập qua **bộ nhập thật** `snapshot_importer.import_snapshot` mất 1,4 s.
- Lần nhập đầu bị bộ nhập từ chối: `serviceprincipalnames must be a list of strings`. Đo kiểu dữ liệu ADSynth thì thấy:
  - SPN là chuỗi nối dấu phẩy ở 6.003 object;
  - SID-history là chuỗi ở 3.000 object;
  - `enabled` là danh sách ở 4 tài khoản gốc;
  - giá trị "null" ở 6 group.
- So hai đường sau khi chuẩn hóa ZIP: ZIP có thêm 624 ADD_MEMBER, JSONL có thêm 1 KERBEROAST. Nguyên nhân là đường JSONL đọc kiểu thô, và hai chỗ trong builder khóa hash xử lý kiểu này trái ngược nhau:
  - `enabled is True` coi `[True]` của ADMINISTRATOR là tắt;
  - `if enabled` coi `[False]` của KRBTGT là bật.
- Sửa: chuẩn hóa kiểu ngay trong `neo4j_jsonl.convert` (`normalise_properties`; đếm trong `report['normalised_fields']`), kèm test mới. 97 test R3 pass. Sau khi sửa, hai đường cho **tập action giống hệt** (88.108; graph 8.657 / 72.871). Bằng chứng: `sharphound/ad_r3_zip_vs_jsonl.json`.
- Hệ quả: các kết quả tính trên ad_r3 trước bản sửa (quét task, phân tích choke, thử train, `tuning_v1`) dựa trên tập action thiếu Administrator.
  - `tuning_v1` đã dừng và đánh dấu `INVALIDATED.md`.
  - Quét reachability đang chạy lại: `training/reach_scan_s20261103_v2.json`.
  - Kế hoạch chọn cấu hình sẽ làm lại thành v2, và lần này khóa cả hash của các file code chính, không chỉ dữ liệu.
- Bài học: khóa kế hoạch bằng hash dữ liệu là chưa đủ, phải khóa cả phiên bản code đọc dữ liệu.

## N. Quét lại và chọn cấu hình v2 (bắt đầu 2026-11-01 khoảng 16:30)
- Quét reachability trên bộ chuyển đổi đã sửa (`training/reach_scan_s20261103_v2.json`, 2.719 s, RAM 583 MiB): cùng 100 entry; phân loại với đích Domain Admins **không đổi**. Vẫn 56 entry d\* = 3, 5 entry d\* = 4, 38 không có đường, 1 chưa biết; 0 entry đổi loại.
- Kế hoạch v2 `training/tuning_plan_v2.yaml` (SHA-256 `fd8c1de5…6fdba19`): giống v1, nhưng dùng nguồn task mới và **khóa hash 14 file code**. `r3_tuning.py` từ chối chạy (kể cả khi chạy tiếp) nếu bất kỳ file nào trong số đó đổi. Cách chia tập không đổi (assert kiểm).
- Đang chạy: `training/tuning_v2/`, log `training/tuning_v2.log`. Dự kiến xong khoảng 23:30–24:00, muộn nhất khoảng 2–3 giờ sáng.
- Ràng buộc trong lúc chạy: không sửa 14 file đã khóa. Phần việc upload SharpHound làm trong module mới.

### N.1 Tiến độ tuning v2 lúc 18:27 ngày 01/11/2026 (kết quả tạm thời, chưa áp luật chọn)
- **Tiến độ:** 61/150 lượt train (15 task × 2 cách khám phá × 5 seed). DP xong cả 7/7 task đã chạy tới, thời gian 4,2–227,4 s, không task nào quá hạn 900 s.
- **Q/DP:** trung bình theo 5 seed nằm trong 0,955–0,999. Seed tệ nhất thấp nhất là 0,936 (task 1026/1099, ε-greedy, mốc 3.000).
- **Ở mốc 1.000:** count-based có 2 task dưới 0,95 ở seed tệ nhất (0,948). Luật chọn dùng **trung bình** 5 seed, nên hiện tại mọi task đều ≥ 0,95 ở mọi mốc.
- **Quan sát:** 1039 và 1097 cho đường cong giống hệt nhau (cùng 9.017 state DP). 1026 và 1099 cũng gần như vậy (cùng 19.364 state). Có thể đây là các entry tương đương về cấu trúc (cùng nhóm hoặc cùng quyền). Cần kiểm tra trước khi viết báo cáo, vì số task độc lập có thể ít hơn 15.
- **Nguồn:** `training/tuning_v2/runs.jsonl`, `training/tuning_v2/tasks.jsonl`.

### N.2 Tiến độ tuning v2 lúc 19:59 ngày 01/11/2026 (tạm thời)
- **Tiến độ:** 95/150 lượt train. DP xong 10/15 task, tất cả đều complete. Task 1200 mất 358 s với 19.361 state, lâu nhất đến giờ.
- **Q/DP trung bình 5 seed:** ≥ 0,95 ở mọi task và mọi mốc. Thấp nhất là 0,955 (1026/1099/1200, ε-greedy, mốc 3.000).
- **Thêm các cặp cho kết quả giống hệt nhau:** 1145 = 1173, 1146 = 1183. Cùng với 1039 = 1097, hiện có ít nhất 3 cặp, nên số task độc lập ít hơn số entry. Cần nhóm các entry tương đương khi báo cáo.

### O. Dọn thư mục review3 (01/11/2026, theo yêu cầu người dùng)
Xóa 29 file (681 KB). Số file giảm từ 82 xuống 53. Chỉ xóa file **không báo cáo hay script nào trỏ tới theo tên**, và nội dung đã có ở file khác hoặc sinh lại được:
- **`training/filtered_probe_1026.err`:** chỉ chứa dòng "exit 0".
- **`logs/breach_ad_easy.log`:** traceback của một lần chạy lỗi. Kết quả đúng nằm ở `ad_easy_assumed_breach.json`.
- **`training/reach_scan_s20261103.log`, `reach_scan_s20261103_v2.log`, `task_analysis_s20261103.log`, `training/tuning_v1.log`:** log tiến độ, từng dòng trùng với file `.json`/`.jsonl` cùng tên (vẫn giữ).
- **23 file `sweep/<tag>_params.json` của các bộ tham số không được chọn:**
  - Mỗi file là `ad_medium_v2_params.json` với 4 trường đổi theo `setting`. Cả hai nguồn đều được giữ: file gốc, và `setting` trong `sweep/sweep.jsonl`.
  - SHA-256 của từng file nằm trong `sweep.jsonl` (`params_sha256`, đủ 24/24), dùng để kiểm bản sinh lại.
  - Vẫn giữ `n0_p20_s10_g5_params.json` (bộ được chọn, tức ad_r3) và `large_n0_p20_s10_params.json` (dùng cho phép thử ZIP lớn).
Không đụng file nào mà tuning v2 đang đọc.

### N.3 Tiến độ tuning v2 lúc 21:16 ngày 01/11/2026 (tạm thời)
- **Tiến độ:** 146/150 lượt train. DP xong 15/15 task, tất cả đều complete, thời gian 4,2–358,1 s, không task nào vượt giới hạn 900 s.
- **Q/DP trung bình 5 seed:** ≥ 0,95 ở mọi task, mọi mốc và cả hai cách khám phá đã có đủ dữ liệu. Thấp nhất 0,955 (ε-greedy, mốc 3.000; các task 1026/1099/1200/1238).
- **Task trùng kết quả:**
  - Thêm 2 cặp: 1210 = 1279 (cùng 4.164 state DP) và 1281 cho kết quả giống 1146/1183 (cùng 7.732 state).
  - Nhóm 19.364/19.361 state (1026, 1099, 1200, 1238) có đường cong gần như trùng.
  - Ước tính chỉ khoảng **6–7 task khác nhau thật sự** trong 15 task. Sẽ kiểm chính thức khi viết báo cáo.

## P. Kết quả tuning v2 và freeze cấu hình (01/11/2026, khoảng 21:30)
- **Tuning v2 kết thúc với exit 0:** 150/150 lượt train, DP complete 15/15 task (4,2–358,1 s, không task nào vượt giới hạn 900 s).
- **Luật chọn** (`r3_tuning.py`, viết trước khi có kết quả) → `tuning_v2/selection.json` (SHA-256 `06f2a739…a0e458`):

| Cách khám phá | 1k | 3k | 10k | 30k | 100k |
|---|---|---|---|---|---|
| ε-greedy: điểm task thấp nhất / trung bình | 0,9822 / 0,9882 | 0,9553 / 0,9793 | 0,9639 / 0,9848 | 0,9775 / 0,9877 | 0,9731 / 0,9920 |
| count-based: điểm task thấp nhất / trung bình | 0,9822 / 0,9874 | 0,9792 / 0,9853 | 0,9781 / 0,9902 | 0,9751 / 0,9892 | 0,9840 / 0,9925 |

- **Mọi cấu hình đều chấp nhận được** (điểm thấp nhất ≥ 0,95).
- **Cấu hình được chọn: count-based, 1.000 episode.** Ở mốc 1.000 cả hai cách khám phá gần như hòa: điểm task thấp nhất 0,982243 so với 0,982200, chênh 4,4e-5, nhỏ hơn nhiều so với độ dao động giữa các seed. Tiêu chí phụ của luật quyết định, và phải nói rõ hai cách khám phá **thực tế ngang nhau**.
- **Đường cong không tăng đều:** điểm thấp nhất của ε-greedy giảm từ 0,982 (1k) xuống 0,955 (3k) rồi tăng lại. Nhiều episode hơn không đảm bảo policy tốt hơn trên mọi task. Đây là lý do luật lấy task tệ nhất làm chuẩn.
- **Freeze:** `training/frozen_config_r3.yaml`, viết trước khi chạy bất kỳ entry nào của nhóm báo cáo.

### P.1 Các task trùng nhau trong nhóm chọn cấu hình
So khớp số state DP, giá trị DP, số action hợp lệ ban đầu và **toàn bộ đường cong của 10 lượt train**:
- **Trùng hoàn toàn**, chỉ còn **10 nhóm khác nhau** trong 15 entry: {1039, 1097}, {1145, 1173}, {1146, 1183, 1281}, {1210, 1279}. 6 entry còn lại mỗi entry một nhóm.
- **Bài toán DP giống hệt nhau nhưng đường cong khác:** 1026, 1099, 1238 (19.364 state, giá trị 55,158, 78 action ban đầu). Khác biệt chỉ đến từ thứ tự hoặc định danh action. Tính theo bài toán DP thì còn **8 nhóm**.
- **Nguyên nhân có thể:** nhiều user ADSynth có cùng nhóm và cùng quyền, nên vị trí xuất phát tương đương nhau.
- **Hệ quả cho báo cáo:**
  - Trung bình theo entry sẽ đếm lặp các nhóm lớn. Báo cáo tập 41 entry phải gộp entry trùng thành nhóm và nêu số nhóm.
  - Kết luận phải dựa trên số nhóm, không phải số entry.
- Cách so khớp: script nội tuyến trên `tuning_v2/tasks.jsonl` và `runs.jsonl`. Kết quả ghi ở đây.

### P.2 Baseline chỉ dùng bộ lọc (đang chạy)
- **Câu hỏi:** Q-learning đóng góp bao nhiêu ngoài phần bộ lọc đã làm?
- **Script:** `scripts/r3_filter_baseline.py`. Tính chính xác Q/DP của hai policy không học:
  - chọn ngẫu nhiên đều trong các action đã lọc;
  - chọn ngẫu nhiên đều trong mọi action hợp lệ.
  Cả hai đánh giá trên env gốc, cùng hash đầu vào với tuning.
- **Đầu ra:** `training/filter_baseline_tuning.jsonl`, `.log`.

### P.3 Cơ sở của thước đo Q/DP và ngưỡng 0,95 (01/11/2026, trả lời câu hỏi người dùng)
- **Thước đo Q/DP: có cơ sở trong tài liệu.**
  - Q là giá trị chính xác của policy học được; DP là giá trị tối ưu tính bằng quy hoạch động. Cả hai được tính bằng policy evaluation và value iteration, theo Puterman 1994 (*Markov Decision Processes*) và Sutton & Barto 2018 (ch. 4).
  - So một policy với giá trị tối ưu theo dạng "V^π ≥ V\* − ε" là định nghĩa policy ε-tối ưu trong lý thuyết PAC-MDP (Kakade 2003; Strehl, Li & Littman, JMLR 2009).
- **Ngưỡng 0,95: không có nguồn tài liệu.**
  - Đây là tiêu chí nội bộ của dự án, kế thừa từ V2.3 (`src/rladpath/experiment_v2/v23.py`, `seeds_q_over_dp_at_least_095`), tức là một ε được chọn. Phải ghi là **GIẢ ĐỊNH (quy ước)**.
  - Để không phụ thuộc ngưỡng, báo cáo sẽ đưa toàn bộ đường cong.
- **Tỷ số Q/DP có điểm yếu:**
  - Tỷ số phụ thuộc gốc 0 của reward: cộng một hằng số vào mọi reward là tỷ số đổi.
  - Tỷ số không trừ phần mà một policy không học cũng đạt được.
  - Chuẩn thường dùng để khắc phục là **điểm chuẩn hóa so với baseline ngẫu nhiên**, (Q − R) / (DP − R). Đây là cách Mnih et al., Nature 2015 dùng cho Atari (human-normalized score), và Agarwal et al., NeurIPS 2021 khuyến nghị báo cáo kèm nhiều seed, khoảng tin cậy và thống kê tổng hợp (IQM). Henderson et al., AAAI 2018 chỉ ra kết quả RL phải báo cáo trên nhiều seed.
- **Kết quả tạm thời của baseline P.2 (12/15 task):**
  - Policy **ngẫu nhiên trong các action đã lọc** đã đạt Q/DP từ **0,959 đến 0,991**, trong khi Q-learning ở 1.000 episode đạt khoảng 0,982–0,994.
  - Policy ngẫu nhiên không lọc chỉ đạt từ −0,47 đến −0,41.
  - **Kết luận tạm thời: gần như toàn bộ Q/DP cao đến từ bộ lọc. Q-learning chỉ thêm khoảng 0–0,02 trên tỷ số Q/DP.** Báo cáo phải nói thẳng điều này.
  - Sẽ tính thêm điểm chuẩn hóa (Q − R_lọc) / (DP − R_lọc) cho từng task khi baseline xong.

### P.4 Kết quả baseline bộ lọc: luật chọn v2 KHÔNG phân biệt được (01/11/2026, khoảng 22:00)
- **Baseline xong với exit 0, đủ 15/15 task.** File: `training/filter_baseline_tuning.jsonl`, phần tính điểm chuẩn hóa ở `training/filter_baseline_normalised.json`.
- **Policy ngẫu nhiên trong bộ lọc, không học gì: Q/DP từ 0,959 đến 0,991.** Mọi task đều ≥ 0,95, nên **luật v2 (điểm Q/DP ≥ 0,95) được thỏa ngay cả khi không học**. Ngưỡng này không đo được Q-learning có học hay không. Đây là thiếu sót của chính kế hoạch v2, phát hiện sau khi chạy.
- **Policy ngẫu nhiên không lọc: Q/DP từ −0,47 đến −0,41.**
- **Điểm chuẩn hóa** n = (Q − R) / (DP − R), với R là giá trị policy ngẫu nhiên trong bộ lọc. n = 0 nghĩa là ngang ngẫu nhiên; n = 1 nghĩa là tối ưu. Lấy trung bình 5 seed theo task:

| Cách khám phá / mốc | n thấp nhất | n trung bình | Số task có n ≤ 0 | Lượt (seed) thua ngẫu nhiên / 75 |
|---|---|---|---|---|
| ε-greedy 1k | −0,300 | 0,154 | 8 | 23 |
| ε-greedy 3k | −0,423 | −0,046 | 9 | 45 |
| ε-greedy 10k | −0,430 | 0,172 | 1 | 28 |
| ε-greedy 30k | −0,050 | 0,267 | 3 | 26 |
| ε-greedy 100k | 0,087 | 0,529 | 0 | 11 |
| **count-based 1k (cấu hình đã freeze)** | **−0,057** | **0,208** | **7** | **24** |
| count-based 3k | −0,463 | 0,096 | 5 | 30 |
| count-based 10k | 0,246 | 0,448 | 0 | 15 |
| count-based 30k | −0,082 | 0,336 | 3 | 25 |
| count-based 100k | 0,120 | 0,517 | 0 | 10 |

- **Hệ quả với cấu hình đã freeze:** ở count-based 1k, 7/15 task, tức 5 nhóm (1145/1173, 1146/1183/1281, 1210/1279), có policy học được **không tốt hơn hoặc kém hơn chút** so với chọn ngẫu nhiên trong bộ lọc.
- **Chỉ ba cấu hình thắng ngẫu nhiên trên mọi task:** count-based 10k, count-based 100k và ε-greedy 100k. Cả ba vẫn còn xa tối ưu: n trung bình khoảng 0,45–0,53.
- **Đường cong không đơn điệu cả theo n:** count-based 30k kém hơn 10k.
- **Nhóm báo cáo 41 entry chưa bị đụng tới.** Sửa luật lúc này không làm bẩn tập báo cáo, nhưng phải ghi rõ luật mới được viết **sau khi** đã xem kết quả của nhóm chọn cấu hình.
- **Chờ người dùng quyết định:** giữ cấu hình đã freeze, hay làm kế hoạch v3 với luật dựa trên n.

## Q. Kế hoạch chọn v3: luật theo điểm chuẩn hóa (01/11/2026, người dùng duyệt phương án "Làm kế hoạch v3")
- **Kế hoạch:** `training/tuning_plan_v3.yaml` (SHA-256 `cf1bc74e…a96d54`). Chỉ thay **luật chọn**, không train lại, dùng nguyên dữ liệu `tuning_v2/`. Hash các đầu vào (runs, tasks, baseline và script sinh baseline) đều được khóa.
- **Điểm của task:** n = (V_Q − V_R) / (V_DP − V_R), lấy trung bình 5 seed. V_R là giá trị chính xác của policy ngẫu nhiên đều trong bộ lọc. Nguồn: Mnih et al. 2015 (điểm chuẩn hóa so với ngẫu nhiên) và Agarwal et al. 2021.
- **Luật:**
  - Một cấu hình chấp nhận được khi **mọi task có n > 0**, tức thắng policy không học.
  - Chọn cấu hình chấp nhận được có ít episode nhất. Hòa thì lấy cấu hình có n thấp nhất cao hơn; vẫn hòa thì lấy ε-greedy.
  - Mốc 0 là ranh giới tự nhiên giữa "có học" và "không học". Không có tài liệu nào cho một ngưỡng cao hơn.
- **Công khai:** luật v3 được viết **sau khi** đã xem kết quả của nhóm chọn cấu hình. Nhóm báo cáo 41 entry vẫn chưa chạy và là phép thử độc lập.
- **Kết quả** (`scripts/r3_select_v3.py` → `training/selection_v3.json`, SHA-256 `c7bb9838…712bce`): **count-based, 10.000 episode.**
  - n thấp nhất 0,246, n trung bình 0,448, không task nào có n ≤ 0.
  - 15/75 lượt seed vẫn thua policy ngẫu nhiên. Mọi task thắng **khi lấy trung bình**, không phải từng seed đều thắng.
- **Freeze:** `training/frozen_config_r3_v3.yaml`. Bản v2 giữ nguyên, kèm `training/frozen_config_r3_SUPERSEDED.md` giải thích vì sao bị thay.
- **Cách hiểu đúng khi trình bày:**
  - Bộ lọc đưa Q/DP từ khoảng −0,42 lên khoảng 0,96–0,99. Đây là đóng góp chính.
  - Q-learning với 10.000 episode lấp thêm trung bình khoảng 45% khoảng cách còn lại giữa ngẫu nhiên-trong-bộ-lọc và tối ưu (thấp nhất 25%).
- **Việc tiếp theo:** chạy nhóm báo cáo 41 entry với cấu hình v3. Mỗi entry cần DP, baseline ngẫu nhiên-trong-bộ-lọc và 5 seed × 10.000 episode. `r3_filter_baseline.py` cần thêm chế độ cho nhóm báo cáo. Báo cáo theo task và theo nhóm task trùng nhau.

## R. Reward tham chiếu có nguồn: reward_reference_v1 (01/11/2026)
- **Audit:** `outputs/reward_reference_v1/20261101T155139Z/`, đọc `CHECKPOINT.md` trước. Thư mục đặt theo yêu cầu của đợt này; ở đây chỉ ghi con trỏ.
- **Nguồn:** Rigaki et al., ICAART 2024, DOI 10.5220/0012391800003636, mục 3.1 "Reward Function": +100 khi đạt goal, −1 mỗi bước, −50 khi defender phát hiện. Đã đọc PDF và ghi hash.
- **Code mới:** `src/rladpath/env/reward_reference.py` gồm hai profile:
  - **base:** sẵn sàng; môi trường không có defender, đã được người dùng duyệt.
  - **defender:** bị chặn (not_ready), vì chưa có mô hình phát hiện được kiểm chứng.
- **Test:** `tests/test_reward_reference.py` 20/20 pass; các regression liên quan đều pass.
- **Không đổi:** config, dataset, frozen config R3 và kết quả tuning. Integrity trước và sau giống nhau.
- **Chưa train**, chưa nối vào `r3_tuning.py`/API/UI. Muốn chạy profile base cần một kế hoạch riêng được duyệt.

### R.1 Pilot profile base (01/11/2026, người dùng duyệt "chạy kiểm tra nhỏ trước")
- **Thư mục:** `outputs/reward_reference_v1/pilot_base_20261101T161322Z/`. Đọc `PILOT_STATUS.md` trước. Script: `scripts/reward_reference_pilot.py`.
- **Smoke r1 phát hiện:** baseline tự dừng khi hết đường nên vượt DP, vì DP và Q không có lựa chọn dừng. Đã sửa cho baseline đi tiếp giống fallback của Q; kế hoạch ghi thành r2.
- **Phát hiện:** với H = d\*, mọi policy dùng đúng 3 action, nên reward base chỉ còn đo P(goal).
- **Pilot 15 task × 5 seed:** đang chạy.

### R.2 Pilot 1 (H = d\*) hoàn tất và được nghiệm thu (02/11/2026, khoảng 00:25)
- **Mức độ hoàn tất:** 15/15 task, 75/75 lượt Q, 0 inconclusive. Hash khớp, exceeds_dp bằng 0, không có dead-end. Mọi quỹ đạo có đúng 3 action, nên return = 100·P(goal) − 3.
- **Q ở 10k so với các baseline**, chênh P(goal) trung bình theo nhóm:

| So sánh | Chênh trung bình | Dải |
|---|---|---|
| Q − DP | −0,0015 | từ −0,0061 đến 0 |
| Q − random_in_filter | +0,0010 | |

- **Hai nhóm không suy biến:** Q đạt DP ở 3/5 seed.
- **maxprob_replan:** bằng DP ở cả 15 task.
- **Báo cáo:** `outputs/reward_reference_v1/pilot_base_20261101T161322Z/PILOT_REPORT.md`.

### R.3 Pilot 2 (H = d\* + 1) bị chặn ở smoke test; bàn giao qua đêm (02/11/2026, khoảng 01:15)
- **Kết quả smoke:** DP inconclusive ở cả hai task thử. Task 1026 mất 1.214 s, task 1119 mất 1.070 s, trong khi 1119 là task nhỏ nhất (92 state ở H = 3). Giới hạn đặt ra là 900 s.
- **Nguyên nhân** (ghi trong `diagnostic_state_space_1119.json`): ở H = 4, số action hợp lệ lên tới khoảng 1.936 mỗi trạng thái khi còn 1 bước.
- **Quyết định:** không chạy toàn bộ pilot 2, không nâng giới hạn, không đổi solver.
- **Sửa runner:** runner r1 ghi đè mất thông báo lỗi; đã sửa ở r2. Bản r1 và kết quả của nó được giữ nguyên.
- **Bàn giao:** `outputs/reward_reference_v1/overnight_20261102/`, gồm `OVERNIGHT_REPORT.md`, `COMPARISON.csv`, `NEXT_STEPS.md`, `HANDOFF.md`.
- **Integrity cuối đợt:** các file được theo dõi (config, dataset, frozen, kết quả tuning, file bị khóa) không đổi so với đầu đợt reward_reference.

### R.4 Kiểm toán DP ở H = d\* + 1 và solver chính xác nhanh hơn (02/11/2026, khoảng 02:05–02:50)
- **Thư mục:** `outputs/reward_reference_v1/dp_h1_audit_20261102T020711Z/`. Đọc `DP_H1_AUDIT.md` trước. Kết quả R.1–R.3 giữ nguyên, không sửa.
- **Nguyên nhân (profiling 90 s trên task 1119, H = 4):**
  - Khoảng 95% thời gian nằm ở `AttackPathEnv.get_available_actions`: 140.481 lần gọi cho 70.188 lần `transition`. `transition` (file khóa) quét cả trạng thái hiện tại lẫn trạng thái kế, trong khi cache 10.000 mục đã đầy.
  - Trạng thái còn 1 bước có trung bình 1.602 action hợp lệ, đúng với tập action của env: các trạng thái này đã có quyền -544/-512. Bộ lọc của Q để lại 8,8 action; DP không lọc.
- **Code mới** (không sửa file có sẵn):
  - `src/rladpath/env/reward_reference_exact.py`: dựng trạng thái kế mà không quét action; bước cuối tính Q₁ = −1 + 100·p·[goal] bằng cùng biểu thức float như solver cũ; kiểm tra hạn thời gian ở mỗi trạng thái.
  - `tests/test_reward_reference_exact.py` (11 test).
  - `scripts/reward_reference_exact_validate.py`, `scripts/reward_reference_h1_smoke.py` (tiến trình con bị kill sau 900 + 15 s).
  - `scripts/r3_probes/rr_h1_profile.py`.
  - `smoke_plan.yaml` khóa hash, viết trước khi chạy.
- **Kiểm chứng:**
  - 49/49 test pass.
  - 15/15 task ở H = d\*: bảng DP giống hệt (==); chênh so với pilot 1 bằng 0,0; hai evaluator khớp.
  - 347.633 action ở H = 4: 0 sai khác so với `transition`.
- **Smoke H = 4:**

| Task | Thời gian DP | Số trạng thái | Bộ nhớ đỉnh |
|---|---|---|---|
| 1119 | 25,4 s | 5.245 | 264 MiB |
| 1026 | 210,8 s | 258.543 | 823 MiB |

  - Cả hai task: DP = 90,3092, P(goal) = 0,936, số action kỳ vọng 3,30.
  - Hai evaluator cho cùng giá trị; policy cố định (id nhỏ nhất) được −4.
- **Khả thi:**
  - DP cho 15 task dự toán khoảng 25–55 phút (giả định theo tỷ lệ đo được).
  - random_unfiltered (evaluator cũ trên mọi action), replanner và train Q ở H = 4 chưa đo hoặc còn chậm. Pilot 2 đầy đủ cần duyệt plan r3 cùng evaluator nhanh có test tương đương.
- **Integrity:** giống hệt cuối đợt qua đêm (vẫn 2 mismatch có từ trước).
- **Không làm:** không commit, không train, không chạy baseline hay pilot 15 task, không dùng 41 entry báo cáo.

### R.5 Plan r3: evaluator nhanh, DP_filtered và smoke H = d\* + 1 (02/11/2026; người dùng duyệt "Tôi duyệt thực hiện ba đề xuất", rồi "Chọn phương án 1")
- **Thư mục:** `outputs/reward_reference_v1/pilot_base_h1_r3_20261102T023801Z/`. `pilot_plan.yaml` (sha256 d6dde3fb…) viết trước khi validation và smoke chạy, không sửa. r1 và r2 giữ nguyên.
- **Code mới:**
  - `src/rladpath/env/reward_reference_fast_eval.py`: uniform_value, FastGoalFilter, replanner, solve_offered.
  - `tests/test_reward_reference_fast_eval.py` (6 test).
  - `scripts/reward_reference_fast_eval_validate.py`.
  - `scripts/reward_reference_pilot_h_r3.py`: mỗi bước chạy trong tiến trình con riêng và bị kill ở `kill_after_seconds`.
- **Kiểm chứng ở H = d\*** (`validation/`):
  - 55 test pass.
  - 5/5 task đạt: 1026 và 1200 (hai nhóm không suy biến), 1119, 1039 và 1146.
- **Deviation 01** (`DEVIATION_01_h4_sample_gate.md`):
  - Kiểm tra bổ sung trên mẫu H = 4 (1119 rồi 1026, mỗi task 40 trạng thái, so với code cũ) không xong sau khoảng 2 giờ 23 phút. Số đo lúc dừng: CPU 8.830,9 s, RAM đỉnh 909 MiB, chưa ghi được dòng kết quả nào.
  - Task đang chạy suy ra là 1119 (không quan sát trực tiếp). Nguyên nhân là giả thuyết: code cũ phải đi qua `transition` khóa.
  - 12:10 dừng đúng PID 10504 (đã xác minh dòng lệnh, không có tiến trình con).
  - Kết quả: **inconclusive**. Không thấy mismatch, nhưng cũng không tuyên bố pass. Log giữ nguyên, có lưu hash.
  - Cơ sở tiếp tục: 5/5 ở H = d\*; successor 347.633 action ở H = 4 có 0 sai khác; DP và evaluator ở H = 4 đã khớp trong kiểm toán.
- **Smoke:** khởi chạy khoảng 12:15 trên task 1026, seed 1, 10.000 episode, ra `smoke/`. Kết quả sẽ ghi ở mục kế tiếp.

### R.6 Kết quả smoke r3 H = 4, task 1026, seed 1 (02/11/2026, 12:11–12:43)
- **Báo cáo:** `outputs/reward_reference_v1/pilot_base_h1_r3_20261102T023801Z/H1_R3_SMOKE_REPORT.md`.
- **Chạy:** 7/7 bước hoàn tất, không bước nào bị kill, mọi exit code bằng 0.
- **Kết quả chính:**
  - DP_full = DP_filtered = 90,3092 (P(goal) 0,936). Mất mát do bộ lọc = 0,0.
  - Q seed 1 = 71,888 (P(goal) 0,759, số action kỳ vọng 4,0). Khoảng cách học = 18,4212.
  - Thứ tự Q ≤ DP_filtered ≤ DP_full đạt; cờ exceeds = false ở cả 3 mốc.
  - random_in_filter 65,877; random_unfiltered −3,9996.
  - Q: fallback 2/15; train 1.403,5 s (gấp khoảng 35 lần so với H = 3); inference 31,2 µs mỗi quyết định; RAM đỉnh 1,64 GiB. RAM đỉnh cao nhất toàn smoke là maxprob, 2,57 GiB.
  - Chỉ có một seed nên không kết luận về độ ổn định hay chuyện Q thắng.
- **Điểm bất thường đã kiểm tra:** hai policy random có số action kỳ vọng bằng nhau. Probe độc lập (`smoke_checks/termination_probe_1026.json`) xác nhận đó là phân bố thật: cả hai về đích ở bước 3 với P = 1,0032e-6. Không phải lỗi.
- **Dự toán 15 × 5** (giả định, ngoại suy từ pilot 1): khoảng 18 giờ tuần tự (11–26 giờ), trong đó train Q chiếm khoảng 16,8 giờ. RAM đỉnh khoảng 2,6 GiB. Pilot đầy đủ **chưa chạy**, chờ quyết định.
- **Integrity:** không đổi (`integrity_after_smoke.json`).

### R.7 Plan r4: tăng tốc train Q (02/11/2026, khoảng 13:00–15:00)
- **Duyệt:** "Chọn phương án làm plan r4 để tăng tốc train Q trước. Chưa chạy pilot 15 task × 5 seed."
- **Plan:** `outputs/reward_reference_v1/pilot_base_h1_r4_20261102T055918Z/pilot_plan.yaml` (sha256 bb4b7b39…), khóa 34 file.
- **Code mới:**
  - `src/rladpath/env/reward_reference_fast_train.py` (FastTrainEnv): GoalFilteredEnv + sampled_transition, chỉ thay `base.transition(...)[0]` bằng `successor_ad`.
  - `tests/test_reward_reference_fast_train.py` (7 test).
  - `scripts/reward_reference_fast_train_validate.py`.
  - `scripts/reward_reference_pilot_h_r4.py`: runner r3, thêm FastTrainEnv và lưu artifact.
  - `scripts/reward_reference_r4_diagnose.py`.
- **Kiểm chứng (đạt, 0 mismatch):**
  - pytest 24/24.
  - Train cũ vs mới giống từng bit: 8/8 lần (H3 seed 1–5 × 10.000 episode; H4 seed 1 × 1.000 episode; H4 seed 2–3 × 200 episode).
  - Shadow trên task thật ở H 1–4: 4.000 danh sách action, 2.000 transition, 57.250 kết quả ép buộc.
  - Chưa phủ: trạng thái có quyền -512/-544 (0), goal sớm trên task thật (0), dead-end trên task thật.
- **Smoke r4** (1026, H = 4, seed 1, 10.000 episode, 14:32–14:50):
  - Mọi trường không liên quan thời gian trùng r3 ở cả 7 bước. Q = 71,888; P(goal) 0,75888; bảng Q 1.431 dòng.
  - Train 1.403,5 → 20,2 s (69,5×). RAM của bước Q 1.637 → 215 MiB.
  - maxprob 39 → 313 s với code và kết quả giống hệt: chưa rõ nguyên nhân, ghi nhận là dao động.
- **Chẩn đoán:**
  - Q đi đường cố định 4 bước, bước 2 đi vòng (GenericAll → WS-01566, không tiến gần goal) nên mất bước dư để retry.
  - Khoảng cách 18,4212 = 0,5202 (trạng thái đầu) + 0,9 × 19,89 (bước đi vòng).
  - Action tối ưu ở bước 2 chỉ được thử 10/7.878 lần; Q ước lượng 63,49 trong khi giá trị thật là 93,39. Nguyên nhân là khám phá chưa đủ.
  - Fallback 2/15: xác suất tới 0,008, không mất return.
  - Policy đứng yên từ episode 1.000; ε chạm đáy ở khoảng episode 2.994.
- **Dự toán pilot 15×5:** khoảng 1,7–4,5 giờ (giả định). **Chưa chạy.**
- **Khuyến nghị:** chạy pilot với tham số hiện tại trước, rồi mới quyết định có cần plan tuning (r5) cho phần khám phá hay không. Cả hai đều cần duyệt.
- **Báo cáo:** `R4_FAST_TRAIN_REPORT.md`. Integrity: r3 22/22, r4 34/34 file khóa không đổi (`integrity_after_r4.json`).

### R.8 Pilot H = d* + 1, 15 task × 5 seed, simulator r4, chưa tuning (02/11/2026, 15:20–16:58)
- **Duyệt:** "Tôi duyệt chạy pilot H = d* + 1 trên 15 task × 5 seed với cấu hình hiện tại bằng simulator nhanh r4."
- **Thư mục:** `outputs/reward_reference_v1/pilot_base_h1_r4full_20261102T081956Z/`.
- **Plan:** sha256 4637f04c…, khóa 44 file.
- **Code mới:**
  - script điều phối `scripts/reward_reference_pilot_h_r4_full.py` (khóa trong plan);
  - script tổng hợp `scripts/reward_reference_r4_pilot_aggregate.py` (sha 106aafde…, ghi hash trước khi có kết quả);
  - 2 probe chỉ đọc, viết sau khi xem kết quả: `rr_r4_pilot_top_state_probe.py`, `rr_r4_pilot_successor_probe.py`.
- **Chạy:**
  - 165/165 dòng complete; 0 failed, missing hay inconclusive; 0 vi phạm bất biến.
  - 98,3 phút tuần tự. Train Q 4–46 s mỗi run. RAM đỉnh lấy mẫu 3,5 GiB.
- **Kết quả (đếm theo 8 nhóm cố định từ trước):**
  - DP_full − DP_filtered = 0 ở 15/15 task.
  - DP_filtered − Q = 7,57–25,46 mỗi run; trung bình 8 nhóm là 14,485.
- **Chẩn đoán:**
  - 75/75 run dùng đủ 4 action, có bước đi vòng tại trạng thái gây thiệt hại lớn nhất (trung bình 99,4% khoảng cách).
  - Mode A (30 run, còn 2 bước): bộ lọc đưa ra 2.308–2.375 action, 96% chưa từng được thử, action tối ưu chưa thử ở 26/30 run.
  - Mode B (45 run, còn 3–4 bước): trạng thái sau action tối ưu chỉ được ghé 1–61 lần, action tối ưu tại đó chưa thử ở 41/45 run.
  - Nguyên nhân chung: thiếu lượt khám phá. ε chạm sàn 0,05 ở episode khoảng 2.994.
- **Đề xuất r5** (chưa chạy): lưới ε_min {0,05; 0,2; 0,4} × episode {10k; 50k}, decay suy ra để ε chạm sàn ở 30% ngân sách. Có 5 cấu hình mới × 75 run, dự toán khoảng 5–10 giờ. 41 entry báo cáo giữ riêng.
- **Báo cáo:** H1_R4_PILOT_REPORT.md, H1_R4_PILOT_SUMMARY.csv, H1_R4_GROUP_SUMMARY.csv, H1_R4_TUNING_DIAGNOSIS.md, HANDOFF.md.
- **Integrity:** plan r3 22/22, r4 34/34, pilot 44/44 file khóa không đổi; thư mục r3 không đổi.
- **Trạng thái:** dừng, chờ quyết định về r5.

### R.9 Lập plan r5: tuning exploration, CHƯA CHẠY (02/11/2026)
- **Duyệt:** "Tôi duyệt lập plan r5 theo hướng tuning exploration. Chỉ lập, kiểm tra và bàn giao plan; chưa chạy tuning."
- **Thư mục:** `outputs/reward_reference_v1/tuning_r5_20261102T104745Z/`.
- **Plan:** `r5_tuning_plan.yaml` (sha256 4357e085…), khóa 73 file, gồm toàn bộ khóa của pilot, kết quả và 15 bảng DP_filtered của r4. Plan đầu tiên (87011e2b…) bị thay trước khi bàn giao vì tách luật chọn thành hàm có test; bản cũ lưu ở `validation/`.
- **Lưới:** C0 = 10k, ε_min 0,05 (baseline r4, dùng lại, không chạy lại). Cấu hình mới C1 = 10k/0,2; C2 = 10k/0,4; C3 = 50k/0,05; C4 = 50k/0,2; C5 = 50k/0,4.
  - decay = ε_min^(1/(0,3E)), ε chạm sàn ở episode 3.001–3.002 (10k) hoặc 15.001–15.002 (50k).
  - Có 375 run mới, 12.750.000 episode. Seed tuning 1–5. Seed đánh giá cuối 101–105.
- **Tiêu chí chọn (đã khóa):** đơn vị là 8 nhóm. Score = trung bình (DP_filtered − Q) ở mốc cuối, so với C0 = 14,48521125.
  - Chấp nhận khi cải thiện ≥ 1,0, không nhóm nào kém C0 quá 1,0, đủ 75/75 run complete và không có Q > DP.
  - Phá hòa theo score, nhóm kém nhất, độ lệch seed, rồi thời gian train, với τ = 0,5.
- **Code mới:**
  - `scripts/reward_reference_tuning_r5.py`: runner, kèm proxy ExplorationRecorder tái tạo chính xác các lần rút ε của trainer.
  - `scripts/reward_reference_r5_select.py`: tổng hợp, chọn cấu hình, chẩn đoán.
  - `tests/test_reward_reference_tuning_r5.py`: 9 test.
- **Kiểm tra (không train cấu hình mới):**
  - pytest 16/16.
  - Runner r5 chạy cấu hình C0 trên 1026 seed 1 tái tạo pilot: 21/21 trường và 4/4 sha256 artifact trùng. Proxy làm train chậm 1,42 lần (28,4 so với 20,0 s).
  - Dry-run: 375 job.
  - Script chọn tính lại C0 = 14,48521125.
- **Dự toán:** lưới khoảng 6–12,4 h. Đánh giá cuối trên 41 entry khoảng 4,9 h (chỉ C0), 6–7,5 h (thêm cấu hình 10k) hoặc 10–17 h (thêm cấu hình 50k). Đây là giả định.
- **Bàn giao:** R5_TUNING_PLAN.md, r5_tuning_plan.yaml, R5_SELECTION_RULES.md, R5_RUNTIME_ESTIMATE.md, R5_FINAL_EVALUATION_PROTOCOL.md.
- **Integrity:** khóa của r3 (22), r4 (34), pilot (44) và r5 (73) đều không đổi. Thư mục `runs/` chưa tồn tại.
- **Trạng thái:** **chưa chạy r5, chưa mở 41 entry.** Chờ duyệt chạy lưới.

### R.10 Chạy lưới r5: tuning exploration (02/11/2026, 18:25–22:29) và chọn cấu hình
- **Duyệt:** "Tôi duyệt chạy đầy đủ tuning r5 theo plan có sha256 bắt đầu bằng 4357e085".
- **Thư mục:** `outputs/reward_reference_v1/tuning_r5_20261102T104745Z/`. Không đổi plan hay code giữa chừng, không dừng sớm.
- **Toàn vẹn trước và sau** (`integrity_before_run.json`, `integrity_after_run.json`):
  - khóa r3 22/22, r4 34/34, pilot 44/44, r5 73/73 đều không đổi;
  - không có worker mồ côi (3 PID khớp bộ lọc rộng là chính shell kiểm tra);
  - manifest của 5 cấu hình gắn đúng plan.
- **Chạy:** 375/375 complete; 0 failed, missing hay inconclusive; 0 run bị kill; 0 dòng trùng; 0 vi phạm Q > DP (sai số 1e-9); 0 lỗi proxy.
  - Wall 14.622 s (4 h 04 phút), thấp hơn dự toán 6–12,4 h. RSS đỉnh 339 MiB. Đĩa 1,9 GB.
- **Score** (trung bình 8 nhóm của DP_filtered − Q ở mốc cuối):

  | C0 | C1 | C2 | C3 | C4 | C5 |
  |---|---|---|---|---|---|
  | 14,485 | 10,316 | 11,337 | 7,891 | 8,008 | **7,863** |

  - Được chấp nhận: C1, C3, C4, C5. C2 bị loại vì nhóm 6 kém C0 1,196.
- **Chọn** (script `r5_select.py`): phá hòa với τ = 0,5. Score giữ C3, C4, C5; nhóm kém nhất giữ C3, C5; độ lệch seed giữ C3, C5; thời gian train chọn **C5** (3.425 s so với 4.318 s).
- **Chẩn đoán:**
  - Bước đi vòng ở trạng thái còn 3–4 bước giảm từ 45/75 run (C0) xuống 1/75 run (C3–C5).
  - Ở trạng thái còn 2 bước, C4 và C5 đã thử hết khoảng 2.350 action, và cả 3 action tối ưu được thử ở 74/74 run. Nhưng mỗi action tối ưu chỉ được thử 1–2 lần, nên Q chỉ đạt 67,0 hoặc 81,93 (giá trị đúng 97,9), trong khi action đi vòng có Q khoảng 86–92.
  - Nguyên nhân: Q khởi tạo bằng 0, learning rate α/√n, exploration đồng đều. Policy vẫn dùng đủ 4 action ở 75/75 run.
- **Đóng băng:** `r5_final_freeze.yaml` (sha256 e129508b…) chứa C5 và C0, 41 entry (chỉ ID), seed 101–105 và hash code. **Chưa chạy trên 41 entry.**
- **Dự toán đánh giá cuối với C5:** khoảng 7,5 h (5,6–11,1 h), giả định.
- **Báo cáo:** `R5_RESULTS_REPORT.md`, `HANDOFF.md`, `selection/*`.
- **Trạng thái:** dừng, chờ duyệt.

### R.11 Lập plan r6: khởi tạo Q lạc quan, CHƯA CHẠY GRID (02/11/2026, khoảng 23:00–23:30)
- **Quyết định của người dùng:** chưa đánh giá trên 41 entry; mở r6 về optimistic Q initialization, chỉ lập và kiểm tra plan. Sau đó: "tiến hành làm cho tới 6h sáng". Grid **không chạy**, vì chưa có duyệt chạy.
- **Thư mục:** `outputs/reward_reference_v1/optimistic_r6_20261102T160322Z/`.
- **Plan:** `r6_plan.yaml` (sha256 b3136874…), khóa 90 file, gồm r5 và freeze r5.
- **Thiết kế:** Q0 = 99 cho mọi mục Q mới tạo; terminal = 0; cập nhật α/√n không đổi; không bonus.
  - O3 giống C3, O5 giống C5, chỉ khác Q0. Tổng 150 run mới. Tham chiếu C3 và C5 của r5 so theo cặp.
- **Code mới:**
  - `src/rladpath/training/q_trainer_optimistic.py`: bản sao trainer khóa, thay 21 dòng giá trị khởi tạo/mặc định 0.0 bằng `q_init`.
  - `scripts/reward_reference_optimistic_r6.py`, `scripts/reward_reference_r6_select.py`.
  - `tests/test_q_trainer_optimistic.py` (12 test), `scripts/r3_probes/rr_r6_validation.py`.
- **Kiểm chứng:**
  - 12/12 test đạt (34/34 kể cả test r5 và fast_train). Mã nguồn bằng trainer khóa khi thay `q_init` → 0.0. Với Q0 = 0 kết quả giống từng bit. Với Q0 = 99, tính lại Q-table độc lập khớp tuyệt đối.
  - Q0 = 0 tái tạo C3 trên task 1026 seed 1: 5/5 sha256 artifact trùng, return 82,445.
- **Smoke Q0 = 99 trên task 1026 seed 1** (không tính vào grid; tham chiếu 82,445):
  - O3 = 66,258, O5 = 13,366.
  - Greedy chọn action chưa từng cập nhật (Q = 99) với tổng xác suất tới 0,215 ở O3 và 0,808 ở O5.
  - Action tối ưu ở nút thắt có Q = 99, hòa với các action chưa thử; tie-break theo id nhỏ nhất không chọn nó ở checkpoint nào.
  - Kết luận: cài đặt đúng đặc tả, nhưng giả thuyết khó đứng khi giữ nguyên evaluator.
- **Dự toán grid:** khoảng 1,9–2,9 h.
- **Integrity:** khóa r3, r4, pilot, r5 và r6 đều đủ; freeze r5 không đổi; `runs/` của r6 chưa có.
- **Bàn giao:** R6_OPTIMISTIC_INIT_PLAN.md, r6_plan.yaml, R6_SELECTION_RULES.md, R6_VALIDATION_PLAN.md, R6_RUNTIME_ESTIMATE.md, HANDOFF.md.
- **Trạng thái:** chờ quyết định (chạy grid như đã khóa, hoặc lập plan mới).

## R.12 Chạy grid r6 (03/11/2026)

- Người dùng duyệt "chạy đi", hiểu là hướng 1: chạy grid r6 đúng như plan đã khóa (`b3136874…`).
- Kiểm tra trước khi chạy [đo]:
  - pytest 28/28 (r6 12, r5 9, fast_train 7). Con số 34 ghi trước đây là đếm sai bộ test; r6 vẫn 12/12.
  - Không có tiến trình python nào khác đang chạy.
- **Sự cố khi dry-run:** `tuning_r5_20261102T104745Z/HANDOFF.md` đã đổi so với khóa, vì mục ghi chú r6 được thêm vào cuối file sau khi khóa plan.
  - Đã khôi phục nội dung gốc; sha trở lại đúng `250b0d2c…` như khóa. Không sửa hash nào.
  - Mục ghi chú được chuyển sang file mới `tuning_r5_20261102T104745Z/HANDOFF_R6_NOTE.md`.
- Dry-run đạt: 150 job, 7.500.000 episode, O3 75 và O5 75.
- Grid đã khởi động ở chế độ nền, các run chạy tuần tự. Log ghi tại `optimistic_r6_20261102T160322Z/run_stdout.log` và `run_stderr.log`.
- **Kết quả (03/11/2026, 02:39 UTC):**
  - 150/150 run `complete`, 2 h 05 phút, exit 0. Không có Q > DP, không lệch recorder.
  - So cặp: O3 tệ hơn / bằng / tốt hơn = 38/27/10; O5 = 55/15/5.
  - Q = DP_filtered ở 7 run (O3) và 4 run (O5), trong khi C3/C5 là 0.
  - Xác suất greedy chọn action chưa cập nhật: 0,31 (O3) và 0,35 (O5), so với 0,01 ở C3/C5.
  - **Luật dừng kích hoạt:** không chọn cấu hình nào, không freeze.
  - Khóa r3 22, r4 34, pilot 44, r5 73, r6 90 đều nguyên vẹn; freeze r5 không đổi.
  - Báo cáo ở `R6_RESULTS_REPORT.md`, toàn vẹn ở `integrity_after_run.json`.
  - Chưa mở 41 entry. Chờ người dùng quyết định.

## R.13 Plan r7: visited-action policy extraction (03/11/2026). CHỈ LẬP PLAN, CHƯA CHẠY

- **Người dùng quyết định:**
  - chưa mở 41 entry, chưa đánh giá cuối với C5;
  - lập plan r7: chỉ đổi cách trích xuất policy trên 150 Q-table của r6, không train lại.
- **Minh bạch:** thay đổi này được đề xuất sau khi đã thấy r6 thất bại và được phát triển trên 15 entry dùng để chọn cấu hình. Nó không phải giả thuyết đăng ký trước r6.
- **Thư mục:** `outputs/reward_reference_v1/visited_r7_20261103T062403Z/`. Plan `r7_plan.yaml`, sha `1a37f636…`, khóa 106 file. HANDOFF và R3_LOG cố ý không khóa.
- **Dữ liệu [đo]:**
  - Đủ số lần thăm/cập nhật cho 150/150 artifact, sha khớp.
  - N(s, a) = 2 · tried(s, a).
  - 0 cặp tried thiếu trong Q-table; 0 action chưa thử có Q ≠ 99.
  - 548.505 cặp đã cập nhật vẫn có Q = 99 đúng bằng Q0, nên bắt buộc dùng số đếm, không dùng điều kiện Q ≠ 99.
- **Code mới:**
  - `src/rladpath/experiment_v2/visited_policy.py`;
  - `scripts/reward_reference_visited_r7.py`;
  - `scripts/reward_reference_r7_select.py`;
  - `tests/test_visited_policy.py` (11/11 đạt; 39/39 khi chạy chung với test cũ);
  - `scripts/r3_probes/rr_r7_artifact_audit.py`, `rr_r7_validation.py`.
- **Kiểm chứng trên task 1026, seed 1 [đo]:**
  - Extractor gốc tái tạo đúng từng bit return r6 (O3 66,2576; O5 13,3655).
  - Tại nút thắt, lựa chọn gốc là action 0 lần thử, Q = 99.
  - Extractor mới chọn action đã thử: ở O3 là action tối ưu; ở O5 không tối ưu, vì O5 chưa từng thử action tối ưu nào.
  - Chưa tính return của extractor mới.
- **Lỗi tìm thấy và đã sửa trước khi khóa sha cuối:**
  - "reach mass" thực chất là số quyết định kỳ vọng; đã thêm xác suất gặp ít nhất một lần;
  - runner đánh khóa theo tên V thay vì O.
- **Dự toán:** khoảng 2–10 phút cho 150 artifact cộng selector.
- **Toàn vẹn:** khóa r3 22, r4 34, pilot 44, r5 73, r6 90, r7 106 đều nguyên vẹn; freeze r5 không đổi; `runs/` của r7 chưa có.
- **Trạng thái:** chờ duyệt.

## R.14 r7 amendment 1 và chạy r7 (03/11/2026)

- **Người dùng duyệt:**
  - sau khi khóa thì tự chạy 150 artifact.
- **Amendment:**
  - Plan `r7_plan_amend1.yaml`, sha `325094bebfec…`, khóa 112 file, trong đó có `r7_plan.yaml` lịch sử (`1a37f636…`, không sửa).
  - Test `tests/test_r7_amendment.py` 5/5 đạt; toàn bộ 44/44 đạt.
  - Smoke selector trên thư mục run rỗng: đạt.
- **Chạy (2026-11-03 06:55:00–06:55:41Z) [đo]:**
  - 150/150 complete; extractor gốc tái tạo đúng từng bit r6 ở 150/150; 0 run có Q > DP.
  - Selector chạy 202 s.
- **Kết quả [đo]:**
  - V3: score 8,492 (gốc O3 13,138); so với O3 tốt hơn / bằng / kém hơn = 18/55/2; 12 run đạt DP_filtered (gốc 7).
  - V5: score 14,870 (gốc O5 19,322); so với O5 = 13/58/4; 8 run đạt DP (gốc 4).
  - Xác suất fallback trung bình: 0,0277 (V3) và 0,0184 (V5).
  - Tại nút thắt, extractor visited chọn action tối ưu ở 16/75 run, so với 5–6/75 của extractor gốc.
- **Kết luận:**
  - `chosen = null`, dừng r7, không freeze.
  - "Optimistic initialization kết hợp visited-action extraction vẫn chưa đủ."
  - V3 vẫn kém C3 (7,891) và V5 vẫn kém C5 (7,863).
- **Đính chính r6:** thêm file `optimistic_r6.../R6_CORRECTION_1.md`. "Reach mass" là số quyết định kỳ vọng mỗi episode, không phải xác suất. Không ghi đè file cũ.
- **Toàn vẹn:** khóa r3 22, r4 34, pilot 44, r5 73, r6 90, r7 106, r7 amendment 112 đều nguyên vẹn; freeze r5 không đổi; kết quả r6 không đổi.
- **Phạm vi:** chưa mở 41 entry.

## R.15 Benchmark tốc độ, bộ nhớ và chi phí dùng lặp lại của Q C5 (03/11/2026)

- **Người dùng duyệt:** lập và khóa plan benchmark, viết runner, kiểm chứng rồi tự chạy trên 15 task chọn cấu hình.
  - Mục tiêu: xác định Q có lợi thế thực tế về tốc độ, bộ nhớ hay chi phí dùng lặp lại hay không.
  - Không bắt buộc Q có return cao nhất, nhưng phải báo đầy đủ đánh đổi.
- **Thư mục:** `outputs/reward_reference_v1/speed_bench_20261103T094426Z/`.
- **Kiểm toán phạm vi thời gian:** `TIMING_SCOPE_AUDIT.md`.
  - Số 31,2 µs của Q chỉ đo `q_chooser` bên trong exact evaluation, với danh sách legal action đã được cache sẵn.
  - Số 39/313 s của maxprob là Dijkstra với cache của replanner rỗng ở khoảng 10 trạng thái.
  - Hai số này khác phạm vi, khác trạng thái cache, mẫu quá nhỏ và có nhiễu không kiểm soát, nên không dùng để tính speedup.
- **Code mới:**
  - `src/rladpath/experiment_v2/speed_bench.py`;
  - `scripts/benchmark_q_speed.py` (check / prepare / measure);
  - `scripts/benchmark_q_speed_summarize.py`;
  - `scripts/r3_probes/rr_bench_integrity.py`;
  - `tests/test_speed_bench.py` 10/10 đạt; tổng các bộ test liên quan 54/54.
- **Plan:** `benchmark_plan.yaml`, sha `0671b224c7bcfa2d5b1d21190af40ee57558a22427128ea7866e477b0e5e0a90`, khóa 30 file. Khóa trước mọi phép đo hiệu năng mới.
- **Tóm tắt plan:**
  - Phép đo A: cùng tập trạng thái, cold và warm.
  - Phép đo B: 1.000 episode, dùng chung dãy số ngẫu nhiên.
  - 3 phiên.
  - Luật: nhanh hơn ổn định khi tỉ số ≥ 2 ở mọi phiên trong ≥ 6/8 nhóm và vượt ngưỡng nhiễu. Chất lượng tương đương chỉ khi hòa hoặc thắng ở 8/8 nhóm (tol 1e-9).
- **Toàn vẹn trước và sau khi khóa:** đạt toàn bộ. Khóa r3 22, r4 34, pilot 44, r5 73, r6 90, r7 106/112; freeze r5 không đổi; 150 artifact C5 và 15 bảng DP_filtered không đổi.
- **Phạm vi:** chưa mở 41 entry, không dùng seed 101–105, không train.
- **Bước chuẩn bị:** bắt đầu chạy sau khi khóa.
- **Amendment 1 (sửa lỗi harness):**
  - **Lỗi:** tiến trình con chuẩn bị đầu tiên (DP_full của task 1026) lỗi vì `save()` gọi `relative_to` trên một đường dẫn tương đối. Bước chuẩn bị đã được dừng ngay.
  - **Bằng chứng v1 giữ nguyên:** `prep.jsonl`, `parent.jsonl`, `prep/dp_full_policy_1026.pkl`. Chưa có phép đo hiệu năng nào.
  - **Sửa:** thêm `repo_path()` cùng test hồi quy; summarizer bỏ qua nhóm rỗng (lỗi lộ ra khi chạy thử với 1 task).
  - **Chạy thử trên task 1119** (`validation_v2/`):
    - chuẩn bị: DP_full khớp r4; các kiểm tra tương đương đều đạt;
    - A: 7/7 phương pháp chạy được; warm bằng cold 825/825; q_orig bằng q_deploy 275/275;
    - B: 8/8 loại instance chạy được; hash chuỗi action khớp; |z| của tỉ lệ goal ≤ 0,96;
    - summarizer chạy trọn.
  - **Test:** 55/55 đạt.
  - **Plan v2:** `benchmark_plan_v2.yaml`, sha `f34488c76c4490f203a07774f799650bde73d04355aa87ea419e372de83843f8`, khóa 36 file. So với v1 chỉ đổi 3 file code/test; phương pháp, ngưỡng và luật không đổi. Xem `BENCHMARK_AMENDMENT_1.md`.
  - **Minh bạch:** lần chạy thử có in một dòng hòa vốn của 1 task; số đó không dùng, không luật nào bị đổi.
  - **Lượt chính:** chạy vào `run_v2/`.
- **Lượt chính (plan v2) [đo]:**
  - Chuẩn bị 16:56–17:49: 15/15 task. DP_full khớp r4 ở 15/15; mọi kiểm tra tương đương đạt; tập A 993 trạng thái.
  - Phiên 1/2/3 xong lúc 19:17 / 19:54 / 20:30. 1.065 tiến trình con, 0 lỗi, 0 kill, 0 inconclusive.
  - Kiểm tra nhất quán đạt: warm bằng cold; action giống nhau giữa các phiên; q_orig bằng q_deploy 14.895/14.895; hash B khớp; |z| lớn nhất của tỉ lệ goal 2,70.
  - Nhiễu máy: maxprob cold ở A tốn 3.540 s ở phiên 1 so với 780 s ở phiên 2; DP_full chậm hơn r4 0,84–3,7 lần.
- **Kết quả [đo; luật đã khóa]:**
  - Khi cache ấm: q_deploy và replanner không phân biệt được; q_orig chậm hơn ổn định (80 so với 1,2 µs mỗi quyết định khi ổn định).
  - So với DP đã lưu: q_deploy không phân biệt được; q_orig chậm hơn.
- **Toàn vẹn sau khi chạy:** đạt toàn bộ (`integrity_after_run.json`).
- **Báo cáo:** `BENCHMARK_REPORT.md`, `HANDOFF.md`.
- **Thảo luận sau đó với người dùng:**
  - Chờ người dùng duyệt plan đó.
- **Phạm vi:** chưa mở 41 entry.

## R.16 Đối thủ chính đổi sang đường tĩnh theo đề cương (03/11/2026)

- **Minh bạch:** đây là việc đổi đối thủ chính sau khi đã thấy Q thua replanner ở 8/8 nhóm. Ghi trong plan, mục 0.
- **Thư mục:** `outputs/reward_reference_v1/static_opponents_20261103T140425Z/`. Plan `static_opponents_plan.yaml`, sha `c3704e43c53e20068ddacb9cc8e270923f7ad6eeadde958613c8e20508ffe4b5`, khóa 27 file, khóa trước khi tính giá trị của bất kỳ đối thủ mới nào.
- **Code mới:**
  - `src/rladpath/experiment_v2/static_baselines.py`;
  - `scripts/benchmark_static_opponents.py`;
  - `scripts/benchmark_static_opponents_summarize.py`;
  - `tests/test_static_baselines.py` 9/9; tổng các bộ liên quan 64/64.
- **Định nghĩa:**
  - Đường tĩnh được tính một lần và đi theo, không replan.
  - `static_hop`: trung bình qua 20 lần phá hòa ngẫu nhiên có seed, kèm lần phá hòa theo id, đường tốt nhất và tệ nhất.
  - `static_weighted`: trọng số −log p.
  - `greedy`: xác suất thành công tức thời cao nhất trong số action mà bộ lọc đạt-được-đích đưa ra.
  - Quy tắc khi đường đứt: `stop` (semantics của repo, thiên vị về phía đối thủ) là bản chính; `smallest_id` là bản phụ.
- **Phát hiện khi viết test:** DP không có lựa chọn dừng, còn đường tĩnh theo `stop` có thể "vượt" DP chỉ nhờ việc dừng. Vì vậy `stop` là bản chính (thận trọng cho Q) và `smallest_id` là bản không thể vượt DP.
- **Luật khóa:** đơn vị là 8 nhóm. Thắng, hòa, thua theo tol 1e-9. "Q vượt X" khi thắng ≥ 5/8 nhóm; "Q không kém X" khi thắng cộng hòa ≥ 5/8 nhóm, không gọi là thắng.
- **Kiểm chứng:** worker chạy thử trên task 1119 (63 s, không vi phạm bất biến, đường hop dài bằng d*). Chỉ in tên task, lỗi và thời gian, không đọc giá trị. Summarizer chạy thử, output không đọc.
- **Toàn vẹn trước và sau khi khóa:** đạt toàn bộ.
- **Phạm vi:** chưa mở 41 entry, không dùng seed 101–105, không train.
- **Lượt chạy chính:** bắt đầu sau khi khóa.
  - 61 file nằm dưới khóa hash của một plan nào đó; tổng cộng 139 file dưới khóa.


- **Không cập nhật hash để che việc thay đổi.** Mọi file bị đổi sẽ ghi vào một manifest (trước và sau), để các lỗi kiểm tra toàn vẹn sau này có giải thích rõ ràng.
- **Chưa sửa file nào** vì job so sánh đối thủ tĩnh đang chạy và đọc `src`, `scripts` cùng kết quả r4. Sẽ áp dụng sau khi job xong.
- **Thứ tự dự kiến:**
  1. Kết quả và báo cáo thực nghiệm RL (`reward_reference_v1`, `review3`), script và test của các đợt r3–r7, benchmark.
  3. Thư mục tạm của test (`manual_parser_stabilization`).
  - **Cách giảm rủi ro khi áp dụng:** chạy khô (dry run) từng nhóm file, xem diff trước khi ghi, chạy test sau mỗi nhóm.

## R.18 Giai đoạn 1 của việc loại đối thủ đã bỏ (03/11/2026)

- **Đã làm (giai đoạn 1):**
  - kết quả và báo cáo thực nghiệm RL (`outputs/reward_reference_v1`, trừ các file job đang đọc);
  - thư mục tạm của pytest (`outputs/manual_parser_stabilization`);
  - toàn bộ `docs/`.
- **Số liệu [đo], đọc từ `outputs/review3/EDIT_MANIFEST_20261103.jsonl`:**
  - 127 file ghi lại, 174 file xóa, 4 file sửa bảng, 2 bảng dựng lại;
  - 35 mục thuộc file đang bị khóa hash.
- **Sai sót của chính tôi trong quá trình làm, đã sửa:**
  - xóa theo dòng làm hỏng các bảng markdown có cột đối thủ (mất dòng tiêu đề, còn số liệu không nhãn); đã xóa các bảng hỏng ở báo cáo lịch sử và dựng lại bảng ở các tài liệu benchmark;
  - một script sửa bảng bị treo vì vòng lặp không tiến triển; đã dừng, đối chiếu manifest với sha thực tế, không bỏ sót file nào.
  - Các bảng đã xóa ở báo cáo r3–r7 không khôi phục được dòng tiêu đề, nên cả bảng bị mất, kể cả các cột không liên quan.
- **Kiểm tra toàn vẹn sau giai đoạn 1 (`integrity_after_phase1_removal.json`): không đạt, đúng như dự báo.**
  - Số file khóa lệch: r3 2/22, r4 7/34, pilot 12/44, r5 16/73, r6 23/90, r7 gốc 26/106, r7 amendment 27/112. Chính các file plan cũng đổi hash.
  - Không cập nhật hash nào. Lý do lệch có trong manifest.
- **Chưa làm, chờ job so sánh đối thủ tĩnh xong:** `pilot_base_h1_r4full/.../results.jsonl`, thư mục `static_opponents_*`, `outputs/review3/`, `scripts/`, `src/`, `configs/`.
- **Chưa làm, cần xác nhận:** mã nguồn, API, frontend và test của hệ thống V2.2. Lý do ghi ở báo cáo cuối của lượt này.

## R.19 Dọn dung lượng (03/11/2026)

- **Lệnh người dùng:** xóa bớt khoảng 700 MiB. Lần xóa đầu bị hệ thống chặn vì không hoàn tác được; sau khi người dùng ra lệnh lại thì đã làm.
- **Đã xóa [đo], công cụ `scripts/r3_probes/rr_cleanup.py`, danh sách từng file trong `outputs/review3/CLEANUP_MANIFEST_20261103.jsonl` (3.035 file):**
  - mức A: cache (`__pycache__`, `.pytest_cache`, `.runtime/pycache`), 1.301 file, 24,0 MiB;
  - mức D: dữ liệu chẩn đoán `first_try`, `first_explore`, `state_visits_eps` của mọi run, cùng bảng `q_checkpoints` của hai cấu hình r5 là C1 và C2, 1.734 file, 660,8 MiB.
- **Tổng:** 4.445 → 3.761 MiB (giảm 684 MiB). Số liệu của các artifact đã xóa vẫn nằm trong `results.jsonl` và các file chẩn đoán JSON.
- **Giữ nguyên:** Q-table cuối, `tried`, `episode_goals` của mọi run; bảng DP; toàn bộ artifact của C5 (đã kiểm sha256 225/225, và 75/75 bảng checkpoint của C5 còn nguyên); r6, r7 và pilot r4.
- **Chưa xóa, chờ quyết định:** mức C (Q-table cuối của các cấu hình không chọn, 845 MiB), `node_modules` (199 MiB), bảng `dp_filtered` của pilot r4 (206 MiB), các thư mục `upload_*` (khoảng 280 MiB).
- **Dọn đợt 2 (03/11/2026), theo yêu cầu "còn khoảng 700 MB":** sau khi người dùng thêm quy tắc cho phép ở mức người dùng, đã chạy `rr_cleanup.py --tier G --groups ckpt_not_c5,final_not_chosen,upload_dirs,node_modules,ckpt_c5 --apply`.
  - Xóa 14.697 file, 3.100,3 MiB: bảng checkpoint của mọi run (kể cả C5), Q-table và `tried` cuối của cấu hình không chọn (r5 C1–C4, r6 O3/O5), các thư mục `upload_*`, `frontend/node_modules`.
  - Tổng dung lượng: 3.761 → **662 MiB** (5.925 file). Danh sách file nằm trong `CLEANUP_MANIFEST_20261103.jsonl` (17.732 dòng cho cả hai đợt).
  - Kiểm sau xóa: artifact cuối của C5 còn nguyên, sha256 đạt 225/225; 15 bảng DP pilot còn; mã nguồn frontend còn.
  - Hệ quả không hoàn tác: không trích lại policy của r6/r7 được; không đánh giá lại từng checkpoint được; giao diện cần `npm install` mới chạy.

## R.20 Kết quả so sánh Q với đối thủ tĩnh và hoàn tất giai đoạn 1 (03/11/2026)

- **Job xong [đo]:** 15/15 task, 0 lỗi, 0 vi phạm bất biến. Báo cáo `outputs/reward_reference_v1/static_opponents_20261103T140425Z/STATIC_OPPONENTS_REPORT.md`.
- **Theo luật khóa trước:**
  - static_hop (đối thủ đề cương đăng ký): Q thắng / hòa / thua = 1/0/7, Q không vượt X (return −2,56; P(goal) −1,70 điểm %).
  - static_weighted: 0/0/8, Q không vượt X (−6,37).
  - greedy: 8/0/0, Q vượt X (+14,87); baseline yếu do nhóm định nghĩa.
  - Phụ thuộc cách phá hòa giữa các đường ngắn nhất: đường tệ nhất Q thắng 5/8 nhóm, đường tốt nhất Q thua 8/8.
  - Ở 11/15 task, đường có xác suất cao nhất đạt đúng giá trị tối ưu DP.
- **Sửa một con số sai của chính tôi trong báo cáo:** ban đầu ghi "8/15 task", đo lại là 11/15.
- **Xóa nốt giai đoạn 1:** thêm 3 file sinh ra sau lần kiểm kê vào danh sách; công cụ nay bỏ qua file đã sạch. Đã xử lý 9 file (kết quả r4, kế hoạch và đầu ra của đối thủ tĩnh). Quét lại `outputs/reward_reference_v1`: 0 file còn nhắc. Một bảng bị xóa (mất tiêu đề do xóa dòng).
- **Chưa làm:** mã nguồn V2.2 (`src`, `scripts`, `tests`, `frontend`, `configs`) chờ người dùng chọn phương án A, B hoặc C.

## R.21 Loại đối thủ đã bỏ khỏi toàn bộ mã nguồn, test, cấu hình và tài liệu (03/11/2026)

- **Lệnh người dùng:** "miễn sao xóa hết bfs là được", sau khi đã được báo trước hệ quả (khóa hash của V2.2, API và giao diện, không còn bản sao lưu).
- **Kết quả [đo]:** quét lại toàn dự án (trừ `node_modules`, `.git` và `package-lock.json`, nơi chuỗi này chỉ xuất hiện ngẫu nhiên trong mã băm) cho 0 file còn nhắc đối thủ đã bỏ.
- **Mã nguồn `src/`:** bỏ khỏi mọi báo cáo, cổng so sánh (Q chỉ còn so với Dijkstra), module `experiment_v2`, `evaluation`, `analysis`, API. Hàm kiểm tra tầm với còn lại dưới tên trung tính `shortest_action_path` (module `rladpath/reachability.py`) và `plan()` chỉ còn Dijkstra; hai cái cho kết quả trùng với cách cũ khi chi phí bằng nhau. Hàm duyệt xác suất tới của policy chuyển sang `experiment_v2/reach_walk.py`.
- **Đã xóa hẳn:** bộ chọn r6 và r7, runner r7, các script chạy một lần của giai đoạn cũ (checkpoint C, kiểm tra bảo mật, review 2, báo cáo bài báo, đo hiệu năng, chi phí khấu hao, pilot V2.2, benchmark ADSynth ứng viên) và các test đi kèm.
- **Frontend:** bỏ thẻ, hàng bảng, tùy chọn thuật toán, kiểu dữ liệu và các panel độ trễ xoay quanh đối thủ đó; `tsc -b` sạch, vitest 50/50 file và 373/373 test (mốc trước là 374; một test chỉ kiểm nhánh "không có kết quả" của đối thủ đó bị xóa).
- **Tài liệu và báo cáo:** `docs/`, README, handoff, tài liệu frontend, `generate_report.py`, các bằng chứng cũ trong `outputs/`.
- **Phát hiện về `generate_report.py`:** script này chứa các con số cố định không có số đo nào trong dự án chống lưng (ví dụ độ trễ Q 0,25 ms, bảng điểm thưởng 94,5 và 88,0, "30/30" thành công). Đã bỏ các câu so với đối thủ đã bỏ nhưng các con số còn lại của bảng đó chưa được kiểm chứng.
- **Hệ quả cần quyết định:** cổng đóng băng rủi ro của V2.2 kiểm hash `security_aware_env.py` và `v22.py`; sau khi sửa hai file này luồng phân tích V2.2 từ chối chạy (`frozen_config_violated`). Chưa ghi lại hash nào.
- **Lỗi của chính tôi, đã sửa:**
  - công cụ làm sạch JSON xóa nhầm khóa `objective_note` trong `dataset_results.json` (khôi phục bằng câu trung tính);
  - hai lần để sót cú pháp (dấu phẩy của tuple một phần tử, thụt dòng) và đã bắt được bằng biên dịch và test;
  - một lần xóa nhầm module chứa hàm `reach` (khôi phục sang `reach_walk.py`).
- **Công cụ xóa:** đã xóa cùng các file kiểm kê.

## rl_final_integration_v1 — mục 1–7 (2026-11-04)
- **Phạm vi:** chỉ đọc và trình bày bằng chứng đã khóa. Không train, không chạy episode, không đổi baseline, holdout hay luật thắng.
- **Kết quả:** `rl_final_integration_v1/` gồm:
  - manifest 26 file có SHA-256; `integrity_before.json`: 32/32 file khóa cũ khớp hash;
  - 8 bảng; 9 hình (SVG + PNG 2× + caption);
  - `THESIS_RL_METHOD_AND_RESULTS.md` (mục A–O);
  - `BACKEND_UI_AUDIT.md` (chỉ đọc, 13 mục backend, 15 mục frontend).
- **Script:** `scripts/rl_final_integration_build.py` (manifest / tables / figures). PNG render bằng Edge headless.
- **Phát hiện số liệu:**
  - RAM của đường Dijkstra đã lưu đo được **145 byte** (123/123 dòng), không phải "≈ 159 byte" như trong báo cáo ALIGNED và BASELINE_ALIGNMENT_REPORT. Hai báo cáo cũ giữ nguyên; artifact mới dùng 145.
  - Cached latency của Dijkstra là 0,035 µs (CSV làm tròn thành 0).
  - Hội tụ tính lại từ `final_runs.jsonl.gz` khớp báo cáo.
- **Audit:** API live (`/api/analysis`) vẫn chạy V2.2 với Dijkstra trọng số rủi ro, replanning và DP. Chưa có fewest-hop / Greedy topology, chưa có endpoint đọc bằng chứng cuối.
- **Integrity sau:** 0 file bằng chứng đổi, 0 file khóa cũ đổi.
- **Dừng:** chờ phần brief từ mục 8 (backend/UI, regression, demo ACL Abuse + Kerberoast).

## rl_final_integration_v1 — mục 8–10: tích hợp grounded-v2 vào backend/API/UI (2026-11-04)
- **Backend:**
  - Module mới `grounded_analysis_v1`, `grounded_q_cache_v1`, `api/grounded_v2_api` với 7 route versioned.
  - `service.py` chỉ được nối thêm 3 dòng đăng ký router. Pipeline V2.2 và file khóa không sửa.
  - `methods` luôn đúng 3 khóa: q_learning (C5 frozen, 50.000 episode), dijkstra (ít hop, static-abort), greedy (topology).
  - Dijkstra trọng số chỉ có trong `researchSupplementary` (mặc định tắt). DP chỉ là bộ đánh giá choke.
- **Cache Q:** JSON nén, không pickle; kiểm allowlist, link, size, SHA và schema; cache hỏng thì báo và train lại.
- **Frontend:** trang `/grounded` (upload, chọn start/goal, tiến độ, 3 card, bảng, đường đi, choke top-3, lịch sử, export) và `/rl-final-results` (bằng chứng chỉ đọc, kiểm SHA).
- **Demo:**
  - Audit chỉ đọc 35 ZIP: ACL Abuse và Kerberoast A3 đều VALID, xác minh ACE AddMember và SPN trực tiếp từ JSON.
  - Chạy qua API thật: cache miss → hit, metric giống hệt. Ba phương pháp hòa nhau vì task chỉ có một đường.
- **Lỗi thật phát hiện và sửa:** worker crash do WinError 5 khi API đọc `progress.json` cùng lúc → ghi file nguyên tử có thử lại.
- **Test:**
  - Backend mới: 27 pass + 1 skip (symlink cần quyền admin).
  - Frontend: 378/378; tsc, eslint và build sạch.
  - Regression backend: 198 lỗi có sẵn, trùng khít với trạng thái trước thay đổi (V2.2 risk freeze, thiếu registry A3).
- **Integrity:** 26/26 file bằng chứng và 32/32 file khóa cũ không đổi.
- **Dừng:** chờ duyệt.

## rl_release_uat_v1 — retire A3, UAT end-to-end, bàn giao demo (2026-11-05)
- **Phạm vi:** không train holdout, không tuning, không đổi C5, reward, transition, baseline, số liệu luận văn. Không commit/push.
- **A3:** audit 168 file; retire 83 file của demo A3 bằng cách di chuyển vào `rl_final_integration_v1/demo/_retired_a3/`, có SHA từng file và lệnh khôi phục. Không xóa parser, hỗ trợ ACL/Kerberoast, dependency V2.2, báo cáo.
- **Dataset UAT:** ZIP ADSynth `v22_dev_2026102602` và `v21_dev_2026102501`.
  - `20261027001812_BloodHound.zip` bị loại vì cùng lab A3 (329/340 đối tượng trùng). Các lượt UAT đầu đã chạy trên ZIP này trong data root tạm, trước khi có yêu cầu bổ sung; không tính là kết quả.
  - Chưa có ZIP SharpHound thật ngoài lab A3.
- **UAT cuối:** HTTP 120/120; trình duyệt tương tác (Edge qua DevTools protocol) 50/50.
- **Sửa 15 lỗi tích hợp** (`UAT_FIXES.md`), gồm: không có timeout job thật, race 429 khi chạy lại, ô Start mất giá trị, form cũ còn dùng được khi upload lại, thiếu mã lỗi ổn định.
- **Test:** backend 2.450 pass, 149 fail, 49 error; 198 test ID lỗi trùng khít danh sách lịch sử, 0 lỗi mới. Frontend 383/383; tsc, eslint, build sạch.
- **Integrity:** bằng chứng 26/26, khóa cũ 32/32, lõi C5/baseline 8/8, bảng/hình 35/35, ZIP A3 6/6 không đổi.
- **Kết luận:** `READY_WITH_KNOWN_LIMITATIONS`. Dừng chờ duyệt.

## final_submission_v1 — tài liệu luận văn, slide, Q&A và demo (05/11/2026)
- **Trạng thái:** `FINAL_SUBMISSION_READY_WITH_LIMITATIONS`.
- **Kết quả:** tạo tài liệu luận văn, slide, Q&A, demo, audit trong `outputs/review3/final_submission_v1/`.
- **Phạm vi:** không train, không chạy episode, không chạy UAT, không đổi bằng chứng.
- **Integrity:** đạt (`final_submission_v1/integrity_after.json`).
- **Ghi chú:** mục này được thêm trong `final_delivery_v1`, vì lượt `final_submission_v1` chỉ được tạo tài liệu mới.

## 2026-11-09 — Grounded V4 Task Graph (rl_goal_a_v4_task_graph_v1)
- **Trạng thái:** `TASK_GRAPH_RELEASE_ACCEPTED`.
- **Kết quả:** Graph tab dựng lại toàn bộ task graph từ snapshot (contract `grounded-v4-task-graph-v1`, fail-closed). Demo1: 5 action + 4 MemberOf, đủ hai nhánh. Demo2: 7 action + 4 MemberOf, overlay Q thấy bypass qua ALT.
- **Gate:** ops 314 passed / 8 skipped; targeted 160 passed; Vitest 514/514; tsc, lint, build pass; browser UAT 1440/390 đạt.
- **Integrity:** 3.113 file, 0 thay đổi; verify_release 615 OK.
- **Chưa commit.**

## 2026-11-09 — Demo V4: bỏ Topology Greedy (rl_goal_a_v4_four_methods_v1)
- **Kết quả:** contract mới `goal-a-v4-demo-h8-four-methods-v2`, chỉ còn Q-learning, Dijkstra, Myopic Greedy v1 và DP. Job mới không gọi Topology Greedy (đã kiểm bằng spy và AST). Cache key mới.
- **Job lịch sử:** vẫn mở được, có nhãn "Historical method — not part of the current Demo contract".
- **Metric:** Demo1/Demo2 mới trùng hoàn toàn với job myopic-v1 (4 metric, `q_sha256`, chokes).
- **Lỗi tìm thấy qua UAT:** race WinError 5 khi `os.replace` `progress.json`; đã sửa bằng retry.
- **Gate:** ops 323 passed / 8 skipped; targeted 241 passed; Vitest 516/516; tsc, lint, build pass; browser UAT 1440/390 đạt.
- **Integrity:** 3.113 file, 0 thay đổi.
- **Chưa commit.**

## 2026-11-09 — Chọn task V4 không cần SID (rl_goal_a_v4_task_selection_v1)
- **Kết quả:** endpoint `task-profiles` (`goal-a-v4-task-profile-v1`, chỉ dùng topology).
  - Automatic: thẻ task đề xuất kèm lý do đo được.
  - Manual: mặc định chỉ hiện các cặp Reachable; có Preview trước khi Run; có cảnh báo task một tuyến và start nằm giữa tuyến; cặp không train được không có nút Train.
- **Không đổi:** survey, selector, H=8, kết quả khoa học.
- **Gate:** ops 323 passed / 8 skipped; targeted 202 passed; Vitest 527/527; tsc, lint, build pass; browser UAT Demo1/Demo2 ở 1440/390 đạt.
- **Integrity:** 0/3.113 file thay đổi.
- **Chưa commit.**

## 2026-11-10 — Bốn phương pháp + sửa ràng buộc Automatic (rl_goal_a_v4_four_method_binding_v1)
- **Trạng thái:** `FOUR_METHOD_AND_AUTOMATIC_BINDING_RELEASE_ACCEPTED`.
- **Phần A:** method-set contract `goal-a-v4-demo-four-method-v1` có mặt trong result, cache key và export; cache cũ không hit; job lịch sử gắn nhãn historical.
- **Phần B:** nút Automatic chỉ chạy recommendedTask; thẻ representative không còn đổi task; "Select alternative" ghi Manual. Sửa thêm lỗi header không hiện với job cache hit.
- **UAT có POST thật:** card, POST và header khớp nhau. Demo1 chạy RLD1.ENTRY, Demo2 chạy RLD2.ENTRY.
- **Gate:** ops 323 passed / 8 skipped; targeted 215 passed; Vitest 536/536; tsc, lint, build pass.
- **Integrity:** 0/3.113 file thay đổi.
- **Chưa commit.**

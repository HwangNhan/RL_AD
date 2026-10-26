> Historical document: stored ToyGraph/synthetic fixture paths below were removed on 2026-10-19. Tests now generate temporary inputs. See [cleanup evidence](FIXTURE_CLEANUP_20261019.md).

# Bàn giao workspace A3 — 18/10/2026

## Trạng thái

Bản chạy chính đã chuyển sang **bốn snapshot A3**, có sáu model train mới và UI/API dùng đúng registry/run hiện hành. **Chưa sạch hoàn toàn:** còn **18 đường dẫn bị Windows ACL từ chối truy cập**; công cụ không đọc, xóa hoặc lấy ownership được. Các đường dẫn này được giữ nguyên, không được tính là đã archive/xóa thành công.

Kết quả mới: **338 tests workspace pass**, **443 regression lịch sử pass với backend hiện tại**, **67 frontend tests pass**, typecheck/lint/build pass; integration frontend lịch sử pass riêng **1 test**. Hai profile backend có giao nhau, không cộng chúng thành số test duy nhất.

## Cây thư mục và phân loại

```text
A1/
  .agents/                 giữ hướng dẫn
  .runtime/                pytest/cache tập trung, không đóng gói
  .pytest_tmp/             còn bị ACL chặn
  .refactor_green/         còn bị ACL chặn
  A3/normalized/           baseline, acl_abuse, kerberoast, restored
  datasets/               ToyGraph; fixtures/a2_mock, stealth_tradeoff_v1
  configs/datasets/       chỉ 4 cấu hình A3 active
  configs/scenarios/      chỉ 2 task A3
  configs/testing/        fixture/config synthetic, không đăng ký API/UI
  docs/                   index archive, model/run hiện tại, báo cáo
  frontend/               giữ source, lockfile, node_modules đang dùng, build mới
  outputs/A3_current/     run mới; model/report tách theo snapshot/task/seed
  outputs/maintenance/    inventory, checksum, log và bằng chứng lượt này
  outputs/api_jobs/       job mới từ kiểm thử HTTP thật
  outputs/<16 mục cũ>/    ACL chặn; không được runtime/registry hiện tại sử dụng
  src/, scripts/, tests/, tools/, README.md, requirements.txt, pytest.ini
```

Đã loại **22/24 thư mục tạm ở root** được kiểm kê. Test output còn cần thiết được quản lý dưới `.runtime`, không tạo các root `.pytest_security_*`/`.pytest_validation_*` mới. Không xóa node_modules/môi trường đang dùng. Danh sách chi tiết: [cleanup receipt](../outputs/maintenance/20261018T160413Z/cleanup_receipt.json), [temporary inventory](../outputs/maintenance/20261018T160413Z/temporary_inventory.json), [file đã rời workspace](../outputs/maintenance/20261018T160413Z/retired_archived_files.json).

Đã archive rồi loại khỏi workspace: `datasets/A1`, `datasets/ADSynth_Large`, `A3/normalized/oct16_standalone`, `raw`, output/model lịch sử đọc được, hai thư mục `validation_20261018` và `validation_security_20261018`, config/scenario cũ và static asset A1. `ADSynth_Large` không được coi là ADsyn đã xác minh. Fixture `a3_mock` không có reference, được đối chiếu archive từng file rồi loại. ToyGraph phục vụ loader/Q-learning; a2_mock phục vụ negative admission; stealth_tradeoff là synthetic risk fixture. Các fixture có nhãn synthetic và không xuất hiện trong UI thật.

## Archive và khôi phục

Archive chính ngoài repository:

```text
C:\Users\NguyenNhan\Desktop\RL-ADPath_Archives\RL-ADPath_20261018T155257247889Z\repository_before.zip
```

SHA-256:

```text
5669773d05bb416d18c42b2fcd73de6551008ea7f53d395597d6f60ccc895820
```

**8.298 file đọc được**, **80.928.218 bytes**; inventory tên/size và SHA-256 từng member đã kiểm tra. Archive giữ dataset/config/scenario, source/tests/golden, model/output, log red/green và báo cáo nghiệm thu. Cache/dependencies bị loại; dependency manifests/lockfiles giữ lại. Những directory bị ACL chặn không kiểm kê được nội dung và vẫn còn tại chỗ; không tuyên bố nội dung đó đã archive.

Một lần tạo/giải nén ban đầu thất bại vì dependency junction và giới hạn path Windows; không dùng bản thất bại làm căn cứ xóa dữ liệu. Archive chính ở trên đã verify và phục hồi chạy đủ 443 tests trước khi dọn. Cấu trúc tương đối của docs/artifact cũ được giữ trong ZIP, nên link cũ hoạt động khi giải nén cùng layout.

[WORKSPACE_ARCHIVE_INDEX.json](WORKSPACE_ARCHIVE_INDEX.json) ghi vị trí, checksum, 18 path chặn và regression workspace. Bản phục hồi ngắn `C:\Users\NguyenNhan\Desktop\R2` có tests/data/config/golden nguyên bản cùng backend hiện tại. Chạy lại với đường dẫn **mới, ngắn, ngoài repo**:

```powershell
python scripts/run_legacy_regression.py --output-dir C:\Users\NguyenNhan\Desktop\R3
```

Helper verify ZIP SHA, khôi phục dữ liệu, overlay backend hiện tại và ghi exit code. Không khôi phục A1 vào registry chính. Frontend legacy integration giữ nguyên assertion tại `frontend/integration/export-fixture.test.ts`; lượt kiểm tra đã chạy từ `R2/frontend` bằng Vitest config hiện tại, dùng asset archive và adapter hiện tại. Dependency junction chỉ dùng lại node_modules, không xóa/thay môi trường.

## A3: dữ liệu gốc và graph

Dùng lại cả bốn normalized snapshot: production `verify_snapshot` pass; từng JSON khớp byte với ZIP gốc trong `C:\Users\NguyenNhan\Desktop\A3_20261018_01\A3_20261018_01`. Không import đè, không sửa ZIP/JSON/manifest, không chọn `baseline_failed_*`. **40 file normalized A3** khớp SHA-256 với trước dọn.

| Snapshot | ZIP SHA-256 | Record / unique ID | Data + virtual nodes | Edges / action candidates |
|---|---|---:|---:|---:|
| baseline | `38f70fbd5ed4ca3e1a1cf738ca5318f26340a4dfeab925e0ee5167f847057b7d` | 367 / 339 | 339 + 2 | 1045 / 737 |
| acl_abuse | `835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5` | 367 / 339 | 339 + 2 | 1046 / 738 |
| kerberoast | `27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11` | 367 / 339 | 339 + 2 | 1045 / 756 |
| restored | `ebdc3f8dd6a958f3a8d83b6501f33986a6ceef394ea0f7ab4f189ab6a2da2902` | 367 / 339 | 339 + 2 | 1045 / 737 |

Mỗi snapshot có `nodes.json`, `edges.json`, `graph_summary.json`, `conversion_report.json`, `action_catalog.json` riêng, không gộp graph. Quan hệ mô hình hóa: MemberOf, AdminTo, ACLCapability, HasSession, DCSyncCapability. Mỗi snapshot còn bỏ qua 14 GPO links, 207 quan hệ container và 48 ACE chưa có semantics (37 AllExtendedRights, 11 WriteAccountRestrictions); không diễn giải chúng như đã hỗ trợ.

Baseline/restored có delta node/edge/action bằng 0, không có property change ngoài **4 thuộc tính biến động**. Collection equivalence vẫn **inconclusive**; `rollback_verified=null`, không được ép thành verified. Target có tồn tại, nhưng probe cùng entry/goal cho cả hai task trả unreachable trên baseline/restored. Chúng không được tự gán task hoặc train. Chi tiết: [comparison](../outputs/maintenance/20261018T160413Z/verification/baseline_restored_comparison.json), [diagnostic probes](../outputs/maintenance/20261018T160413Z/baseline_restored_task_probes.json), [integrity](../outputs/maintenance/20261018T160413Z/final_a3_integrity.json).

## Model/run mới và kết quả

Root output mới: `outputs/A3_current/20261018T160413Z`. [CURRENT_RUN_INDEX.json](CURRENT_RUN_INDEX.json) ghi **đường dẫn chính xác** của sáu Q-table, graph artifacts và report được publish; không cần dò output lịch sử.

| Task | Entry / goal | Seeds / episodes / horizon | Kết quả |
|---|---|---|---|
| ACL | nhan2.user → GG_A3_ACL_Target, MEMBERSHIP_REACHED, member=entry, direct | 42/43/44, 30, 10 | 3/3 success, 1 action, 1 action khả dụng ban đầu |
| Kerberos | nhan2.user → svc_sql, TGS_ACQUIRED, target_sid rõ ràng | 42/43/44, 30, 10 | 3/3 success, 1 action, 1 action khả dụng ban đầu |

Kerberos task mới dùng `nhan2.user` thay entry ảo của scenario lịch sử; đây là thay đổi cấu hình được yêu cầu, không hardcode SID trong thuật toán. Mọi model bắt đầu Q-table rỗng, không lấy model archive làm warm-start.

Cả sáu model: Q-table equality, greedy policy tại mọi state đã lưu và evaluation equality đều true khi train độc lập lại với source hiện tại; budget `{10}` giữ nguyên. Envelope schema 2, action `a3-capabilities-v2`, state schema 1, model context 1, gamma .9, R1 version R1-v1. Metadata có dataset hashes, entry/target/full goal, seed/horizon/hyperparameters và thời gian training/evaluation thực tế. Không có Git repository/commit; sidecar [source provenance](../outputs/maintenance/20261018T160413Z/final_source_provenance.json) ghi source SHA và environment. Training metadata của model không bị sửa sau train.

BFS/Dijkstra/replay/greedy policy dùng cùng snapshot, entry, target, full goal và horizon. Mỗi task có một can thiệp độc lập: thu hồi AddMember hoặc bỏ SPN/hasspn trên clone. Action/permission alias được ghi trong `equivalent_candidate_ids`, không đếm thành hai biện pháp. Sau can thiệp, search hoàn tất trả `blocked_within_horizon`, không tìm thấy đường thay thế; replay mẫu cũ bị vô hiệu hóa. Policy cũ thất bại chỉ là evidence bổ sung, không phải căn cứ kết luận unreachable. SPN removal là can thiệp mô phỏng; TGS không phải credential/control của account.

Lệnh thực tế của từng lượt train/save/load/collect/build/analyze có argv/exit/timing trong [commands.json](../outputs/maintenance/20261018T160413Z/verification/commands.json), các report label cuối trong [final_analysis_commands.json](../outputs/maintenance/20261018T160413Z/final_analysis_commands.json). Tất cả exit 0. Đây là cấu hình kiểm chứng, không phải tối ưu hay bằng chứng RL vượt BFS trên đồ thị khó.

## Registry, exporter, API/UI

- Active configs chỉ bốn A3; hai scenario trỏ đúng snapshot. Research matrix cũ được archive và thay bằng hai task hiện tại. Synthetic configs chuyển sang `configs/testing`, `ui_export=false`/internal.
- Exporter giữ actor/member/permission_holder; validate Q-table và policy bằng environment/config hiện tại; lọc full goal/horizon/model/hash và pin run IDs. Asset hiện tại là `dataset_results.json`, không đọc `a1_results.json` lịch sử.
- UI nhận đủ goal MEMBERSHIP/TGS/TICKET; bỏ selection dataset đã retire; chặn report sai dataset/context. Saved report phải khớp preview; live job được dùng horizon mà người dùng thực sự yêu cầu, thay vì bị ép theo preview.
- Sửa nhãn profile/version (`R1` và `R1-v1`) để UI không từ chối report R1 thật; **không đổi giá trị reward**. Form dùng defaultParameters từ registry (42/30/10), không lấy default từ kết quả cũ.
- [HTTP smoke](../outputs/maintenance/20261018T160413Z/app_http_smoke.json): Vite proxy/API thật thấy cùng bốn dataset; A1 cũ trả 404; một POST phân tích mới hoàn tất đúng dataset/scenario/goal/horizon/profile. Helper processes đã dừng. Saved results vẫn là static export; existing API job chạy thật; không có UI upload mới.
- Importer/registry vẫn tổng quát: các synthetic ZIP/registry tests chạy production importer/API với ID khác bốn snapshot. Không có allowlist bốn ID trong thuật toán/API.

## Kiểm thử và mở ứng dụng

| Kiểm chứng mới | Kết quả thật |
|---|---|
| Full suite trước dọn tại source ban đầu | 443 passed, exit 0 |
| Phục hồi archive trước dọn | 443 passed, exit 0 |
| Workspace hiện tại `python -m pytest -q` | **338 passed, 2 deselected**, exit 0; 17 module phụ thuộc data/config lịch sử được delegate, không tính pass |
| Archive profile với backend cuối | **443 passed**, exit 0; gồm A1/golden và test lịch sử nguyên assertion |
| Frontend typecheck / lint / build | Exit 0 cả ba |
| Frontend current tests | **67 passed / 10 files**, exit 0 |
| Frontend historical asset integration | **1 passed**, exit 0, chạy riêng từ archive với adapter hiện tại |
| Real app + POST job + export/registry agreement | Pass |

Không báo full regression từ việc deselect test. Lượt workspace đầu sau di chuyển có 11 lỗi đường dẫn fixture/config lịch sử; chúng được chuyển đúng profile và **được chạy pass trong suite archive**, không xóa test/assertion/golden. Test red còn tái hiện exporter mất fields A3, UI từ chối goal A3, context nhầm, và nhãn reward profile; log giữ dưới [maintenance/logs](../outputs/maintenance/20261018T160413Z/logs).

```powershell
python run_app.py --check
python run_app.py --open

python run_pipeline.py all --dataset-config configs/datasets/a3_acl_abuse.yaml --scenario-file configs/scenarios/a3_acl_addmember.yaml --episodes 30 --max-steps 10 --seed 42
python run_pipeline.py all --dataset-config configs/datasets/a3_kerberoast.yaml --scenario-file configs/scenarios/a3_kerberoast_tgs.yaml --episodes 30 --max-steps 10 --seed 42
```

`run_app.py --check` đã pass. Dùng `collect-paths` với đúng config/scenario/horizon và `--model-file` từ CURRENT_RUN_INDEX. Lệnh tái lập/publish cả batch có trong README; lệnh đó cập nhật pins, còn một `all` thông thường không tự thay run đang publish.

## Phần chưa đạt

**Dọn ACL-blocked còn chưa đạt.** 16 mục dưới outputs: `a3green1`, `a3red`, `p1_snapshot_20261017`, `refactor_phase01`, `t22f64`, `t50ecf`, `t6c0cb`, `tea2e1`, `tfinal1`, `tp1a`, `tp1b`, `tp1cred`, `tp1final`, `tp1full`, `tp1pred`, `tui2`; cùng `.pytest_tmp`, `.refactor_green`. Windows trả Access denied cho read ACL, rmdir, icacls reset và takeown. Không thể xác minh nội dung hoặc ép xóa bằng quyền công cụ hiện tại. Cần người có quyền quản trị Windows cấp quyền đọc trước, kiểm kê/archive bổ sung rồi mới xóa; **không chạy xóa wildcard** hoặc dùng receipt cũ để xóa output mới.

Chưa có task chính thức cho baseline/restored; provenance completeness/ground-truth vẫn pending; chưa có chứng cứ enterprise, exploit/detection đo thực, hay RL superiority. Không mở rộng RiskEnv A3, ADsyn, upload hoặc thuật toán. Bản chạy A3 tái lập được và kiểm thử đã đạt; không ký nhận rằng toàn bộ filesystem đã sạch khi 18 path trên còn bị chặn.

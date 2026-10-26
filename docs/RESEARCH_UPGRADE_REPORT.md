# Báo cáo nâng cấp RL-ADPath — 15/10/2026

Phạm vi là hoàn thiện phần mềm nghiên cứu cục bộ trên A1 và fixture synthetic.
Không triển khai hệ thống, không thay đổi AD, không chạy exploit và không coi toàn
bộ đồ án đã hoàn thành. Kiến trúc đã kiểm tra nằm trong
[RESEARCH_ARCHITECTURE.md](RESEARCH_ARCHITECTURE.md).

## Kết quả đã chạy

| Dữ liệu / điều kiện | Kết quả |
|---|---|
| KAP, Action Model v2 | 344 raw objects; 316 nodes; 919 edges; 642 executable actions |
| KAP trainability | Source chưa đạt goal; 1 action ban đầu; 2 trạng thái không terminal được khảo sát; 0 branching states; 1 đường hợp lệ |
| KAP BFS / Dijkstra | Cùng đường 2 action; unit cost = 2; cùng horizon 100 |
| KAP seed 42–46, 500 episodes | Random, untrained và trained đều 5/5 thành công, length 2, recorded return 99, SD 0 |
| Synthetic choice, seed 42–51, 1.000 episodes | Trained 10/10, length 2; untrained 0/10; random 4/10, successful length 3 |
| Synthetic tight horizon 2 | Trained 10/10; untrained/random 0/10 |
| Synthetic unreachable | 10/10 trained rollout thất bại `dead_end`; recorded return -13 |
| Synthetic horizon 1 | 10/10 trained rollout thất bại `max_steps`; recorded return -1 |

KAP xác nhận integration, **không cung cấp bằng chứng học lựa chọn**, vì policy
rỗng cũng tìm được đường. Fixture synthetic mới kiểm tra lựa chọn; không dùng kết
quả đó làm thực nghiệm AD Lab hoặc kết luận RL vượt BFS. Không tuyên bố hội tụ.

Fixture có các ACL GenericAll S→A, S→B, S→D, B→C, G→T, C→T và MemberOf A→G.
State đầu có ba action hợp lệ. Đường ngắn S→A rồi G→T dài 2: recorded return 99,
discounted return -1+0,9×100 = 89. Đường dài S→B→C→T dài 3: recorded 98,
discounted -1-0,9+81 = 79,1. Nhánh S→D là detour, không phải trap, vì quyền
đã kiểm soát được tích lũy. Unreachable bỏ cả hai cạnh vào T và hết action sau
bốn bước: -1-1-1-10 = -13. Horizon 1 truncate ngay bước đầu với -1.

Trong cả 10 seed choice, Q của nhánh ngắn đứng cao nhất tại state đầu. Seed 42:
Q nhánh ngắn ≈89, hai nhánh còn lại ≈74,726 và ≈67,980; visits lần lượt
876, 62, 62. Đây là số đo sau training, không phải giá trị lý thuyết của mọi
nhánh. Control set cho phép rẽ lại; không được đồng nhất Q của nhánh B với
return của một đường B cố định. Q trước training, visits, mọi rollout và lý do
thất bại đều được lưu.

## Choke point và remediation đã chạy

KAP chỉ có một unique path trong scope đã khảo sát. Hai action và một membership
được mô phỏng gỡ lần lượt, trên ba bản sao graph; catalog được dựng lại. BFS sau
mỗi thay đổi trả `unreachable` khi đã duyệt xong, old policy thất bại. Coverage
1/1 chỉ nói về tập đường của cặp source/target này, không phải xác suất tấn công
hay choke point toàn doanh nghiệp. Không có remediation vật lý.

Synthetic choice có 6 unique successful action sequences trong horizon 3. Gỡ
membership A→G hoặc action thuộc đường ngắn vẫn tìm được đường dài 3; các thay
đổi khác vẫn giữ đường dài 2. Test cũng kiểm tra graph gốc không bị thay đổi.
Policy sau remediation dùng Q cũ và legal-action masking, **không retrain**;
không đánh đồng với policy học lại hoặc khả năng transfer.

## Các sửa đổi có tác động

- Inventory KAP so sánh theo normalized relative path, size, SHA256, độc lập thứ
  tự và dấu phân cách; phát hiện thêm/xóa/đổi nội dung/đổi kích thước/collision.
  Verify-only không viết lại audit gốc. Test checksum hỗ trợ Windows/POSIX paths.
- Frontend bỏ đúng Promise thất bại khỏi cache, giữ request đang chạy và cache
  thành công. Đã tái hiện 503 rồi kiểm tra request mới 200.
- GenericWrite trên User/Computer không đủ bằng chứng để cấp full control.
  Graph giữ nguyên ACL; executable action tương ứng bị loại. Group vẫn có effect
  có điều kiện. Catalog tăng version v1→v2; model v1 không được âm thầm dùng như v2.
- Counts executable actions: B0 666→632; V1/V2 667→633; V3 674→640;
  KAP 676→642. Graph/input không đổi. Chỉ expectation đếm action được cập nhật;
  golden specification, golden path/Q hashes, R1 và Q-key không đổi.
- Action evidence ghi điều kiện, membership witness, observed relation/property
  và giả định. Replication capability không đồng nghĩa Domain Admin.
- `analyze` dùng chung environment, planner, learner và transition với pipeline.
  Có random, empty-Q, trained greedy, bounded BFS/Dijkstra, replay, Q/visits,
  failures, timing và giới hạn. Không biến hết ngân sách thành unreachable.
- Cost mặc định là một đơn vị modeled action. YAML cho phép cost không âm theo
  type/action; test Dijkstra chọn đường 3 cost 3 thay vì đường 2 cost 6.
  Cost này không phải detection risk đo được. Không thêm reward R2/R3.
- API thay placeholder counts/candidate/hardcoded scenario bằng dữ liệu thật;
  request phải khớp scenario. Job có một worker, tối đa một job chờ, trạng thái
  lưu đĩa, timeout, artifact riêng và seed/hyperparameters thực. I/O job được khóa
  để tránh read/replace race trên Windows. Capacity được trả cả khi job lỗi.
- React hiển thị report của dataset/run hợp lệ, các seed thất bại, Q evidence,
  ranking, remediation; có chế độ saved artifact và local API rõ ràng.
  Đã sửa trường hợp job hoàn thành ngay trong POST khiến UI giữ report cũ;
  có regression test. Node Inspector thay các Risk Score hard-code 6,78/3,42
  bằng số quan hệ incoming thật, không tạo detection risk giả.
  Architecture/settings chưa có trình chỉnh cấu hình hoàn chỉnh.
- Public packaging dùng ToyGraph synthetic; scrub cả ID ghép trong research
  rankings. Internal giữ dữ liệu lab, loại outputs/cache/build. Không publish ZIP.
- FastAPI hiện có được nâng từ 0.115.1 lên 0.128.8 để hỗ trợ Python 3.14:
  bản cũ phát DeprecationWarning lúc import với warnings-as-errors của pytest.
  Không tắt warnings/test để che lỗi. Lý do tương thích đối chiếu
  [release notes chính thức](https://fastapi.tiangolo.com/release-notes/).

Các file chính: `src/rladpath/{analysis,planning,security,pipeline,scenarios}.py`,
`actions/{action_model,evidence}.py`, `env/attack_path_env.py`, `api/{main,service}.py`,
`run_pipeline.py`, `scripts/{import_kap_dataset,export_ui_results,package_a1,
verify_policy_choice,run_research_matrix}.py`, `configs/costs/unit_action.yaml`,
`configs/research_matrix.yaml`, React ResearchPage/report service/provider và tests.

## Bằng chứng và giới hạn

Audit cùng log lệnh nằm tại `outputs/research_upgrade/20261015_8b7cf136/`.
Inventory trước/sau bao phủ toàn bộ 176 file trong datasets/raw/json, gồm manifest
và evidence; kết quả so sánh cuối cùng lưu `source_integrity_result.json`.
KAP original 9 JSON và normalized 18 file nằm trong phạm vi này.
Kết quả: 176/176 file không đổi, 0 added, 0 removed, 0 changed.

Nghiệm thu: 182 Python tests pass; 40 frontend tests pass; typecheck, lint và build
pass. Bốn golden tests vẫn pass, không sửa golden specification. Chrome headless
đã kiểm tra saved report, job API thật seed 43/7 episodes và canvas Full graph 316
node, không có runtime exception. Ảnh và thông số nằm trong `browser_probe.json`,
`research_ui.png`, `attack_graph.png` của thư mục audit.

KAP analysis chuẩn: `outputs/A1/KAP_DEMO_01/A1_KAP_DEMO_01/KAP-COMBINED-WIN02/seed_42/20261015T114952032040Z_8834fa3a/analysis_report.json`.
Synthetic: `outputs/choice_verification/20261015T114955Z_bec532f6/` gồm bốn
report và `fixture_export.json`. Matrix: `outputs/research_matrix/20261015T114539Z_cea9533d/`.
Artifacts KAP ghi load/validate ≈0,01386s, graph/action build ≈0,00413s,
analysis ≈0,886s trong lần chạy này. Không khái quát timing một lần chạy thành
benchmark scalability. Memory chưa đo; raw edge count không có định nghĩa
one-to-one trong JSON quan hệ lồng nhau, nên lưu null, không dựng số 0 giả.

**Hoàn thành và đã kiểm chứng:** lõi phân tích và fixture, KAP CLI, regression,
retry/inventory, API worker thực, export theo version/checksum và các kiểm tra
frontend. Kết quả check cuối và browser/package ghi trong `verification_summary.json`
cùng thư mục audit; không dùng log thất bại trước sửa làm kết quả nghiệm thu.

**Đã triển khai nhưng còn giới hạn:** choke point là sampled/per-pair; remediation
là simulation; API cục bộ một process, chưa phải deployment đa người dùng có
authentication; UI cung cấp evidence tables/JSON, chưa là công cụ biên tập toàn bộ
scenario/cost. Detection risk, remediation implementation cost và convergence
criterion chưa có số đo nên để null. Không thực hiện retraining sau remediation.

**Bị chặn do thiếu dữ liệu/điều kiện:** ADSynth_Large/json đang rỗng; không có
benchmark >8.000 được chạy, chưa xác định đơn vị yêu cầu với giảng viên; không có
dataset doanh nghiệp. Chưa có matched baseline/KAP/remediation collection hoặc
exploit/PTH được xác minh. KAP và V3 vẫn giữ nhãn limited/biased. Các template mới
ở docs không đăng ký thành dữ liệu thật. Checklist: [NEXT_COLLECTION_CHECKLIST.md](NEXT_COLLECTION_CHECKLIST.md).

## Lệnh tái lập

Chạy từ repository root, Python 3.14 và dependencies trong requirements.txt:

```powershell
python -m pip install -r requirements.txt
python scripts/import_kap_dataset.py --verify-only
python -m pytest -q
python run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42 --episodes 500
python run_pipeline.py analyze --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --episodes 500 --seeds 42 43 44 45 46 --cost-config configs/costs/unit_action.yaml --max-states 2000 --planner-seconds 2 --training-seconds 20 --max-paths 25
python scripts/verify_policy_choice.py --seeds 42 43 44 45 46 47 48 49 50 51 --episodes 1000
python scripts/run_research_matrix.py --config configs/research_matrix.yaml
python scripts/export_ui_results.py
python -m uvicorn rladpath.api.main:app --app-dir src --host 127.0.0.1 --port 8000
```

API chạy ở terminal riêng. Frontend ở terminal khác:

```powershell
cd frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
npm.cmd run dev -- --host 127.0.0.1
```

Mở localhost:5173; chọn KAP, Benchmark/RL Training. Report đã lưu hiện ngay;
Connect local API → chọn validated scenario → seed/episodes → Run bounded analysis.
Graph vẫn dùng verified saved export. Kết quả job được ghi rõ riêng trên research
page, không tự tráo artifact graph/path đang chọn.

Packaging (tên mới, không ghi đè ZIP cũ):

```powershell
python scripts/package_a1.py --mode internal-research
python scripts/package_a1.py --mode public-demo
```

Nếu pytest temp mặc định bị khóa trên Windows, dùng `--basetemp` với một thư mục
temp **mới** cho mỗi lần chạy; không xóa cache/output cũ. Logs của lượt này ghi
đầy đủ argv thực tế và temp path. Không cần chạy bất kỳ legacy script nào.

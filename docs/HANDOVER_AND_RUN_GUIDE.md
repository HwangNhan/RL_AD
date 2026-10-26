> Historical document: stored ToyGraph/synthetic fixture paths below were removed on 2026-10-19. Tests now generate temporary inputs. See [cleanup evidence](FIXTURE_CLEANUP_20261019.md).

# RL-ADPath — Bàn giao trạng thái và hướng dẫn chạy

Đã tích hợp bộ giao diện toàn dự án và lệnh mở cả UI/Python. Xem
[hướng dẫn mới nhất](PROJECT_UI_DELIVERY.md). Lệnh nhanh: `python run_app.py --open`.

Giao diện đã được Việt hóa và làm lại phần đường tấn công sau bản tổng hợp dưới đây.
Xem [cập nhật giao diện và hướng dẫn mở](UI_VIETNAMESE_UPDATE.md): kiểm tra mới
đạt 203 Python tests và 48 frontend tests.

Báo cáo tổng hợp tại thời điểm 15/10/2026. Kết quả kiểm tra dưới đây lấy từ
`outputs/experiment_ready/20261015T121201Z_1417681d/verification.json`, không phải
một lượt chạy tests mới khi viết tài liệu này.

## 1. Trạng thái của đồ án

Đã có bộ khung thực nghiệm hoạt động từ dữ liệu đầu vào tới báo cáo/UI, có kiểm
chứng lựa chọn của Q-learning trên fixture có kiểm soát. Chưa hoàn thành thực nghiệm
cuối của đồ án. Nhóm xác nhận dữ liệu AD Lab hiện tại được trích xuất khi lab chưa
cấu hình xong; các snapshot này dùng kiểm tra integration. Dataset cuối sẽ được
đưa vào sau; ADSynth thực hiện sau khi AD Lab chạy ổn định.

Luồng đang hoạt động:

```mermaid
flowchart LR
  A[SharpHound JSON và manifest] --> B[Schema và checksum]
  B --> C[NetworkX capability graph]
  C --> D[Action catalog và environment]
  D --> E[Q-learning và reference planners]
  E --> F[Evaluation độc lập và replay]
  F --> G[Choke point và remediation simulation]
  G --> H[JSON CSV HTML và React UI]
  C -. CSV bridge / HTTP read đã có; DB thật chưa kiểm chứng .-> N[Neo4j]
  N -. Đọc lại và đối chiếu graph hash .-> C
```

Mặc định pipeline đọc JSON trực tiếp. Tùy chọn Neo4j chỉ được bật chủ động, có
kiểm tra hash và dừng khi không khớp; chưa có database thật được kiểm chứng trong
workspace này. Training chỉ chạy trên graph, không thực thi action lên máy lab.

## 2. Dữ liệu hiện có

Counts dùng Action Model `a1-capabilities-v2`:

| Dataset | Nodes | Edges | Executable actions | Vai trò |
|---|---:|---:|---:|---|
| B0 | 316 | 908 | 632 | Lab extract tạm, baseline lịch sử |
| V1 AS-REP | 316 | 908 | 633 | Lab extract tạm, functional scenario |
| V2 Kerberoast | 316 | 909 | 633 | Lab extract tạm, functional scenario |
| V3 Local Admin | 320 | 932 | 640 | Lab extract tạm, biased collection |
| KAP | 316 | 919 | 642 | Combined lab extract tạm; 344 raw objects |
| ToyGraph | 7 | 5 | 3 | Fixture synthetic tuyến tính |
| Synthetic stealth | 8 | 6 | 6 | Fixture synthetic có đánh đổi độ dài/rủi ro |

176/176 file dữ liệu cũ giữ nguyên size/SHA256. Chỉ thêm 9 file trong thư mục
synthetic mới `datasets/fixtures/stealth_tradeoff_v1/`. Không sửa lab data để tạo
nhánh. V3 và KAP chưa có điều kiện collection đủ để so sánh global với B0.

## 3. Những chức năng đã có

| Thành phần | Đang làm được | Giới hạn |
|---|---|---|
| Import/validation | Đọc SharpHound JSON, kiểm tra schema, manifest, checksum, inventory portable | Định dạng mới vẫn phải qua validator |
| Capability graph | Object IDs, ACL, MemberOf, AdminTo, roasting properties, replication capability | Không phải mọi quan hệ là một exploit |
| Action semantics | Sáu nhóm action có evidence và giả định; GenericWrite User/Computer không tự thành full control | GPO Abuse chưa có executable transition |
| R1 environment | State là tập object trực tiếp kiểm soát; quyền nhóm được suy diễn; finite horizon và terminal guards | R1 phục vụ baseline chức năng |
| Risk environment | State thêm tập action đã thực hiện; risk/exploitability/effort có cấu hình | Các xác suất là đầu vào định giá, không mô phỏng SOC/exploit ngẫu nhiên |
| Q-learning | Private RNG theo seed, Q-table sparse, training nhiều episode | Tabular state có thể tăng nhanh trên graph lớn |
| Evaluation | Greedy tắt exploration, không cập nhật Q/RNG/env; replay; giữ cả seed thất bại | Không suy ra hội tụ từ một lần thành công |
| Baselines | BFS, weighted Dijkstra, random, empty-Q, exact bounded utility reference | Objective khác nhau phải được giải thích |
| Trainability | Khảo sát reachable states/branching/alternate paths với ngân sách | Hết ngân sách là inconclusive |
| Choke points | Coverage trên unique validated paths, có membership witness | Per-pair và sampled, không là xác suất tấn công |
| Remediation | Clone graph, gỡ quan hệ/property, dựng lại action catalog, tìm đường thay thế | Chưa thay đổi AD thật; old policy chưa retrain |
| Model persistence | Risk Q-table từng seed, context hash dataset/catalog/profile/goal/horizon | Context khác bị từ chối; CLI analysis train mới |
| Reports | JSON, benchmark/risk/remediation CSV, checkpoint/history CSV, HTML | Risk matrix hiện là dữ liệu/evidence, chưa phải heatmap 2D |
| API jobs | Request khớp dataset/scenario/profile, một worker và một job chờ, persistence/timeout/download | API local/private, chưa là deployment có authentication đa người dùng |
| Frontend | Xem graph/path, đổi dataset, báo cáo và chạy job local | Architecture/Settings còn placeholder |
| Packaging | Internal research và public ToyGraph-only demo; public đã build/test riêng và quét private markers | Public package không chứa bộ dữ liệu/lab artifacts đầy đủ |

R1 giữ nguyên reward goal +100, ordinary step -1, dead end -10, invalid action -5.
MemberOf không tiêu tốn một action và không tự thêm group vào direct-control set.
DCSync/replication không được gọi là Domain Admin membership.

`RISK_UTILITY_V1` là profile riêng, gamma=1. Nó định giá expected undetected goal
value, effort và cumulative detection dưới giả định độc lập/cố định theo action.
Profile `placeholder_unreviewed` bị chặn. Profile synthetic không dùng cho A1.
Mapping MITRE là taxonomy; không phải nguồn cung cấp xác suất phát hiện.

## 4. Bằng chứng thực nghiệm đang có

**KAP R1:** BFS và learned path dài 2; policy chưa train cũng đạt goal. Source đã
đăng ký chỉ có một action hợp lệ ban đầu, chưa có branching để chứng minh RL học
lựa chọn. Đây là bằng chứng pipeline integration, không phải RL advantage.

**Synthetic stealth:** seeds 42–51, 2.000 episodes/seed, horizon 3, checkpoint mỗi
100 episodes. Các xác suất sau chỉ là giả định đã công bố của fixture:

| Phương pháp | Kết quả |
|---|---|
| BFS | Đường 2 bước; modeled detection 64%; path value 21,2 |
| Weighted Dijkstra | Đường 3 bước |
| Trained Q-learning | 10/10 success; đường 3; modeled detection 2,9701%; value 93,43588 |
| Exact utility reference | Xác nhận nghiệm của cả 10 trained policies trong sai số 1e-6 |
| Empty-Q | 0/10 success |
| Random | 6/10 success |

Dijkstra cũng tìm được đường tốt: chưa có bằng chứng RL vượt Dijkstra. Exact
reference có objective phi tuyến giống RL; Dijkstra dùng additive log cost.

Sensitivity ba seed/1.000 episodes: ở mức risk trung gian, seed 42 vẫn chọn đường
ngắn, gap khoảng 40,408985. Kết quả này được giữ lại. Policy stability và success
rate không đồng nghĩa optimality hay convergence.

Remediation synthetic: gỡ đường ngắn có thể không giảm metric vì đường dài còn
nguyên; gỡ một action của đường dài giảm maximum modeled undetected goal value
khoảng 62,898% trong scope fixture. Không gọi đây là cải thiện bảo mật thực đo
62,898% của AD Lab hay toàn tổ chức.

Lần kiểm chứng gần nhất: **203 Python tests pass, 43 frontend tests pass**;
typecheck/lint/build pass; bốn golden tests không đổi. Chrome đã kiểm tra job risk
thật seed 43/100 episodes/gamma=1, tải CSV và Full graph KAP 316 nodes, không có
runtime exception.

## 5. Mở giao diện ngay trên máy hiện tại

Mở PowerShell tại repository. Nếu dependencies đã có, dùng:

```powershell
Set-Location -LiteralPath 'C:\Users\NguyenNhan\Desktop\A1'
python scripts/export_ui_results.py
Set-Location frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Giữ terminal chạy và mở **http://127.0.0.1:5173**. Nếu 5173 đang có Vite của dự án,
dùng server đó hoặc Ctrl+C trong terminal cũ trước khi chạy lại. `--strictPort`
giúp tránh tự chuyển sang cổng khác mà không nhận ra.

Xem saved reports không cần API. Để xem minh chứng RL: chọn dataset **Synthetic ·
Stealth Tradeoff**, vào **Benchmark**, đổi **Report profile** sang **Stealth-aware
modeled utility**. Bảng seed, curve checkpoint, risk matrix và remediation đều lấy
từ artifacts đã xuất. Sau một lần CLI/export mới, F5 để đọc export mới.

Nếu cài trên máy mới hoặc dependencies chưa có, cài trước:

```powershell
Set-Location -LiteralPath 'C:\Users\NguyenNhan\Desktop\A1'
python -m pip install -r requirements.txt
Set-Location frontend
npm.cmd ci
```

Dependencies Python đã được kiểm chứng trong môi trường Python 3.14. Public build
trong lượt trước dùng lại dependency installation có sẵn; không có bằng chứng về
một lượt cài `npm ci` mới qua mạng trong lần kiểm chứng đó.

## 6. Chạy training/phân tích mới từ giao diện

Giữ frontend ở terminal thứ nhất. Mở terminal PowerShell thứ hai:

```powershell
Set-Location -LiteralPath 'C:\Users\NguyenNhan\Desktop\A1'
python -m uvicorn rladpath.api.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Health: http://127.0.0.1:8000/api/health. API docs: http://127.0.0.1:8000/docs.
Vite đã proxy `/api` tới localhost:8000.

Trên trang Benchmark/RL Training:

1. Dataset: **Synthetic · Stealth Tradeoff**.
2. Report profile: **Stealth-aware modeled utility**.
3. Nhấn **Connect local API**.
4. Scenario: `SYNTHETIC-STEALTH-CHOICE`.
5. Risk parameters: `synthetic-stealth-v1`.
6. Seed: `42`; Episodes: `2000`; Horizon: `3`.
7. Nhấn **Run bounded analysis**, đợi `completed`, xem kết quả và tải CSV/HTML.

Một UI job chạy một seed. Protocol 10 seed dùng CLI matrix ở mục tiếp theo. Job
completed nghĩa là computation đã hoàn tất; vẫn phải xem success/failure của policy.
KAP chưa có reviewed risk parameters nên không chạy profile risk cho KAP; vẫn
chạy được R1. Không copy profile synthetic sang lab để bỏ qua chặn này.

## 7. Các màn hình đang có và cách đọc

| Màn hình | Nội dung/cách dùng |
|---|---|
| Overview | Counts, trạng thái dataset, limitations và metrics đã có |
| Data Sources | Nguồn dữ liệu, provenance, trạng thái validation/collection |
| Attack Graph | Radar/fCoSE, lọc node/relationship, inspector, overlay selected path |
| Attack Path Analysis | Đọc precomputed path theo dataset/source/target/algorithm |
| RL Training | Cấu hình job local và xem training/evaluation evidence |
| Benchmark | So sánh các phương pháp, seed table, reference gap, risk/return diagnostics |
| Security Choke Points | Coverage trên các unique validated sampled paths |
| Remediation Analysis | Thay đổi mô phỏng, alternative paths, old policy và modeled posture |
| Experiment Reports | Evidence đầy đủ và download từ job local |
| System Architecture / Settings | Placeholder; tài liệu kiến trúc nằm trong docs |

Năm trang research hiện dùng chung component evidence, khác tiêu đề; chưa phải
năm workflow độc lập. Mục có dấu mở rộng cần bấm để xem JSON/evidence chi tiết.

Để xem toàn graph KAP: chọn KAP → Attack Graph → **View: Full graph** → bỏ chọn
**Ẩn Container LDAP** → **Fit**. Kỳ vọng 316 nodes khi không có filter khác.
Selected path hoặc high-value view hiển thị ít node hơn là hành vi có chủ đích.

Graph/Path Analysis đang dùng saved path R1 từ lệnh `all`. Risk report có trajectory
riêng trong research artifacts; chọn risk profile chưa tự thay overlay của Attack
Graph. Vì vậy demo đường risk ba bước ở research report, không suy từ overlay R1
hai bước. Mode trên research page ghi rõ saved artifacts hay local API job.

## 8. Chạy CLI tái lập kết quả

Tất cả lệnh dưới chạy từ `C:\Users\NguyenNhan\Desktop\A1`.

Kiểm tra KAP source và pipeline R1:

```powershell
python scripts/import_kap_dataset.py --verify-only
python run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42 --episodes 500
```

Chạy bộ thực nghiệm risk chính 10 seed theo YAML đã định nghĩa:

```powershell
python scripts/run_research_matrix.py --config configs/research_ready.synthetic.yaml
```

Chạy trực tiếp để export tự tìm thấy run theo output_dir của dataset:

```powershell
python run_pipeline.py analyze --dataset-config configs/datasets/synthetic_stealth.yaml --scenario-file configs/scenarios/synthetic_stealth.yaml --reward-profile RISK_UTILITY_V1 --risk-config configs/risk/synthetic_stealth.yaml --gamma 1 --episodes 2000 --max-steps 3 --seeds 42 43 44 45 46 47 48 49 50 51
python scripts/export_ui_results.py
```

Matrix runner lưu kết quả trong `outputs/research_matrix/`, không tự chọn matrix
run đưa lên saved UI export. Lệnh `analyze` trực tiếp ở trên lưu theo dataset config
và được exporter chọn nếu scenario/version/checksum khớp.

Chạy sensitivity và negative controls:

```powershell
python scripts/verify_stealth_tradeoff.py --seeds 42 43 44 --episodes 1000
```

Chạy bộ kiểm chứng lựa chọn R1 riêng:

```powershell
python scripts/verify_policy_choice.py --seeds 42 43 44 45 46 47 48 49 50 51 --episodes 1000
```

Preflight KAP và tạo risk template chưa có số liệu:

```powershell
python scripts/preflight_dataset.py --dataset-config configs/datasets/a1_kap.yaml --scenario-files configs/scenarios/kap_combined_win02.yaml --emit-risk-template
```

Preflight fixture đủ điều kiện cho thực nghiệm có scope:

```powershell
python scripts/preflight_dataset.py --dataset-config configs/datasets/synthetic_stealth.yaml --scenario-files configs/scenarios/synthetic_stealth.yaml --risk-config configs/risk/synthetic_stealth.yaml --max-steps 3 --require-research-ready
```

Mỗi run tạo thư mục mới. CLI in dòng `Artifacts:` để tìm đúng output. Trạng thái
inconclusive khác unreachable; null metric là thiếu cơ sở tính, không phải số 0.

## 9. Các artifacts cần đọc

| File | Ý nghĩa |
|---|---|
| `run_metadata.json` | Dataset/scenario/seed/config/version/hash/trạng thái |
| `graph_summary.json`, `action_catalog.json` | Counts và executable actions |
| `learned_path.json`, `bfs_result.json` | Kết quả R1 của run `all` |
| `analysis_report.json` | Báo cáo phân tích, mọi seed, metrics, reference, scope |
| `benchmark.csv` | Các phương pháp, success/failure, path length/value/risk |
| `risk_matrix.csv` | Tham số và nguồn gốc theo action |
| `risk_training_history.csv` | Training history theo seed/episode của risk run |
| `evaluation_checkpoints.csv` | Evaluation riêng theo checkpoint |
| `remediation.csv` | Candidate, trạng thái sau gỡ và modeled reduction |
| `risk_q_table_seed_*.json` | Q-table risk và context từng seed |
| `research_report.html` | Báo cáo offline mở bằng trình duyệt |

Vị trí outputs: KAP ở `outputs/A1/KAP_DEMO_01/`, synthetic ở
`outputs/synthetic_stealth/`, jobs ở `outputs/api_jobs/`, matrix ở
`outputs/research_matrix/`, sensitivity ở `outputs/stealth_sensitivity/`, preflight
ở `outputs/preflight/`, Neo4j bridge ở `outputs/neo4j_bridge/`.

## 10. Kiểm tra code

```powershell
Set-Location -LiteralPath 'C:\Users\NguyenNhan\Desktop\A1'
python -m pytest -q
Set-Location frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

Nếu thư mục pytest temp mặc định trên Windows bị khóa, dùng một path mới:

```powershell
Set-Location -LiteralPath 'C:\Users\NguyenNhan\Desktop\A1'
$rladTestTemp = Join-Path $env:TEMP ('rladpath-' + [guid]::NewGuid().ToString('N'))
python -m pytest -q --basetemp $rladTestTemp
```

Không cần xóa outputs/cache cũ để chạy kiểm tra. Lượt kiểm chứng đã ghi log đầy đủ
argv/temp path; một lần test pass không chứng minh toàn bộ giả thuyết nghiên cứu.

## 11. Những phần còn thiếu và hướng làm 3,5 tuần

| Thời gian mục tiêu | Việc cần làm | Gate |
|---|---|---|
| Tuần 1 | Hoàn tất AD Lab, final collection, review input/scenario/risk, GPO evidence, Neo4j thật | Hash/schema đúng; scope/goal/action có evidence; có lựa chọn reachable |
| Tuần 2 | Multi-seed trên dataset cuối, sensitivity, đối chiếu objective/reference, điều chỉnh budget | Giữ mọi seed; giải thích gap/failures; không chỉ báo success |
| Tuần 3 | Choke/remediation theo nhiều cặp; đối chiếu lab sau khắc phục nếu kịp; ADSynth khi lab đã ổn định | Scope/denominator rõ; alternate paths được kiểm tra; ngân sách scale rõ |
| Nửa tuần cuối | Freeze source/config/dataset, regression, báo cáo/biểu đồ/slides, luyện demo | Chạy lại từ lệnh ghi trong báo cáo và giải thích được giới hạn |

Việc quan trọng nhất cần nhóm bổ sung là **dataset lab cuối và nguồn tham số**.
GPO Abuse còn cần model phù hợp với bằng chứng về quyền ghi GPO, application scope,
security filtering/inheritance; hiện chưa triển khai executable transition. Neo4j
còn cần kiểm chứng import/read trên DB thật. Không có dữ liệu ADSynth lớn hoặc kết
quả enterprise/scalability để báo cáo ở thời điểm này.

Khi có dataset mới: tạo snapshot mới, điền templates tại `configs/templates/`,
đăng ký config/scenario, chạy preflight, review risk profile rồi chạy matrix.
`ui_export: true` cho config mới cho phép UI export nhận dataset mà không sửa Python.
Profile và Q-table phải khớp context. Không biến tham số synthetic thành số đo lab.

Chưa có retraining sau remediation, correlated detection, DQN hoặc deployment đa
người dùng. Đây là các giới hạn/extension, không nên đưa lên trước integration và
bằng chứng nghiên cứu chính trong quỹ 3,5 tuần.

## 12. Tài liệu và bản đóng gói

- Chi tiết objective/giả định: `docs/EXPERIMENT_READY_REPORT.md`.
- Kiến trúc nền: `docs/RESEARCH_ARCHITECTURE.md`.
- Collection checklist: `docs/NEXT_COLLECTION_CHECKLIST.md`.
- Kiểm chứng: `outputs/experiment_ready/20261015T121201Z_1417681d/verification.json`.
- Internal source ZIP: `outputs/releases/RL-ADPath_experiment_ready_internal_20261015_1417681d.zip`.
- Public ToyGraph-only ZIP: `outputs/releases/RL-ADPath_experiment_ready_public_20261015_1417681d.zip`.

Các ZIP trên được tạo trước tài liệu bàn giao này; chúng không chứa file hướng dẫn
mới này. Public package không có lab dataset/backend/đầy đủ thực nghiệm risk.
Chưa publish package hoặc ứng dụng.

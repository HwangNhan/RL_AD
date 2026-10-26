# Tích hợp KAP vào A1 — 2026-10-09

**Đã hoàn tất tích hợp và kiểm chứng. KAP vẫn là A1 experimental, chưa phải A2/A3.**
Pipeline chạy bằng dữ liệu và kết quả huấn luyện thực tế; không sửa reward,
transition, graph builder hoặc action model để thay đổi kết quả KAP.

## Nguồn và bản sao chuẩn hóa

Nguồn duy nhất tìm thấy:

```text
datasets/A1/source/kap_original/KAP-demo-01-Collect-20261008-060320-036f9292/
```

Không có bản trùng trong workspace này. Script tìm cả folder/ZIP có prefix
`KAP-demo-01-Collect-`, ưu tiên `kap_original`, so sánh nội dung SHA-256 giữa các
bản nguồn. Bản giống nhau được ghi `duplicate_source_copy`, giữ nguyên trên đĩa;
bản khác nhau khiến tích hợp dừng. Tests kiểm tra cả folder trùng, ZIP bọc cùng
nội dung và nguồn xung đột. Không xóa/di chuyển bất kỳ nguồn nào.

ZIP lồng trong collection có đúng chín SharpHound JSON. Script đọc ZIP an toàn,
ghi byte vào vùng tạm rồi copy nhị phân sang bản chuẩn hóa; không serialize lại
JSON, không sửa ZIP gốc. Manifest YAML là metadata mới; loader đã hỗ trợ YAML nên
không cần tạo `json/manifest.json`, và không tạo manifest trong source KAP.

```text
datasets/A1/combined_demo/KAP_DEMO_01/
├── json/
│   ├── KAP-demo-01_20261008060324_computers.json
│   ├── KAP-demo-01_20261008060324_containers.json
│   ├── KAP-demo-01_20261008060324_domains.json
│   ├── KAP-demo-01_20261008060324_gpos.json
│   ├── KAP-demo-01_20261008060324_groups.json
│   ├── KAP-demo-01_20261008060324_ous.json
│   ├── KAP-demo-01_20261008060324_sites.json
│   ├── KAP-demo-01_20261008060324_siteservers.json
│   └── KAP-demo-01_20261008060324_users.json
├── metadata/
│   ├── Collection.json
│   ├── Run.json
│   ├── Connectivity.csv
│   ├── KAP-demo-01_20261008060324_compstatus.csv
│   ├── collector-console.txt
│   ├── collector-help.txt
│   └── Transcript.txt
├── evidence/
│   └── ZWM2OGU3YmUtNTdlMi00ZDg1LTgyMzktMjVlYTJjZWQ5OTg4.bin
└── manifest.yaml
```

Tổng cộng 18 tệp mới tại thư mục chuẩn hóa. Mọi JSON/metadata/evidence copy khớp
SHA-256 với byte gốc, kể cả console UTF-16. Chạy lại importer giữ nguyên nội dung
và mtime của bản đã tồn tại. File xung đột hoặc file lạ tại destination khiến
script dừng trước khi ghi. `--verify-only` không ghi normalized data hay audit.

## Kiểm chứng bất biến

Hai inventory bắt buộc, gồm relative path, kích thước và SHA-256 từng tệp:

- `outputs/A1/source_audit/kap_source_inventory_before.json`
- `outputs/A1/source_audit/kap_source_inventory_after.json`

**Nội dung hai inventory giống nhau 100%; chín tệp nguồn không đổi.** SHA-256
của chính mỗi file inventory, trước và sau:

```text
19f96eb903bbeb342adeca33878d55757c212623e9f7a18f1494169fe7d99609
```

SHA-256 của biểu diễn JSON canonical/sorted của inventory, trước và sau:

```text
ad51736a4b5a9727a8afe880393bc5651404d7478579060844098de37d201b9c
```

Chi tiết hash chín tệp nằm trong [KAP_SOURCE_CHECKSUMS.json](KAP_SOURCE_CHECKSUMS.json).
Các hash trước tích hợp của toàn bộ dữ liệu có sẵn nằm trong
[KAP_INTEGRATION_INPUT_CHECKSUMS.json](KAP_INTEGRATION_INPUT_CHECKSUMS.json).
Đã đối chiếu 158 tệp có sẵn: **156 tệp giữ nguyên**, chỉ hai tệp
`datasets/A1/registry.yaml` và `datasets/A1/README.md` thay đổi như được yêu cầu
ở mục registry/tài liệu. Đây là ngoại lệ metadata được chỉ định rõ, không phải
thay đổi nội dung collection. Kết quả chi tiết:
`outputs/A1/source_audit/kap_integrity_result.json` và
`workspace_source_after.json`.

B0/V1/V2/V3, source/lab_original, ToyGraph, ADSynth_Large, raw/ và root json/
giữ nguyên mọi byte có sẵn. Các fixture A2/A3 giữ nguyên; workspace không có
dataset release thật `datasets/A2/` hay `datasets/A3/` và không tự tạo chúng.
Không có artifact training trong datasets/. Các output cũ được giữ nguyên.
`datasets/A1/json/` được ghi rõ `legacy_unclassified`, không đổi/di chuyển và
không dùng làm input KAP. Các config chỉ đọc thư mục JSON snapshot cụ thể.

## Metadata collection thực tế

| Trường | Giá trị đọc từ nguồn |
|---|---|
| ConfigurationId | KAP-demo-01 |
| Scenario / ComponentScenarios | KAP / K1, A1, P1 |
| Collector / host | AD\dung.user / RLAD-WIN03 |
| SharpHound version | 2.17.0 |
| CollectionMethods | Default |
| UTC started | 2026-10-08T13:03:23.0761872Z |
| UTC completed | 2026-10-08T13:03:35.4519949Z |
| CollectorExitCode | 0 |
| Run.Completed | true |
| DataCompleteness nguồn | Not yet reviewed |
| Completeness chuẩn hóa | not_reviewed |

Resolved methods được đọc từ console: Group, LocalAdmin, Session, Trusts, ACL,
Container, RDP, ObjectProps, DCOM, SPNTargets, PSRemote, CertServices, LdapServices,
WebClientService, SmbInfo, Site. Collection/account/host/version/time không được
hard-code vào runtime. Các mã component nguồn được giữ riêng; tên modeled
component là ASREP_ROAST, KERBEROAST, EXCESSIVE_LOCAL_ADMIN.

DC, WIN01, WIN02 và WIN03 có ComputerAvailability Success theo compstatus.
PC01 có PortNotOpen; Ubuntu có NonWindowsOS. Sessions trên DC/WIN01/WIN02 có
ErrorAccessDenied; WIN03 session được collected. Lỗi và nguyên bản CSV/JSON được
giữ trong metadata, manifest và UI. Completed/exit code 0 không đồng nghĩa
collection đầy đủ; completeness chưa được review.

## Số liệu graph/action và findings

Số liệu tính lại từ loader, không lấy số tham chiếu làm runtime output:

| Loại raw object | Số lượng |
|---|---:|
| computers | 6 |
| containers | 206 |
| domains | 1 |
| gpos | 9 |
| groups | 91 |
| ous | 10 |
| sites | 1 |
| siteservers | 1 |
| users | 19 |
| Tổng | **344** |

**Graph: 316 nodes, 919 edges. Action catalog: 676 candidates.** Số liệu khớp
tham chiếu. Sites/siteservers được validate nhưng chưa modeled trong A1; graph
reconcile các BUILTIN placeholder được cho phép và thêm hai virtual attacker.
Duplicate ObjectIdentifier ngoài ngoại lệ BUILTIN bị từ chối bởi validator.

LAB.ASREP01 enabled và dontreqpreauth=true; LAB.SVC01 enabled với SPN
`MSSQLSvc/rlad-win02.ad.rladpath.com:14330`. LAB.PTH01 enabled và là thành viên
cả GG_RLAD_WIN01_ADMINS, GG_RLAD_WIN02_ADMINS. LAB.SVC01 là thành viên nhóm WIN02.
Các action được suy ra từ thuộc tính/quan hệ thực tế, không từ tên scenario.

| Action | Source → target | Capability / ID |
|---|---|---|
| ASREP_ROAST | EXTERNAL_ATTACKER → LAB.ASREP01 | dontreqpreauth / 0419859539da32bce59a6d6f6f44fc81e02cfae3 |
| KERBEROAST | AUTHENTICATED_ATTACKER → LAB.SVC01 | hasspn / 0ec0b9fe9f4198eba9fb68b8dd1bad12355c8693 |
| ADMIN_ACCESS | GG_RLAD_WIN02_ADMINS → WIN02 | AdminTo / b0428a9f849b571ebabb8a562269cb7a9aa296c2 |

Catalog chứa 13 ADMIN_ACCESS relations:

| Principal | Computer |
|---|---|
| DOMAIN ADMINS | WIN01 |
| GG_RLAD_WIN01_ADMINS | WIN01 |
| DOMAIN ADMINS | DC |
| GG_LAB_COLLECTORINVENTORYADMINS | WIN01 |
| GG_LAB_WORKSTATIONADMINS | WIN02 |
| ENTERPRISE ADMINS | DC |
| ADMINISTRATOR | DC |
| DOMAIN ADMINS | WIN02 |
| GG_RLAD_WIN02_ADMINS | WIN02 |
| GG_LAB_COLLECTORINVENTORYADMINS | WIN02 |
| GG_LAB_WORKSTATIONADMINS | WIN01 |
| GG_LAB_COLLECTORINVENTORYADMINS | WIN03 |
| DOMAIN ADMINS | WIN03 |

Tên máy đầy đủ là RLAD-WIN0n.AD.RLADPATH.COM và RLAD-DC-FSIU.AD.RLADPATH.COM.
Danh sách đầy đủ 15 ASREP/Kerberoast/Admin findings, gồm source/target SID, action
ID và capability, tại `outputs/A1/source_audit/kap_findings.json` và action_catalog
của mỗi run. Có principal Domain Admin trong catalog không có nghĩa attacker đã
đạt quyền đó; scenario và kết quả này chỉ chứng minh modeled control tới WIN02.

## Source-target, BFS và Q-learning

Scenario `KAP-COMBINED-WIN02`, goal mode `OBJECT_CONTROL`:

```text
Source: AUTHENTICATED_ATTACKER_SID
LAB.SVC01: S-1-5-21-1466586123-1960960237-480500863-1132
Effective group: S-1-5-21-1466586123-1960960237-480500863-1129
Target WIN02: S-1-5-21-1466586123-1960960237-480500863-1104
```

```mermaid
flowchart LR
  A[AUTHENTICATED_ATTACKER] -->|KERBEROAST: modeled credential recovery| S[LAB.SVC01]
  S -. MemberOf: effective privilege propagation .-> G[GG_RLAD_WIN02_ADMINS]
  G -->|ADMIN_ACCESS: modeled object control| W[RLAD-WIN02]
```

BFS reachable=true, length=2. Expected actions khai báo đúng source/target SID,
type và capability từ catalog; returned path được replay/validate. MemberOf
không tính thành action hay bước chi phí. ASREP được kiểm tra riêng, không ép
vào đường WIN02. Target không đổi thành Domain Admin.

Đã chạy trainer thực với R1 hiện có, 500 episodes mỗi seed:

| Seed | Greedy success | Path length | Reward | Expected actions seen | Length bằng BFS | Training episode success |
|---|---|---:|---:|---|---|---:|
| 42 | true | 2 | 99 | true | true | 100% |
| 43 | true | 2 | 99 | true | true | 100% |
| 44 | true | 2 | 99 | true | true | 100% |
| 45 | true | 2 | 99 | true | true | 100% |
| 46 | true | 2 | 99 | true | true | 100% |

Greedy success rate 5/5=100%; mean successful path length=2, sample SD=0;
mean evaluated reward=99, sample SD=0. Mean training reward=99 cho từng seed.
Convergence episode **không được đo**, không suy ra từ tỷ lệ success.
Chuỗi này đơn giản và cùng graph/scenario, nên các seed không phải held-out
datasets hoặc benchmark về generalization/scalability. Không kết luận
Q-learning tốt hơn BFS/Dijkstra.

Artifact từng seed và stdout/stderr/command được ghi tại:

```text
outputs/A1/multiseed/20261009T043036Z_de5d48b5/results.json
outputs/A1/KAP_DEMO_01/A1_KAP_DEMO_01/KAP-COMBINED-WIN02/seed_<seed>/<unique_run>/
```

## Semantic diff và giới hạn so sánh

So với old B0: 11 edges thêm, 0 edges mất; 10 actions thêm, 0 actions mất;
9 property changes và 11 volatile property changes. Action thêm gồm
8 ADMIN_ACCESS, 1 ASREP_ROAST, 1 KERBEROAST. Edge thêm gồm ba MemberOf và tám
AdminTo. Chúng được giữ đầy đủ trong semantic_diff, **comparison_validity: limited**.

B0 không thu được WIN01/WIN02 khi offline, KAP thu được khi online. Tám AdminTo
delta tới hai máy này bị loại khỏi phần so sánh machine-scoped có availability
tương đương; vẫn được giữ như observed deltas. Máy giao nhau là DC và WIN03,
collector account giống nhau; phần comparable AdminTo delta không có thêm/mất.
Không dùng tổng +11 edges để quy mọi thay đổi cho misconfiguration.
Không thiết lập matched baseline hoặc combined-union validation cho A3.

## Lệnh và kiểm thử

Đã chạy thành công theo thứ tự (stdout/stderr/exit code đầy đủ tại
`outputs/A1/source_audit/kap_pipeline_checks.json`):

```text
python scripts/import_kap_dataset.py --source datasets/A1/source/kap_original/KAP-demo-01-Collect-20261008-060320-036f9292
python scripts/import_kap_dataset.py --source datasets/A1/source/kap_original/KAP-demo-01-Collect-20261008-060320-036f9292 --verify-only
python run_pipeline.py validate --dataset-config configs/datasets/a1_kap.yaml
python run_pipeline.py build --dataset-config configs/datasets/a1_kap.yaml
python run_pipeline.py check-scenarios --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml
python run_pipeline.py baseline --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml
python run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42
python scripts/run_multiseed.py --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seeds 42 43 44 45 46
python scripts/export_ui_results.py
python scripts/generate_quality_report.py
```

| Kiểm tra | Kết quả |
|---|---|
| `python -m pytest -q` | **128 passed, 0 failed**, 15.09s |
| Frontend `npm.cmd ci` | Pass clean install |
| `npm.cmd run typecheck` | Pass strict project build check |
| `npm.cmd run lint` | Pass |
| `npm.cmd run test` | **31 passed, 0 failed**, bốn test files |
| `npm.cmd run build` | Pass production build |
| Chrome headless KAP smoke | Pass, sáu datasets, không có runtime exception |
| Checksum nguồn KAP | Pass 100% |
| Binary normalized copies | Pass từng tệp |
| Internal/public ZIP audit | Pass; chi tiết ở kap_release_audit.json |

Các log kiểm thử: `kap_python_checks.json`, `kap_frontend_checks.json`,
`browser_smoke.json`, `browser_data_sources.png` dưới outputs/A1/source_audit/.
Windows dùng npm.cmd vì npm.ps1 bị ExecutionPolicy chặn; không sửa global policy.
Ambient NODE_TLS_REJECT_UNAUTHORIZED=0 vẫn được npm cảnh báo, không do thay đổi
KAP. Không đổi package versions/lockfile trong đợt này.

Tests mới kiểm tra immutability, idempotence, verify-only, chín types, metadata,
binary copy, duplicate conflicts, unsafe ZIP, loader/counts, ba capability types,
membership/BFS/real training, limited diff, nguồn/stage khác, không output vào
datasets, exact scenario export và training metrics/experimental UI. Toàn bộ
tests B0/V1/V2/V3 cũ tiếp tục pass. Không disable tests/rules/type checking.

## UI và packaging

UI có sáu records, mỗi dataset một lần: B0, V1, V2, V3, ToyGraph và
**KAP · Combined Demo**. KAP có dataset ID, stage A1, role, explicit
eligible_for_a3=false, limited comparison, counts, actual source/target,
BFS/learned actions và saved training metrics. Data Sources details giữ collector,
host availability, completeness, version và warnings. Badge **A1 Experimental – Not A3**
hiển thị trên overview/path/graph quality notice và card KAP.

Exporter yêu cầu đúng completed/schema-2/all run của scenario KAP-COMBINED-WIN02,
không lấy run mới hơn từ scenario khác. Hiện export chọn seed 46 vì đó là run
completed gần nhất; bảng nhiều seed vẫn giữ toàn bộ artifacts. Không có fallback
path hay target giả. Training episode success tách khỏi greedy/BFS success.
Chrome smoke kiểm tra chọn KAP, virtual source, hai action, path graph overlay
(bốn node gồm effective group), zoom/fit/reset, filter và mở provenance detail.

Gói release mới:

```text
outputs/releases/RL-ADPath_A1_KAP_internal_20261009.zip
outputs/releases/RL-ADPath_A1_KAP_public_20261009.zip
```

Internal-research giữ nguồn lab/KAP, normalized copies, manifest, code/docs và
private export. Public-demo dùng allowlist hiện có, chỉ chứa synthetic ToyGraph
với IDs remapped; không KAP records, AD lab/raw JSON, config/provenance lab hoặc
private integration fixture. Public có 30 tests synthetic, internal có 31 frontend
tests gồm integration actual export. Cả hai ZIP loại node_modules, dist,
.pytest_cache, .pytest_tmp, __pycache__, pyc, tsbuildinfo, outputs và release ZIP cũ.
ZIP SharpHound nguồn được giữ ở internal như input bất biến. Không xóa cache
hoặc các release cũ trên máy. Packaging rules hiện có đủ đáp ứng, không cần
nới allowlist. Hash/entry count và audit đầy đủ ở
`outputs/A1/source_audit/kap_release_audit.json`.

## Files tạo mới/chỉnh sửa

| File | Thay đổi |
|---|---|
| scripts/import_kap_dataset.py | Mới: discovery, duplicate check, immutable inventory, safe ZIP/binary copies, manifest và read-only verify |
| scripts/run_multiseed.py | Mới: gọi CLI riêng mỗi seed, lưu log/artifacts và summary thực, không đoán convergence |
| configs/datasets/a1_kap.yaml | Mới: input/output cụ thể, old B0 limited reference, scenario filter và configured WIN02 high-value target |
| configs/scenarios/kap_combined_win02.yaml | Mới: exact SID/action/capability, OBJECT_CONTROL, experimental |
| tests/test_kap_dataset.py | Mới: 14 regression/integration tests |
| docs/KAP_SOURCE_CHECKSUMS.json | Mới: copy inventory trước để tests/review dùng được cả trong internal ZIP không outputs |
| docs/KAP_INTEGRATION_INPUT_CHECKSUMS.json | Mới: checksum ledger dữ liệu có sẵn trước tích hợp |
| docs/KAP_INTEGRATION_REPORT.md | Mới: báo cáo này |
| frontend/src/components/TrainingMetrics.tsx | Mới: metric lấy từ history và cảnh báo convergence chưa đo |
| datasets/A1/combined_demo/KAP_DEMO_01/ (18 files như cây trên) | Mới: 17 binary copies và một manifest YAML mới, không có training output |
| datasets/A1/registry.yaml | Thêm snapshot KAP; giữ vai trò snapshot cũ, phân loại legacy json |
| datasets/A1/README.md | Mô tả combined A1, counts, commands, giới hạn và B0_KAP_MATCHED |
| src/rladpath/scenarios.py | Chấp nhận status experimental; không đổi goal/action/reward semantics |
| scripts/export_ui_results.py | Thêm KAP, chỉ chọn scenario đúng, explicit A3 eligibility |
| scripts/generate_quality_report.py | Đọc registry manifest path cho nested combined snapshot, giữ stage/eligibility |
| tests/test_ui_export.py | Tạo KAP run trong fixture; test loại newer unrelated scenario |
| frontend/src/types/raw.ts | Typed collection completion/resolved methods, availability errors và eligibility |
| frontend/src/types/index.ts | Dataset training metrics và eligibility |
| frontend/src/adapters/validate-export.ts | Validate eligibility và finite/complete episode metrics |
| frontend/src/adapters/a1-results-adapter.ts | Derive training statistics thực, preserve eligibility |
| frontend/src/components/QualityNotice.tsx | Explicit experimental/not-A3 badge |
| frontend/src/pages/DataSourcesPage.tsx | Dataset ID/role/eligibility/version, provenance, metrics và warnings |
| frontend/src/pages/OverviewPage.tsx | Hiển thị saved training metrics |
| frontend/src/pages/PathAnalysisPage.tsx | Hiển thị saved training metrics cùng path/BFS |
| frontend/src/test/contract.test.ts | Ba tests metric validity/eligibility |
| frontend/src/test/interactions.test.tsx | Test experimental badge/limitations/metrics |
| frontend/integration/export-fixture.test.ts | Sáu real exported datasets và exact combined path |
| frontend/public/data/a1_results.json | Generated private export từ sáu completed pipeline results |
| frontend/README.md | Mô tả KAP hiển thị và public scope |
| frontend/DATA_MAPPING.md | Trường mới, metric semantics và exact scenario selection |
| README.md | KAP status/counts/commands/report link hiện tại |
| docs/ROADMAP_TO_A3.md | Thay trạng thái Missing bằng integrated A1 và matched collection gates |
| docs/STABILIZATION_REPORT.md | Gắn chú thích báo cáo lịch sử trước KAP, giữ evidence cũ |

Scratch browser helper và output logs/artifacts được tạo dưới scratch/ và outputs/,
không đưa vào release. Repository read inventory gồm 139 code/config/test/docs
files tại `kap_repository_read_inventory.json`; không có AGENTS.md áp dụng.

## Claim boundaries và việc còn thiếu

Được phép: modeled ASREP của LAB.ASREP01, modeled Kerberoast của LAB.SVC01,
observed local-admin relations, evaluated modeled WIN02 control path, combined
A1 functional validation. Đây là capability model với giả định credential recovery
thành công; không phải khai thác được thực hiện ngoài hệ thống.

Không được phép: production representativeness, verified exploit/PTH success,
unrestricted global old-B0 comparison, confirmed Domain Admin compromise,
A3 completeness hoặc Q-learning superiority. Tất cả claim lists và limitations
được giữ trong manifest và UI.

Chưa có **B0_KAP_MATCHED**. Cần collection thật khi cả ba misconfigurations bị tắt,
cùng AD\dung.user, RLAD-WIN03, SharpHound version, Default/resolved methods,
DC/WIN01/WIN02/WIN03 availability và collection time gần KAP; sau đó review
completeness/collection errors. Không tự tạo baseline từ dữ liệu hiện tại.
Để lên A3 còn cần matched isolated variants, combined-union/path/reproducibility
gates trong ROADMAP_TO_A3.md. API và benchmark mở rộng vẫn ở roadmap.

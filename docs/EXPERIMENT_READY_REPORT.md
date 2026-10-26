> Historical document: stored ToyGraph/synthetic fixture paths below were removed on 2026-10-19. Tests now generate temporary inputs. See [cleanup evidence](FIXTURE_CLEANUP_20261019.md).

# Khung thực nghiệm RL-ADPath — 15/10/2026

## Phạm vi thực tế

Theo xác nhận của nhóm, toàn bộ AD Lab extracts hiện có là dữ liệu thu tạm khi lab
chưa cấu hình xong. Chúng phục vụ integration, không phải dataset thực nghiệm cuối.
Lượt này xây dựng và kiểm chứng phần mềm trước khi nhận snapshot AD Lab hoàn chỉnh;
ADSynth chỉ thực hiện sau khi pipeline trên AD Lab ổn định. Không thay đổi AD hoặc
chạy kỹ thuật tấn công. Không cài dependency mới, không deploy/publish.

## Những phần đã triển khai

| Phần | Trạng thái và bằng chứng |
|---|---|
| Reward theo exploitability/detection | `RISK_UTILITY_V1`, cấu hình nguồn tham số, scope dataset và review; R1 mặc định giữ nguyên |
| State đủ cho rủi ro tích lũy | `RiskState(controlled, executed)` bất biến; hai kỹ thuật đạt cùng control set vẫn có Q-key khác nhau |
| Baselines | BFS, Dijkstra cost log không âm, random, empty-Q, trained; thêm exact bounded reference khớp objective RL |
| Learning diagnostics | History, checkpoint evaluation không sửa learner/env, final-window policy stability và khoảng cách tới reference |
| Posture | Giảm maximum modeled undetected successful goal value của một cặp source/target; không gán thành posture toàn tổ chức |
| Risk matrix/report | CSV, HTML offline, JSON đầy đủ và chart trên React; source/status của tham số được giữ lại |
| Điều chỉnh thực nghiệm | Matrix YAML theo cặp/scenario/profile, nhiều seed, alpha/epsilon/horizon/budget; sensitivity và negative controls riêng |
| Thay dataset | Preflight schema/hash/scenario/branch/risk; template dataset/scenario/risk; export mới opt-in không phải sửa Python |
| Neo4j | CSV/Cypher bridge bảo toàn multigraph, HTTP read-only, tùy chọn pipeline đọc graph từ Neo4j rồi đối chiếu hash |
| API/UI | Job risk có gamma=1, scope/profile validation, chọn R1/risk report riêng, CSV/HTML download whitelist |
| Saved model | Q-table risk riêng từng seed, context gồm hash dataset/catalog/profile, goal/horizon/state schema; loader từ chối context khác |

Các file chính: `src/rladpath/risk.py`, `risk_analysis.py`, `readiness.py`,
`neo4j_bridge.py`, `reporting.py`, `pipeline.py`, `api/service.py`,
`agents/qlearning.py`; `scripts/preflight_dataset.py`, `neo4j_bridge.py`,
`verify_stealth_tradeoff.py`, `run_research_matrix.py`, `export_ui_results.py`;
`configs/risk/`, `configs/templates/`, `configs/research_ready.synthetic.yaml`;
React `RiskEvidence.tsx`, `ResearchPage.tsx`, provider và quality notices.

## Contract reward và giả định

Với mỗi action i, tham số gồm success probability s_i, detection probability d_i
và effort c_i. Các tham số này **không được MITRE cung cấp dưới dạng xác suất**.
Mapping taxonomy đã đối chiếu [Kerberoasting](https://attack.mitre.org/techniques/T1558/003/),
[AS-REP Roasting](https://attack.mitre.org/techniques/T1558/004/) và
[DCSync](https://attack.mitre.org/techniques/T1003/006/). ACL/local admin/key-credential
chưa đủ ngữ cảnh để tự gán một technique cụ thể nên ghi `requires_context_review`.

Trong mô hình hiện tại:

```
S = product(s_i)
U = product(1 - d_i)
P_detection = 1 - U
F(path) = goal_reached * goal_value * S * U
          - effort_weight * sum(c_i)
          - detection_weight * P_detection
reward = F(next) - F(current)
terminal failure: thêm -failure_penalty
gamma = 1
```

Reward là thay đổi potential của objective, không phải bonus shaping trên R1.
Gamma=1 làm tổng reward khớp objective đã định nghĩa (trừ potential ban đầu, cố định
cho một scenario). Mọi profile khác phải version hóa; không dùng lại Q của R1.
State chứa executed action IDs để tính risk chính xác khi cùng control set đạt
được qua kỹ thuật khác nhau; không lượng tử hóa xác suất thành bucket.

Các tích xác suất giả định độc lập, cố định theo action; chưa hỗ trợ detection có
tương quan, SOC thích nghi, hay thứ tự thay đổi xác suất. Probabilities dùng để
**định giá đường hợp lệ**, không lấy mẫu exploit/detection trong transition. Effort
là chi phí của toàn bộ đường được lên kế hoạch, không phải expected cost khi một
cuộc tấn công bị chặn giữa chừng. Legal privileges/goal vẫn dùng production env.

Dijkstra tối ưu `effort_weight*c - log(s) - detection_weight*log(1-d)`, một objective
cộng được. Không đồng nhất nó với F phi tuyến. Exact reference duyệt augmented
state, tính cả terminal failure; vì vậy còn phát hiện cấu hình weight khiến agent
thích thất bại. Chỉ báo optimal khi đã duyệt xong. Hết state/time/frontier budget
trả inconclusive; posture phần trăm và optimality gap khi đó để null. Với s=0 hoặc
d=1, risk model vẫn chạy; log-cost Dijkstra ghi unsupported, không ghi unreachable.

Profile synthetic bị khóa scope `SYNTHETIC_*`, không áp vào A1. Profile lab phải có
reviewer, thời điểm, evidence và parameter_source; `placeholder_unreviewed` bị chặn.
`reviewed_assumptions` và `lab_calibrated` là nhãn nguồn chứng cứ do nhóm chịu trách
nhiệm review, không được phần mềm tự suy ra. Thay weight/cost/probability đều đổi
fingerprint; loader model bắt buộc đối chiếu context. Các run CLI mặc định train mới.

## Kết quả đo trên fixture synthetic

Fixture mới `datasets/fixtures/stealth_tradeoff_v1/` được ghi rõ synthetic: 6 objects,
8 graph nodes (gồm 2 virtual attacker nodes), 6 edges, 6 actions. Hai đường tới T
dài 2 và 3, thêm nhánh phụ S→D. Không chỉnh dữ liệu lab để tạo kết quả đẹp.

Tham số **chỉ phục vụ fixture**: hai action đường ngắn có d=0,4; các action khác
d=0,01; mọi s=1, effort=1; goal value=100, detection weight=20. Tính tay:

| Đường | Length | P_detection mô hình | Path value |
|---|---:|---:|---:|
| Ngắn S→A→T | 2 | 1−0,6² = 0,64 | 100×0,36−2−20×0,64 = 21,2 |
| Dài S→B→C→T | 3 | 1−0,99³ = 0,029701 | 100×0,970299−3−20×0,029701 = 93,43588 |

Protocol chính: seeds 42–51; 2.000 episodes; alpha=0,1; gamma=1; epsilon 1→0,05,
decay=0,995; horizon=3; checkpoint mỗi 100; planner 2.000 states/2s;
training cap 20s/seed; tối đa 25 unique paths, 3 remediation candidates.
Protocol nằm trong `configs/research_ready.synthetic.yaml`.

- Trained: 10/10 thành công, đều chọn đường 3; path value 93,43588; SD=0;
  mọi seed khớp exact utility reference trong sai số 1e-6.
- Empty-Q: 0/10; failures được giữ lại.
- Random: 6/10; successful length mean 2,3333; path value mean ≈20,72267.
- BFS chọn đường 2. Dijkstra log-cost cũng chọn đường 3. **Không có bằng chứng
  RL hơn Dijkstra trên fixture này**; có bằng chứng policy học lựa chọn theo objective.
- Stability là ba checkpoint cuối cùng thành công và cùng chuỗi action. Có lưu
  first matching episode và ever_met riêng; không gọi đó là chứng minh hội tụ.

Sensitivity riêng: seeds 42,43,44, 1.000 episodes, detection multiplier 0/0,5/1/1,5.
Khi risk=0, cả ba chọn đường 2. Ở 0,5, seed 42 vẫn chọn đường 2, optimality gap
≈40,408985; seed 43/44 chọn đường 3. Ở 1 và 1,5, cả ba chọn đường 3. Negative
controls unreachable và horizon=1 đều 0/3 success và giữ termination reason.
**Success rate cao không đồng nghĩa objective tối ưu hoặc policy hội tụ.**

Trong ba remediation candidates đã mô phỏng, gỡ hai action đường ngắn không làm
giảm maximum modeled undetected goal value vì đường dài còn nguyên (0%). Gỡ một
action của đường dài giảm metric từ 97,0299 xuống 36, tương đương ≈62,8980% trong
scope fixture. Không phải số đo bảo mật thật; old policy evaluation có masking,
không retrain, được ghi riêng.

## Bằng chứng, kiểm tra và giới hạn

Log và audit của lượt này: `outputs/experiment_ready/20261015T121201Z_1417681d/`.
`source_before.json`, `source_after.json`, `source_integrity.json` đối chiếu các file
cũ theo size/SHA256; fixture mới được liệt kê riêng. `verification.json` tổng hợp
exit code thật, browser và packaging. Báo cáo chi tiết synthetic chuẩn:

`outputs/synthetic_stealth/SYNTHETIC_STEALTH/SYNTHETIC-STEALTH-CHOICE/seed_42/20261015T124706764816Z_07cea68c/`

Sensitivity: `outputs/stealth_sensitivity/20261015T124028Z_69e2752f/`.
Preflight KAP: `outputs/preflight/20261015T122106Z_47e43a14/`;
synthetic: `outputs/preflight/20261015T122107Z_7fce9afe/`.
Neo4j CSV: `outputs/neo4j_bridge/20261015T122107Z_34a708b2/`.

R1 KAP CLI vẫn đạt 316 nodes/919 edges/642 actions, đường 2; nguồn được giữ nguyên.
Các lab extracts được UI đánh dấu provisional. Preflight KAP trả integration-only
vì thiếu risk evidence và chưa có bài toán chọn nhánh tại source đã đăng ký.

Neo4j CSV round-trip đã kiểm tra trên KAP, giữ parallel edges, keys và properties;
HTTP read contract có tests. **Chưa kiểm chứng import trên database Neo4j thật**:
localhost:7474 không có dịch vụ. Cypher được chuẩn bị theo
[LOAD CSV](https://neo4j.com/docs/cypher-manual/current/clauses/load-csv/) và
[HTTP transactions](https://neo4j.com/docs/http-api/current/transactions/).
Schema RLADObject/RLAD_REL là bridge riêng, không phải schema BloodHound nguyên bản.
Import cần thực hiện trong Neo4j lab, không được tự báo đã xong chỉ từ CSV tests.

**Còn chờ:** final AD Lab snapshot; probability/effort evidence và review; matched
baseline/remediation collection; GPO abuse evidence (writable GPO, application scope,
security filtering/inheritance) và transition phù hợp. Hiện mới nhập GPO objects,
**chưa có executable GPO Abuse model**. Không suy diễn áp GPO là chiếm mọi máy.
ADSynth chưa có dữ liệu và chưa chạy scale benchmark. Tabular augmented state có
thể tăng nhanh, nên giới hạn search và kết luận inconclusive được giữ bắt buộc.

## Chạy lại và điều chỉnh

```powershell
python -m pytest -q
python run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42 --episodes 500
python scripts/run_research_matrix.py --config configs/research_ready.synthetic.yaml
python scripts/verify_stealth_tradeoff.py --seeds 42 43 44 --episodes 1000
python scripts/preflight_dataset.py --dataset-config configs/datasets/synthetic_stealth.yaml --scenario-files configs/scenarios/synthetic_stealth.yaml --risk-config configs/risk/synthetic_stealth.yaml --max-steps 3 --require-research-ready
python scripts/preflight_dataset.py --dataset-config configs/datasets/a1_kap.yaml --scenario-files configs/scenarios/kap_combined_win02.yaml --emit-risk-template
python scripts/export_ui_results.py
```

API: `python -m uvicorn rladpath.api.main:app --app-dir src --host 127.0.0.1 --port 8000`.
Terminal frontend: `cd frontend`, rồi `npm.cmd run dev -- --host 127.0.0.1`.
Chọn **Synthetic · Stealth Tradeoff → Benchmark → Report profile: Stealth-aware**.
Saved report có sẵn. Chạy job mới: Connect local API, chọn scenario/profile, seed,
episodes và horizon. Có download benchmark CSV/report HTML; chưa có reviewed risk
parameters cho lab thì nút run risk bị chặn, R1 vẫn dùng được.

Khi có dataset mới: tạo snapshot mới, giữ bản cũ; điền templates trong
`configs/templates/`, tạo manifest có nguồn gốc/hash, đăng ký config và scenario.
`ui_export: true` cho phép exporter nhận config mới mà không sửa code. Chạy preflight,
review risk template, rồi chạy `analyze --reward-profile RISK_UTILITY_V1 --risk-config
PATH --gamma 1` với dataset/scenario config tương ứng. Đưa các cặp cần chạy vào matrix
YAML; mỗi cặp có thể override profile/hyperparameters/budget. Không tái sử dụng
fingerprint/model cũ sau khi chỉnh giả định.

Neo4j:

```powershell
python scripts/neo4j_bridge.py export --dataset-config configs/datasets/a1_kap.yaml
# Copy the produced CSVs into the private Neo4j import directory and review/run import.cypher there.
# Set RLADPATH_NEO4J_PASSWORD locally, without putting the password in CLI/history.
python scripts/neo4j_bridge.py verify --bundle PATH_TO_BUNDLE_DIRECTORY
# Optional production read path after verify:
python run_pipeline.py build --dataset-config configs/datasets/a1_kap.yaml --neo4j-bundle PATH_TO_BUNDLE_DIRECTORY/bundle.json
```

Neo4j input failure/hash mismatch dừng run; không tự fallback sang JSON. CSV/Cypher
export không tự kết nối, không import hay sửa database ngoài workspace.

## Kế hoạch cho 3,5 tuần còn lại

1. **Tuần 1:** hoàn tất AD Lab và final collection; review input/action/risk evidence,
   xác định ít nhất hai lựa chọn reachable và hai đường tới cùng goal; xác nhận phạm
   vi GPO với giảng viên. Chạy preflight và Neo4j round-trip thật ngay khi có môi trường.
2. **Tuần 2:** chạy multi-seed theo protocol cố định, xem return/gap/failure reasons,
   làm sensitivity với các giả định được ghi nhãn; điều chỉnh rồi chạy lại protocol
   đầy đủ. Không chọn bỏ seed xấu hoặc chỉnh reward chỉ để hơn baseline.
3. **Tuần 3:** remediation theo nhiều cặp có scope rõ, alternative paths và đối chiếu
   collection sau khắc phục nếu kịp; ADSynth sau khi AD Lab ổn định và còn ngân sách.
4. **Nửa tuần cuối:** freeze phiên bản/tham số/dataset, regression, biểu đồ/bảng số liệu,
   viết giới hạn nghiên cứu và luyện demo/bảo vệ. Chừa thời gian sửa lỗi integration.

Đây là kế hoạch mục tiêu. Nếu dataset chưa sẵn sàng trong tuần 1, ưu tiên phần cốt
lõi theo bản đăng ký và báo rõ extension chưa kiểm chứng; không dùng UI hoặc fixture
synthetic để thay thế bằng chứng thực nghiệm AD Lab.

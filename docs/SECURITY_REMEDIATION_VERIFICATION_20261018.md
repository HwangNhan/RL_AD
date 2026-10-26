# Kiểm chứng nút thắt bảo mật và remediation RL-ADPath — 18/10/2026

## Kết quả bàn giao

**443 backend tests pass** (421 regression trước đó + 22 test mới), frontend typecheck/lint, **61 frontend tests** và build đều exit 0. Production `analyze` chạy thành công trên ACL và Kerberos A3 với ba seed 42/43/44, 30 episodes, horizon 10. SHA-256 của **245 tệp đầu vào** trong `datasets/`, `A3/normalized/`, `raw/` giữ nguyên.

Đã kiểm chứng xếp hạng theo đường replay thành công, gom quyền chung của nhiều actor, remediation đúng permission holder và quan hệ nguồn, sau đó tìm lại đường trên clone cùng goal/horizon. Không thay Q-learning, reward, loader/model context, goal resolver, dataset/golden, RiskEnv hay dữ liệu demo. Không thao tác AD thật, không triển khai ADsyn.

## Nguyên nhân và thay đổi thực tế

| Vấn đề trước sửa | Sửa |
|---|---|
| AddMember qua group/nested group lấy actor làm nguồn cạnh cần gỡ; cạnh actor→target không tồn tại nên remediation có thể không có tác dụng | `action_dependency()` xác định `permission_holder → target: AddMember`; evidence và remediation dùng chung helper |
| Các action AddMember của actor A/B cùng dùng quyền H→G nhưng được xếp hạng riêng | Thêm ứng viên `permission` theo source holder, target, relation, capability; mỗi đường chỉ được đếm một lần cho quyền đó |
| Evidence chỉ nhìn MemberOf trong graph, bỏ qua ADState.added_memberships; có thể tìm đường từ token `member:...` như một node | Duyệt đúng controlled principals, kết hợp graph membership với state-added membership; witness xác định, có `origin` |
| Membership phát sinh dễ bị coi như cạnh gốc có thể xóa | Dynamic witness đánh dấu không remediate trực tiếp; giữ toàn bộ producer action IDs qua các đường, hướng tới quyền nguồn của action tạo membership |
| Evidence liệt kê cả ACL/quan hệ không cấp quyền cho action đang xét | Chỉ lấy quan hệ/quyền được action dùng; các quyền khác trên cùng cặp node được giữ khi remediation |
| SESSION_CREDENTIAL_ACCESS không gỡ HasSession | Xóa đúng quan hệ HasSession; giữ ACL khác |
| Ranking chứa node, nhưng analyze đưa node vào remediate và bị lỗi | Node là ứng viên thống kê `remediable=false`; analyze chỉ mô phỏng ứng viên hỗ trợ |
| R1 analyze bỏ qua path_methods khi xếp hạng | Gom đúng nguồn đường đã chọn: survey/BFS/Dijkstra/policy thành công; replay rồi loại trùng và giới hạn max_paths |
| Membership làm đạt PRIVILEGE_REACHED sau action cuối bị bỏ sót nếu action source được kiểm soát trực tiếp | Thu thêm witness của goal cuối, cho cả MEMBERSHIP_REACHED và PRIVILEGE_REACHED; có test red riêng rồi sửa |
| R1 remediation report chỉ có candidate_id/bfs_after; exporter cần candidate/after_bfs | Đồng bộ record với exporter, giữ alias bfs_after, bổ sung trước–sau BFS/Dijkstra, đường thay thế, replay mẫu, policy cũ theo seed |
| Không có cùng reward/discount score cho planner và RL | Planner path và policy path dùng chung score_path/replay với gamma/cost/reward giống nhau; budget tính toán được mô tả riêng |

Remediation chỉ chỉnh graph clone và dựng lại catalog. Gỡ một quyền giữ nguyên các quyền còn lại trong cùng ACL; gỡ semantic relation áp dụng cho tất cả cạnh quan sát trùng quan hệ đó trên cùng cặp node. Replication cập nhật cả DCSyncCapability dẫn xuất và GetChangesAll nguồn, giữ GetChanges/quyền không liên quan. Roast remediation chỉ đổi thuộc tính trong clone; TGS evidence không mô tả việc thu ticket như kiểm soát service account. Thay đổi không có tác dụng bị từ chối bằng lỗi, không báo remediation thành công.

## Phạm vi và cách đọc kết quả

Mỗi analysis/ranking/remediation có `scope` gồm:

```text
source_id, target_id, goal_mode, goal_spec, max_steps, action_model_version
```

Planner sau remediation dùng clone giữ nguyên scope. Cost của mọi action còn lại được giữ nguyên; override của action đã bị xóa không làm planner báo unknown action. Reward và gamma cũng giữ nguyên khi chấm đường trước–sau và policy.

`path_coverage = số đường có action/quyền hoặc prerequisite witness đã chọn / số đường hợp lệ duy nhất`. `paths_affected` giữ tên cũ để tương thích, nhưng đây là **độ phủ witness**, chưa phải số đường bị phá vỡ khi can thiệp. Số đường cũ thực sự còn hợp lệ được kiểm tra riêng trong `sample_replay.survived/invalidated`.

Witness là một chuỗi membership xác định được chọn theo thứ tự node; chưa liệt kê mọi witness thay thế. Vì vậy một cạnh có coverage 100% vẫn có thể không phải điểm bắt buộc. Việc chạy planner và replay lại sau can thiệp kiểm tra chính trường hợp này.

| Kết luận remediation | Ý nghĩa |
|---|---|
| `alternative_found` | Tìm thấy đường sau can thiệp, replay thành công dưới cùng goal/horizon |
| `blocked_within_horizon` | Trước reachable; tìm kiếm sau hoàn tất và không có đường trong horizon/mô hình hiện tại |
| `inconclusive` | Planner sau hết state/time/frontier budget; reachable=null, không được kết luận đã chặn |
| `before_inconclusive` | Không đủ bằng chứng tìm kiếm trước để suy ra thay đổi đã gây ra việc chặn |

Không có khẳng định nút thắt toàn cục: `global_choke_point_claim=false`. Kể cả khi search sau hoàn tất, kết luận chỉ áp dụng cho cặp entry–target, goal, horizon, snapshot và action model này, không áp dụng cho toàn AD hay entry/goal khác.

## Synthetic fixtures và kết quả đo được

Tất cả fixture là graph **synthetic trong bộ nhớ**, có artifact riêng ghi `source_type=synthetic_fixture`, không sửa hay giả làm snapshot AD gốc. Dùng seed 42/43/44, 80 episodes, gamma .9, R1 mặc định, unit action cost. Mỗi planner có max_states=2000/max_seconds=2, riêng resource_limited dùng max_states=1.

| Fixture | Horizon | Đường mẫu duy nhất | Trước | Can thiệp chính / độ phủ | Sau | Đường mẫu cũ còn hợp lệ |
|---|---:|---:|---|---|---|---:|
| Quyền chung | 3 | 2 | Found, 3 actions | H→G AddMember, 100% | Unreachable trong horizon | 0/2 |
| Hai nhánh độc lập | 2 | 2 | Found, 2 actions | Gỡ S→A GenericAll, 50% | Found, nhánh S→B→T, 2 actions | 1/2 |
| Không reachable | 2 | 0 | Unreachable | Không có ứng viên từ đường thành công | Không mô phỏng | — |
| Hết state budget | 2 | 0 đường từ các search được chọn | Inconclusive, reachable=null | Không suy luận điểm chặn | Không mô phỏng | — |
| AddMember trực tiếp | 4 | 2 | Found, ngắn nhất 1 action | Gỡ U→G AddMember, giữ WriteOwner | Unreachable | 0/2 |
| AddMember qua group | 4 | 2 | Found, ngắn nhất 1 action | Gỡ H→G AddMember, giữ membership/quyền khác | Unreachable | 0/2 |
| AddMember qua nested group | 4 | 2 | Found, ngắn nhất 1 action | U→H0→H là witness; gỡ quyền H→G | Unreachable | 0/2 |
| Membership phát sinh | 4 | 2 | Found, ngắn nhất 2 actions | Gỡ quyền H→G, không xóa cạnh membership phát sinh như cạnh gốc | Unreachable | 0/2 |
| Hai membership witness | 4 | 2 | Found | Gỡ U→H0, coverage 100% | Found qua U→H1→H, 1 action | **2/2** |

Fixture quyền chung: S kiểm soát A hoặc B; A/B có membership trong H; quyền H→G AddMember cho phép actor tự thêm mình vào G; G có AdminTo T. Hai action của A/B được gom vào **một quyền nguồn chung H→G**. Đường sau gỡ quyền không tồn tại trong horizon 3.

Fixture hai witness là phản ví dụ trực tiếp cho suy luận “coverage 100% ⇒ nút thắt”: gỡ U→H0 vẫn có U→H1→H; cùng action AddMember vẫn hợp lệ, nên cả hai action sequence cũ đều replay thành công.

Test bổ sung kiểm tra planner **sau remediation** hết state budget vẫn trả inconclusive; malformed/incomplete/path tiếp tục sau goal không vào ranking; custom member/goal/horizon trong regression cũ được giữ; initial effective-membership goal có graph witnesses; stale remediation không được chấp nhận như no-op.

Fixture bổ sung `PRIVILEGE_REACHED`: S dùng GenericAll kiểm soát A, A là MemberOf H; goal là đạt privilege H. Ranking phải giữ cạnh A→H dù action S→A không cần membership làm prerequisite. Test trước sửa fail do không có ứng viên membership; sau gỡ A→H, planner xác nhận không còn goal trong horizon 3. [Report riêng](../validation_security_20261018/privilege_goal_final/analysis_report.json), [HTML](../validation_security_20261018/privilege_goal_final/research_report.html).

## RL, BFS và Dijkstra

Các phương pháp dùng cùng graph, entry, target, full goal, horizon, action model và cùng hàm replay/reward/discount/cost. Planner tìm được đường sẽ có `score` cùng cấu trúc với đánh giá policy. CSV benchmark ghi total_reward, discounted_return, gamma và cost; JSON ghi evidence từng action.

- Với quyền chung, BFS/Dijkstra tìm đường 3 actions; greedy Q-learning đạt **3/3 seed**, dài 3 actions.
- Với hai nhánh độc lập, BFS/Dijkstra tìm đường 2 actions; greedy Q-learning đạt **3/3 seed**, dài 2 actions. Sau gỡ một nhánh, planner vẫn tìm/replay đường còn lại.
- Với fixture không reachable, RL đạt **0/3 seed**; planner hoàn tất xác nhận không có đường trong horizon.
- Với resource_limited, BFS/Dijkstra inconclusive do cap 1 state, trong khi RL vẫn có thể tìm đường sau 80 episodes. Đây là **khác budget tính toán**, không phải bằng chứng RL vượt BFS. Ranking của fixture này chỉ chọn nguồn đường search nên không lấy đường RL vào mẫu.

BFS tối thiểu số action, Dijkstra tối thiểu chi phí cộng, Q-learning tối ưu discounted R1; không đổi mục tiêu để ép so sánh. Episode/training-time cap của RL và state/time cap của planner được ghi riêng trong `comparison_protocol`/`limits`, không tuyên bố equal-compute. Policy sau remediation dùng **Q-table cũ + legal action masking**, ghi kết quả mọi seed, không huấn luyện lại và không suy ra unreachable từ một policy thất bại.

## Production A3

Hai scenario đều vẫn là bài toán một action; kết quả này kiểm chứng sự nhất quán và pipeline báo cáo, không chứng minh khả năng học trên đồ thị khó.

| Scenario | Goal / horizon | Trước | Remediation | Sau |
|---|---|---|---|---|
| a3_acl_addmember | MEMBERSHIP_REACHED, member=entry, direct, horizon 10 | BFS/Dijkstra found; RL 3/3 seed | Thu hồi AddMember tại entry→target group | BFS/Dijkstra unreachable; Q-table cũ không đạt goal |
| a3_kerberoast_tgs | TGS_ACQUIRED, service target giữ nguyên, horizon 10 | BFS/Dijkstra found; RL 3/3 seed | Tắt SPN/hasspn trong graph clone của target | BFS/Dijkstra unreachable; Q-table cũ không đạt goal |

ACL report có hai record tương đương: ứng viên action và ứng viên permission cùng thu hồi một quyền nguồn. Đây là hai cách mô tả cùng can thiệp, không phải hai phát hiện độc lập. Node thống kê và membership phát sinh không được đưa vào mô phỏng xóa node/cạnh gốc.

## Test-first, lệnh và exit code

| Lệnh / lượt | Exit | Kết quả |
|---|---:|---|
| `python -m pytest -q tests/test_security_scoped_remediation.py --basetemp=.pytest_security_red` | 1 | **11 fail, 3 pass** trên source trước sửa; tái hiện lỗi nguồn AddMember, dynamic evidence, session no-op, ranking/scope/export |
| Targeted green1 | 1 | 102 pass, 2 fail do test chọn nhầm dynamic witness và không đóng CSV file; sửa harness, không đổi fixture dữ liệu để che lỗi |
| Targeted green2 | 0 | 46 pass, gồm research/risk regression |
| `python -m pytest -q --basetemp=.pytest_security_full1` | 0 | 440 pass trước hai test bổ sung cuối |
| `python -m pytest -q --basetemp=.pytest_security_final` | 0 | 442 pass, 48.01s, trước regression privilege-goal bổ sung |
| Test privilege-goal trước sửa | 1 | 1 failed, 21 deselected; StopIteration vì ranking không có membership của goal |
| `python -m pytest -q --basetemp=.pytest_security_acceptance` | 0 | **443 pass**, 48.32s, trên source/test bàn giao |
| `npm.cmd run typecheck` | 0 | Pass |
| `npm.cmd run lint` | 0 | Pass |
| `npm.cmd run test` | 0 | 9 files, **61 tests** pass |
| `npm.cmd run build` | 0 | Pass, không đổi dependency |
| Export synthetic artifacts | 0 | 9 case, JSON/CSV/HTML, assertions trước–sau đạt |
| Production analyze ACL và Kerberos | 0 mỗi lệnh | completed, 3 seed/scenario, remediation được kiểm tra |

Lệnh xuất synthetic có thể chạy lại bằng **output directory mới**:

```powershell
python validation_security_20261018/export_synthetic_artifacts.py --output-dir outputs/security_verification_repeat
```

Lệnh production thực tế (output mới, không ghi đè lịch sử):

```powershell
python run_pipeline.py analyze --dataset-config configs/datasets/a3_acl_abuse.yaml --scenario-file configs/scenarios/a3_acl_addmember.yaml --episodes 30 --max-steps 10 --seeds 42 43 44 --max-states 2000 --planner-seconds 2 --remediation-limit 10 --output-dir validation_security_20261018/a3_acl_final
python run_pipeline.py analyze --dataset-config configs/datasets/a3_kerberoast.yaml --scenario-file configs/scenarios/a3_kerberoast_tgs.yaml --episodes 30 --max-steps 10 --seeds 42 43 44 --max-states 2000 --planner-seconds 2 --remediation-limit 10 --output-dir validation_security_20261018/a3_kerberos_final
```

## Artifact dùng cho báo cáo

Các đường dẫn sau tính từ repository root:

- [Tổng hợp 9 fixture CSV](../validation_security_20261018/synthetic_final/summary.csv), [JSON](../validation_security_20261018/synthetic_final/summary.json).
- [HTML quyền chung](../validation_security_20261018/synthetic_final/shared_permission/research_report.html), [HTML hai nhánh độc lập](../validation_security_20261018/synthetic_final/independent/research_report.html), [HTML hai membership witness](../validation_security_20261018/synthetic_final/alternate_membership/research_report.html).
- Mỗi case trong `synthetic_final/` có `analysis_report.json`, `fixture_graph.json`, `benchmark.csv`, `remediation.csv`, `research_report.html`; graph và action evidence đủ dựng lại các đường.
- [Evidence trước–sau theo action](../validation_security_20261018/before_after_action_evidence.csv): **266 dòng**, gồm candidate, planner, phase, source/target/capability, permission dependency và membership witness.
- [Chỉ mục kết quả A3](../validation_security_20261018/a3_verification.json) ghi đường dẫn chính xác đến từng report production; các report cũng có CSV/HTML bên cạnh.
- [Các lệnh và exit code](../validation_security_20261018/verification_commands.json), [frontend results](../validation_security_20261018/frontend_results.json), [backend log cuối](../validation_security_20261018/backend_acceptance.log), [log red](../validation_security_20261018/red.log), [red privilege-goal](../validation_security_20261018/privilege_red.log).
- [Checksum verification](../validation_security_20261018/checksum_result.json), inventory `input_before.json`/`input_after.json`: **245/245 không đổi**. Golden A1/R1 không được cập nhật; toàn bộ test loader/goal trước đó tiếp tục pass.

## File thay đổi và giới hạn

Source: `src/rladpath/security.py`, `src/rladpath/actions/evidence.py`, `src/rladpath/analysis.py`, `src/rladpath/planning.py` (chỉ thêm lý do hết tài nguyên), `src/rladpath/reporting.py`.

Test mới: `tests/test_security_scoped_remediation.py` (**22 cases**). Harness/artifact mới: `validation_security_20261018/export_synthetic_artifacts.py` và các output trong thư mục kiểm chứng này. Báo cáo này là tài liệu bàn giao. Không sửa frontend source hoặc các file loader/goal của giai đoạn trước.

Giới hạn còn lại:

- Độ phủ là trên các đường khảo sát được chọn, có giới hạn và loại trùng. Khảo sát hết budget hoặc giới hạn số đường không cho phép kết luận đã biết mọi attack path.
- Mỗi lần chỉ mô phỏng một can thiệp, không tìm minimum cut hay tập remediation tối ưu; không đánh giá chi phí triển khai hay tác động vận hành thực tế.
- Action và permission có thể mô tả cùng một can thiệp; không cộng số record thành số phát hiện độc lập.
- Membership witness được chọn là một witness; phản ví dụ đã kiểm chứng cho thấy phải dùng kết quả sau can thiệp thay cho suy luận từ coverage.
- Graph clone giả định thu hồi quyền/quan hệ hoặc bỏ SPN có hiệu lực như mô hình; không chứng minh khả thi/an toàn trên AD vận hành. Không đo exploit success, detection probability hay hiệu quả phòng thủ thật.
- Không mở rộng mô hình AD/RiskEnv, không thay reward/thuật toán, không cleanup dataset/demo và không triển khai ADsyn.

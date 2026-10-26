# Bàn giao sửa Q-table A3 và goal specification — 18/10/2026

Kết quả cuối: **421 backend tests pass**, frontend typecheck/lint pass, **61 frontend tests pass**, build exit 0. Hai pipeline A3 và collect-paths hợp lệ thành công; các model bị sửa bị từ chối. Checksum 245 tệp đầu vào giữ nguyên.

## Thay đổi và nguyên nhân

| Lỗi | Nguyên nhân | Sửa tại |
|---|---|---|
| Thiếu goal vẫn nạp | Loader chỉ so sánh khi cả expected và saved cùng có `goal_spec` | `pipeline.py`, `model_context.py`: A3 bắt buộc context đầy đủ; thiếu trường phải train lại |
| Gamma/reward/entry không tương thích vẫn nạp | Danh sách compatibility cũ thiếu các trường ảnh hưởng Q-value | `model_context.py`: so sánh context hiện tại, không dùng model làm expected |
| Bool version, collection unhashable | Python coi bool bằng int; gọi `set()` trước khi kiểm tra phần tử | `domain/state.py`, `pipeline.py`: parse schema trước rồi kiểm tra ngữ nghĩa |
| Ticket Domain/Group/User không phù hợp | Chỉ kiểm tra node tồn tại | `domain/capabilities.py`: dùng chung predicate ticket giữa catalog, transition và loader |
| Domain làm thành viên self-add | Chưa kiểm tra loại actor | Predicate self-add dùng chung: User hoặc Computer; đích phải Group |
| Goal mất ở API | Registry bỏ goal và endpoint dựng environment bằng mặc định | `api/service.py`: registry giữ `goalSpec`; endpoint dùng goal đã validate của scenario được đăng ký |
| Goal public không nhất quán | Constructor không gọi resolver; mode sai bị hiểu như effective; TGS target_sid bị bỏ qua | `scenarios.py`, `env/attack_path_env.py`: resolver chung, từ chối mode/target xung đột |

Controlled state vẫn hỗ trợ User, Computer, Group; Domain được chấp nhận khi catalog biểu diễn quyền replication tới Domain đó; Virtual chỉ chấp nhận entry hiện tại. Không áp đặt mọi controlled principal phải là User.

Ticket target phải là enabled User có domain SID phù hợp node Domain, ID thuộc domain đó, có SPN (`hasspn` hoặc danh sách SPN), và có KERBEROAST action trong catalog. Thu được ticket không đưa service account vào controlled principals. Self-add không được mở rộng thành thêm principal tùy ý.

## Contract model

- Envelope artifact vẫn là schema v2; canonical ADState vẫn schema v1; action model vẫn `a3-capabilities-v2`. Thêm `training_metadata.model_context_version = 1` riêng cho A3; không sửa version model lịch sử.
- A3 yêu cầu: `model_context_version`, `dataset_id`, `scenario_id`, `dataset_checksums`, `action_catalog_version`, `state_schema_version`, `entry_node`, `target_node`, `goal_mode`, `goal_spec`, `max_steps`, `reward_profile`, `reward_configuration_version`, `rewards`, `gamma`.
- Identity snapshot: dataset ID và SHA-256 của các JSON đầu vào thực sự. Checksum phải có inventory không rỗng, đúng kiểu SHA-256.
- Context entry/target/goal/horizon/action/state/reward thực tế được dựng từ environment. Dataset identity/checksum, gamma và reward profile/version đến từ config hiện tại. Production collect-paths không lấy expected từ model.
- Seed, episodes, alpha, epsilon, timestamp/run ID là provenance của training; A3 inference không yêu cầu giống chúng. Gamma, horizon, reward và goal ảnh hưởng ý nghĩa Q-value nên phải tương thích.
- A3 cũ thiếu contract bị từ chối, báo cần train lại; giữ nguyên file lịch sử. Không tự điền metadata hoặc chuyển version JSON cũ.
- A1/R1 giữ định dạng entries/golden và đường tương thích cũ. Không thay Q-learning, dữ liệu hay golden baseline.

Schema state được kiểm tra trước hashing/lookup: trường bắt buộc, list đúng kiểu, ID string không rỗng, pair membership, trùng collection, version/budget int thực sự. Loader kiểm tra tiếp graph/type, horizon, state chưa terminal/còn budget, action tồn tại và khả dụng, Q-value finite và key state/action duy nhất.

## Contract goal/API

Canonical goal dùng snake_case, gồm `goal_mode`, `target`; membership có đủ `member_sid`, `group_sid`, `membership_mode`; ticket có `target_sid`. API registry xuất cấu trúc canonical này trong trường camelCase `goalSpec`. Không chuyển đổi các khóa bên trong hoặc để client ghi đè goal.

`target_node` phải bằng `group_sid` của membership hoặc `target_sid` của ticket. Xung đột bị từ chối. Member khác entry được hỗ trợ và không bị thay bằng entry. `membership_mode` chỉ chấp nhận `direct` hoặc `effective`, kể cả gọi trực tiếp environment/is_member.

Registry chỉ lấy scenario trong `configs/scenarios`; selected request vẫn kiểm tra endpoint khớp scenario. Scenario được chọn có goal sai trả HTTP 422 kèm lý do. Không thêm request filesystem path hay tùy chọn goal do client cung cấp.

Preflight, training, evaluation/replay, analysis và remediation dùng goal đã resolve/clone. Báo cáo preflight và analysis cũng giữ `goal_spec`. Constructor A1 không truyền endpoint vẫn khởi tạo được như trước.

## Test-first và kiểm chứng

- [red_loader.log](../validation_20261018/red_loader.log): trước sửa loader, test tái hiện thiếu goal, gamma khác/thiếu, state version bool, ticket Domain, membership Domain đều thất bại đúng vì loader chấp nhận; phần tử unhashable làm lộ TypeError. Log này còn có lỗi ban đầu của harness HTTP/budget, nên không dùng tổng số fail để kết luận tất cả đều là lỗi production.
- [red_goal.log](../validation_20261018/red_goal.log): constructor cũ không từ chối ba mode sai và TGS target xung đột. Harness HTTP ban đầu chưa chạy được trên Python 3.14.
- [red_http_registry.log](../validation_20261018/red_http_registry.log): tái chạy HTTP/registry với hành vi bỏ `goalSpec`: **2 failed**, lỗi `KeyError: goalSpec`; sau đó phục hồi bản sửa. Đây là regression HTTP độc lập, không monkeypatch endpoint hoặc selected().
- Không thêm httpx/dependency: HTTP test dùng uvicorn và urllib có sẵn; đặt interface ASGI3 và tắt websocket trong test để tránh cảnh báo deprecated của uvicorn trên Python 3.14.
- [contract_final.log](../validation_20261018/contract_final.log): **87 passed** ở lượt kiểm tra contract trước test bổ sung bảo toàn constructor A1 mặc định.
- [backend_acceptance.log](../validation_20261018/backend_acceptance.log): **420 passed**, exit 0 trước test A1 constructor bổ sung. [backend_release.log](../validation_20261018/backend_release.log): **421 passed in 53.66s**, exit 0, trên source/test cuối cùng.

HTTP regression tạo ZIP synthetic trong tmp_path, chạy production importer và snapshot loader, đăng ký dataset/scenario YAML thật, rồi gọi HTTP thật. Không stub model/registry/selected/endpoint. Với cùng snapshot, entry S, target G2 và horizon 5, goal `effective` đạt từ initial state; `direct` không đạt. CLI baseline, BFS/Dijkstra HTTP, environment và preflight nhất quán. Goal sai trả 422. Test riêng kiểm tra analysis/remediation clone giữ member A khác entry S và mode effective.

## Lệnh và kết quả

Các log nằm trong `validation_20261018/`; không ghi đè output lịch sử. Các lần chạy pytest dùng basetemp mới có prefix `.pytest_validation_` để các bản sao collection trong test không bị công cụ audit source nhận thành input mới.

| Lệnh kiểm chứng | Exit | Kết quả |
|---|---:|---|
| `python -m pytest -q` lúc đầu | 1 | Không đủ quyền thư mục `.pytest_temp` cũ và snapshot A3: 183 passed, 3 skipped, 159 errors, 1 failed; không coi là baseline hợp lệ |
| `python -m pytest -q --basetemp=.validation_baseline_20261018` với quyền đọc snapshot | 1 | 345 passed, 1 failed: source audit nhìn thấy bản sao collection trong thư mục temp mới; đổi vị trí temp thuộc lần chạy này sang prefix bị audit loại trừ, không sửa source audit/dataset |
| Full suite lần đầu sau sửa, `.pytest_validation_full1` | 1 | 401 passed, 1 failed: Windows từ chối rename staging ở test importer; lượt sau thao tác này pass |
| Full suite `.pytest_validation_final_20261018` | 1 | 419 passed, 1 failed do test ticket chọn nhầm action có source Virtual; sửa test để chọn source DOM-1 đúng initial state |
| Full suite `.pytest_validation_acceptance_20261018` | 0 | 420 passed |
| `python -m pytest -q --basetemp=.pytest_validation_release_20261018` | 0 | **421 passed**, gồm golden A1/R1 và regression mới |
| `npm.cmd run typecheck` | 0 | Pass; `frontend_typecheck.log` |
| `npm.cmd run lint` | 0 | Pass; `frontend_lint.log` |
| `npm.cmd run test` | 0 | 9 files, 61 tests pass; `frontend_test.log` |
| `npm.cmd run build` qua PowerShell redirect | 1 | Vite báo build xong nhưng warning stderr tạo lỗi PowerShell; không dùng mã này để báo build pass |
| `npm.cmd run build` qua Python subprocess, giữ nguyên dependency | 0 | Build thành công; `frontend_build_confirmed.log`, `frontend_build_exit.json` |
| Production `all` ACL | 0 | Success, 1 action |
| Production `all` Kerberos | 0 | Success, 1 action |
| `collect-paths` model hợp lệ, cả hai scenario | 0 | Status completed, learned path success |
| `collect-paths` thiếu goal/ticket Domain/sai gamma/sai entry, mỗi scenario | 1 | Status failed, lỗi cụ thể, không tạo learned_path |

Hai lệnh production all thực tế:

```powershell
python run_pipeline.py all --dataset-config configs/datasets/a3_acl_abuse.yaml --scenario-file configs/scenarios/a3_acl_addmember.yaml --episodes 30 --max-steps 10 --seed 42 --output-dir validation_20261018/pipeline_acl
python run_pipeline.py all --dataset-config configs/datasets/a3_kerberoast.yaml --scenario-file configs/scenarios/a3_kerberoast_tgs.yaml --episodes 30 --max-steps 10 --seed 42 --output-dir validation_20261018/pipeline_kerberos
```

[pipeline_verification.json](../validation_20261018/pipeline_verification.json) ghi đầy đủ argv, exit code, stderr và trạng thái artifact cho **10 lệnh collect-paths** trên hai scenario. Test CLI còn kiểm tra checksum và goal bị đổi trong cùng scenario ID. Các bản sao model bị sửa chỉ nằm trong thư mục kiểm chứng/tmp_path.

## Train/save/load và dữ liệu

| Kiểm chứng | ACL | Kerberos | Synthetic nhiều nhánh |
|---|---|---|---|
| Seed / episodes / horizon | 42 / 30 / 10 | 42 / 30 / 10 | 42 / 80 / 5 |
| Q entries | 1 | 1 | 8 |
| Q-table equality | true | true | true |
| Greedy evaluation equality | true | true | true |
| Greedy policy tại mọi state đã lưu | true | true | true |
| Budget giữ nguyên | `{10}` | `{10}` | `{3,4,5}` |
| Đường greedy | 1 action | 1 action | 2 actions, 2 lựa chọn ban đầu |

Production table được so với agent train lại bằng cùng seed/tham số, rồi nạp model qua loader thật. Synthetic dùng save/load production và so sánh từng key/Q-value cũng như tie-break tại từng state, không suy ra fidelity chỉ từ success trên model một action.

Bằng chứng: [synthetic_verification.json](../validation_20261018/synthetic_verification.json), [pipeline_verification.json](../validation_20261018/pipeline_verification.json).

[input_checksum_verification.json](../validation_20261018/input_checksum_verification.json): **245/245** file trong `datasets/`, `A3/normalized/`, `raw/` không đổi; không thêm file vào input. Hai inventory SHA-256 đầy đủ ở `input_hashes_before.json` và `input_hashes_after.json`. Không cập nhật golden; full suite chạy các golden R1/A1/Toy hiện có.

## File source/test thay đổi

- `src/rladpath/pipeline.py`
- `src/rladpath/model_context.py` — mới
- `src/rladpath/domain/state.py`
- `src/rladpath/domain/capabilities.py` — mới
- `src/rladpath/actions/action_model.py`
- `src/rladpath/scenarios.py`
- `src/rladpath/env/attack_path_env.py`
- `src/rladpath/api/service.py`
- `src/rladpath/readiness.py`
- `src/rladpath/analysis.py`
- `tests/test_a3_model_goal_contract.py` — mới
- `tests/test_qtable_deep_validation.py` — fixture metadata theo contract mới
- `tests/test_goal_spec_end_to_end.py` — contract mới, custom member và target xung đột
- Báo cáo này; các artifact/log mới trong `validation_20261018/`.

## Giới hạn

Validation schema, ID/type và action precondition không chứng minh state reachable từ initial state. Chưa tìm đường để chứng minh mọi tổ hợp capability đã lưu thực sự đạt được. HTTP test dùng dữ liệu synthetic, không chứng minh collection hay tấn công AD thật.

Hai scenario A3 thật vẫn chỉ là bài toán một action. Kết quả này chứng minh tính nhất quán round-trip/goal trong phạm vi đã kiểm tra, không chứng minh RL vượt BFS hay tính đại diện enterprise. Không thay thuật toán/reward, không thêm dependency, không mở rộng RiskEnv, không thu thập hoặc thao tác AD thật.

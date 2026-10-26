# Upload SharpHound và phân tích trực tiếp — 2026-10-19

Đã triển khai luồng **Nguồn dữ liệu → upload ZIP → đăng ký → tạo task → job BFS/RL → replay → ranking/remediation → kết quả/tải artifact**, không sửa YAML hay chép JSON thủ công. Luồng này dùng importer, CLI `build`/`analyze`, environment, planner, learner và remediation hiện có. Không có pipeline thuật toán thứ hai, dependency mới hoặc thao tác AD thật.

## File thay đổi

| File | Thay đổi |
|---|---|
| `src/rladpath/data/snapshot_importer.py` | Nhận JSON qua `meta.type`; chuẩn hóa tên không theo convention cho loader, giữ byte và tên member gốc trong receipt/ZIP; kiểm tra schema version, duplicate type và budgets cũ |
| `src/rladpath/data/quality.py` | Snapshot `AD_SNAPSHOT` pending không được tự mang nhãn comparison valid/functional test; trả pending_review/unknown |
| `src/rladpath/api/intake.py` (mới) | Giao dịch staging → importer → CLI build → công bố thư mục → atomic registry commit; duplicate policy |
| `src/rladpath/api/service.py` | Streaming upload, metadata/graph/actions, task API, chọn task qua job/path API, tải model, result từ artifact_dir của đúng job |
| `src/rladpath/scenarios.py` | Validation riêng cho `analysis_task`, không có oracle; giữ nhánh scenario kiểm thử |
| `src/rladpath/analysis.py` | Callback tùy chọn để lưu model đã train trong phân tích; không đổi quá trình học/tìm kiếm |
| `src/rladpath/pipeline.py` | Task mới chỉ dùng `analyze`; lưu Q-table với metadata hiện tại, gắn task ID vào report |
| `frontend/src/components/UploadWorkspace.tsx` (mới) | Upload, registry live, graph, tìm đối tượng, goal/task, run ID/polling, context validation, paths/replay/remediation/download |
| `frontend/src/pages/DataSourcesPage.tsx` | Gắn luồng live; ghi rõ khu vực A3 export là kết quả trước đó |
| `frontend/src/components/layout/Layout.tsx` | Trang upload vẫn mở khi static export bị thiếu/lỗi |
| `tests/test_upload_workflow.py` (mới) | 6 kiểm thử HTTP thật qua Uvicorn, importer, registry và CLI worker |
| `tests/test_active_workspace.py` | Vẫn yêu cầu đủ đúng 4 A3 gốc; cho phép bổ sung snapshot upload standalone đã validate, đúng yêu cầu giai đoạn mới |
| `frontend/src/test/upload-workflow.test.tsx` (mới) | 7 kiểm thử UI: flow, lỗi, context sai, oversize, không phụ thuộc static export |
| `scripts/verify_upload_workflow.py` (mới) | Nghiệm thu HTTP, restart tiến trình thật và load/evaluate model bằng production loader |
| `README.md`, tài liệu/chỉ mục nghiệm thu | Cách mở app, demo, API và bằng chứng |
| `configs/datasets/UP_788cd39fc5f548d5.yaml` | Registry do server tạo cho ZIP nghiệm thu, không hardcode thuật toán |

SHA xác nhận Q-learning, planner, environment/goal, action model/evidence, graph builder, model context và security/remediation không đổi so với trước giai đoạn upload. **40 file A3 gốc giữ nguyên**, production `verify_snapshot` đạt cho cả bốn. [Integrity receipt](../outputs/upload_acceptance/20261019_complete/integrity.json).

## API và contract task

| Endpoint | Contract |
|---|---|
| `POST /api/datasets/upload` | Body là ZIP bytes, `Content-Type: application/zip`, `X-Upload-Filename` là basename hoặc basename percent-encoded; không nhận filesystem path |
| `GET /api/datasets` | Registry persisted, gồm A3 và snapshot mới; không có allowlist bốn ID |
| `GET /api/datasets/{id}` | ZIP/SHA/schema version, collector version, validation, counts, provenance, supported/unsupported conversion |
| `GET /api/datasets/{id}/graph` | Node ID/name/type, modeled edges và action catalog của chính dataset |
| `POST /api/datasets/{id}/tasks` | Tạo intent phân tích chưa review; server validate endpoints/type/goal rồi lưu ID ổn định |
| `GET /api/datasets/{id}/tasks` | Đọc task persisted, không suy ra ground truth từ BFS |
| `POST /api/training` | `taskId`, `datasetId`, `algorithm: "analysis"`, episodes/seed và `maxSteps` khớp task; trả 202 queued |
| `GET /api/jobs/{runId}` | queued → running → completed/failed; job đang chạy bị ngắt khi restart được đánh dấu failed |
| `GET /api/jobs/{runId}/result` | Report/metadata ở artifact_dir của đúng job, không lấy run gần nhất của dataset |
| `GET /api/jobs/{runId}/artifacts/{name}` | Report JSON/HTML, tables, run metadata và `q_table_seed_{seed}.json` trong allowlist |

Ví dụ body tạo task (ID minh họa, phải thay bằng ID có trong graph):

```json
{
  "name": "Membership analysis",
  "sourceId": "USER_ID",
  "targetId": "GROUP_ID",
  "goalMode": "MEMBERSHIP_REACHED",
  "goalSpec": {
    "member_sid": "USER_ID",
    "group_sid": "GROUP_ID",
    "membership_mode": "direct"
  },
  "maxSteps": 10
}
```

Task lưu `kind=analysis_task`, `status=analysis_unreviewed`, `dataset_id`, endpoints, full goal và horizon; **không có expected_reachable/expected_actions**. Client gửi field oracle bị từ chối. ID task được dùng làm scenario/context identity của pipeline; report cũng có `task_id`, `task_kind`, `ground_truth=null`. `scenarioId` và `taskId` loại trừ nhau. Task đã lưu không sửa ngầm horizon; tạo task mới để đổi điều kiện. Scenario A3 vẫn yêu cầu ground truth và exact action như trước.

Goal hỗ trợ: OBJECT_CONTROL, PRIVILEGE_REACHED, REPLICATION_REACHED (Domain), MEMBERSHIP_REACHED (Group; direct/effective; member ổn định), TGS_ACQUIRED/TICKET_OBTAINED (enabled domain User có SPN). Entry là modeled principal. Server kiểm tra ID có thật, specification nhất quán và loại đối tượng; không tự gán account của A3.

## Intake, persistence và giới hạn

- ZIP nhận theo stream, kiểm tra Content-Length trước và đếm actual bytes trong lúc nhận: **128 MiB**. Importer vẫn giới hạn 512 entries, 128 MiB giải nén tổng, 64 MiB/member; không symlink/junction, traversal, encrypted/nested ZIP, duplicate/colliding member/type. Một upload được xử lý tại một thời điểm.
- Nhận loại qua metadata, schema validation hiện có; giữ fallback convention cho collection lịch sử thiếu metadata. Tên đã nhận diện mà mâu thuẫn `meta.type` bị từ chối. Version khai báo chỉ hỗ trợ 5/6; thiếu version giữ null/unknown và kiểm tra cấu trúc. Không suy ra collector version từ schema version.
- ZIP gốc giữ nguyên trong `outputs/uploads/{datasetId}/snapshot/source/`; JSON giữ byte gốc. JSON tên bất kỳ được đặt tên chuẩn `imported_{type}.json`; receipt vẫn ghi original member/hash. Không import bộ bốn snapshot từ ZIP ngoài.
- Dataset ID do server sinh; role standalone, stage AD_SNAPSHOT, review pending. Unknown provenance không được điền bằng suy đoán. Registry YAML được server viết atomically sau importer **và graph build** thành công; lỗi được dọn ở staging/incoming và không có ready config. Crash/power loss có thể để lại thư mục staging/orphan chưa đăng ký; không công bố như dataset ready.
- ZIP cùng SHA với registry trả **409**, `detail.datasetId` và policy no_overwrite. Không ghi đè hoặc clone dataset trùng. ZIP khác byte có identity mới, kể cả trùng tên file. Content type sai: 415; quá dung lượng: 413; ZIP/schema/goal lỗi: 422; bận upload/job capacity: 429.
- Config active nằm trong `configs/datasets`, task trong `outputs/analysis_tasks`, job trong `outputs/api_jobs`. Giữ các thư mục này khi restart để tiếp tục nhận diện dataset/task/job. `build.yaml` nằm trong upload bundle là audit config tại staging, không phải registry active.
- Mỗi `analyze` khởi tạo Q-table rỗng; không lấy model A3 cũ. Planner và learner dùng cùng snapshot/endpoints/full goal/horizon/action model. Found/unreachable/inconclusive giữ nguyên; RL không đạt goal không chứng minh unreachable.

## Nghiệm thu thực tế

ZIP có tại `C:/Users/NguyenNhan/Desktop/R2/datasets/A1/E1_ENTERPRISE_MAIN/source/20261016011739_BloodHound.zip` — bản khôi phục từ archive đã kiểm chứng, không phải collection A3 mới. SHA-256:

`d64144ecfdff838836ef5a793a9aaee0c9f1ab453586e981b96d6f4b70f2a4d5`

Dataset: **UP_788cd39fc5f548d5**. Import đầu trả **201**, lần lặp trả **409** cùng ID. 365 raw objects, 339 nodes (337 data + 2 virtual), 1049 modeled edges, 739 action candidates; schema 6, collector version null, pending review. Import bao gồm nhận ZIP và build: khoảng 0.833 s trên máy này.

Task demo cuối **fc6077ae304145beb123eae6c0e54b4b**, job **052232bfbd084ae3b39e0501d73af257**:

- Entry `GG_LAB_WORKSTATIONADMINS@AD.RLADPATH.COM` (`…-1119`), target `PC01.AD.RLADPATH.COM` (`…-1120`), OBJECT_CONTROL, horizon 10, seed 42, 30 episodes, R1. Giả định initial control của entry là điều kiện mô hình, không phải quyền truy cập AD đã xác minh.
- BFS/Dijkstra/RL cùng tìm đường **1 action AdminTo**, replay đạt goal. Training khoảng 0.0102 s; evaluation khoảng 0.00089 s, không bao gồm import.
- Hai candidate action/permission là alias của **một can thiệp độc lập**. Sau thu hồi modeled AdminTo trên clone: `blocked_within_horizon`, search hoàn tất, không có đường thay thế; 1/1 sampled path bị vô hiệu hóa. Coverage 100% chỉ thuộc đường khảo sát, không phải nút thắt toàn cục.
- Save/load bằng production model loader cho cùng rollout/policy. Dataset, task và completed job đọc lại được sau **restart API bằng tiến trình mới**.
- Lượt demo trước với entry Administrator có BFS **inconclusive**, RL chưa đạt goal và không có remediation từ đường thành công. Artifact này được giữ; không đổi reward, budget hoặc diễn giải để gọi nó unreachable.

[Chỉ mục artifact](UPLOAD_RUN_INDEX_20261019.json) nối lượt upload 201 với lần phân tích cuối cùng của cùng dataset/SHA. [HTTP đầu](../outputs/upload_acceptance/20261019_http/http_acceptance.json), [HTTP cuối](../outputs/upload_acceptance/20261019_verified/http_acceptance.json). Report/Q-table/CSV/HTML nằm trong artifact directory ghi trong chỉ mục, có link tải qua job API.

## Test và lệnh đã chạy

| Kiểm tra | Kết quả |
|---|---|
| `python -m pytest -q --basetemp .runtime/u19verified` | **344 passed, 2 deselected**; 17 module lịch sử được delegate như profile trước, không tính pass |
| Nguyên suite lịch sử trong R3, overlay backend hiện tại | **443 passed**; test/data/golden/assertion lịch sử không sửa |
| `npm.cmd run typecheck` | Exit 0 |
| `npm.cmd run lint` | Exit 0 |
| `npm.cmd run test` | **74 passed / 11 files**, exit 0 |
| `npm.cmd run build` | Exit 0 |
| `python run_app.py --check` | Ready |
| HTTP importer → registry → task → CLI worker → result → restart → model roundtrip | Pass; fixture synthetic và ZIP trên máy |
| Integrity A3 + source thuật toán | 40 input files giữ nguyên; 8 source lõi SHA giữ nguyên |

6 backend tests mới kiểm tra valid ZIP tên JSON bất kỳ, duplicate, malformed/nested/unsupported schema/oversize, streaming không Content-Length, graph build failure rollback, persistence, sai goal/endpoints/oracle, task unreachable hợp lệ và planner inconclusive. Test importer cũ tiếp tục kiểm tra đường dẫn/CRC/duplicate/budgets/atomic import failure. 7 UI tests kiểm tra upload/task/polling/results, lỗi, context sai run/dataset/full goal, oversize trước gửi, không đọc static output, xóa kết quả khi đổi task và upload hoạt động khi static export lỗi.

Test-first logs và tất cả log green/failure được giữ trong thư mục logs của artifact cuối. Lần chạy sandbox mặc định không đọc được A3; đã chạy lại đầy đủ với quyền đọc và basetemp mới. Lần lệnh regression có lỗi đường dẫn relative/thiếu thư mục basetemp không được tính pass; đã sửa command và chạy lại. UI test là React/jsdom với API mock; HTTP integration là server/CLI thật, không tuyên bố đã tự động click trình duyệt thật.

## Demo từng bước

```powershell
python run_app.py --open
```

1. Mở **Nguồn dữ liệu**. Dùng khu vực **Upload ZIP → task → phân tích trực tiếp**.
2. Chọn một ZIP độc lập và **Upload và import**. Với ZIP nghiệm thu đã đăng ký, 409 là đúng policy; chọn `UP_788cd39fc5f548d5` trong **Dataset trực tiếp** để dùng lại.
3. Xem SHA/validation/provenance/counts/graph. Tìm tên entry, chọn entry; tìm tên target, chọn target. Lựa chọn đã chọn vẫn giữ ID khi thay bộ lọc tên.
4. Ví dụ entry GG_LAB_WORKSTATIONADMINS, target PC01, OBJECT_CONTROL, horizon 10; **Tạo task phân tích**. Hoặc chọn task demo đã lưu ở trên.
5. Episodes 30, seed 42; **Chạy BFS / RL và remediation**. Theo dõi run ID/status; mở paths/replay/coverage/remediation và tải artifact.
6. Đổi dataset/task sẽ bỏ kết quả đang xem. Chọn lại task có run đã lưu trong cùng browser để polling đúng run đó. Không có model cũ tự nạp cho task mới.

Lệnh nghiệm thu HTTP có thể chạy lại với **output-dir mới**:

```powershell
python scripts/verify_upload_workflow.py --zip C:\Users\NguyenNhan\Desktop\R2\datasets\A1\E1_ENTERPRISE_MAIN\source\20261016011739_BloodHound.zip --output-dir outputs/upload_acceptance/repeat --entry S-1-5-21-1466586123-1960960237-480500863-1119 --target S-1-5-21-1466586123-1960960237-480500863-1120
```

## Chưa hỗ trợ / giới hạn

- Local/private app, chưa có authentication/multi-user service, resumable multipart upload hoặc background import job. Upload request chờ validation/build; analysis dùng job API persisted hiện có.
- Chưa nhập outer ZIP bốn snapshot, ADsyn, nhiều cặp entry–target, hoặc schema/relationship ngoài subset importer/model hiện có.
- Graph live hiển thị tối đa 40 node/160 edge mỗi viewport; chọn entry để xem lân cận. Graph nguồn/action catalog và planner vẫn dùng toàn bộ dataset.
- Luồng live nằm tại Nguồn dữ liệu với selector riêng. Header và các trang A3 cũ vẫn là saved preview, không tự publish upload vào static export. Không lấy static graph làm graph upload.
- Trình duyệt lưu run ID theo task để resume; không có trang liệt kê toàn bộ lịch sử run hoặc resume Q-table. Dataset/task/job vẫn được server nhận diện sau restart; job đang chạy bị ngắt không tự chạy tiếp.
- SPN removal luôn là mô phỏng trên clone, chưa xác nhận an toàn vận hành. Ticket không phải credential recovery/control; modeled control không phải exploit thực tế. Không có kết luận enterprise/RL superiority từ demo một action.
- 18 đường dẫn ACL-blocked của giai đoạn dọn trước vẫn giữ nguyên, không thuộc thao tác dọn ở giai đoạn upload này.

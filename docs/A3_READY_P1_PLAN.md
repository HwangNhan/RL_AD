# Kế hoạch P1 — Importer và contract snapshot A3

Ngày rà soát: 2026-10-17. Trạng thái: đã được người dùng chốt triển khai P1 và đã hoàn tất code/kiểm thử trên Windows hiện tại. Xem [walkthrough P1](P1_SNAPSHOT_IMPORTER.md) để đọc kết quả thật và giới hạn xác minh WIN03.
Yêu cầu mới được tiếp nhận trong lúc hoàn tất UI Review 2. Tài liệu này không tuyên bố đã có A3 thật hoặc đã hoàn thành 80–85% dự án.

Phần dưới giữ lại kế hoạch và audit trước triển khai; không dùng cột “còn thiếu” trong bảng lịch sử làm trạng thái hiện tại.

## Code đã có và phần cần bổ sung

| Phần | Bằng chứng hiện tại | Việc còn thiếu |
| --- | --- | --- |
| A1 regression | Action model a1-capabilities-v2; bộ golden hiện có | Tiếp tục giữ nguyên, không sửa dataset hay artifact R1 |
| Import ZIP | scripts/import_kap_dataset.py: inventory, kiểm tra đường dẫn, byte copy, giới hạn giải nén | Importer đang gắn KAP/prefix/destination; chưa có CLI snapshot tổng quát |
| Loader/manifest | data/loader.py yêu cầu 7 loại JSON, hỗ trợ 2 loại tùy chọn; data/manifest.py dùng compute_sha256 canonical | Contract snapshot_role, registry và verify ZIP lẫn JSON đầy đủ |
| A3 admission | data/dataset_config.py, readiness.py; phân biệt data/scenario/R1/risk | Chưa có registry cho baseline, acl_abuse, kerberoast, restored |
| Action A3 | a3-domain-auth-v1: user enabled cùng domain kiểm soát trực tiếp; Kerberoast có điều kiện | Chưa phê duyệt a3-capabilities-v1 hay transition ticket/credential riêng |
| BFS | planning.plan: found/unreachable/inconclusive, horizon và tài nguyên; replay dùng transition production | Artifact validation gắn identity và đối chiếu RL đầy đủ ở P3 |
| Semantic diff | So node/edge/action/property, tách volatile, collection_equivalence xét collector/method/version/availability/review | Điều phối 3 cặp snapshot và gate rollback ba trạng thái ở P4 |
| Frontend | Đợt Review 2 sửa mẫu số, R1/risk, bằng chứng, menu | Workflow A3/API và thẻ snapshot mới thuộc P5 |

## Phạm vi P1 đề xuất

1. Tạo `src/rladpath/data/snapshot_manifest.py`: schema có version, validator và read-only registry; tái sử dụng manifest/integrity hiện có. Không tạo bản hashing thứ hai.
2. Tạo `src/rladpath/data/snapshot_importer.py`: kiểm tra ZIP, nhận diện JSON, validate bằng schema production, lưu byte nguyên vẹn và manifest, từ chối overwrite.
3. Tạo `scripts/import_snapshot.py`: CLI Windows, không auto chạy graph/RL, không tự export hoặc đăng ký snapshot chưa duyệt.
4. Tạo template contract dưới `configs/templates/` và hướng dẫn intake. Không tạo SID, SPN, ground truth hay probability giả cho AD Lab.
5. Thêm tests importer/manifest/registry dùng ZIP tổng hợp trong tmp_path. Chỉ đọc ZIP A1 hiện có khi kiểm tra tích hợp, xuất vào thư mục thử nghiệm mới; không gán chúng thành bằng chứng A3 thật.

P1 không đổi environment, action model, Q-learning, API, frontend hoặc semantic diff. Không tiếp tục Phase 2 refactor cũ. Không chuyển sang P2–P6 trong cùng đợt.

## Contract đề xuất

```yaml
schema_version: 1
dataset_id: null
stage: A3
snapshot_role: baseline # baseline | acl_abuse | kerberoast | restored
scenario_id: null
status: placeholder_unreviewed
source_type: null
collection:
  collector_host: null
  collector_account: null
  sharphound_version: null
  collection_methods: null
  utc_started: null
  utc_completed: null
  completeness: pending_review
availability: null
integrity:
  source_zip_name: null
  source_zip_sha256: null
  json_sha256: {}
expected_semantic_changes: []
ground_truth_review: pending_review
```

Template được validate ở chế độ template, không được registry coi là snapshot thu thập. Import thành công chỉ xác nhận tính toàn vẹn/schema; không tự đổi collection thành reviewed_complete, không đạt scenario/risk gate tự động. Tên bốn vai trò là contract kỹ thuật đề xuất, không khẳng định leader đã chốt ground truth.

Manifest sau import tương thích `integrity.json_sha256` đang được loader dùng. Metadata chưa có giữ null/pending_review. Chỉ nhận review từ file người vận hành cung cấp, giữ nguồn gốc và không suy luận collector từ tên ZIP. Registry kiểm tra identity/stage/role và duplicate ID; chỉ dùng config đăng ký rõ ràng, không quét template như dữ liệu.

## Đầu ra và CLI

```text
<output>/
  source/<original ZIP filename>
  json/<original JSON basenames>
  metadata/import_report.json
  manifest.yaml
```

```powershell
python scripts/import_snapshot.py --stage A3 --snapshot acl_abuse --zip C:\Collected\acl_BloodHound.zip --output A3\normalized\acl_abuse
```

`--snapshot` là role, không thay cho dataset identity. CLI có `--dataset-id` tùy chọn; nếu không có, sinh ID từ stage, role và hash ZIP để tránh trộn snapshot cùng vai trò. ID và hash luôn được báo rõ.

Hai chế độ verify đề xuất: với `--zip ... --verify-only` chỉ kiểm tra nguồn, không tạo output; với `--output <snapshot đã import> --verify-only` đọc manifest và đối chiếu ZIP/JSON trên đĩa, phát hiện thiếu/thừa/tamper, không viết lại hash. Tổ hợp tham số mâu thuẫn bị từ chối.

## Invariant importer

- Nguồn chỉ đọc. Bản sao RAW phải có SHA-256 bằng nguồn; JSON giữ nguyên bytes.
- Từ chối traversal, absolute/UNC/drive path, ADS colon, Windows reserved name, symlink/reparse và collision sau chuẩn hóa/case-fold; kiểm tra toàn bộ tên trước khi ghi.
- Không xử lý nested ZIP ngầm. Giới hạn số entry, tổng bytes giải nén và bytes thực đọc được; kiểm tra CRC. Budget hiển thị trong import report, vượt budget báo lỗi rõ.
- Mỗi loại JSON yêu cầu đúng một file; đối chiếu meta.type khi có với loại nhận diện; loại chưa hỗ trợ phải được báo, không bỏ qua im lặng.
- Tái sử dụng REQUIRED_TYPES/OPTIONAL_TYPES và validator hiện tại. Không nới schema A1 để nhận dữ liệu A3 lỗi.
- Validate trước khi xuất bản; staging riêng cùng volume, commit output chỉ khi chưa tồn tại. Lỗi không để snapshot nửa vời được registry nhận diện.
- Không overwrite đích, không sửa/xóa dataset hiện có. Bất kỳ cleanup staging nào phải xác minh đường dẫn nằm trong staging do thao tác đó tạo.

## Test matrix và gate

| Nhóm | Ca bắt buộc | Kết quả mong đợi |
| --- | --- | --- |
| ZIP | Traversal/UNC/drive/ADS, tên reserved, trùng/case collision, symlink, nested ZIP, budget/CRC | Fail, nguồn nguyên vẹn, không xuất snapshot hoàn chỉnh |
| JSON | Thiếu 1/7 loại, trùng loại, malformed JSON, meta.type lệch, schema sai | Fail trước publication |
| Integrity | ZIP/JSON bị sửa, JSON thiếu/thừa, manifest sai hash | verify-only fail, không viết lại manifest |
| Roles | 4 role đúng; role/stage/ID sai; duplicate ID | Chỉ role/identity hợp lệ được nhận |
| Metadata | Collector/times thiếu; template pending; synthetic marker | Giữ pending, không claim reviewed, không xuất hiện như A3 thật |
| Filesystem | Đích đã tồn tại; lỗi giữa chừng; Windows paths có khoảng trắng | Không overwrite, không ảnh hưởng input |
| Tích hợp | Import ZIP fixture → loader production → verify manifest | Đọc được, hash khớp, không sửa A1 |
| Regression | Python, frontend typecheck/lint/test/build; golden hiện có | Pass trên thư mục tmp hợp lệ, artifact R1 không đổi |

Điều kiện hoàn thành P1: lệnh import và cả hai chế độ verify chạy trên Windows; tất cả test mới và regression pass; chưa có dữ liệu thật vẫn rõ pending; không cần sửa loader/action model để mở output đã import hợp lệ. Chưa gọi đây là gate A3 thực nghiệm.

## Những quyết định để dành đúng giai đoạn

- P2 phải đối chiếu proposal a3-capabilities-v1 với a3-domain-auth-v1 đã duyệt. Không rename model để tạo cảm giác semantics đã thay đổi. Việc tách ticket request/credential recovery thành state/action riêng cần thiết kế effect/precondition và migration được duyệt.
- P3 không đồng nhất RL rollout thất bại với unreachable. `same_reachability` chỉ kết luận khi BFS không inconclusive và có định nghĩa so sánh rõ; failed policy là bằng chứng policy, không phải bằng chứng không tồn tại đường.
- P4 chỉ rollback_verified khi collection đủ tương đương và không còn semantic delta ngoài phạm vi được chấp nhận; edge mất do collection thiếu phải inconclusive_collection_mismatch.
- BloodHound validation, SID thật, log thật và risk đo được phải chờ nhóm lab. Không suy ra phần trăm hoàn thiện dự án từ số file đã viết.

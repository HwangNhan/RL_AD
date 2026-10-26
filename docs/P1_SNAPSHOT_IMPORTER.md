# P1 — SharpHound snapshot intake

Hoàn tất code và kiểm thử Windows hiện tại ngày 2026-10-17. Đây là P1 của kế hoạch A3-ready; không phải tiếp tục refactor Phase 2. Chưa chạy trên WIN03 thật và chưa có snapshot A3 thực nghiệm mới được nghiệm thu.

## Task list và phạm vi

- [x] Snapshot contract schema 1, đúng bốn role baseline/acl_abuse/kerberoast/restored.
- [x] Import ZIP, verify ZIP không tạo output, verify snapshot đã import không sửa file.
- [x] Tên file an toàn trên Windows, CRC, duplicate/case collision, symlink/reparse, nested ZIP, số entry/byte budgets.
- [x] Nhận diện JSON bằng filename, đối chiếu meta.type/meta.count nếu có, yêu cầu đủ bảy loại, dùng validator production.
- [x] Source RAW và JSON nguyên byte, hash canonical, import report, staging trước publication, từ chối overwrite.
- [x] Registry read-only từ config chỉ định rõ, phát hiện duplicate ID/manifest/config mismatch; pending bị loại khỏi danh sách đã review.
- [x] Regression, integration đọc ZIP A1, không sửa dataset cũ, không đổi action model/R1/algorithm/frontend/API.
- [x] Sửa packaging loại pytest cache, refactor temp, staging, node_modules, dist, outputs, pyc; tạo gói internal bằng package_a1.py.

## Cách dùng

Chạy tại thư mục repository. Cần Python và các dependencies đã có trong `requirements.txt`; không thêm dependency cho P1.

```powershell
# 1. Kiểm tra nguồn; không tạo thư mục snapshot.
python scripts/import_snapshot.py `
  --stage A3 --snapshot acl_abuse `
  --zip C:\Collected\acl_BloodHound.zip --verify-only

# 2. Import; output phải chưa tồn tại.
python scripts/import_snapshot.py `
  --stage A3 --snapshot acl_abuse `
  --zip C:\Collected\acl_BloodHound.zip `
  --output A3\normalized\acl_abuse

# 3. Đối chiếu lại ZIP, JSON, receipt và schema bằng loader production.
python scripts/import_snapshot.py `
  --output A3\normalized\acl_abuse --verify-only
```

Lệnh trả JSON, exit 0 khi kiểm tra/import thành công, exit 1 khi dữ liệu/IO lỗi, exit 2 khi tham số CLI sai. Không tự chạy graph, RL, export UI hay sửa config đăng ký. `passed: true` chỉ là tính toàn vẹn/schema, không phải gate A3 được nghiệm thu.

`--snapshot` là role. ID mặc định `A3_<ROLE>_<16 ký tự đầu SHA-256 ZIP>`; có thể cung cấp `--dataset-id`. Registry kiểm tra trùng ID không phân biệt hoa/thường, kể cả ID pending. Nhiều snapshot cùng role được phép nếu khác identity; một lần thu không ghi đè lần thu trước.

Output mặc định theo đối số người vận hành:

```text
<snapshot>/
  source/<original ZIP basename>
  json/<original JSON basenames>
  metadata/import_report.json
  manifest.yaml
```

JSON trong thư mục con của ZIP được đưa về `json/` mà giữ nguyên basename/bytes; receipt giữ đường dẫn member gốc. Va chạm sau flatten bị từ chối. Optional types `sites`, `siteservers` được validate; đúng bảy loại bắt buộc của loader hiện tại. File ngoài loại được hỗ trợ và nested ZIP bị từ chối rõ ràng.

Importer từ chối output trong `datasets/` và `raw/` được bảo vệ của repository; dùng `A3/normalized/` hoặc một thư mục mới ngoài input. Đây là quy tắc của công cụ intake, không yêu cầu di chuyển/sửa dataset A1. Nếu process bị dừng cưỡng bức, staging có thể còn, nhưng chưa được publish và không tự xuất hiện trong registry; không tự xóa staging của thao tác khác.

## Collector và metadata

Tùy chọn `--metadata <file.yaml>` nhận scenario_id, collection, availability, expected_semantic_changes. Chỉ cung cấp thông tin có bằng chứng, thời gian UTC phải là chuỗi ISO 8601 có timezone, ví dụ chuỗi kết thúc bằng Z. collection_methods là list tên phương thức. Không dùng tên ZIP để suy đoán collector.

Template đầy đủ: `configs/templates/a3_snapshot.pending.yaml`. Template có dataset_id và hash null, status placeholder_unreviewed nên không được coi là snapshot đã thu. Không truyền nguyên template làm `--metadata` (template có identity/status/integrity ngoài phạm vi metadata).

Ví dụ file metadata tối thiểu khi chưa có thông tin:

```yaml
scenario_id: null
collection:
  collector_account: null
  collector_host: null
  completeness: pending_review
availability: null
expected_semantic_changes: []
```

Mọi import có status, collection.completeness và ground_truth_review là pending_review. Metadata không được override identity, hash hoặc nâng review status. Manifest có thêm `integrity.import_report_sha256` để phát hiện receipt bị sửa; production manifest loader vẫn dùng `integrity.json_sha256` như trước.

Review metadata trong manifest có thể được cập nhật sau intake khi có bằng chứng. Verify kiểm tra cấu trúc của metadata nhưng không chứng minh giá trị collector/ground truth là thật. ZIP/JSON/report và identity được đối chiếu với nhau; hash không phải chữ ký chống người sửa đồng bộ tất cả file. Nên lưu SHA-256 ZIP gốc ngoài snapshot theo quy trình nhóm.

## Registry

`load_snapshot_registry(config_paths, root, include_pending=False)` chỉ đọc các config được truyền rõ ràng; không tự quét thư mục/template. Config dùng contract production đã có: dataset_id, stage A3, dataset_dir, manifest, output_dir, tùy chọn snapshot_role phải khớp manifest. `dataset_dir` phải trỏ đúng `<snapshot>/json`; manifest phải là `<snapshot>/manifest.yaml`.

- Mặc định trả về các snapshot khai báo reviewed_complete với metadata review bắt buộc.
- `include_pending=True` dùng để xem danh sách intake đang chờ; không đổi trạng thái hoặc cấp phép thực nghiệm.
- Không auto tạo config trong `configs/datasets/`, không bật ui_export. Việc nối registry này vào API/UI thuộc P5.
- Khai báo review bằng tay không thay cho preflight scenario/BloodHound ở P3/P7.

## Resource budget

Default: 512 entry ZIP (gồm directory), 128 MiB ZIP, 128 MiB tổng bytes giải nén, 64 MiB mỗi member. Kiểm tra cả kích thước khai báo và bytes thực đọc. Không dùng `extractall`.

Các flag `--max-entries`, `--max-archive-bytes`, `--max-uncompressed-bytes`, `--max-member-bytes` nhận số nguyên dương. Khi đã chủ động import với budget cao hơn, cung cấp cùng budget cho verify-only. P1 chưa chạy benchmark dataset lớn/ADSynth. JSON được nạp trong RAM dưới budget, chưa phải streaming parser cho dữ liệu lớn.

## Bằng chứng kiểm thử

| Kiểm tra | Exit / kết quả |
| --- | --- |
| Test-first module P1 chưa có | Exit 1, ModuleNotFoundError như dự kiến |
| Packaging regression bổ sung `.pytest_temp` và temp refactor | Exit 1 trước fix; pass sau fix |
| `python -m pytest -q` | Exit 1, lỗi quyền WinError 5 tại `.pytest_temp` có sẵn |
| `python -m pytest -q --basetemp=outputs/tp1final` | Exit 0; **290 passed** (226 cũ + 64 mới) |
| Frontend `npm.cmd run typecheck` | Exit 0 |
| Frontend `npm.cmd run lint` | Exit 0 |
| Frontend `npm.cmd run test` | Exit 0; **61 passed** |
| Frontend `npm.cmd run build` | Exit 0 |
| Ba CLI mode trực tiếp qua PowerShell hiện tại | Đều exit 0 |
| So hash với checkpoint cuối P0 | 220 file inputs không đổi |

Test bổ sung bao phủ path traversal/absolute/UNC/drive/ADS/reserved name, case/flatten collision, duplicate member, symlink, nested ZIP, CRC, entry/byte budget, thiếu/trùng loại, malformed JSON, meta mismatch, schema sai, optional types/BOM, hash tamper, JSON+manifest cùng sửa nhưng lệch RAW, no-overwrite/publication race, lỗi ghi giữa chừng, protected datasets, metadata review bypass, role/stage/ID/status và registry mismatch.

Integration dùng ZIP E1 A1 thật đang có, **chỉ đọc nguồn và import vào thư mục thử nghiệm mới**. Test khẳng định ZIP nguồn/bản sao cùng hash và JSON cùng bytes; loader production đọc thành công. Dùng nhãn A3 trong bản thử để kiểm tra contract không làm E1 trở thành A3 thực nghiệm. Thư mục này nằm dưới outputs, không được auto đăng ký/export hay đưa vào release.

Logs: `outputs/p1_snapshot_20261017/` gồm python_checks.json, python_final_check.json, python_final.log, frontend_checks.json, các log frontend, cli_checks.json, cli_1/2/3.json và protected_inputs.json. Không tuyên bố pytest mặc định đã pass.

## Gói bàn giao

```powershell
python scripts/package_a1.py --mode internal-research `
  --output outputs/releases/RL-ADPath_P1_20261017_internal.zip
```

Đích phải chưa tồn tại. Internal giữ raw/dataset và frontend export nội bộ; không phải gói public. Public-demo vẫn chỉ có ToyGraph đã sanitize. Không ZIP trực tiếp cả workspace.

## File của đợt P1

Mới: `src/rladpath/data/snapshot_importer.py`, `snapshot_manifest.py`; `scripts/import_snapshot.py`; `configs/templates/a3_snapshot.pending.yaml`; `tests/snapshot_test_support.py`, `test_snapshot_importer.py`, `test_snapshot_manifest.py`, `test_import_snapshot_cli.py`; tài liệu này.

Sửa: `src/rladpath/data/integrity.py` tách hashing stream dùng chung, giữ kết quả hàm hash file cũ; `scripts/package_a1.py` và `tests/test_package_modes.py` cho exclusions; `docs/A3_READY_P1_PLAN.md`, `docs/A3_STATUS.md` cho trạng thái hiện hành.

## Gate tiếp theo

Code và regression P1 đã đạt trên Windows hiện tại. Người vận hành cần chạy ba lệnh trên WIN03 với ZIP nguồn được bàn giao để xác minh Python/dependencies/quyền đĩa tại máy đó; phiên làm việc này không có truy cập WIN03 nên không ghi gate ấy là đã pass.

Không triển khai P2–P6 trong đợt này. `a3-domain-auth-v1` và `a1-capabilities-v2` giữ nguyên. P2 cần thiết kế ticket request/credential recovery/control effect trước khi code; SID thật, ground truth, BloodHound/log và kết luận rollback vẫn chờ dữ liệu/review thực.

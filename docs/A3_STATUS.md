# Trạng thái A3 và phạm vi mô hình

Đây là tài liệu trạng thái hiện hành; báo cáo cũ là bằng chứng tại thời điểm được viết. Refactor dừng tại Phase 1. Đợt P0 chỉ sửa hợp đồng tiếp nhận, readiness, export và semantics authenticated user đã được người dùng chốt.

Cập nhật 2026-10-17: P1 intake đã có importer ZIP, snapshot manifest, registry đọc config đăng ký rõ ràng và hai chế độ verify-only. Đã kiểm thử trên Windows hiện tại, chưa chạy trên máy WIN03 thật. Xem [P1_SNAPSHOT_IMPORTER.md](P1_SNAPSHOT_IMPORTER.md). P1 này là giai đoạn A3-ready, khác Phase 1 refactor đã đóng băng.

| Hạng mục | Đã có / đã kiểm chứng | Giới hạn |
|---|---|---|
| Loader, manifest, schema | Regression historical và fixture | Chưa xác minh snapshot A3 thật |
| P1 importer / registry | ZIP an toàn, giữ nguyên byte, hash, schema production, atomic publication trên Windows, pending review | Không auto đăng ký UI/API, không tự xác nhận collection hay ground truth; WIN03 cần smoke riêng |
| Tiếp nhận A3 | CLI/API/readiness dùng chung validation config và manifest identity | Stage A3 không tự chứng minh collection reviewed |
| Graph/action/R1 | NetworkX, control-set transition, BFS, Q-learning, Dijkstra trong analysis | Quyền quan sát khác modeled effect; objective thuật toán khác nhau |
| Authenticated user | Model `a3-domain-auth-v1`; cùng domain, enabled, kiểm soát trực tiếp, domain SID đối chiếu được | Kerberoast giả định credential recovery; không chứng minh khai thác |
| A1/KAP | Giữ model `a1-capabilities-v2` | Chỉ functional/integration evidence |
| Session | Quan hệ quan sát và action có điều kiện | Session không chứng minh có credential dùng được |
| GPO | Import object | Chưa có GPO abuse transition; cần thiết kế riêng nếu leader yêu cầu |
| Readiness | Data valid → scenario config valid → expectation verified trong horizon → R1 ready | Inconclusive không phải unreachable; không có risk vẫn có thể chạy R1 |
| Risk experiment | Profile có scope/review, collection reviewed, scenario đúng, ít nhất hai đường đến cùng mục tiêu | Không gán probability/effort để vượt gate; pending đến khi có bằng chứng |
| FastAPI/React | Local API, jobs, đồ thị, đường đi và báo cáo đã có | Không phải public deployment; file export lab cũ vẫn private |
| Choke point/remediation | Ranking tập đường, graph clone, đánh giá tác động mô hình | Theo source–target đã khai báo, không phải risk toàn tổ chức |
| Public demo | Package riêng sanitized ToyGraph | Không chia sẻ nguyên frontend/public export lab |
| A3 collection | Chưa có snapshot mới đã nghiệm thu | Leader chưa chốt scenario/identities; đọc A3_INTAKE_CONTRACT.md |
| WEF | Thu log song song | Không chặn graph intake; log-based claims phải có log thật |
| ADSynth/Neo4j mở rộng | Hoãn | Không thuộc P0 |

## Lệnh kiểm tra khi đã có config và dữ liệu thật

```powershell
python scripts/preflight_dataset.py --dataset-config configs/datasets/<snapshot>.yaml --scenario-files configs/scenarios/<scenario>.yaml --require-r1-ready
```

Không chạy lệnh bằng placeholder. Config A3 cần dataset_id, stage A3, dataset_dir, manifest, output_dir; version mặc định là a3-domain-auth-v1. Manifest phải trùng dataset_id/stage và đủ SHA-256 JSON. Dùng ObjectIdentifier thật cho entry/target; không chọn collector làm mặc định.

`research_ready` giữ ý nghĩa gate thí nghiệm risk để compatibility; dùng `gates.r1_ready` cho kiểm tra R1. Readiness report schema tăng lên 2. Planner phải khớp expected_reachable và expected_actions; sai kỳ vọng bị chặn tại gate. Các lệnh train hiện có không tự chạy preflight: nhóm phải chạy gate trước training. Đây là checklist có thể kiểm tra bằng CLI, chưa phải workflow tự động end-to-end.

Export private yêu cầu ui_export true cho mọi dataset. Danh sách CONFIGS chỉ giữ nhãn/thứ tự; không còn tự cấp quyền export. Visibility public của config lab không làm nó thành dữ liệu được chia sẻ; public package vẫn chỉ ToyGraph sanitized. Không sửa role/visibility E1 trong đợt này; E1 không phải snapshot A3 đã được chấp thuận.

# Audit A3 (chỉ đọc)

- **Cách quét:** `scripts/r3_probes/rl_release_uat_a3_audit.py`, quét `src`, `frontend/src`, `frontend/integration`, `frontend/public`, `tests`, `scripts`, `configs`, `schemas`, `docs`.
- **Từ khóa:** `A3`, `a3_`, `a3-` (trừ `a3-capabilities`, `a3-domain`), tên ZIP A3, `a1_results`, `ACL Abuse`, `acl_abuse`, `Kerberoast demo`.
- **Danh sách đầy đủ từng file và nhóm:** `a3_audit_index.json` (168 file).
- **Thời điểm:** làm xong audit rồi mới di chuyển file.

## Kết quả phân loại

| Nhóm | Số file | Xử lý |
|---|---:|---|
| `ACTIVE_A3_ONLY` | 3 file code + dữ liệu demo bên dưới | Retire |
| `GENERIC_SHARED` | 9 | Giữ |
| `LEGACY_V22_DEPENDENCY` | 105 | Giữ, chỉ ghi chú |
| `HISTORICAL_EVIDENCE` | 31 | Giữ |
| `UNCERTAIN` | 20 | Giữ |

Chỉ mục chỉ quét mã nguồn và cấu hình. Dữ liệu trong `outputs/` và `A3/` được phân loại riêng ở các mục dưới.

## A. `ACTIVE_A3_ONLY` (retire)

Toàn bộ đều do giai đoạn `rl_final_integration_v1` tạo cho demo A3.

| Mục | Vì sao chỉ phục vụ A3 |
|---|---|
| `scripts/rl_final_demo_run.py` | Chỉ upload và chạy các ZIP A3 |
| `scripts/rl_final_demo_audit.py` | Chỉ gắn nhãn kịch bản ACL/Kerberoast của A3 |
| `frontend/src/test/fixtures/grounded_v2_acl.json` | Fixture chứa kết quả ACL của A3 |
| `demo/data_root/` | Bản sao 2 ZIP A3, cache Q và 4 lượt phân tích của demo A3 |
| `demo/DEMO_CHECKLIST.md`, `demo/DEMO_FALLBACK.md` | Checklist và fallback của demo A3 |
| `demo/demo_runs.json`, `demo/demo_*_export.*`, `demo/screenshots/` | Kết quả và ảnh của demo A3 |

**Giao diện:** `/grounded` và `/rl-final-results` không có chữ A3 nào, menu cũng không có mục A3. UAT trình duyệt kiểm tra điều này. Vì vậy không có UI text nào phải sửa.

## B. `GENERIC_SHARED` (không xóa)

| Mục | Ghi chú |
|---|---|
| `a3-capabilities-v2` | Tên action model dùng chung cho **mọi** dataset upload; chỉ trùng chữ "A3" |
| `src/rladpath/data/*`, `api/intake.py`, `graph/`, `actions/`, `domain/capabilities.py` | Parser SharpHound, dựng graph, GenericAll/WriteDacl/AddMember/SPN/Kerberoast |
| `env/attack_path_env.py`, `risk*.py`, `model_context.py` | Môi trường và mô hình dùng chung |
| `grounded_analysis_v1.py`, `grounded_v2_api.py` | Không có logic riêng cho A3; chỉ kiểm tra tên action model. ZIP nào hợp lệ cũng được xử lý như nhau |

## C. `LEGACY_V22_DEPENDENCY` (không xóa, chỉ ghi chú)

| Mục | Ghi chú |
|---|---|
| `service.py` dòng 414–451, 2537, 2658 | Chính sách tạm dừng train A3 và bảo vệ snapshot A3 của luồng V2.2 |
| `unified_v22.py` (`training_policy`) | Luồng V2.2 không train trên A3; giữ nguyên |
| `configs/scenarios/a3_*.yaml` (5 file) | Có test và script cũ đọc |
| `frontend/src/pages/Review2Page.tsx`, `EvidencePage.tsx`, `Review2Readiness.tsx`, `CheckpointCSection.tsx`, `PaperEvidenceSection.tsx`, `QualityNotice.tsx`, `DataSourcesPage.tsx`, `UploadWorkspace.tsx`, `LegacyAnalysisWorkspacePage.tsx`, `utils/display.ts` | Trang Review 2 và trang cũ; nội dung là lịch sử của giai đoạn trước |
| `tests/test_a3_*.py`, `frontend/src/test/a3-context.test.ts`, `frontend/integration/current-a3.test.ts` | Test lịch sử; không xóa để giảm số lỗi |
| `scripts/build_a3_*.py`, `run_a3_*.py`, `survey_a3_tasks.py`, `register_a3_real_v2.py`, `verify_a3_v2_bundle.py`, `run_v2_a3.py` | Script của giai đoạn trước, không thuộc demo hiện tại |

## D. `HISTORICAL_EVIDENCE` (không xóa, không sửa)

| Mục | Ghi chú |
|---|---|
| `A3/A3_REAL_V2_COMPLETE_20261023/` | Dữ liệu lab gốc; 6 ZIP được hash trong `integrity_before.json` và kiểm lại |
| `outputs/v2/a3_snapshots/` | Snapshot lịch sử |
| `configs/archive/*`, `configs/amendments/*`, `docs/*` | Cấu hình đã lưu trữ và tài liệu lịch sử |
| `R3_LOG.md`, các báo cáo có nhắc A3, `demo/DATASET_AUDIT.md`, `demo/dataset_audit.json` | Giữ nguyên; `FINAL_INTEGRATION_HANDOFF.md` vẫn mô tả demo A3 như lịch sử |

## E. `UNCERTAIN` (không xóa)

20 file, gồm:
- `configs/templates/a3_snapshot.pending.yaml`, `configs/v2_action_risk_a3.yaml`, `configs/evaluation/*`
- `scripts/export_ui_results.py`, `scripts/import_snapshot.py`, `scripts/rebuild_registry.py` và các script khác

Bộ quét bắt được chúng nhưng tôi không chắc phạm vi sử dụng, nên giữ nguyên.

**`frontend/src/pages/SystemInfoPage.tsx`:** có dòng ghi "/data/a1_results.json". File này hiện không có trong `frontend/public/data/`. Route `/settings` không nằm trong menu. Đây là trang cũ, nên tôi không sửa trong lượt này và ghi lại để anh/chị quyết định.

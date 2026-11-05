# Bàn giao — rl_release_uat_v1

**Trạng thái:** hoàn tất, dừng chờ duyệt. **Kết luận:** `READY_WITH_KNOWN_LIMITATIONS` (`RELEASE_READINESS.md`).

Không train lại holdout, không tuning, không đổi C5 / reward / transition / Dijkstra / Greedy, không đổi số liệu luận văn, không sửa hash cũ, không khôi phục BFS, không commit/push, không sửa git config.

## Kết quả

| Hạng mục | Kết quả |
|---|---|
| UAT HTTP | 120/120 |
| UAT trình duyệt tương tác | 50/50 |
| Backend toàn bộ | 2.450 pass, 149 fail, 49 error; 0 test ID lỗi mới |
| Frontend toàn bộ | 383/383; tsc, eslint, build sạch |
| Integrity | Bằng chứng 26/26, khóa cũ 32/32, lõi C5/baseline 8/8, bảng/hình 35/35, tài liệu luận văn 5/5, ZIP A3 6/6: không đổi |
| A3 | 83 file đã retire bằng cách di chuyển, khôi phục được |
| Process mồ côi | Không có |

## Tài liệu

| File | Nội dung |
|---|---|
| `DEMO_RUNBOOK.md`, `PRE_DEMO_CHECKLIST.md`, `POST_DEMO_CLEANUP.md`, `TROUBLESHOOTING.md` | Chạy và xử lý sự cố demo |
| `UAT_REPORT.md`, `TEST_REPORT.md`, `UAT_FIXES.md` | Kết quả và 15 lỗi đã sửa |
| `RELEASE_READINESS.md` | Kết luận và hạn chế |
| `A3_RETIREMENT_AUDIT.md`, `A3_RETIREMENT_REPORT.md`, `A3_RETIREMENT_MANIFEST.jsonl`, `a3_audit_index.json` | Audit và retire A3 |
| `UAT_DATASET_AUDIT.md`, `uat_dataset_audit.json` | Chọn dataset |
| `PRE_FLIGHT.md`, `RUNTIME_LOG.md`, `integrity_before.json`, `integrity_after.json` | Vận hành và integrity |
| `uat_http_final.json`, `uat_browser_final.json`, `screenshots/`, `test_lists/` | Dữ liệu chi tiết |
| `uat_http_before_fixes_on_a3_lab_zip.json` | Hồ sơ lượt đầu trước khi sửa lỗi, chạy trên ZIP cùng lab A3; **không** phải kết quả UAT |

## Code đã đổi

| File | Loại |
|---|---|
| `src/rladpath/api/grounded_v2_api.py`, `src/rladpath/experiment_v2/grounded_analysis_v1.py` | Sửa |
| `frontend/src/services/grounded-v2.ts`, `components/grounded/GroundedResultView.tsx`, `pages/GroundedAnalysisPage.tsx`, `pages/RlFinalResultsPage.tsx`, `components/layout/Layout.tsx` | Sửa |
| `tests/test_grounded_v2_integration.py`, `frontend/src/test/grounded-v2.test.tsx`, fixture `rl_final_results.json` | Sửa |
| `frontend/src/test/fixtures/grounded_v2_generic.json` | Mới |
| `scripts/rl_final_integration_build.py` | Sửa một dòng, bỏ qua file đã retire |
| `scripts/r3_probes/rl_release_uat_*.py`, `rl_release_uat_browser.mjs` | Mới |

Không sửa `service.py` hay file bị khóa hash nào trong lượt này.

## Chạy lại UAT

```powershell
python scripts/r3_probes/rl_release_uat_http.py final <thư mục tạm>
node scripts/r3_probes/rl_release_uat_browser.mjs final <thư mục tạm>
python scripts/r3_probes/rl_release_uat_integrity.py after
```

## Khôi phục A3 (nếu cần)

`python scripts/r3_probes/rl_release_uat_retire_a3.py restore`

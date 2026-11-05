# Báo cáo bộ test active-release

**Kết quả: pass 100% trên Windows.** Backend 175 pass, 1 skip, 0 fail. Frontend 21/21 trong profile; toàn bộ 394/394.

## Lệnh

```
python scripts/run_grounded_release_tests.py              # backend, rồi frontend
python scripts/run_grounded_release_tests.py --backend
python scripts/run_grounded_release_tests.py --frontend
```

Lệnh này đặt `scripts/` vào đường dẫn và dùng thư mục tạm mới. `python -m pytest -m grounded_release --basetemp=<thư mục khác>` cũng chạy được: 175 pass, 1 skip, 2.550 deselected. Trên máy này phải có `--basetemp`, vì `.runtime/pytest` bị từ chối quyền.

## Phạm vi

| Thành phần | Test |
|---|---|
| `grounded_v2_api`, `grounded_analysis_v1`, Q cache, history, export | `test_grounded_v2_integration.py`, `test_grounded_release_flow.py` |
| Integrity | `test_grounded_release_integrity.py` |
| Retry, process identity | `test_grounded_release_portability.py` |
| `reward_grounded_v2` | `test_reward_grounded_v2.py` |
| `grounded_transition_v2` | `test_grounded_transition_v2.py` |
| `grounded_q_trainer_v2`, `grounded_exact_eval_v2` | `test_grounded_policy_fairness_v2.py`, `test_grounded_telemetry_v2.py` |
| `traditional_baselines_v1` | `test_traditional_baselines_v1.py` |
| `choke_ranking_v1` | `test_choke_ranking_v1.py`, `test_choke_ranking_advantage_v1.py` |
| `/grounded`, `/rl-final-results` | `grounded-v2.test.tsx`, `demo-mode.test.tsx` |

Marker gắn trong `tests/conftest.py` theo tên file; không sửa từng file test lịch sử.

`test_grounded_pilot_v2.py` không thuộc profile vì kiểm tra pipeline pilot, không phải đường cuối; nó vẫn chạy trong full suite.

## Kết quả

| Bước | Trước khi sửa | Sau khi sửa |
|---|---:|---:|
| Backend grounded | 149 pass, 1 skip (9 file cũ) | **175 pass, 1 skip** (profile mới) |
| Test mới | | 47: integrity 23, portability 22, flow 2 |
| Vitest toàn bộ | 383/383 | **394/394** |
| TypeScript, ESLint, build | Đạt, đạt, chưa chạy | **Đạt, đạt, đạt** (exit 0) |
| Python compile | | **587 file, 0 lỗi** |
| Trình duyệt Edge thật | | **32/32** |

Hai con số backend không so trực tiếp được, vì khác tập file.

**Test bị skip:** có từ trước, là kiểm tra từ chối thư mục symlink; tạo symlink trên Windows cần quyền admin. Không phải skip mới. Nhánh đó vì vậy chưa được kiểm tra trên máy này.

## Luồng API đã kiểm

`test_upload_analysis_cache_history_export_and_evidence`, qua HTTP thật, **trainer giả**: upload → endpoints → analysis (cache miss) → analysis (cache hit, không train lại) → history → export JSON, CSV, MD → bằng chứng cuối.

## Train trong test: cần biết

Brief yêu cầu không chạy episode mới, đồng thời yêu cầu chạy test có sẵn. Hai điều này giao nhau ở đây:

- **Test mới của lượt này không train;** trainer được mock.
- **Test có sẵn vẫn train trên fixture.** `test_end_to_end_zip_to_grounded_analysis_with_cache_hit` chạy C5 thật 50.000 episode trên ZIP tổng hợp một bước. Các test khác dùng fixture `small` với 400 episode. Chúng chạy ở mọi lần chạy bộ test trong lượt này.
- Những lần train đó chỉ trên dữ liệu kiểm thử, ghi vào thư mục tạm. Không dùng ADSynth, không dùng holdout, không dùng A3, không ghi vào bằng chứng.

## Phân loại lỗi

| Nhãn | Số lượng | Ghi chú |
|---|---:|---|
| `ACTIVE_RELEASE_FAILURE` | **0** | |
| `LEGACY_HISTORICAL_FAILURE` | 198 ID, cộng 1 lỗi teardown | `FULL_REGRESSION_REPORT.md` |
| `PLATFORM_SPECIFIC_FAILURE` | 0 đo được | **Linux chưa chạy.** Audit ghi 11 lỗi trên Linux; xem `PORTABILITY_REPORT.md` |

## Giới hạn

- Mới chạy trên Windows; máy này không có Linux hay WSL.
- `demo-mode.test.tsx` chạy trên jsdom, không đo được layout thật. Tràn ngang được đo bằng `scripts/r3_probes/grounded_hardening_browser.mjs` (không thuộc lệnh trên).

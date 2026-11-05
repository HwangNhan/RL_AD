# Báo cáo enforce SHA-256

**Kết quả:** đã đóng lỗ hổng audit nêu. Sửa đồng thời plan và freeze với giá trị giống nhau giờ bị chặn. Test: 23/23 pass.

## Trước và sau

| Tình huống | Trước | Sau |
|---|---|---|
| Sửa `plan.yaml` và freeze cùng lúc, giá trị vẫn khớp nhau | **Vẫn chạy, vẫn gọi là C5** | Bị chặn, HTTP 409 |
| Chỉ thêm comment vào file cấu hình | Vẫn chạy | Bị chặn |
| Sửa reward profile | Vẫn chạy | Bị chặn |
| Sửa cả file bằng chứng lẫn manifest cho khớp | Trang kết quả vẫn trả số | Bị chặn, HTTP 409 |
| Sửa file trong manifest mà trang không đọc | Không phát hiện | Bị chặn, HTTP 409 |
| Thiếu file bằng chứng | Lỗi 500 | HTTP 409 |
| Sửa file hình | Vẫn trả hình | Bị chặn, HTTP 409 |

## Allowlist duy nhất

`src/rladpath/experiment_v2/grounded_release_lock.py`. Module chỉ đọc file; một test kiểm tra mã nguồn của nó không gọi hàm ghi nào.

| Giá trị | SHA-256 | Nguồn |
|---|---|---|
| `final_evaluation_v1/plan.yaml` | `578ceb28…` | `FINAL_EVIDENCE_MANIFEST.json` |
| `configs/grounded_v2_c5_freeze.yaml` | `e499e2b5…` | `FINAL_EVIDENCE_MANIFEST.json` |
| `configs/reward_profile_rigaki_goel_v1.yaml` | `2f12852b…` | `FINAL_EVIDENCE_MANIFEST.json` |
| `FINAL_EVIDENCE_MANIFEST.json` | `f3e08185…` | `final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json` |
| 18 file hình `.png`, `.svg` | | `final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json` |

Các SHA được lấy từ bản ghi có sẵn, không tính từ file hiện tại. Không có SHA cũ nào bị thay. Một test đối chiếu lại allowlist với hai bản ghi này.

Code chỉ đọc ba file cấu hình trên, nên allowlist cấu hình gồm đúng ba file.

## Điểm kiểm tra

| Trước khi | Nơi kiểm | Nếu sai |
|---|---|---|
| Khởi động analysis | `start_analysis`, trước khi tạo thư mục hay worker | HTTP 409 `GROUNDED_CONFIG_INTEGRITY_MISMATCH` |
| Chạy analysis | `frozen_config()`, bước đầu của worker | Job `failed`, cùng mã lỗi |
| Đọc Q cache | `train_or_load()` | Không đọc cache |
| Train | `train_or_load()`, kiểm lại sau cache miss | Không train |
| Trả bằng chứng | `_verified_evidence()`: manifest, rồi cả 26 file | HTTP 409 `evidence_changed` |
| Trả hình | `rl_final_figure()` | HTTP 409 `evidence_changed` |

Bằng chứng giữ mã `evidence_changed` vì tài liệu vận hành và `TROUBLESHOOTING.md` đã dùng mã này.

## Nội dung lỗi

```json
{"detail": {"code": "GROUNDED_CONFIG_INTEGRITY_MISMATCH", "message": "…",
  "mismatches": [{"file": "configs/grounded_v2_c5_freeze.yaml", "expected": "e499e2b5…", "actual": "…"}]}}
```

Chỉ dùng đường dẫn tương đối trong repo. `actual` là `null` khi không đọc được file. Lịch sử và kết quả cũ vẫn mở được khi cấu hình sai; chỉ công việc mới bị chặn.

## Test bắt buộc (`tests/test_grounded_release_integrity.py`)

Mọi thao tác sửa file chỉ làm trên bản sao trong thư mục tạm.

| Yêu cầu | Test |
|---|---|
| File đúng hash chạy được | `test_correct_files_pass_and_the_config_still_loads` |
| Sửa freeze, sửa plan bị chặn | `test_any_tampered_config_file_is_blocked` (3 file) |
| Sửa cả plan và config, giá trị giống nhau | `test_plan_and_freeze_changed_together_with_equal_values_are_still_blocked` |
| Không dùng Q cache khi hash sai | `test_analysis_with_a_wrong_config_hash_reads_no_cache_and_trains_nothing`, `test_config_changed_after_the_first_check_still_blocks_cache_and_training` |
| Evidence sai trả 409 | `test_changed_evidence_file_returns_409_with_details` và 3 test liên quan |
| Không tự ghi SHA mới | `test_a_failed_check_writes_nothing`, `test_the_lock_module_has_no_way_to_write` |

## Giữ nguyên

`config_sha256` và công thức khóa cache không đổi, nên cache Q cũ vẫn dùng được. Một test xác nhận `files` trùng allowlist. Kiểm tra giá trị `frozen_config_violated` vẫn giữ làm lớp thứ hai.

## Giới hạn

1. **Sửa chính allowlist trong source thì qua được.** Đây là kiểm tra toàn vẹn của release, không phải chống kẻ tấn công có quyền sửa code.
2. **Module RL không nằm trong cổng analysis.** Trang kết quả kiểm cả các module đó (trong 26 file), nhưng `start_analysis` chỉ kiểm cấu hình, theo đúng phạm vi brief.
3. **Xuống dòng:** máy này có `core.autocrlf=true`, trong khi file YAML đang là LF. Bản clone mới trên Windows có thể đổi xuống dòng và bị chặn với lỗi này. Đó là chặn đúng về kỹ thuật nhưng gây trở ngại. Repo chưa có `.gitattributes`; cần thử trước khi đóng gói bằng clone.

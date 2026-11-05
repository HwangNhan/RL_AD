# Báo cáo full backend regression

**Kết quả: 0 lỗi logic mới; 0 lỗi lịch sử biến mất. Tuy nhiên lần chạy thường cho 199 ID lỗi, nhiều hơn mốc 198 đúng 1 ID.** Không sửa test lịch sử nào.

Lệnh: `python -m pytest tests -q --basetemp=<ngoài repo>`, trên Windows.

| Lần chạy | Pass | Fail | Error | Skip | ID lỗi | Mới | Mất |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mốc cũ (`release_uat_v1`) | 2.450 | 149 | 49 | | 198 | | |
| Lần 1, sau khi sửa | 2.497 | 149 | 50 | 30 | 199 | 1 | 0 |
| Lần 2, sau khi sửa | 2.497 | 149 | 50 | 30 | 199 | 1 | 0 |
| Lần 3, ép GC sau mỗi test | 2.497 | 149 | **49** | 30 | **198** | **0** | 0 |

Số pass tăng 47 đúng bằng số test mới.

## ID mới

`tests/test_auto_analysis_api.py::test_a_tampered_frozen_configuration_fails_closed`, lỗi ở **teardown**:

```
PytestUnraisableExceptionWarning: ... Popen.__del__
ResourceWarning: subprocess … is still running
```

**Đã kiểm chứng:**
- Thân test pass. Lỗi là cảnh báo khi GC giải phóng một đối tượng `Popen` của test khác, gán vào test đang chạy lúc đó. `pytest.ini` biến cảnh báo thành lỗi.
- Lặp lại 2/2 lần chạy full thường, nên **không phải ngẫu nhiên**.
- Chạy riêng module 3 lần: test này pass. Chỉ chạy các module đứng trước: cũng không tái hiện.
- Ép `gc.collect()` sau mỗi test (plugin chẩn đoán, không nằm trong repo): lỗi biến mất, còn đúng 198 ID.
- Không còn tiến trình `rladpath` nào sau các lần chạy.

**Suy luận, chưa chứng minh trực tiếp:**
- Module này chạy trước mọi test grounded, nên đối tượng `Popen` không xuất phát từ đường code tôi sửa.
- Thay đổi của lượt này (thêm import, thêm test) có thể đã dịch thời điểm GC, làm cảnh báo cũ rơi vào một test đang pass thay vì một test vốn đã fail.

**Chưa biết:** test nào tạo `Popen` đó, vì tracer không ghi được đối tượng nào khi GC chạy đều. Cũng chưa chạy lại full suite trên code trước khi sửa trong lượt này, nên không có đối chứng trực tiếp.

**Phân loại:** `LEGACY_HISTORICAL_FAILURE`, kèm ghi chú trên. Không thêm vào danh sách 198 và không sửa test. Đề xuất cho sau này: các test V2.2 cần dọn worker của chúng.

## Phân loại

| Nhãn | Số ID | Ghi chú |
|---|---:|---|
| `ACTIVE_RELEASE_FAILURE` | **0** | Không có ID lỗi nào trong 11 module của profile |
| `LEGACY_HISTORICAL_FAILURE` | 198 + 1 | Trùng danh sách `release_uat_v1/test_lists/historical_failing_ids_198.txt` |
| `PLATFORM_SPECIFIC_FAILURE` | 0 đo được | Linux chưa chạy |

## Các file có nhiều lỗi lịch sử nhất

| File | ID |
|---|---:|
| `test_parser_v3_reconciliation.py` | 21 |
| `test_task_evidence_reuse.py` | 19 |
| `test_label_task_deadline.py` | 18 |
| `test_a3_real_v2_registry.py` | 11 |
| `test_auto_analysis_terminal.py` | 11 |
| `test_auto_worker_lifecycle.py` | 11 |
| `test_auto_analysis_api.py` | 7, cộng 1 ID mới |
| `test_performance_equivalence.py`, `test_v22_historical_baseline.py`, `test_v22_unified.py` | 7 mỗi file |

Theo các báo cáo trước, phần lớn đến từ hash gate của V2.2 và registry A3 không còn trong workspace.

## Khuyến nghị về cách nói

Không nói "toàn bộ test backend đều pass". Nói: bộ test active-release pass 100%; full suite còn các lỗi lịch sử ngoài đường cuối, được báo riêng.

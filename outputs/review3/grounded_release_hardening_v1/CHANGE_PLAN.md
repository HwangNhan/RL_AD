# Kế hoạch sửa — grounded_release_hardening_v1

## Sẽ tạo

| File | Mục đích |
|---|---|
| `src/rladpath/experiment_v2/grounded_release_lock.py` | Allowlist SHA-256 duy nhất và hàm kiểm tra. Không có code ghi file |
| `tests/test_grounded_release_integrity.py` | Test tamper bắt buộc |
| `tests/test_grounded_release_portability.py` | Test retry và process identity |
| `tests/test_grounded_release_flow.py` | Luồng HTTP đầy đủ với trainer giả |
| `scripts/run_grounded_release_tests.py` | Lệnh chạy bộ test release |
| `scripts/r3_probes/grounded_hardening_integrity.py` | Chụp integrity |
| `scripts/r3_probes/grounded_hardening_browser.mjs` | Kiểm tra giao diện bằng Edge headless |
| `frontend/src/test/demo-mode.test.tsx` | Test mặc định và Demo Mode |

## Sẽ sửa

| File | Thay đổi |
|---|---|
| `grounded_analysis_v1.py` | `frozen_config()` kiểm hash trước; `train_or_load()` kiểm lại trước khi đọc cache và trước khi train; `_atomic()` nhận diện đúng lỗi chia sẻ file |
| `grounded_v2_api.py` | Chặn trước khi khởi động worker; evidence và hình kiểm với allowlist; trả chi tiết file sai |
| `process_identity.py` | Zombie không còn được coi là tiến trình sống; thêm hàm chờ token có thời hạn |
| `tests/conftest.py` | Đăng ký marker `grounded_release`, gắn theo tên file |
| `tests/test_grounded_v2_integration.py` | Chỉ sửa test `winerror` để chạy được trên mọi nền tảng |
| `run_app.py`, `App.tsx`, `Layout.tsx` | Mặc định `/grounded`; Demo Mode lọc điều hướng |
| `README.md` | Một dòng URL `/overview`, để khớp launcher mới |
| Test frontend cũ | Chỉ sửa chỗ khẳng định hành vi bị đổi có chủ đích; liệt kê từng chỗ |

**Phát sinh khi làm, thêm vào sau khi lập kế hoạch:** `frontend/src/index.css` (kiểu banner lưu trữ), `scripts/r3_probes/grounded_hardening_cleanup.py` (dọn file), `outputs/review3/grounded_release_hardening_v1/browser_checks.json`, `cleanup_result.json`, `screenshots/`.

## Quyết định thiết kế

1. **Nguồn SHA:** ba file cấu hình lấy từ `FINAL_EVIDENCE_MANIFEST.json`; manifest và hình lấy từ `final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json`. Không tính hash từ file hiện tại rồi tin ngay. Test đối chiếu lại allowlist với hai nguồn đó.
2. **Vì sao ghim SHA của cả evidence manifest:** nếu chỉ đọc manifest thì ai sửa đồng thời file và manifest sẽ qua được.
3. **Mã lỗi:** cấu hình sai dùng `GROUNDED_CONFIG_INTEGRITY_MISMATCH`, HTTP 409. Bằng chứng sai giữ mã `evidence_changed` đã có trong tài liệu vận hành, HTTP 409, và thêm chi tiết file.
4. **`config_sha256` và khóa cache không đổi.** Cache cũ vẫn dùng được.
5. **Giữ kiểm tra giá trị `frozen_config_violated`** như lớp thứ hai.
6. **URL trực tiếp của trang cũ trong Demo Mode vẫn mở được, kèm banner cảnh báo.** Brief chỉ yêu cầu ẩn khỏi điều hướng. Chặn hẳn sẽ làm các trang cũ không kiểm thử được ở Demo Mode và buộc sửa nhiều test cũ.
7. **Không đổi ACL.** Nếu `.runtime/pytest` không xóa được bằng quyền hiện có thì báo lại, không `takeown`.

## Không đụng tới

Reward, transition, horizon, manifest xác suất, filter, C5, số episode, biểu diễn state/action, baseline, choke ranking, evaluator, dữ liệu holdout, bảng, hình, luận văn, file bằng chứng, báo cáo lịch sử. Không ghi thêm vào `R3_LOG.md`, vì brief cấm sửa báo cáo lịch sử; dòng đề xuất nằm trong `FINAL_HANDOFF.md`.

## Ảnh hưởng đã biết tới bản ghi cũ

Các bản ghi SHA cũ là ảnh chụp tại thời điểm tạo, không phải khóa đang được kiểm tra. Sau lượt này, chúng sẽ không còn khớp ở: `README.md` (trong `FINAL_DELIVERY_MANIFEST.json`), `grounded_analysis_v1.py`, `grounded_v2_api.py`, `Layout.tsx` (trong `RELEASE_CANDIDATE_MANIFEST.json`). Không sửa các bản ghi đó.

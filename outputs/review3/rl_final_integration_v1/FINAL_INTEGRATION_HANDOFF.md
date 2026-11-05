# Bàn giao — rl_final_integration_v1 (mục 1–10)

**Trạng thái:** hoàn tất, **dừng chờ duyệt**. Không commit, không push, không sửa git config.

## Đã giao

| Mục | Kết quả | File |
|---|---|---|
| 1–7 | Khóa bằng chứng, bảng, hình, chương 3–4, audit | `FINAL_EVIDENCE_*`, `tables/`, `figures/`, `THESIS_RL_METHOD_AND_RESULTS.md`, `BACKEND_UI_AUDIT.md` |
| 8 Backend/API | 7 route versioned mới, pipeline grounded-v2, cache Q dạng JSON | `BACKEND_IMPLEMENTATION_REPORT.md`, `API_CONTRACT.md` |
| 8 Frontend | Trang `/grounded` và `/rl-final-results`, 2 mục điều hướng | `FRONTEND_IMPLEMENTATION_REPORT.md` |
| 9 Demo | ACL Abuse và Kerberoast đều VALID, chạy thật, cache miss → hit | `demo/DATASET_AUDIT.md`, `demo/DEMO_CHECKLIST.md`, `demo/DEMO_FALLBACK.md`, `demo/demo_runs.json`, `demo/screenshots/` |
| 10 Test | Xem `TEST_REPORT.md` | `TEST_REPORT.md` |
| Integrity | Bằng chứng 26/26 và file khóa cũ 32/32 không đổi; `service.py` chỉ được nối thêm 3 dòng | `integrity_after.json` |

## Cách chạy

- **Backend:** `python run_app.py`, hoặc uvicorn với `rladpath.api.service:app`.
- **Frontend:** `npm run dev` trong `frontend/`, rồi mở `/grounded` và `/rl-final-results`.
- **Demo tái lập:** `python scripts/rl_final_demo_audit.py`, sau đó `python scripts/rl_final_demo_run.py`.
- **Test:** đặt `PYTHONPATH=scripts;tests;src`, rồi chạy:
  - `python -m pytest tests/test_grounded_v2_integration.py`
  - `npx vitest run`, `npx tsc -b`, `npx eslint .`

## Những điểm cần chủ dự án biết

1. **Số liệu luận văn cũ sai một chỗ:** con số "≈ 159 byte" trong hai báo cáo cũ là sai; giá trị đo được là 145 byte. Hai báo cáo cũ giữ nguyên, artifact mới dùng 145.
2. **Lỗi có sẵn trong regression backend** (149 fail + 49 error), giống hệt khi chạy trên trạng thái trước thay đổi:
   - Phần lớn là hash gate V2.2 "risk freeze violated: `security_aware_env`", để fail có chủ đích theo quyết định trước đây.
   - Còn lại là thiếu registry A3 / dataset trong workspace.
   - Không sửa, không ghi lại hash.
3. **Train Q trên dữ liệu A3:** đường grounded-v2 train C5 trên A3 theo quyết định 1 của brief. Chính sách V2.2 cấm việc này vẫn giữ nguyên. Kết quả A3 chỉ là minh họa: ba phương pháp hòa nhau, vì task chỉ có một đường.
4. **E2E trình duyệt** là chụp màn hình bằng Edge headless và kiểm tra bằng mắt. Dự án không có Playwright, nên chưa có E2E tương tác tự động.
5. **Một test cũ đã được cập nhật** (`review2-ux.test.tsx`): số mục điều hướng 7 → 9, theo yêu cầu thêm trang của brief.
6. **Brief mục 7 yêu cầu** "cache hỏng thì báo và train lại": đã làm (`corrupt_retrained` kèm lý do).

## Chưa làm / đề xuất

- Chưa có E2E tương tác tự động (cần cài Playwright).
- Trang và route V2.2 cũ vẫn hiển thị DP và Dijkstra trọng số đúng như trước, theo yêu cầu không sửa V2.2. Nếu muốn ẩn chúng khỏi giao diện mặc định, cần một brief riêng (xem `BACKEND_UI_AUDIT.md`, mục F1–F12).

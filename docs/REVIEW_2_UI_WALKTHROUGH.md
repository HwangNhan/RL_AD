# UI Review 2 — kết quả thực hiện

Đợt đã được người dùng duyệt. Hoàn tất 2026-10-17; không triển khai P1 A3 trong đợt UI này.

## Task list

- [x] Tách remediation R1 và risk. R1 hiển thị reachability và số bước; chỉ risk mới có posture/reduction.
- [x] Phân biệt tìm thấy đường, không còn trong horizon/phạm vi xét, và tìm kiếm inconclusive.
- [x] Tỷ lệ đạt = successes/evaluated; hiển thị attempted, evaluated, seed lỗi/hết budget. Không lấy attempted làm mẫu số.
- [x] Ẩn cột risk cho R1; không tự nhận Q-learning vượt BFS hay có baseline Greedy độc lập.
- [x] Đổi nhãn node/catalog, bước mô phỏng và ứng viên nút thắt; coverage là số đường chứa ứng viên trên mẫu.
- [x] Bỏ nhãn E1 chính cố định, mặc định tạm thời cho mọi non-fixture và bộ lọc ID làm ẩn dataset mới. Role primary chỉ ưu tiên khi metadata khai báo.
- [x] Nhóm menu thành 5 nhóm, giữ routes và chức năng. Kiến trúc/settings ở mục phụ, theme ở settings, ADSynth thu gọn.
- [x] Ngữ cảnh dataset, scenario, endpoint, goal, model, run, nguồn saved/new; thiếu trường thì hiển thị thiếu, không mượn metadata khác để lấp chỗ trống.
- [x] Evidence bước đọc từ artifact khi có; đối chiếu action_id/source/target trước khi gắn. Có quan hệ đồ thị, observed properties và membership witness; phân biệt SPN/session với credential recovery giả định.
- [x] Hiển thị sampled path count, sampling cap/truncation, survey status và link can thiệp thực sự đã có.
- [x] Test mới, regression và kiểm tra Chrome desktop/mobile.

## File thay đổi

- `frontend/src/components/AlgorithmComparison.tsx`, `RemediationEvidence.tsx` (mới), `ResultContext.tsx` (mới), `StepEvidence.tsx` (mới), `KillChainPipeline.tsx`, `QualityNotice.tsx`, `layout/Layout.tsx`.
- `frontend/src/pages/ResearchPage.tsx`, `OverviewPage.tsx`, `DataSourcesPage.tsx`, `PathAnalysisPage.tsx`, `AttackGraphPage.tsx`; `frontend/src/App.tsx`.
- `frontend/src/state/AnalysisProvider.tsx`, `adapters/a1-results-adapter.ts`, `services/artifact-data-provider.ts`, `types/index.ts`, `types/raw.ts`, `utils/evidence.ts` (mới).
- Tests: `review2.test.tsx` (mới), `project-ui.test.tsx`, `report-paths.test.ts`, `vietnamese-ui.test.tsx`.
- Tài liệu này và `docs/A3_READY_P1_PLAN.md`.

Không sửa backend, dataset, config hoặc golden specification. Không thêm dependency. Không regenerate JSON đã xuất hay xóa output lịch sử. Không có Git khả dụng để tạo commit/diff; danh sách trên là file của đợt làm việc này, không khẳng định toàn bộ workspace sạch.

## Kiểm tra thực tế

| Lệnh / kiểm tra | Exit | Kết quả |
| --- | ---: | --- |
| `npm.cmd run test -- --run src/test/review2.test.tsx` trước implementation | 1 | Test đỏ: module remediation mới chưa tồn tại |
| `python -m pytest -q` | 1 | 141 pass, 85 setup errors do WinError 5 ở `.pytest_temp` |
| `python -m pytest -q --basetemp=outputs/tui2` | 0 | 226 pass |
| `npm.cmd run typecheck` trong frontend | 0 | Pass |
| `npm.cmd run lint` trong frontend | 0 | Pass |
| `npm.cmd run test` trong frontend | 0 | 61 pass, 9 test files |
| `npm.cmd run build` trong frontend | 0 | Pass |
| Chrome headless, local Vite, ToyGraph đã xuất | 0 | 8 trang/kích thước, 0 runtime exception, không tràn ngang document |

Test mới bao phủ: attempted khác evaluated, R1 không có risk, inconclusive không bị gọi là loại bỏ đường, risk reduction 0%, missing maturity không bị gọi là provisional, dataset mới và fixture không bị E1 ẩn, evidence action khớp/mismatch.

Browser: overview/path-analysis/attack-graph/benchmark/choke-points/remediation ở 1440px; overview/benchmark ở 390px. Chụp riêng phần trước–sau R1 và xem ảnh. Đây là kiểm tra UI với artifact đã có, không phải chạy training mới hoặc nghiệm thu A3 thật. Chrome dùng profile tạm riêng và đã đóng.

Vite kiểm tra chạy riêng không bật backend: request scenario có ECONNREFUSED ở proxy; dữ liệu đã lưu vẫn hiển thị. Có console warning Cytoscape về `data(label)`, chưa xử lý trong đợt này. “0 runtime exception” không đồng nghĩa console/network hoàn toàn sạch hoặc kiểm chứng mọi tương tác graph. Server kiểm tra đã dừng sau khi chụp ảnh.

Log và exit codes: `outputs/review2_ui/python_checks.json`, `python_default.log`, `python_isolated.log`, `frontend_final_checks.json`, `*_final.log`. Browser: `browser.json` và ảnh PNG cùng thư mục. `protected_inputs.json` so hash input với checkpoint cuối P0; không sửa inputs để sửa UI.

## Cách mở

```powershell
cd C:\Users\NguyenNhan\Desktop\A1
python run_app.py --open
```

Nếu cần cài dependencies, dùng `npm.cmd install` trong frontend (tránh npm.ps1 bị execution policy chặn). Luồng demo: chọn bộ dữ liệu → Đường đi & đồ thị → đọc bước/nguồn quyền → Nút thắt & khắc phục → xem trước–sau. ToyGraph là lựa chọn kiểm thử có report đầy đủ, không phải A3 thực nghiệm.

## Giới hạn còn lại

- Artifact report cũ chưa có scenario_id/run_id và số seed dự kiến riêng: UI giữ thiếu, không ghép run ID từ artifact khác. Report path có action_evidence được hiển thị khi khớp; đường legacy thiếu evidence chỉ dùng quan hệ có trong graph và thông báo thiếu.
- Trạng thái collection thực tế do metadata/nhóm lab quyết định; đổi label không thẩm định dữ liệu.
- Python mặc định vẫn bị quyền thư mục tmp, có lệnh thay thế kiểm tra toàn bộ suite; không báo lệnh mặc định pass.
- A3 workflow/importer/rollback/API mới thuộc kế hoạch P1–P6, chưa được coi là chức năng hoàn thành trong đợt UI.

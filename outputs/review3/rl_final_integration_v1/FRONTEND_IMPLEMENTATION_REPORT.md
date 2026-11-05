# Báo cáo triển khai frontend — rl_final_integration_v1

## File

| File | Loại | Nội dung |
|---|---|---|
| `frontend/src/services/grounded-v2.ts` | mới | Kiểu dữ liệu, client API, nhãn/màu 3 phương pháp, định dạng số vi-VN |
| `frontend/src/components/grounded/GroundedResultView.tsx` | mới | Card 3 phương pháp, bảng metric, đường đi, choke top-3, điểm mạnh/hạn chế, export |
| `frontend/src/pages/GroundedAnalysisPage.tsx` | mới | `/grounded`, `/grounded/:analysisId` |
| `frontend/src/pages/RlFinalResultsPage.tsx` | mới | `/rl-final-results`, trang bằng chứng chỉ đọc |
| `frontend/src/App.tsx` | sửa | Thêm 3 route |
| `frontend/src/components/layout/Layout.tsx` | sửa | Thêm 2 mục điều hướng: "Phân tích grounded-v2" và "Kết quả RL cuối" |
| `frontend/src/test/grounded-v2.test.tsx` + 2 fixture | mới | 5 test; fixture lấy từ output thật (demo ACL và endpoint bằng chứng) |
| `frontend/src/test/review2-ux.test.tsx` | sửa | Số mục điều hướng 7 → 9, kiểm thêm tên và href của 2 mục mới. Đây là thay đổi có chủ đích theo brief. |

Không sửa trang V2.2, Review 2, RL development hay trang nghiên cứu cũ.

## Trang "Phân tích grounded-v2" (`/grounded`)

1. **Upload ZIP** qua `/api/datasets/upload`. Nếu ZIP đã đăng ký (409), trang dùng lại dataset cũ, không ghi đè.
2. **Chọn start/goal:**
   - tìm theo tên hoặc SID, chọn từ danh sách;
   - nút gợi ý kịch bản từ backend;
   - chọn goal mode.
3. **Chạy:** POST chỉ gửi `datasetId, entry, target, goalMode`. Không có danh sách phương pháp; backend luôn trả đúng 3.
4. **Tiến độ:** phase, thanh tiến độ theo giai đoạn và thời gian đã chạy, poll mỗi 1 s. Trang ghi rõ trainer C5 không báo tiến độ theo episode.
5. **Kết quả:**
   - Ba card với nhãn cố định:
     - "Q-learning — học từ trải nghiệm"
     - "Dijkstra — đường ít bước nhất"
     - "Greedy — bước gần mục tiêu nhất"
   - Mỗi card ghi phương pháp đọc thông tin gì. Card Q có trạng thái cache: miss / hit / hỏng → train lại.
   - Bảng metric so sánh trên một task, cột "Q so với …" ghi Q tốt hơn / Q kém hơn / Hòa.
   - Đường đi khi mọi bước thành công (chuỗi node, viền theo màu phương pháp).
   - Choke top-3 của từng phương pháp: ΔV, ΔP(goal), coverage; edge padding có nhãn "(padding, occupancy 0)".
   - Điểm mạnh và hạn chế trên task này.
   - Nút xuất JSON / CSV / MD.
6. **Lịch sử:** bảng mọi lần chạy, gồm return của 3 phương pháp và trạng thái cache.
7. **Thông báo cố định:** kết quả một task, không có khoảng tin cậy, không phải bằng chứng luận văn, không thuộc holdout.

## Trang "Kết quả RL cuối" (`/rl-final-results`)

- Đọc `GET /api/research/rl-final-results`; backend kiểm SHA trước khi trả dữ liệu.
- Ba card return.
- Bảng chính và bảng choke: giá trị, kết quả thắng/thua theo luật đã khóa (✓ Q thắng / ✗ Q thua / ? Chưa xác nhận), chênh lệch, KTC 95% và W/T/L theo nhóm.
- Nhãn chỉ số bằng tiếng Việt.
- 9 hình luận văn.
- Ghi chú amendment, đối chứng mạnh và danh sách các câu không được viết.

## Quy ước

- **Màu:** Q `#2a78d6`, Dijkstra `#eb6834`, Greedy `#1baf7a`, giống hình luận văn. Màu chỉ dùng cho swatch và viền; chữ luôn dùng màu chữ của theme, và luôn có nhãn đi kèm.
- **Số liệu:** frontend không tự tính hay bịa số nào; mọi giá trị đến từ API.

## E2E smoke (trình duyệt thật)

- **Cách chạy:** uvicorn thật với data root của demo, `vite preview` (bản build production) proxy `/api`, rồi Edge headless chụp màn hình. Ảnh trong `demo/screenshots/`.
  - `e2e_acl_result.png`: trang kết quả ACL. Kiểm bằng mắt: 3 card, bảng, đường đi, choke có padding, export, lịch sử 4 lần chạy.
  - `e2e_rl_final_results.png`: trang bằng chứng. Kiểm bằng mắt: return 50,56 / 37,79 / 42,81, return so với Greedy "? Chưa xác nhận", đủ 9 hình.
  - `e2e_kerberoast_result.png`, `e2e_grounded_start.png`.
- **Lỗi phát hiện qua E2E và đã sửa:** thời gian train bằng 0 hiện thành "0,00 µs"; nay hiện "0 s".
- **Giới hạn:** dự án không có Playwright. E2E này là chụp màn hình cộng kiểm tra bằng mắt, không phải script tương tác tự động. Luồng tương tác (upload → chọn → chạy → điều hướng) được kiểm bằng test Vitest với fetch giả lập.

# Giao diện tiếng Việt và đường tấn công dễ đọc

Thực hiện ngày 15/10/2026. Phạm vi: giao diện React, không thay đổi thuật toán,
R1, tập hành động, schema kết quả hay dữ liệu thực nghiệm.

## Cách chạy và xem

Từ PowerShell:

```powershell
Set-Location "C:\Users\NguyenNhan\Desktop\A1\frontend"
npm.cmd run dev -- --host 127.0.0.1
```

Mở địa chỉ mà Vite in ra, thông thường `http://127.0.0.1:5173/attack-graph`.
Nếu đang chạy Vite, tải lại trang bằng `Ctrl+F5`. Xem kết quả đã xuất không cần API.

1. Chọn **KAP · Kịch bản kết hợp** ở thanh trên để xem ví dụ hiện tại.
2. Trang **Đường tấn công** mở mặc định ở **Chuỗi hành động**: điểm bắt đầu,
   mục tiêu, trạng thái kết quả, số bước, phần thưởng và các bước đánh số.
3. Nhấn một bước hoặc **Bước trước / Bước sau** để đọc giải thích. Mỗi bước
   hiển thị nguồn quyền và đối tượng tác động thực tế; không nối nhầm nguồn quyền
   nhóm với đối tượng bị kiểm soát trực tiếp ở bước trước.
4. Mở **Khám phá đồ thị**: mặc định chỉ các đối tượng thuộc đường đã chọn.
   KAP hiện có 4 đối tượng trong chế độ này, so với 316 đối tượng toàn bộ.
   Quan hệ thành viên nhóm được chú thích riêng; hành động có số thứ tự.
5. Chọn **Toàn bộ đồ thị** khi cần khám phá rộng. Bộ lọc, nhãn, vùng chứa,
   tìm tên/định danh, bố cục, phóng to/thu nhỏ và vừa khung vẫn có sẵn.
   Tìm kiếm làm nổi bật đối tượng trong phạm vi đang hiển thị.
6. Tại **So sánh thuật toán**, chọn bộ dữ liệu mô phỏng đánh đổi độ dài/rủi ro,
   rồi chọn hồ sơ **Giá trị đường đi có xét rủi ro** để đọc bảng đối chiếu.
   Các ô chưa đo được hiển thị **Chưa có**.

## Những phần đã sửa

- Chuyển menu, nhãn, nút, trạng thái, thông báo, bộ lọc và các trang sang tiếng Việt.
  Tên máy/tài khoản, định danh, tên thuật toán và bằng chứng gốc được giữ nguyên.
- Thay sơ đồ bốn giai đoạn gán cứng bằng danh sách đúng các hành động đã ghi nhận.
  Hiển thị `success` và mục tiêu thực tế; bỏ nhãn mặc định khẳng định Domain Admin
  hoặc kiểm soát toàn miền.
- Đồ thị tập trung không tự kéo thêm hàng xóm không liên quan, không cắt mất
  đối tượng của đường đi vì giới hạn số node. Nhãn bước giữ nguyên khi lọc quan hệ.
- Bảng so sánh trình bày BFS, Dijkstra, Q-learning sau học, bảng Q chưa học và
  chính sách ngẫu nhiên từ báo cáo đã lưu. Không tạo kết quả Greedy độc lập.
  Đánh giá tham lam của bảng Q được giải thích riêng.
- Các trang huấn luyện, điểm nghẽn và khắc phục trình bày phần tương ứng của báo cáo.
  Trang kiến trúc mô tả pipeline hiện có; cấu hình là thông tin phiên xem chỉ đọc.
- Thu gọn cảnh báo chi tiết và bằng chứng kỹ thuật; chỉnh bố cục cho màn hình hẹp.

Các tệp chính:

| Nhóm | Tệp |
|---|---|
| Điều hướng, ngôn ngữ, bố cục | `frontend/index.html`, `frontend/src/App.tsx`, `frontend/src/components/layout/Layout.tsx`, `frontend/src/index.css`, `frontend/src/utils/display.ts` |
| Đường tấn công | `frontend/src/pages/AttackGraphPage.tsx`, `frontend/src/pages/PathAnalysisPage.tsx`, `frontend/src/components/KillChainPipeline.tsx`, `frontend/src/utils/graph-elements.ts` |
| Bằng chứng và so sánh | `frontend/src/pages/ResearchPage.tsx`, `frontend/src/components/AlgorithmComparison.tsx`, `frontend/src/components/RiskEvidence.tsx` |
| Tổng quan và nguồn dữ liệu | `frontend/src/pages/OverviewPage.tsx`, `frontend/src/pages/DataSourcesPage.tsx`, `frontend/src/pages/SystemInfoPage.tsx` |
| Thông báo | `frontend/src/components/QualityNotice.tsx`, `TrainingMetrics.tsx`, `ResultStatus.tsx`, `frontend/src/state/AnalysisProvider.tsx` |
| Kiểm chứng | `frontend/src/test/vietnamese-ui.test.tsx`, các assertion giao diện trong `interactions.test.tsx`, `research.test.tsx`; `scratch/ui_browser_probe.py`, `scratch/ui_check.py` |

## Kiểm chứng đã chạy

Bằng chứng tại `outputs/ui_vietnamese/20261015T131150Z/`:

- `python -m pytest -q --basetemp <thư mục tạm riêng>`: **203 passed**.
- `npm.cmd run test`: **48 passed**, tăng 5 kiểm thử so với trước.
- `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run build`: **pass**.
- Chrome headless thật: KAP 2 hành động; 4 node tập trung; mở đủ 316 node;
  chuyển bước; các trang tiếng Việt; màn hình rộng 1440 và hẹp 390 pixel;
  không ghi nhận ngoại lệ JavaScript.
- Đối chiếu bảng mô phỏng với tệp nguồn: BFS 2 bước, phần thưởng 21,2;
  Dijkstra 3 bước, phần thưởng 93,43588; Q-learning 10/10 seed ở cấu hình đã lưu.
  Đây là bằng chứng giao diện đọc đúng kết quả cũ, không phải thực nghiệm RL mới.
- Hash 230 file dữ liệu, lõi Python và test Python không thay đổi.

Ảnh: `duong_tan_cong.png`, `do_thi_tap_trung.png`, `so_sanh_thuat_toan.png`,
`man_hinh_hep.png`. Nhật ký từng lệnh, kết quả trình duyệt và hash được lưu cùng thư mục.

## Giới hạn hiện tại

AD Lab vẫn là bản trích xuất tạm thời. Đồ thị đường đi đọc kết quả R1 đã xuất;
Dijkstra và mô hình rủi ro được đối chiếu ở bảng báo cáo, chưa có bộ chọn đường
Dijkstra trực tiếp trên đồ thị. Không có số liệu cho baseline Greedy độc lập.
Các ghi chú/bằng chứng JSON và tệp báo cáo tải xuống vẫn giữ nội dung gốc.
Để chạy thực nghiệm mới cần khởi động API theo `docs/HANDOVER_AND_RUN_GUIDE.md`.

# Bàn giao v3 — kiểm tra, thông tin còn thiếu, việc cần xác nhận (2026-11-14)

## Đầu ra

| # | Tệp | Ghi chú |
|---|---|---|
| 1 | `report/RL_ADPath_Capstone_Report_v3_Final_Review.docx` | 113 trang. SHA-256 bắt đầu bằng 97b6cacbd5fac5be |
| 2 | `report/RL_ADPath_Capstone_Report_v3_Final_Review.pdf` | PDF/A, nhúng toàn bộ font, có bookmark. SHA-256 bắt đầu bằng 832cae35be6e6596 |
| 3 | `report/v3_notes/CHANGELOG_v3.md` | Danh sách thay đổi |
| 4 | `report/v3_notes/HANDOVER_v3.md` | Tệp này |
| 5 | `report/RL_ADPath_Evidence_Package_v3.zip` (cùng thư mục `RL_ADPath_Evidence_Package_v3/`) | 1,945 tệp, 15.6 MB khi giải nén, 4.1 MB khi nén |
| 6 | `report/v3_notes/figure_sources/` | 16 tệp SVG chỉnh sửa được và `make_figures.py` |

## A. Đã kiểm tra trực tiếp (có lệnh và kết quả đo)

**Số liệu và dữ liệu**
- **C5:** tính lại từ 615 result rows đã khóa.
  - Trung bình theo profile của C5, DP, Dijkstra và Topology Greedy (Bảng 21) khớp với báo cáo.
  - DP − C5 = 1.1489. C5 thắng Dijkstra ở 28/41 task.
  - Holm p của C5 − Dijkstra: ACL và MIXED 0.0078, GPO 0.260, KERBEROS 0.250. Tính lại bằng phép hoán vị đầy đủ.
- **T2:** tính lại từ `T2_ROWS.csv`.
  - Trung bình theo profile khớp. DP − T2 = 0.189.
  - Số task có T2 = DP là 19, có C5 = DP là 11. T2 so với C5: 30 thắng / 11 hòa / 0 thua.
  - Fallback lớn nhất mỗi lượt của T2: MIXED 0.381, FULL 0.433.
  - 51 lượt STOP ngay từ đầu, tất cả thuộc GPO: 50 lượt có DP = 0, 1 lượt có DP = 4.188.
  - Seed SD trung bình: C5 1.040, T2 0.187.
  - Gate 615/615 đạt. Holm p của T2 − C5 trên GPO là 0.0625.
- **Choke:** 67 choke tính theo task, thuộc 14 cạnh khác nhau, trên 27 task; có 18 cut set.
  - Nguồn: `VERIFIED_CHOKES.csv` và `CHOKE_UNIQUE.json`.
- **Demo:** Demo1 56.4938 / 50.3272; Demo2 27.2155 / 27.3943; cả hai fallback 0/13.
  - Nguồn: `DEMO_READINESS.json`.
- **Re-run:** 615/615 row và Q SHA trùng khớp.
  - Nguồn: `REPRODUCTION_SUMMARY.json` và `REPRODUCTION_615.csv`.

**Gói bằng chứng**
- `tools/verify_report_numbers.py` chạy bên trong gói: 64 OK, 0 MISMATCH, exit code 0.
- `sha256sum -c SHA256SUMS.txt`: 1,944/1,944 tệp OK.
- Zip có 1,945 mục; `testzip` không báo mục hỏng.
- Quét bí mật (secret scan) không tìm thấy mật khẩu, khóa hay token truy cập nào. Các kết quả khớp mẫu chỉ là:
  - tên quyền AD `ForceChangePassword`;
  - trường `token` của supervisor: giá trị dùng một lần do `secrets.token_hex(16)` sinh ra trong `src/rladpath/runtime/supervisor.py:86`.

**Tài liệu tham khảo**
- Đã đọc toàn văn bốn bài:
  - [5]: arXiv 2112.13175;
  - [6]: arXiv 2406.19596;
  - [18]: arXiv 2204.03397v3;
  - [4]: bản PDF ACM, DOI 10.1145/3688401, tải từ trang của đồng tác giả H. X. Nguyen.
- Các ô dữ liệu trong Bảng 3 lấy từ phần thực nghiệm của từng bài.

**Bản xuất cuối (PDF render bằng Word)**
- Mục lục: 73/73 mục khớp với trang thật. Danh mục Hình và Danh mục Bảng: 72/72 mục khớp.
  - Có một cảnh báo về "REFERENCES" nhưng đó là dương tính giả: chữ này xuất hiện sớm hơn trong một bảng ở trang 16, còn tiêu đề thật nằm đúng trang 101.
- Tham chiếu mục: 159 tiêu đề, không có tham chiếu "Section/Appendix" nào trỏ vào mục không tồn tại.
- Không có "Error! Reference", không có ký tự U+FFFD, không có chữ tràn lề, không có tiêu đề lẻ ở cuối trang.
- Toàn bộ font đã được nhúng. Có 17/17 phương trình là phương trình Word chỉnh sửa được, và mọi bảng đều là bảng Word.
- Đã xem bằng mắt cả 113 trang qua các ảnh ghép. Đã sửa hai lỗi tìm thấy: chữ chạm viền ở Hình 2 và khoảng trắng giãn ở Phụ lục D.
- Bảng dài lặp lại hàng tiêu đề và không bị cắt ngang hàng (`tblHeader`, `cantSplit`). Caption luôn đi liền với bảng hoặc hình.
- Hình có độ phân giải khoảng 2,100–2,800 px cho bề rộng khoảng 6 inch, tức khoảng 350 dpi trở lên.

## B. Chỉ đối chiếu từ báo cáo hoặc hồ sơ (không chạy lại lần này)

- Số liệu của các vòng phát triển K1, K4, T2, OOS và kiểm tra Demo-readiness (Phụ lục B).
  - Các tệp CSV gốc đã có trong gói, nhưng lần này không tính lại.
- Kết quả kiểm thử: 339 test backend, Vitest 559/559, UAT trên trình duyệt, clean-room. Nguồn là Bảng 39 và hồ sơ cũ.
- Bảng tham chiếu đến kỹ thuật MITRE và event ID (Bảng 6) cùng các trích dẫn khác ngoài [4], [5], [6], [18]. Lấy từ lần audit trích dẫn trước, lần này không đọc lại.
- Gói bằng chứng mới được kiểm tra bằng cách đọc kết quả đã lưu. **Chưa chạy lại huấn luyện từ đầu trên gói đã giải nén**; README ghi rõ điều này.

## C. Thông tin còn thiếu hoặc cần người dùng xác nhận

| # | Mục | Tình trạng | Việc cần làm |
|---|---|---|---|
| 1 | Tên máy DC, tên máy thu thập, địa chỉ mạng, số máy trong lab | Không có trong hồ sơ; báo cáo chỉ thể hiện vai trò | Nếu hội đồng yêu cầu, nhóm cung cấp. Không điền suy đoán. |
| 2 | 79 tệp trong gói chứa đường dẫn tuyệt đối trên máy dự án (có tên tài khoản Windows) | Không sửa, vì các tệp này đã được băm SHA | Bạn quyết định có chấp nhận khi chia sẻ gói ra ngoài không |
| 3 | URL repository trong README của gói | Đang để `<repository URL>` | Điền URL khi phát hành gói |
| 4 | Demo1 và Demo2 dạng ZIP (dữ liệu lab) | Không đưa vào gói | Quyết định có phát hành hay không |
| 5 | DOI bản ASIA CCS của [23] Shen et al. | Chưa xác minh; đang trích dẫn qua arXiv | Kiểm tra nếu cần |
| 6 | Dữ liệu của [8] Goel et al. ("Synthetic graph r500") | Không thuộc phạm vi yêu cầu, chưa đọc lại toàn văn | Tùy chọn |
| 7 | Tần suất fallback chọn STOP | Chưa đo (báo cáo đã ghi rõ) | — |
| 8 | Sensitivity và remediation cho T2; tách riêng lịch học với ngân sách | Chưa chạy (đã ghi "C5 only" và F2a) | Không chạy theo giới hạn công việc |
| 9 | Sơ đồ trong DOCX là ảnh PNG | Nguồn SVG có trong `v3_notes/figure_sources/` | Sửa SVG rồi chèn lại nếu cần |
| 10 | Bản tiếng Việt | Chưa cập nhật theo v2/v3 | Có thể làm nếu bạn yêu cầu |
| 11 | Hiển thị trên phiên bản Word hoặc máy khác | Mới chỉ render bằng Word trên máy này | Mở DOCX và bấm F9 (Update Field → Entire table) nếu số trang lệch |
| 12 | Thư mục gói | Lần dựng gói thứ hai bị cơ chế an toàn chặn lệnh xóa thư mục cũ, nên gói được làm mới tại chỗ (cùng tập tệp, chạy lại SHA256SUMS và zip). Không có gì bị xóa. | — |

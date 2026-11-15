# Change log — v3 Final Review (2026-11-14)

- **Bản mới:** `report/RL_ADPath_Capstone_Report_v3_Final_Review.docx` và `.pdf`, 113 trang. Thân bài Ch1–6 nằm ở trang 12–100.
- **Nguồn md:** `report/output_v3/`, tạo bằng cách lấy v2 rồi áp ba script vá theo thứ tự: `compose/patch_v3.py` → `patch_v3b.py` → `patch_v3c.py`. Mỗi thay thế phải khớp đúng một lần.
- **Không đổi:** bản gốc `Final_Concise*` và bản `v2_Restructured*`. Không sửa thuật toán, dataset, reward, manifest, seed hay kết quả đã khóa. Không chạy thêm thực nghiệm.

| Mục | Sửa gì | Lý do |
|---|---|---|
| 2.5, Bảng 3 | Điền ô Data của [5], [4], [6] và ghi đủ dữ liệu của [18], dựa trên toàn văn từng bài (chi tiết theo bài ở cuối bảng). Thay câu "Not verified here" bằng câu nêu rõ các cột đã được kiểm tra trên toàn văn. | Yêu cầu §2. Nguồn chính thức đọc được. |
| 2.5, Bảng 3, dòng [18] | Đổi "retries after a failure" thành: sau một thất bại không bị phát hiện, attacker tiếp tục với các cạnh khác chưa thử; cạnh đã thất bại không được thử lại. | Đúng với mô hình của [18] và [4]: cạnh thất bại bị coi là "lost". |
| 2.7, mục 4 | Thêm "incomplete checks are reported as inconclusive". | Nhất quán với các trạng thái của verifier. |
| 3.2.1 | Viết lại: tương tác duy nhất với lab là bước SharpHound thu thập; sau đó RL training, evaluation và verification chạy offline, không thực thi kỹ thuật tấn công nào. Bỏ câu ghi chú nội bộ "project records do not identify…". | Yêu cầu §3.3, §3.4. Phần thông tin còn thiếu được chuyển sang danh sách bàn giao. |
| Hình 2 | Ghi chú trong hình rút còn "only the known roles and components are shown"; giảm cỡ chữ hộp "Domain-joined clients" vì chữ chạm viền. | §3.4, §7 |
| 4.6 | Ghi rõ "fallback rate **of T2**" cho các số 0.381 và 0.433. | Đối chiếu dữ liệu: đây là giá trị của T2. |
| 4.13 | Thêm "At the task level … (30 wins, 11 draws)". Ghi rõ remediation set là "in the original C5 study". | §4 |
| 5.2, Bảng RQ3 | Thêm "at the level of task means", 30/11, và "not on GPO (Holm p = 0.0625)". | §4 |
| 5.4 | Thay câu "RL would be needed…" bằng câu "may be useful … not evaluated in this project", kèm phần nói rõ nghiên cứu đo được gì và verifier hoạt động độc lập với RL. | Yêu cầu §3.1 |
| 5.6 | Thay "proof of necessity" bằng: verified choke có chứng minh unreachability, trường hợp reachable có bypass witness, kiểm tra chưa hoàn tất ghi là inconclusive. | Yêu cầu §3.2, đối chiếu với các trạng thái trong Algorithm 5. |
| 5.7, mục 3 | Gắn nhãn "learned **C5** attacker" và dẫn Table 22. | Số 0.829/0.686 là của C5. |
| 5.9, mục 3 | Bỏ câu kết luận "step-size conditions are therefore a practical concern". Thay bằng: các vòng phát triển *gợi ý* step size có ảnh hưởng, nhưng lần đánh giá này không tách riêng được tác động đó. | Không quy hiệu quả cho lịch học khi còn lẫn với ngân sách. |
| 6.1 | Rút gọn mục 1, 2, 6 vì lặp lại định nghĩa ở Ch3. Mục 5: chỉ choke và cut set được báo cáo mới được chứng minh; còn lại là inconclusive. Mục 7: "support reproduction" và trỏ tới A.2. | §6 rút lặp; tránh nói quá. |
| 6.2, phát hiện 4 | "Remediation by the top-3 edges of a policy (measured for C5)" | §4 |
| A.2 | Viết lại hoàn toàn: gói bằng chứng, script kiểm tra 64/64, Bảng 47 với lệnh đầy đủ (không có "…"), thời gian đo được, và ghi chú rằng quy trình chạy lại từ đầu chưa được thử. | Yêu cầu §5 |
| D | Đường dẫn dài trong đoạn căn đều gây giãn chữ; thay bằng tên tệp kèm tham chiếu A.2. | §7, trình bày |
| Xuất bản | Script render mới cập nhật toàn bộ field, mục lục và Danh mục Hình/Bảng, phân trang lại hai lần. PDF xuất ở chế độ PDF/A: nhúng mọi font và có bookmark theo tiêu đề. | §8. Bản trước có font chưa được nhúng. |

**Dữ liệu đã điền vào Bảng 3, theo bài:**
- **[5]:** Section 8 của bài. Dùng R2000 sinh bằng DBCreator, gồm 5,997 nút và 18,795 cạnh, với các loại cạnh AdminTo/MemberOf/HasSession; thêm biến thể R2000-DAG.
- **[4]:** Section 9 và Table 3 của bài. Dùng R500–R4000, lớn nhất 12,001 nút và 45,780 cạnh; xác suất theo phân phối U(0, 0.2) độc lập và các biến thể tương quan.
- **[6]:** Mục dataset của bài. Dùng r1000/r2000/r4000; mỗi cạnh HasSession có xác suất 0.5; attacker khám phá các cạnh chưa thử cho tới khi bị phát hiện hoặc hết lựa chọn.
- **[18]:** Dùng R500, R1000, R2000 sinh bằng DBCreator.

**Về yêu cầu rút gọn (§6):** phần rút gọn thực tế chỉ ở §6.1. Các phần lặp còn lại nằm ở phần tóm tắt chương (4.13), phần trả lời RQ (5.2) và phần kết luận (6.2, 6.5). Đây là những vị trí mà cấu trúc sáu chương yêu cầu phải có, nên được giữ lại. Số trang tăng từ 112 lên 113, chủ yếu do Bảng 47 (lệnh tái lập) được thêm vào A.2.

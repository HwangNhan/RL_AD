# Runbook demo — RL-ADPath grounded-v2

Dành cho người chạy demo trên máy Windows của dự án. Demo gồm hai trang: **Kết quả RL cuối** (số liệu luận văn đã khóa) và **Phân tích grounded-v2** (chạy thật trên một ZIP).

## 1. Yêu cầu

| Thành phần | Yêu cầu |
|---|---|
| Python | 3.14, đã cài `requirements.txt` |
| Node | 24, đã có `frontend/node_modules` |
| Cổng | 5173 (giao diện), 8000 (API) đang trống |
| Dataset | ZIP SharpHound **không thuộc lab A3**. Bản đã UAT: `outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip` (dữ liệu tổng hợp ADSynth) |

Kiểm tra nhanh, không khởi động gì:

```powershell
python run_app.py --check
```

Kết quả đúng: `Ready: Python service, frontend dependencies and ports.`

## 2. Khởi động

Dùng data root riêng để demo không ghi vào registry của repo. Chạy trong PowerShell, tại thư mục gốc dự án:

```powershell
$env:RLADPATH_DATA_ROOT = "$env:TEMP\rladpath_demo"
New-Item -ItemType Directory -Force $env:RLADPATH_DATA_ROOT | Out-Null
python run_app.py --open
```

Lệnh này chạy cả backend và frontend, và mở trình duyệt. Giữ nguyên cửa sổ này; dừng bằng **Ctrl+C**.

**Health check** (ở cửa sổ khác):

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

Kết quả đúng có `api_availability: True`. Góc trên giao diện hiện "Sẵn sàng".

| Trang | URL |
|---|---|
| Phân tích | http://127.0.0.1:5173/grounded |
| Kết quả cuối | http://127.0.0.1:5173/rl-final-results |

## 3. Trình bày kết quả luận văn

Mở **Kết quả RL cuối** trên menu.

- Trang chỉ đọc; mọi file được kiểm SHA-256 trước khi hiển thị.
- Return: Q 50,56, Dijkstra 37,79, Greedy 42,81.
- Bảng chính ghi ✓ Q thắng / ✗ Q thua / ? Chưa xác nhận theo luật đã khóa. Return so với Greedy là **chưa xác nhận**.
- Phía dưới có điểm mạnh, hạn chế và 9 hình.

## 4. Chạy một phân tích

1. Mở **Phân tích grounded-v2**, bấm chọn file và chọn ZIP. Chờ dòng "Dataset: UP_…".
2. Gõ `WS-00000` vào **Tìm đối tượng**, chọn ở ô **Start**.
3. Gõ `ENTERPRISE ADMINS`, chọn ở ô **Goal**. Ô Start vẫn giữ giá trị đã chọn.
4. Giữ **Goal mode** là `OBJECT_CONTROL`, bấm **Chạy phân tích**.
5. Kết quả gồm 3 card, bảng chỉ số, đường đi, choke top-3, điểm mạnh và hạn chế.

**Thời gian train dự kiến** (Q-learning C5, 50.000 episode, không đổi được):

| Task | Train | Cả lượt |
|---|---:|---:|
| ZIP ADSynth ở trên, d* = 2 (đo trong UAT) | khoảng 2 s | khoảng 3 s |
| Quy mô holdout luận văn (số đã báo cáo) | khoảng 40 s | lâu hơn, tùy graph |

Thanh tiến độ đi theo giai đoạn, không theo episode, vì trainer đã khóa không báo tiến độ.

**Điều cần nói rõ:** đây là kết quả của **một task**, không có khoảng tin cậy, không phải bằng chứng luận văn. Kết luận so sánh chỉ lấy từ trang Kết quả RL cuối. Số liệu của lượt chạy demo không được dùng cho luận văn.

## 5. Nhận biết cache hit

Trên trang kết quả, bấm **Phân tích task khác**, chọn lại đúng ZIP và cùng start/goal, rồi chạy. Upload lại cùng ZIP không báo lỗi và dùng lại dataset đã có.

Dòng **Train / cache** trên card Q-learning sẽ đổi:

| Lần | Nội dung |
|---|---|
| Đầu | `cache miss → đã train …` |
| Sau | `cache hit · không train lại (lần train gốc …)` |

Các chỉ số chất lượng giống hệt nhau giữa hai lần.

## 6. Lịch sử và xuất file

- **Lịch sử:** bảng cuối trang `/grounded`; bấm **Mở** để xem lại. Lịch sử vẫn còn sau khi khởi động lại backend, miễn là dùng cùng data root.
- **Xuất file:** các nút **Xuất JSON / CSV / MD** ở cuối trang kết quả.

## 7. Khi có lỗi

Xem `TROUBLESHOOTING.md`. Trang hiện message kèm **mã lỗi**, ví dụ `(mã lỗi: no_path)`.

## 8. Fallback khi phân tích trực tiếp lỗi

Làm theo thứ tự, **không dùng dữ liệu A3**:

1. Thử ZIP dự phòng `outputs/v2_1/graphs/seed2026102501/v21_dev_2026102501/converted/v21_dev_2026102501.zip`: Start `S-00060`, Goal `ENTERPRISE ADMINS`.
2. Trình bày trang **Kết quả RL cuối**. Trang này không cần ZIP hay train; đây là nội dung chính của luận văn.
3. Nếu giao diện lỗi: mở `figures/` và `tables/` trong `outputs/review3/rl_final_integration_v1/`.
4. Để minh họa phân tích: mở ảnh `release_uat_v1/screenshots/`, ghi rõ đó là ảnh UAT đã chụp.

## 9. Dừng

Nhấn **Ctrl+C** ở cửa sổ `run_app.py`, rồi làm theo `POST_DEMO_CLEANUP.md`.

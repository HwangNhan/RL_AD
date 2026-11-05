# Báo cáo giao diện và Demo Mode

**Kết quả:** `/grounded` là trang mặc định; Demo Mode chỉ hiện hai trang cuối. Không đổi số liệu hay nội dung bằng chứng. Vitest 394/394; Edge thật 32/32.

## Thay đổi

| Hạng mục | Trước | Sau |
|---|---|---|
| `run_app.py` | `/overview` | `/grounded` |
| Route `/` | `/overview` | `/grounded` |
| Link thương hiệu | `/overview` | `/grounded` |
| README, dòng URL | `/overview` | `/grounded` |
| Điều hướng Demo Mode | 9 mục | **2 mục:** Phân tích grounded-v2, Kết quả RL cuối |
| Điều hướng Research / Archive Mode | 9 mục | 9 mục, hai trang cuối đứng đầu |
| Nhãn chế độ | Research Mode | Research / Archive Mode |
| Mở URL trang cũ ở Demo Mode | Hiện như trang bình thường | Hiện kèm banner "Trang lưu trữ, không thuộc demo" và hai nút |

Không xóa trang nào. Không thêm thư viện. Demo Mode vốn đã là mặc định trong `DisplayModeProvider`, lựa chọn được nhớ trong `localStorage`.

**History/Export không có mục riêng,** vì `/grounded` đã có sẵn bảng Lịch sử và các nút Xuất. Mục "Lịch sử" cũ là của pipeline V2.2.

## Quyết định cần bạn xem

**URL trực tiếp của trang cũ vẫn mở được ở Demo Mode, kèm banner.** Audit viết "chỉ có ở Research/Archive mode", còn brief yêu cầu không xuất hiện trong điều hướng và vẫn truy cập được khi bật Research/Archive Mode. Tôi không chặn hẳn vì nhiều test cũ kiểm tra hành vi Demo Mode của các trang đó. Nếu muốn chặn hẳn, đó là một thay đổi nhỏ ở `Layout.tsx` cộng với việc sửa các test đó.

## Trình duyệt thật (Edge headless, `browser_checks.json`)

32/32 kiểm tra đạt, chạy lại sau khi dọn file và `npm ci`.

| Kiểm tra | 1440×900 | 390×844 |
|---|---|---|
| `/grounded` không tràn ngang | Đạt | Đạt |
| Màn hình kết quả không tràn ngang | Đạt | Đạt |
| `/rl-final-results` không tràn ngang | Đạt | Đạt |
| Không có chữ A3 trên ba màn hình trên | Đạt | Đạt |
| `/rl-final-results` hiện return khóa 50,56 | Đạt | Đạt |
| Hình không hỏng | Đạt | Đạt |
| Banner vừa khung | Đạt | Đạt |

Cộng thêm: `/` chuyển tới `/grounded`; Demo Mode là mặc định; đủ các mục ở Research / Archive Mode; trang cũ vẫn mở sau khi chuyển chế độ; không có exception từ code app; không có HTTP 5xx.

Đã xem trực tiếp ảnh `desktop_grounded`, `narrow_rl_final_results`, `narrow_grounded_fixture_result` trong `screenshots/`.

**Màn hình kết quả dùng fixture kiểm thử,** không có lượt train nào. Các số trong ảnh `*_fixture_result` và ảnh `desktop_grounded` là dữ liệu kiểm thử, không dùng cho báo cáo hay slide.

## Test

`frontend/src/test/demo-mode.test.tsx`, 11 test: chuyển hướng mặc định, link thương hiệu, điều hướng Demo Mode, mục đang chọn, chuyển chế độ, trang cũ ở Research Mode, banner ở Demo Mode, không có banner ở trang cuối, không có A3, bảng rộng nằm trong vùng cuộn, quy tắc CSS màn hẹp.

jsdom không có layout, nên hai test cuối chỉ giữ các quy tắc CSS. Phép đo tràn ngang thật là ở script trình duyệt.

## Test cũ phải sửa

Mỗi file thêm đúng một dòng bật Research Mode, vì các test này kiểm tra mục điều hướng cũ, nay chỉ có ở chế độ đó. Không xóa hay nới lỏng khẳng định nào.

| File | Test |
|---|---|
| `project-ui.test.tsx` | `uses the complete project navigation…` |
| `review2-ux.test.tsx` | `exposes the Review 2 routes…` |
| `rl-development.test.tsx` | `the URL alone opens the page…` |
| `unified-analysis.test.tsx` | `keeps /results on the unified empty state…` |

## Còn lại

- Màn 390 px: thanh trên chiếm khoảng 190 px chiều cao. Không tràn, vẫn dùng được, nhưng chiếm nhiều chỗ. Không sửa vì không thuộc phạm vi.
- Chunk build vẫn cảnh báo lớn hơn 500 kB (audit P3). Không phải lỗi.
- `final_delivery_v1/DEMO_REHEARSAL.md` dùng URL đầy đủ và tên mục điều hướng còn giữ, nên vẫn đúng. `DEMO_RUNBOOK.md` là báo cáo lịch sử, không sửa.

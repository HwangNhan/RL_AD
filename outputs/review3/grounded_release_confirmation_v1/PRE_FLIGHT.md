# Pre-flight — grounded_release_confirmation_v1

Lấy trước khi sửa file nào, ngày 05/11/2026. File này được viết sau, từ kết quả đã ghi lại lúc đó.

## Môi trường

| Mục | Giá trị |
|---|---|
| Hệ điều hành | Windows 11, `10.0.26200.9711` |
| Python, Node, npm, git | 3.14.8, 24.21.0, 11.19.0, 2.56.0.windows.3 |
| `core.autocrlf` | `true`, từ `C:/Program Files/Git/etc/gitconfig` |
| `.gitattributes` | Chưa có |
| Linux, WSL, Docker, Podman | **Không có** |

## Working tree

Nhánh `main`, HEAD `40c07a7`. Có nhiều thay đổi chưa commit, phần lớn từ trước các lượt hardening: 254 sửa, 69 xóa, 242 chưa track.

**Phát hiện:** không file nào trong 26 file bằng chứng được git track. 17 file bị `.gitignore` bỏ qua (`outputs/*`), gồm `final_evaluation_v1/plan.yaml`; `FINAL_EVIDENCE_MANIFEST.json` cũng bị bỏ qua. 9 file còn lại chưa track. Xem `CLEAN_CLONE_CRLF_REPORT.md`.

## SHA của file khóa và bằng chứng

`integrity_before.json`: bằng chứng 26/26 khớp manifest, khóa lịch sử 32/32 khớp bản ghi. Không thay SHA nào.

| Nhóm | File |
|---|---:|
| Bằng chứng, khóa lịch sử | 26, 32 |
| `final_evaluation_v1`, `baseline_alignment_v1` | 9, 10 |
| Config C5, plan, reward | 4 |
| Module lõi RL | 10 |
| Bảng, hình, manifest | 36 |
| Báo cáo lịch sử | 36 |
| `final_submission_v1`, `final_delivery_v1`, báo cáo hardening | 12, 17, 20 |
| ZIP A3 (chỉ băm, không dùng) | 6 |

## Cổng và tiến trình

- Cổng 8000, 5173, 9333, 9334: trống.
- Tiến trình `python`, `node`, `msedge` liên quan đến dự án: 0.

## `.runtime/pytest`

Tồn tại, tạo ngày 25/10/2026, không đọc được; chi tiết trong `RUNTIME_CLEANUP_REPORT.md`.

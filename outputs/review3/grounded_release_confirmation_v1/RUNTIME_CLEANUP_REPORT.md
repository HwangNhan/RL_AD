# Báo cáo `.runtime/pytest`

**Kết luận: chưa xóa được, không chặn release.** Không đổi ACL.

## Đã kiểm, chỉ trên đúng thư mục này

| Kiểm tra | Kết quả |
|---|---|
| `Get-Item` | Tồn tại; thư mục; tạo 25/10/2026 16:13, sửa lần cuối 16:13:50 |
| `ls` | `Permission denied` |
| `icacls` | `Access is denied` |
| `Get-Acl` | `Attempted to perform an unauthorized operation` |
| `rmdir`, không đệ quy | `Directory not empty` |
| Tài khoản hiện tại | `NguyenNhan` |

## Nguyên nhân

**Đã xác định:** tài khoản hiện tại không có quyền đọc ACL hay liệt kê thư mục, và thư mục không rỗng.

**Chưa xác định:** chủ sở hữu thật, nội dung, dung lượng, và vì sao quyền bị đặt như vậy. Không đọc được ACL thì không thể biết. `scripts/manual_stabilization_handoff.py` cho thấy vấn đề đã có từ các giai đoạn trước.

## Ảnh hưởng

| Lệnh | Kết quả |
|---|---|
| `python -m pytest ...` theo `pytest.ini` | Test dùng `tmp_path` lỗi ở bước dựng fixture: `WinError 5`. Thử lại: 2 pass, 6 error |
| `python scripts/run_grounded_release_tests.py` | **Không ảnh hưởng:** 187 pass, 1 skip |
| `python -m pytest ... --basetemp=<nơi khác>` | **Không ảnh hưởng** |
| Ứng dụng và `run_app.py` | **Không ảnh hưởng** (rehearsal 56/56) |
| Bản clone sạch | **Không ảnh hưởng:** không có thư mục này |

## Xử lý tùy chọn

Cần PowerShell Administrator, do bạn tự quyết định sau khi xem:

```powershell
takeown /F .runtime\pytest /R /D Y
icacls .runtime\pytest /grant "$($env:USERNAME):(OI)(CI)F" /T
Remove-Item .runtime\pytest -Recurse -Force
```

Chỉ áp dụng cho đúng thư mục này. Tôi không chạy vì brief không cho đổi ACL diện rộng và lệnh này cần quyền cao.

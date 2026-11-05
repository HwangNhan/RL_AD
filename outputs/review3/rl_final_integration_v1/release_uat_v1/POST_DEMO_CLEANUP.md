# Dọn dẹp sau demo

## 1. Dừng ứng dụng

Nhấn **Ctrl+C** ở cửa sổ `run_app.py`.

## 2. Kiểm tra không còn process

```powershell
foreach($p in 5173,8000){ "port $p : " + $(if(Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue){'ĐANG BẬN'}else{'trống'}) }
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'grounded_analysis_v1|uvicorn rladpath' } | Select-Object ProcessId,CommandLine
```

Kết quả đúng: hai cổng trống, lệnh thứ hai không in gì.

Nếu backend bị dừng khi đang có job, worker của job đó có thể còn chạy nốt cho tới khi xong. Dừng nó theo đúng `ProcessId` in ra:

```powershell
Stop-Process -Id <ProcessId>
```

## 3. Xóa dữ liệu demo

Chỉ xóa thư mục demo riêng. Xem đúng đường dẫn trước khi xóa:

```powershell
$env:RLADPATH_DATA_ROOT
Remove-Item -Recurse -Force "$env:TEMP\rladpath_demo"
Remove-Item Env:RLADPATH_DATA_ROOT
```

## 4. Không được xóa

- `outputs/review3/` (báo cáo, bảng, hình, bằng chứng)
- `outputs/reward_reference_v2_grounded/` (dữ liệu RL)
- `A3/` và `demo/_retired_a3/` (lịch sử và bản khôi phục)

## 5. Nếu đã chạy mà quên đặt data root

Dữ liệu sẽ nằm trong repo: `outputs/grounded_v2/`, `outputs/uploads/`, `configs/datasets/`, `outputs/graph_cache/`. Đừng xóa tay. Xóa dataset đó bằng nút xóa trên trang **Dữ liệu** (có thùng rác và khôi phục được), hoặc báo lại để xử lý.

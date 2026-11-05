# Báo cáo clone sạch và CRLF

**Kết luận:**
1. Line ending đã xử lý xong: clone sạch không còn bị chặn sai ở cả `autocrlf=false` và `true`.
2. **Vẫn còn một điều kiện đóng gói:** `git add -A` thông thường **không** đưa các file bị khóa vào repo, vì `.gitignore` có `outputs/*`. Phải force-add. Tôi không sửa `.gitignore` vì ngoài phạm vi brief.

## Cách kiểm

Working tree chưa commit, nên clone của HEAD không nói lên gì về bản này. Script dựng repo tạm **ngoài repository**, sao chép file hiện tại (không gồm `A3/`), commit trong repo tạm với `autocrlf=true` như máy này, rồi clone với từng chế độ. HEAD và index của repo làm việc không đổi (đã so SHA của index).

Script: `scripts/r3_probes/grounded_clean_clone_check.py`. Kết quả thô: `clean_clone_results.json`. Mọi thư mục tạm đã xóa.

## Kết quả

| Kịch bản | `autocrlf` | Cổng SHA | Hash đổi | File thiếu |
|---|---|---|---:|---:|
| `git add -A` thường | false | Chặn | 0 | **19** |
| `git add -A` thường | true | Chặn | 2 | **19** |
| Force-add file khóa, không `.gitattributes` | false | **Chặn sai** | **20** | 0 |
| Force-add file khóa, không `.gitattributes` | true | **Chặn sai** | **14** | 0 |
| Force-add file khóa, có `.gitattributes` | false | **Qua** | 0 | 0 |
| Force-add file khóa, có `.gitattributes` | true | **Qua** | 0 | 0 |

Trong hai kịch bản cuối, **bộ release chạy ngay trong clone: 187 pass, 1 skip** cho mỗi chế độ, gồm cả các test tamper. Cổng SHA vì vậy vẫn chặn file bị sửa.

## File bị ảnh hưởng khi chưa có `.gitattributes`

**`autocrlf=true`, 14 file (LF thành CRLF khi checkout):** 3 file `configs/*.yaml`, `R3_FINAL_RL_RESULTS.md`, `R3_FINAL_RL_RESULTS_ALIGNED.md`, `AMENDMENT.md`, `BASELINE_ALIGNMENT_REPORT.md`, `FINAL_RL_REPORT.md`, và 6 module lõi RL.

**`autocrlf=false`, 20 file (CRLF thành LF khi commit):** 9 file hình `.svg`, `plan.yaml` và `freeze.yaml` của `final_evaluation_v1`, `plan.yaml` của `baseline_alignment_v1`, các CSV và JSON kết quả. Ngoài 20 file này, `FINAL_EVIDENCE_MANIFEST.json` cũng đổi hash.

Hai chiều đều hỏng nên không thể chọn một kiểu xuống dòng chung. Việc đúng là giữ nguyên byte.

## Thay đổi

**`.gitattributes` (mới):** 77 dòng `<đường dẫn> -text`, đúng từng file bị khóa, không có pattern. Gồm 26 file bằng chứng, 32 file khóa lịch sử, manifest, ba file cấu hình và 18 hình (có trùng nhau). Không sửa file bằng chứng nào. Không đổi SHA nào. Không nới cổng.

**`tests/test_grounded_release_line_endings.py` (mới), 8 test, trong bộ release:**
- Mọi file khóa đều được miễn; chỉ file khóa được liệt kê; không pattern.
- Git thật: byte giữ nguyên qua commit và clone với `false`, `true`, `input`.
- Đối chứng không có quy tắc: `true` làm đổi file LF, `false` làm đổi file CRLF. Hai test này chứng minh phép thử phát hiện được lỗi.
- Cổng vẫn chặn file bị đổi xuống dòng bằng tay.

Trước khi tạo `.gitattributes`, hai test đầu thất bại đúng như mong đợi.

## Việc bạn cần quyết định khi commit

Lệnh `git add -A` không đủ. Cần một trong hai:

**Cách 1, force-add** (`clean_clone_results.json` đã kiểm cách này). Dùng đúng danh sách trong `.gitattributes`:

```bash
grep -v '^#' .gitattributes | awk 'NF{print $1}' | xargs git add -f --
git add -f outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml
```

Hai file cuối không bị khóa nhưng bộ test release đọc chúng.

**Cách 2, sửa `.gitignore`.** Cần thêm ngoại lệ cho từng thư mục cha dưới `outputs/`. Cách này chưa được kiểm.

**Nếu giao bằng ZIP từ allowlist,** cần đóng gói đủ các file này và kiểm tra lại.

## Tác động tới repo làm việc

Git sẽ xử lý các file bị khóa đã track theo `-text`, nên có thể hiện là đã sửa dù nội dung không đổi. Trong số 32 file khóa lịch sử, những file đã có trong HEAD có thể cần `git add` lại một lần khi commit.

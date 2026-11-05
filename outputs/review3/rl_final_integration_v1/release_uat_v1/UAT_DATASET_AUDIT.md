# Audit dataset UAT (chỉ đọc)

- **Script:** `scripts/r3_probes/rl_release_uat_dataset_audit.py`. Dữ liệu đầy đủ, gồm SHA-256 đủ độ dài, mọi bản sao và start/goal đã kiểm: `uat_dataset_audit.json`.
- **Cách kiểm tra:** mỗi ZIP được nhập qua luồng upload thật trong một data root tạm, rồi kiểm tra có đường đi bằng `build_env`. Không train, không chạy episode.
- **Bỏ qua:** ZIP trong thư mục test-temp, node_modules, dữ liệu retired.

**Tình trạng:** có dataset hợp lệ, không phải `UAT_DATASET_MISSING`.

**Giới hạn:** không có ZIP SharpHound **thật** nào nằm ngoài lab A3. Mọi ứng viên hợp lệ là dữ liệu ADSynth chuyển sang định dạng SharpHound.

## Ứng viên

| SHA (12 ký tự) | Byte | Nguồn | Domain | Node / edge / action | Trạng thái | d* lớn nhất đã kiểm |
|---|---:|---|---|---|---|---:|
| `e5dde5eace00`, `837793e0635b`, `62bbbfc3742d`, `4f1c2e869717`, `ecc0048982da`, `83beb1f02620` | ~39.000 | SharpHound thật (A3) | AD.RLADPATH.COM | — | **Loại:** A3 | — |
| `9fe02214512b` (`20261027001812_BloodHound.zip`) | 41.446 | SharpHound thật 2.17.1 | AD.RLADPATH.COM | — | **Loại:** cùng lab A3 (329/340 đối tượng trùng, có `GG_A3_ACL_TARGET`) | — |
| `b73b9cff2f9b` (`ad_r3_sharphound.zip`) | 563.240 | ADSynth | TESTLAB.LOCALE | — | **Loại:** graph của holdout luận văn | — |
| **`59ab15a72808`** (`v22_dev_2026102602.zip`) | 55.456 | ADSynth | TESTLAB.LOCALE | 1.154 / 5.602 / 23.414 | **Chọn: chính** | 2 |
| **`b377af347d2b`** (`v21_dev_2026102501.zip`) | 54.147 | ADSynth | TESTLAB.LOCALE | 1.113 / 5.481 / 29.409 | **Chọn: phụ** | 2 |
| `83498f40ae3e` (`v22_dev_2026102601.zip`) | 55.512 | ADSynth | TESTLAB.LOCALE | 1.158 / 5.605 / 22.097 | Hợp lệ | 2 |
| `54465748e7d5` (`v22_dev_2026102604.zip`) | 55.620 | ADSynth | TESTLAB.LOCALE | 1.162 / 5.624 / 25.199 | Hợp lệ | 2 |
| `11c1bd162500` (`v21_dev_2026102503.zip`) | 54.308 | ADSynth | TESTLAB.LOCALE | 1.110 / 5.589 / 20.751 | Hợp lệ | 2 |
| `124b2b56b185` (`v22_dev_2026102603.zip`) | 55.742 | ADSynth | TESTLAB.LOCALE | 1.155 / 5.654 / 30.848 | Hợp lệ | 1 |
| `a899f8efcc3f` (`v21_dev_2026102504.zip`) | 54.097 | ADSynth | TESTLAB.LOCALE | 1.115 / 5.465 / 23.732 | Hợp lệ | 1 |
| `7101e53354bb` (`v21_dev_2026102502.zip`) | 54.549 | ADSynth | TESTLAB.LOCALE | 1.112 / 5.640 / 28.157 | Hợp lệ | 1 |
| `fbf9c8b8e372` (`dev_1413.zip`) | 54.223 | ADSynth | TESTLAB.LOCALE | 1.109 / 5.535 / 32.576 | Hợp lệ | 1 |
| `6e370ef374c2` (`report_1414.zip`) | 45.491 | ADSynth | TESTLAB.LOCALE | 1.049 / 3.639 / 52.717 | Hợp lệ | 1 |
| `c35f66d88a14` (`v22_ext_2026102701.zip`) | 55.277 | ADSynth | TESTLAB.LOCALE | 1.147 / 5.598 / 22.818 | Hợp lệ | 1 |

**JSON trong mỗi ZIP ADSynth:** users, groups, computers, domains, gpos, ous, containers. Không ZIP nào có tên member traversal, đường dẫn tuyệt đối hay symlink.

**d*** chỉ đo trên tối đa 5 start/goal do hệ thống gợi ý, không phải giá trị lớn nhất của cả graph.

## Lựa chọn

Thứ tự trong brief: (1) SharpHound hiện hành không thuộc A3 → không còn ZIP nào, vì ZIP thật duy nhất là của lab A3. (2) Dataset lab mới hơn đã xác minh → không có. (3) Dữ liệu tổng quát → **chọn ZIP ADSynth**.

| Vai trò | Start → goal | Goal mode | d* |
|---|---|---|---:|
| Chính | `WS-00000` → `ENTERPRISE ADMINS` | OBJECT_CONTROL | 2 |
| Phụ | `S-00060` → `ENTERPRISE ADMINS` | OBJECT_CONTROL | 2 |
| Không có đường | `DVILLAMAYOR00001` → `ENTERPRISE ADMINS` | OBJECT_CONTROL | — |

Hai ZIP chọn có d* = 2 để kiểm tra đường nhiều bước. Chúng không phải graph của holdout. Kết quả UAT không được nhập vào holdout hay luận văn.

## Việc cần anh/chị

Nếu muốn UAT trên dữ liệu SharpHound **thật**, cần một ZIP từ môi trường khác lab A3. Upload nó theo `DEMO_RUNBOOK.md`; không cần sửa code.

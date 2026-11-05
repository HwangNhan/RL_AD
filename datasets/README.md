# Dữ liệu môi trường AD cho RL (sinh bằng ADSynth, pipeline `generate`)

Gồm 2 file đồ thị, cùng định dạng, cùng domain `TESTLAB.LOCALE`, quy mô ~50k node.

| | `ad_easy.jsonl` | `ad_hard.jsonl` |
|---|---|---|
| Vai trò | Môi trường **dễ / nhiều lỗi cấu hình** (curriculum bước đầu) | Môi trường **khó / ít lỗi cấu hình** (train chính, kiểm tra tổng quát hóa) |
| Tham số sinh | `ad_easy_params.json` (= preset gốc `vul_50k`) | `ad_hard_params.json` (bản tự chỉnh từ `secure_50k`, tăng nhẹ misconfig) |
| Dung lượng | 97 MB | 74 MB |
| Số node | 50.141 | 48.286 |
| Số edge | 377.581 | 236.431 |
| User | 16.604 | 15.003 |
| Computer | 16.609 | 25.009 |
| Group | 16.834 | 8.179 |
| OU / GPO / Domain / Container | 48 / 41 / 1 / 1 | 48 / 41 / 1 / 1 |
| Node `Compromised` (điểm xuất phát gợi ý) | 3 | 4 |
| Cạnh `HasSession` | 150.225 | 86.843 |
| Cạnh quyền tấn công (không tính MemberOf/Contains/HasSession/GpLink) | ~13.500 | 843 |
| Có đường tới Domain Admins* | 78,6% User (13.047 / 16.607) | 41,3% User (6.201 / 15.007) |
| Độ dài đường trung bình / dài nhất* | 2,00 / 3 bước | 3,17 / 12 bước |

\* Đo trên **toàn bộ User** làm điểm xuất phát, theo các cạnh khai thác được (xem mục "Các loại edge"), bằng `scripts/measure_paths.py`. Đây là phép đo của riêng chúng tôi, không phải số liệu do ADSynth cung cấp. Chi tiết quá trình tạo và kiểm chứng ở `PROVENANCE.md`.

Tham số khác biệt chính giữa hai bản: `perc_misconfig_sessions`, `perc_misconfig_permissions`, `perc_misconfig_nesting_groups`, `perc_misconfig_permissions_on_groups`, `misconfig_permissions_to_tier_0.limit`, `ACLsProbability.AddMember`, `Admin_Percentage`.

Lưu ý về seed: file tham số có trường `seed` và lệnh `generate` có đọc nó (`ADSynth.py`, `random.seed`). Đã thử chạy lại `ad_medium` hai lần: **cấu trúc đồ thị giống hệt** (cùng node, cùng edge), chỉ khác một số `objectid`, mốc thời gian (`pwdlastset`, `lastlogon`...) và vài đường dẫn, nên file không giống từng byte. Hãy giữ nguyên các file này làm bản gốc.

## Bản thứ ba: `ad_medium.jsonl`

Sinh từ `ad_medium_params.json` (do người dùng soạn, lấy `ad_hard` làm gốc, đưa vào `A1/outputs/review3/`), seed `20261101`. Quy mô nhỏ hơn nhiều.

| | `ad_medium.jsonl` |
|---|---|
| Số node / edge | 8.643 / 26.753 |
| User / Computer / Group | 3.003 / 3.009 / 2.536 (và 4 node `Compromised`) |
| `HasSession` | 1.559 |
| Cạnh quyền tấn công | 807 (gồm `GenericAll` 166, `WriteOwner` 109, `WriteDacl` 107, `GenericWrite` 101, `AdminTo` 59, `Owns` 53...) |
| Node `Compromised` | 4, đều `highvalue=false`, `admincount=false` (tức là user thấp quyền) |
| User là thành viên Domain Admins (kể cả lồng nhóm) | 523 / 3.007 = **17,4%** |
| User **không phải** DA nhưng có đường tới DA | **8 / 2.484 = 0,3%** |

### So sánh ba bản (đo bằng cùng một cách)

| | `ad_easy` | `ad_hard` | `ad_medium` |
|---|---|---|---|
| Số User | 16.607 | 15.007 | 3.007 |
| User đã là thành viên DA (lồng nhóm) | 77,2% | 18,5% | 17,4% |
| User **chưa** là DA | 3.779 | 12.235 | 2.484 |
| ...trong đó có đường tới DA | 219 (5,8%) | **3.429 (28,0%)** | **8 (0,3%)** |
| ...độ dài đường trung bình / dài nhất | 3,00 / 3 | 4,14 / 12 | 3,00 / 3 |

Cách đọc: số "có đường tới DA" ở bảng đầu README tính cả những User **đã là DA** (đường 1–2 bước qua `MemberOf`). Với bài toán RL tấn công, nên xét nhóm "chưa phải DA". Theo cách đo này `ad_hard` là bản có nhiều tình huống nhất, còn `ad_medium` hiện **gần như không có đường tấn công thật** cho User thường (chỉ 8 điểm xuất phát).

## Định dạng

JSONL: mỗi dòng là một object JSON, là một node hoặc một edge (định dạng xuất APOC của Neo4j). Đuôi `.jsonl` do chúng tôi đặt, file gốc của ADSynth có đuôi `.json`.

### Node (`"type": "node"`)

```json
{"id":"75","labels":["Base","User"],"type":"node","properties":{...}}
```

| Trường | Ý nghĩa | Mức quan trọng |
|---|---|---|
| `id` | Id node (chuỗi), dùng để nối với edge | **Chính** |
| `labels` | Danh sách nhãn. Bỏ `Base`; loại node là **nhãn cuối** (`User`, `Computer`, `Group`, `OU`, `GPO`, `Domain`, `Container`, `Compromised`). `Compromised` là User đã bị chiếm, dùng làm điểm xuất phát | **Chính** |
| `properties.name` | Tên đầy đủ, ví dụ `TMCHUGH05959@TESTLAB.LOCALE`. Dùng để tìm `DOMAIN ADMINS@...` | **Chính** |
| `properties.objectid` | SID / định danh AD | Phụ |
| `properties.highvalue` | Tài sản giá trị cao (Tier-0), có thể dùng để xác định đích | **Chính** |
| `properties.owned` | Đã bị chiếm hay chưa | **Chính** |
| `properties.enabled` | Tài khoản/máy đang bật | Có ích |
| `properties.admincount` | Có quyền admin (User, Group) | Có ích |
| `properties.distinguishedname` | DN, chứa tên OU (ví dụ `OU=T1 Admin`) nên có thể suy ra tier | Có ích |
| `properties.domain` | Tên domain | Phụ |
| `properties.displayname`, `description`, `pwdlastset`, `lastlogon`, `lastlogontimestamp` | Thông tin mô tả, thời gian | Phụ |

Thuộc tính riêng theo loại node:

- **User:** `hasspn`, `serviceprincipalnames` (Kerberoast), `dontreqpreauth` (AS-REP roast), `unconstraineddelegation`, `passwordnotreqd`, `pwdneverexpires`, `sensitive`, `sidhistory`, `savedcredentials`. Có thêm `special_role` ở ~1.300 user (chúng tôi chưa xác định ý nghĩa chính xác).
- **Computer:** `operatingsystem`, `haslaps`, `unconstraineddelegation`, `privesc`, `creddump`, `exploitable`.
- **GPO:** `exploitable`, `gpcpath` (chỉ vài GPO có).
- **OU:** `blocksInheritance`.
- **Domain:** `functionallevel`.
- `plane`, `runId`: siêu dữ liệu của lần sinh, không dùng cho RL.

Không phải node nào cũng có đủ thuộc tính (ví dụ ~3–6 node mỗi loại thiếu thuộc tính), nên code đọc phải dùng giá trị mặc định.

Quan sát: một số node có hai nhãn `Group` và `User` cùng lúc. Nếu cần chắc chắn, kiểm tra thêm khi chuẩn hóa.

### Edge (`"type": "relationship"`)

```json
{"type":"relationship","id":"r_0","label":"Contains",
 "start":{"id":"0","labels":[...]},"end":{"id":"1","labels":[...]},"properties":{}}
```

| Trường | Ý nghĩa | Mức quan trọng |
|---|---|---|
| `label` | **Loại quan hệ** (xem bảng dưới) | **Chính** |
| `start.id` | Node nguồn, khớp với `id` của node | **Chính** |
| `end.id` | Node đích | **Chính** |
| `id` | Id edge (`r_0`, `r_1`...) | Phụ |
| `properties.isacl` | Cạnh sinh từ ACL (khoảng 20.400 edge mỗi file) | Có ích |
| `properties.isinherited` / `isInherited`, `inheritanceType`, `enforced`, `fromgpo` | Chi tiết ACL / GPO, hiếm gặp | Phụ |

### Các loại edge (`label`)

Cấu trúc (không phải bước tấn công): `Contains`, `GpLink`.

Nhóm / phiên: `MemberOf`, `HasSession`.

Cạnh khai thác:
- Quyền ACL: `GenericAll`, `GenericWrite`, `WriteDacl`, `WriteOwner`, `Owns`, `AllExtendedRights`, `AddMember`, `AddSelf`, `ForceChangePassword`.
- Truy cập máy: `AdminTo`, `CanRDP`, `CanPSRemote`, `ExecuteDCOM`, `SQLAdmin`.
- Ủy quyền / LAPS: `AllowedToDelegate`, `AllowedToAct`, `ReadLAPSPassword`.
- DCSync: `GetChanges`, `GetChangesAll`.

| Loại edge | `ad_easy` | `ad_hard` |
|---|---|---|
| MemberOf | 163.666 | 100.455 |
| HasSession | 150.225 | 86.843 |
| Contains | 50.098 | 48.243 |
| AllowedToDelegate | 1.666 | 31 |
| SQLAdmin | 1.635 | 25 |
| AdminTo | 1.630 | 50 |
| ReadLAPSPassword | 1.621 | 39 |
| CanPSRemote | 1.618 | 24 |
| CanRDP | 1.614 | 29 |
| ExecuteDCOM | 1.609 | 29 |
| AllowedToAct | 1.564 | 27 |
| GenericAll | 171 | 171 |
| WriteOwner / WriteDacl / GenericWrite | 108 / 106 / 98 | 103 / 110 / 102 |
| Owns | 53 | 53 |
| GpLink | 42 | 42 |
| AllExtendedRights | 26 | 24 |
| AddSelf / ForceChangePassword / AddMember | 11 / 8 / 7 | 11 / 8 / 7 |
| GetChanges / GetChangesAll | 3 / 2 | 3 / 2 |

## Cách dùng khuyến nghị cho RL

- **Đích:** node `Group` có tên chứa `DOMAIN ADMINS` (mỗi file có đúng 1), hoặc các node `highvalue = true`.
- **Điểm xuất phát:** node `Compromised`, hoặc User bất kỳ. Với `ad_hard`, chỉ ~41% User có đường tới DA nên cần lọc các cặp (xuất phát, đích) có đường đi.
- **Cạnh khai thác:** các cạnh trong nhóm "Nhóm / phiên" và "Cạnh khai thác" ở trên. Bỏ `Contains` và `GpLink`.
- **Gợi ý curriculum:** huấn luyện trên `ad_easy` (2–3 bước) trước, sau đó `ad_hard` (đến 12 bước, nhiều điểm xuất phát không có đường).
- File lớn (74–97 MB): nên parse một lần rồi cache (pickle hoặc npz).

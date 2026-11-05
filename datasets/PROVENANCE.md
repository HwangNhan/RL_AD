# Bằng chứng quá trình tạo dữ liệu

Tài liệu ghi lại cách tạo `ad_easy.jsonl` và `ad_hard.jsonl`: công cụ, lệnh đã chạy, tham số, kết quả, và những điều chưa kiểm chứng. Mô tả các trường dữ liệu nằm ở `README.md`.

## 1. Môi trường

| Mục | Giá trị |
|---|---|
| Ngày thực hiện | 2026-10-31 (các giờ bên dưới là giờ máy, theo thời gian sửa file) |
| Máy / OS | Windows 11 Home, Git Bash |
| Python | 3.14.8 |
| Công cụ | ADSynth, thư mục `C:\Users\NguyenNhan\Downloads\ADSynth-main\ADSynth-main` (bản tải về, không phải git repo nên không có commit hash) |
| Thư viện | `pip install -r requirements.txt` (`tabulate`, `neo4j==4.4.10`) |
| Mã nguồn ADSynth | **Không sửa**. Mọi thay đổi chỉ là tham số đầu vào và biến môi trường |

Dữ liệu được sinh bằng CLI tương tác `python -m adsynth`, lệnh `generate` (pipeline on-prem). Lệnh được đưa vào qua stdin, không gõ tay trong prompt.

## 2. Diễn biến theo thứ tự

### Bước 1: thử `run.py` (pipeline hybrid): **không dùng**
- Lệnh: `python run.py --seed 42 --output-dir generated_datasets --run-id env-001`
- Lần đầu lỗi `UnicodeEncodeError` (console Windows cp1252 không in được ký tự "→"). Khắc phục không sửa code: đặt biến môi trường `PYTHONUTF8=1`.
- Kết quả: graph nhỏ, khoảng 300 node và chỉ 73 relationship (100 user, 8 computer, 21 group...), cả 4 invariant I1–I4 đạt.
- Kết luận: quá ít cạnh tấn công cho RL. Loại bỏ và đã xóa thư mục `env-001`.

### Bước 2: thử pipeline `generate` với preset `vul_5k`: **không dùng**
- Lệnh (qua stdin): `setparams adsynth/experiment_params/vul_5k.json` rồi `generate`.
- Kết quả: 5.274 node, 28.364 edge, có đủ các loại cạnh tấn công. Chạy mất ~0,4 giây.
- Kết luận: pipeline `generate` phù hợp. Chuyển sang quy mô 50k.

### Bước 3: sinh `vul_50k` và `secure_50k` (17:09)
- `vul_50k`: 50.141 node, 377.581 edge, mất 6,18 giây. **Trở thành `ad_easy.jsonl`.**
- `secure_50k`: 48.286 node, 235.716 edge, mất 3,56 giây. **Không giữ**, vì từ các node `Compromised` hoàn toàn không có đường tới Domain Admins (reward luôn 0).

### Bước 4: kiểm tra đường tấn công, rồi tạo bản trung gian
- Phát hiện: `vul_50k` chỉ cách DA 2 bước từ cả 3 điểm xuất phát (quá dễ), `secure_50k` không có đường (quá khó).
- So sánh tham số `vul_50k` với `secure_50k` để tìm tham số quyết định độ khó: `perc_misconfig_sessions`, `perc_misconfig_permissions`, `perc_misconfig_nesting_groups`, `perc_misconfig_permissions_on_groups`, `misconfig_permissions_to_tier_0.limit`, `ACLs.ACLsProbability.AddMember`, `Admin.Admin_Percentage`, cùng các tham số số lượng (`nUsers`, `nComputers`...).
- Tạo 4 bản `mid1`–`mid4` bằng `scripts/make_hard_params.py` (sao chép `secure_50k.json`, nâng dần các tham số trên) rồi sinh graph (17:16, ~3,5–3,9 giây mỗi bản).
- Đo phân bố độ dài đường đi từ 400 User ngẫu nhiên tới nhóm Domain Admins (lần đo đầu, trên mẫu 400):

| Graph | Có đường tới DA | Trung bình | Dài nhất (trong mẫu) |
|---|---|---|---|
| secure_50k | 1% | 2,2 | 3 |
| mid1 | 40% | 3,2 | 10 |
| mid2 | 64% | 2,7 | 6 |
| mid3 | 84% | 2,2 | 4 |
| mid4 | 80% | 2,0 | 3 |
| vul_50k | 77% | 2,0 | 3 |

- Chọn `mid1` làm bản khó vì có phân bố độ dài rộng nhất, và còn nhiều User không có đường (buộc agent học nhận biết). **`mid1` trở thành `ad_hard.jsonl`.**

### Bước 5: gộp và dọn
- Chỉ giữ `ad_easy` (`vul_50k`) và `ad_hard` (`mid1`).
- Xóa các file do phiên này sinh ra và không dùng: `secure_50k`, `mid2`–`mid4`, các file thô có timestamp, `env-001`. Các file có sẵn từ trước (ví dụ `2026-10-23_*.json`, `ad_rl_dataset_seed100`, `capstone_rl_run`) **không bị đụng tới**.
- Copy hai file `.jsonl` vào `C:\Users\NguyenNhan\Desktop\A1\datasets\`, kiểm tra bằng `cmp` thấy giống hệt từng byte.

## 3. Tham số

- `ad_easy_params.json` là bản copy nguyên vẹn của `adsynth/experiment_params/vul_50k.json`.
- `ad_hard_params.json` được sinh từ `secure_50k.json`. So sánh bằng `diff` thấy chỉ khác 5 chỗ:

| Tham số | `secure_50k` | `ad_hard` |
|---|---|---|
| `graph_name` | secure_50k | mid1 |
| `perc_misconfig_sessions` (Customized, Low) | 0,05 | 2 |
| `perc_misconfig_permissions` (Customized, Low) | 0,08 | 1,5 |
| `perc_misconfig_nesting_groups` (Customized, Low) | 0 | 3 |
| `perc_misconfig_permissions_on_groups` (Customized, Low) | 0 | 3 |

Các tham số `AddMember`, `Admin_Percentage` và `misconfig_permissions_to_tier_0.limit` trong `mid1` trùng với `secure_50k` (15, 10, 1). Chúng chỉ khác ở `ad_easy`.

Các giá trị của `mid1` là do chúng tôi tự đặt, **không phải preset của ADSynth** và không có tài liệu nào xác nhận chúng tương ứng với mức độ "thực tế" nào.

## 4. Kết quả kiểm chứng cuối cùng

Chạy `scripts/measure_paths.py` trên hai file cuối. Điểm xuất phát là **toàn bộ User**, đích là nhóm `DOMAIN ADMINS` (mỗi file có đúng 1), đi theo các cạnh khai thác (xem script):

| | User | Có đường tới DA | Trung bình | Dài nhất | Phân bố độ dài (bước: số User) |
|---|---|---|---|---|---|
| `ad_easy` | 16.607 | 78,6% (13.047) | 2,00 | 3 | 1:221, 2:12.607, 3:219 |
| `ad_hard` | 15.007 | 41,3% (6.201) | 3,17 | 12 | 1:90, 2:2.676, 3:114, 4:3.123, 5:43, 6:64, 7:33, 8:13, 9:21, 10:13, 11:4, 12:7 |

Số dòng: `ad_easy` 427.722, `ad_hard` 284.717 (mỗi dòng là một node hoặc edge).

## 5. Mã băm SHA-256

| File | SHA-256 |
|---|---|
| `ad_easy.jsonl` | `489c597a63dbacae30ed4b33e5df6587eb6bb71885bd9119f6e0449ad00ee26a` |
| `ad_hard.jsonl` | `18d68de947ed9992befd739ac247086aa77ddb86a8786580a1d347d48d41e92e` |
| `ad_easy_params.json` | `f43e8fdc21d4b0b2f87528a28a7870b9789535ea9b7785943449cfce7dbe1191` |
| `ad_hard_params.json` | `dcaf3616aecb29dde7085147e1bc0c391a94077f969b462d0e8346e89b40d0da` |
| `scripts/make_hard_params.py` | `151d296609166002609b52409fc201b5b135f96e22f69890ce0f708fa2d1ebdb` |
| `scripts/measure_paths.py` | `1f6555743c7e4c8bbddacebbb774d3279667939452c7b5dfd1faf123e5607aed` |

Kiểm tra lại: `sha256sum ad_easy.jsonl ad_hard.jsonl`.

## 5b. Bản thứ ba: `ad_medium` (sinh ngày 2026-10-31, khoảng 19:06)

- **Tham số:** `ad_medium_params.json`, do người dùng soạn tại `C:\Users\NguyenNhan\Desktop\A1\outputs\review3\ad_medium_params.json`, lấy `ad_hard_params.json` làm gốc. Đã đối chiếu bằng `diff` thấy khớp với bảng thay đổi trong yêu cầu (quy mô 3.000 user / 3.000 computer, `nestingGroupProbability` 15, `nGroupsPerUsers` [2,4], `nResourcesThresholds` [150,160], các tỷ lệ misconfig sessions 10 / permissions 8 / nesting 5 / permissions_on_groups 10, `tier_0.limit` 3, `user_comp` 3, `seed` 20261101, `graph_name` r3_medium_6k). **Không chỉnh thêm tham số nào.**
- **Lệnh:** `setparams <đường dẫn file params>` rồi `generate` (qua stdin, `PYTHONUTF8=1`). Chạy 0,44 giây, không lỗi.
- **Kết quả:** 8.643 node, 26.753 edge (README có số chi tiết). Khác với dự kiến "khoảng 6–8k node" một chút (8,6k).
- **Chạy lần hai** để kiểm chứng seed (xem giới hạn 1): file cuối cùng đã xóa, chỉ giữ lần chạy đầu.
- **`user_comp = 3`:** sinh ra 4 node `Compromised`, đều `highvalue=false` và `admincount=false`, tức là user thấp quyền. Chưa rõ vì sao là 4 chứ không phải 3, chưa kiểm tra.
- **Phát hiện chính:** 17,4% User đã là thành viên Domain Admins nhờ lồng nhóm, và chỉ **8 trên 2.484** User chưa là DA có đường tới DA. Tức `ad_medium` hiện gần như "chết" cho bài toán tấn công, đúng khả năng mà người soạn tham số đã nêu trước.
- **Đo lại cả `ad_easy` và `ad_hard` theo cách này:** `ad_easy` có 77,2% User đã là DA (số "78,6% có đường" ở mục 4 chủ yếu là những User này), trong khi User chưa là DA chỉ 5,8% có đường. `ad_hard` có 28,0% User chưa là DA có đường (dài đến 12 bước). Vì vậy các con số ở mục 4 nên đọc kèm bảng so sánh trong `README.md`.

| File | SHA-256 |
|---|---|
| `ad_medium.jsonl` | `8d11a3284a9261dbc3cdacb36ad51967bb9f1113a7a11778c7bdca1527950811` |
| `ad_medium_params.json` | `31716cce5d6f281305211d31d70f678d75785f4a73c85bb9ce0d230b4fc077bb` |

## 6. Cách tái tạo và giới hạn

Sinh lại (từ thư mục `ADSynth-main\ADSynth-main`):

```
export PYTHONUTF8=1
printf "setparams adsynth/experiment_params/vul_50k.json\ngenerate\nexit\n" | python -m adsynth
printf "setparams <đường dẫn>/ad_hard_params.json\ngenerate\nexit\n" | python -m adsynth
```

File xuất ra nằm ở `generated_datasets/<timestamp>.json`.

**Giới hạn cần biết:**
1. **Không tái lập được từng byte, nhưng cấu trúc tái lập được.** *(Sửa lại: bản trước ghi nhầm là pipeline không có seed.)* File tham số có trường `seed` (cả `vul_50k` và `mid1` đều là 1) và `ADSynth.py` gọi `random.seed(seed)`. Đã kiểm chứng trên `ad_medium` bằng cách chạy hai lần: cùng tập node và cùng tập edge, chỉ khác một số `objectid`, `pwdlastset`, `lastlogon`, `lastlogontimestamp`, `distinguishedname`, `gpcpath`. Chưa kiểm chứng lại như vậy cho `ad_easy` và `ad_hard`, nhưng cùng cơ chế nên khả năng cao là giống. Mã băm ở mục 5 vẫn là bằng chứng của đúng các file này.
2. **Số liệu đường tới DA là phép đo của chúng tôi.** Việc chọn tập cạnh "khai thác được", coi nhóm `DOMAIN ADMINS` là đích, và chiều đi theo hướng `start -> end` là giả định của chúng tôi. Chúng tôi chưa đối chiếu với BloodHound hay với code ở `A1`.
3. **Lần đo đầu ở bước 4 chỉ là mẫu 400 User,** nên "dài nhất 10" của `mid1` không còn chính xác. Con số đúng khi đo toàn bộ là 12 (mục 4).
4. Ý nghĩa thuộc tính `special_role` (~1.300 User) và việc một số node mang cả hai nhãn `Group` và `User` chưa được xác minh.
5. Chưa chạy thử huấn luyện RL trên hai file này, và chưa kiểm tra code `A1` đọc được định dạng này.

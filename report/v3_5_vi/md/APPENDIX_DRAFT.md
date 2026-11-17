# APPENDIX A - HỒ SƠ TÁI LẬP VÀ ĐÓNG BĂNG MÃ NGUỒN

## A.1. Đóng băng mã nguồn và các hợp đồng

Phần mềm mô tả trong Chương 3 và 4 được đóng băng thành một commit với một tag có chú thích (Table 9.?fz). Gói mã nguồn đã đóng băng được dựng từ các byte của vùng làm việc tại commit đó, vì bốn tệp nguồn được lưu với ký tự xuống dòng kiểu Windows và digest nguồn Demo được tính trên chính các byte đó. Table 9.?ct liệt kê các định danh hợp đồng mà mọi bản ghi kết quả và bản xuất đều mang; một kết quả có hợp đồng khác sẽ không bao giờ được dùng lại.

Table 9.?fz: Các định danh đóng băng mã nguồn

| Mục | Giá trị |
|---|---|
| Commit | c0dd693153a57e58f4a80d512859d189240e13ee |
| Tag | goal-a-v4-demo-freeze-20261115 |
| Phiên bản / digest mô hình | a3-capabilities-v4-goal-a-gpo / 158786681eb81c207be86d6f253c6cc3d3ec76311634f4015c89c3a85ff2f719 |
| Digest nguồn phân tích Demo | 0ea3f1d7cb234e2a08c7fb6a01879992fddbf9c269580eb3a37f950df4bcbe84 |
| Digest cấu hình C5 | e499e2b525221b64d4374c99c19793fa8ed195f07aa28b7fefd2667b0496a0af |
| Gói mã nguồn đã đóng băng (SHA-256) | 3d05e594e2cfdf94abdd01a1aa1cb7e256d8c1ffb1de2d434964becacf705554 |
| Chấp nhận gói đã đóng băng | Table 4.?fa (Section 4.12.4) |

Table 9.?ct: Các định danh hợp đồng của hệ thống đã đóng băng

| Hợp đồng | Định danh |
|---|---|
| Phân tích Demo | goal-a-v4-demo-h8-four-methods-v2 (H = 8, FULL_PROFILE, seed manifest 20261104) |
| Tập phương pháp | goal-a-v4-demo-four-method-v1 (Q-learning, Dijkstra, Myopic Greedy, DP) |
| Q-policy (job Demo mới) | goal-a-v4-demo-q-policy-t2-staged-v1; lịch học staged-c5-50k-k1-150k-v1; 200,000 episode |
| Phần thưởng | C5 Frozen (−1 / +100 / −50) |
| Xác minh nút thắt | goal-a-v4-verified-choke-v1 |
| Xác minh cấu trúc theo cặp | goal-a-v4-structural-pair-v1 |
| Overview dataset / tổng hợp | goal-a-v4-dataset-overview-v1 / goal-a-v4-overview-aggregation-v1 |
| Structural planner | goal-a-v4-structural-planner-v2 (goal-a-v4-structural-planner-v1 vẫn đọc được như lịch sử) |

## A.2. Tái lập và gói bằng chứng

Mã nguồn, cấu hình và dataset nghiên cứu nằm trong commit phát hành d333dd2; commit đã đóng băng c0dd693 giữ nguyên các digest mô hình và nguồn Demo cùng 615 dòng kết quả đã đăng ký. Các tệp kết quả của các lần chạy ngày 2026-11-14, 615 dòng kết quả C5 đã khóa, 615 dòng T2, các kế hoạch đã khóa của mọi vòng, các script phân tích và ảnh chụp bằng chứng Demo3 được lưu ngoài quản lý phiên bản và được bàn giao thành một gói bằng chứng riêng, có digest SHA-256 của mọi tệp. Một công cụ kiểm tra chỉ dùng thư viện chuẩn trong gói tính lại các con số chính của Chương 4 từ các tệp đã lưu (64 trên 64 kiểm tra khớp). Các lệnh tái lập, danh sách tệp, digest của mọi tạo phẩm và kế hoạch, các dòng theo lần chạy và trung bình theo task của 41 task không được chép lại ở đây. Các tài liệu này có trong gói bằng chứng đi kèm.

Overview Demo3 và hai job phân tích sâu của nó được sao chép có kiểm tra SHA-256 của mọi tệp trước và sau khi sao chép, theo một manifest riêng (Appendix E). Ảnh chụp này không thuộc commit c0dd693; nó là bằng chứng kỹ thuật và không thuộc 615 lần chạy đã đăng ký.

## A.3. Tổng quan kỹ thuật về kiến trúc logic

Figure 9.?ov trình bày kiến trúc logic đầy đủ ở dạng nguyên bản. Vì kiến trúc đầy đủ gồm sáu giai đoạn và nhiều liên kết giữa các giai đoạn, Figures 9.?oc(a)–(c) cung cấp các góc nhìn phóng to theo khổ dọc. Tệp PNG độ phân giải đầy đủ và mã nguồn Draw.io có thể chỉnh sửa được bàn giao cùng báo cáo.

![Figure 9.?ov: Kiến trúc logic đầy đủ của RL-ADPath](fig:arch_full)

Figure 9.?oc(a)–(c) là các vùng cắt chữ nhật từ cùng tệp PNG, in cùng một tỉ lệ và không thay đổi gì khác; các vùng liền kề chồng nhau một chút để mũi tên qua ranh giới giai đoạn vẫn hiển thị. Mũi tên “task” đi từ panel (a) sang panel (b); các mũi tên “occupancy” và “same environment” đi từ panel (b) sang panel (c). Figure 9.?ov là kiến trúc logic, không phải kiến trúc vật lý (Figure 3.?ph). Tệp bàn giao: `RL_ADPath_Overall_Architecture_v4.drawio.png` và `RL_ADPath_Overall_Architecture_v4.drawio`.

![Figure 9.?oc: Các góc nhìn nguyên bản phóng to của kiến trúc logic](fig:arch_crops)

# APPENDIX B - LỊCH SỬ PHÁT TRIỂN CHÍNH SÁCH

Mọi vòng trong phụ lục này là bằng chứng phát triển: chúng được dùng để chọn chính sách và không thể xác nhận nó. Vòng đóng kỹ thuật không tìm thấy lỗi cài đặt nào đằng sau sự bất ổn của C5 (ví dụ, job C5 trên Demo2 cho 13.8781 trong khi DP là 27.3943); chẩn đoán của nó chỉ ra phương sai ước lượng dưới 0.5/√n với các phần thưởng kết thúc cách xa nhau (+99 / −1 / −51), mà không tách được bước học khỏi các yếu tố khác. Bốn ứng viên sau đó được đăng ký trước trên 21 task phát triển × 5 seed (K0 = C5, K1 với 0.1/√n, và cả hai với 200,000 episode là K2 và K3), tiếp theo là họ K4 hybrid và T2 (Table 41).

Table 41: Kết quả phát triển, 21 task × 5 seed, mức task, không mang tính xác nhận

| Chính sách | TB / trung vị Q − Dijkstra | TB / trung vị DP − Q | Trung vị SD giữa các seed | Trung vị dự phòng trạng thái chưa thấy |
|---|---|---|---|---|
| C5-50k (K0) | 11.283 / 11.639 | 1.523 / 0.428 | 0.319 | 0.146 |
| K1-50k | 12.116 / 13.2923 | 0.691 / 0.187 | 0.076 | 0.027 |
| K4-A (N0 = 100) | 12.062 / 12.222 | 0.745 / 0.240 | 0.211 | 0.142 |
| K4-B (N0 = 500) | 11.888 / 12.042 | 0.918 / 0.239 | 0.236 | 0.164 |
| K4-C (N0 = 2,000) | 11.727 / 12.994 | 1.080 / 0.388 | 0.331 | 0.142 |
| C5-200k (K2) | 11.527 / 11.919 | 1.279 / 0.196 | 0.164 | 0.080 |
| K1-200k (K3) | 12.359 / 13.298 | 0.447 / 0.094 | 0.040 | 0.011 |
| **T2 Staged** | **12.390 / 13.2802** | **0.416 / 0.066** | **0.037** | **0.040** |

Figure 9.?sc so sánh các lịch bước học của các ứng viên phát triển.

![Figure 9.?sc: Các lịch bước học được so sánh trong quá trình phát triển (C5, K1, K4-B, T2)](fig:figB_schedules_full)

T2 được đăng ký trước với kế hoạch riêng; trong 105 lần chạy mới, checkpoint của nó tại episode 50,000 có Q SHA của C5-50k ở 105/105 lần chạy, và không lần chạy nào có Q > DP, STOP ban đầu, sự cố dừng chương trình hay hết thời gian. Tuy vậy nó vẫn trượt cổng G5 khoảng 0.012 trên task trung vị, nên kết quả được ghi lại là “no staged promotion”. So với K1, mức cải thiện của nó nhỏ và không đồng nhất, và nó tốn gấp bốn lần số episode. Kết quả phát triển theo task của T2 có trong gói bằng chứng đi kèm.

Trước mọi lần dùng cho Demo, T2 được chạy nguyên trạng trên 49 task khác của cùng đồ thị × 3 seed (Table 43). Đây là kiểm tra trong cùng dataset, không phải bên ngoài.

Table 43: Kiểm tra OOS của T2, 49 task, mức task

| Đại lượng | T2 | C5-50k | K1-50k |
|---|---|---|---|
| W/D/L so với Dijkstra | 49/0/0 | 47/0/2 | 49/0/0 |
| TB / trung vị Q − Dijkstra | 9.012 / 6.980 | 8.384 / 6.634 | 8.871 / 6.980 |
| Khoảng tin cậy bootstrap 95% của trung bình (10,000 lần lấy mẫu lại, seed 20261110) | [6.808, 11.400] | [6.183, 10.724] | [6.669, 11.255] |
| TB / trung vị DP − Q | 0.047 / 0 | 0.675 / 0 | 0.188 / 0 |
| Số task có Q = DP | 41/49 | – | – |
| SD giữa các seed trung vị / lớn nhất | 0 / 0.530 | 0 / 3.166 | 0 / 1.665 |
| TB / trung vị Q − Myopic | 1.863 / 0 | 1.236 / 0 | 1.723 / 0 |
| Số lần chạy có Q > DP; STOP ban đầu | 0; 0 | 0; – | 0; – |

Cổng kiểm định trượt V1 (không có holdout bên ngoài mới, theo cách dựng) và V7 (trung vị Q − Myopic = 0, vì 34 trong 49 task là task một đường mà Myopic Greedy bằng DP). Một kế hoạch sẵn sàng Demo đã khóa sau đó chạy T2 một lần trên mỗi Demo với bảy điều kiện (Table 46); VerifiedChoke v2 chỉ được dùng cho kết quả cổng đã ghi của nó, vì hồ sơ dựng nó không còn.

Table 46: Kết quả sẵn sàng Demo

| Demo | Q (T2) | Dijkstra | DP | Q của job C5 | STOP ban đầu | Dự phòng T2 / C5 | D1–D3 | D4 | D5–D7 |
|---|---|---|---|---|---|---|---|---|---|
| Demo1 | 56.4938 | 50.3272 | 56.4938 | 56.4938 | không | 0/13 / 0/13 | đạt | đạt | đạt |
| Demo2 | 27.2155 | 24.3299 | 27.3943 | 13.8781 | không | 0/13 / 7/49 | đạt | đạt | đạt |
| VerifiedChoke v2 | 14.8896 | 9.9586 | 19.1671 | 9.4239 | không | 6/56 = 0.107 / 3/42 = 0.071 | đạt | **trượt** | đạt |

Table 9.?fg tập hợp mọi cổng đã khóa mà một ứng viên đã trượt; không cổng nào bị thay đổi sau khi đã biết kết quả. Việc phát hành T2 sau đó cho các job Demo mới là một quyết định kỹ thuật hậu kiểm có ghi lại và không biến cổng đã trượt nào thành đạt.

Table 9.?fg: Các cổng đã trượt trong các vòng phát triển, kiểm định và sẵn sàng

| Vòng | Cổng | Yêu cầu | Giá trị ghi nhận | Kết quả |
|---|---|---|---|---|
| Vòng K | G9 | thời gian chạy tối đa 600 s dưới tải 10 tiến trình | K2 và K3 tới 716 s | trượt (K1 đóng băng, chỉ ở mức phát triển) |
| K4 hybrid | G1, G2, G4, G5, G6, G8 | các cổng so với K1 | cả ba ứng viên K4 đều trượt các cổng này | NO_HYBRID_PROMOTION |
| T2 Staged | G5 | trung vị Q − Dijkstra của T2 ít nhất bằng của K1-50k | 13.2802 < 13.2923 | NO_STAGED_PROMOTION |
| Kiểm định OOS của T2 | V1 | một holdout bên ngoài mới với ít nhất 20 task | không có (cùng đồ thị, theo cách dựng) | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| Kiểm định OOS của T2 | V7 | trung vị Q − Myopic Greedy > 0 | 0 | T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT |
| Sẵn sàng Demo | D4 | không có sự cố và tỉ lệ dự phòng không cao hơn của job C5 | VerifiedChoke v2: 6/56 (T2) so với 3/42 (job C5) | T2_DEMO_DEPLOYMENT_FAILED |

# APPENDIX C - KẾT QUẢ THỐNG KÊ CHI TIẾT

Table 9.?tt liệt kê các kết quả đã lưu của ba họ so sánh trong đánh giá ghép cặp T2 (quy trình ở Table 3.?st). Các p-value Wilcoxon chính xác chỉ là thống kê bổ sung; các quyết định dùng p-value hoán vị đã hiệu chỉnh Holm. Các kiểm định của C5 được trình bày đầy đủ ở Table 59 và Table 5.?d (Section 4.8). Trung bình mức task của 41 task cho mọi phương pháp có trong gói bằng chứng đi kèm.

Table 9.?tt: Đánh giá ghép cặp T2, các kiểm định mức task theo profile (mỗi profile 10 task; khác không = số task có chênh lệch trên 10⁻⁹)

| Phép so sánh | Profile | Khác không | TB | Trung vị | Khoảng t 95% | p hoán vị | p Holm | p Wilcoxon (bổ sung) |
|---|---|---|---|---|---|---|---|---|
| T2 − Dijkstra | ACL | 10 | 11.103 | 10.433 | [5.613, 16.594] | 0.00195 | 0.00781 | 0.00195 |
| T2 − Dijkstra | KERBEROS | 2 | -0.093 | 0.000 | [-0.240, 0.054] | 0.5 | 0.5 | 0.5 |
| T2 − Dijkstra | GPO | 10 | 1.558 | 1.114 | [0.700, 2.415] | 0.00195 | 0.00781 | 0.00195 |
| T2 − Dijkstra | MIXED | 10 | 15.164 | 15.893 | [10.463, 19.866] | 0.00195 | 0.00781 | 0.00195 |
| T2 − best baseline | ACL | 9 | 4.404 | 1.999 | [1.026, 7.783] | 0.00781 | 0.01562 | 0.00781 |
| T2 − best baseline | KERBEROS | 2 | -0.093 | 0.000 | [-0.240, 0.054] | 0.5 | 0.5 | 0.5 |
| T2 − best baseline | GPO | 10 | 1.558 | 1.114 | [0.700, 2.415] | 0.00195 | 0.00781 | 0.00195 |
| T2 − best baseline | MIXED | 10 | 5.560 | 5.756 | [2.497, 8.624] | 0.00391 | 0.01172 | 0.00391 |
| T2 − C5 | ACL | 9 | 0.478 | 0.533 | [0.204, 0.752] | 0.00391 | 0.01172 | 0.00391 |
| T2 − C5 | KERBEROS | 4 | 0.983 | 0.000 | [-0.163, 2.129] | 0.125 | 0.125 | 0.125 |
| T2 − C5 | GPO | 6 | 0.863 | 0.608 | [0.202, 1.523] | 0.03125 | 0.0625 | 0.03125 |
| T2 − C5 | MIXED | 10 | 1.432 | 1.165 | [0.763, 2.102] | 0.00195 | 0.00781 | 0.00195 |

# APPENDIX D - CHI TIẾT NÚT THẮT VÀ KHẮC PHỤC

Table 9.?du: Nút thắt và tập cắt theo task và phân biệt trên 41 task đã đăng ký

| Đại lượng | Giá trị |
|---|---|
| Nút thắt đã xác minh theo task / số task có nút thắt | 67 / 27 |
| Số cạnh nút thắt phân biệt | 14 (KERBEROAST 10, ADD_MEMBER 2, GRANT_RIGHT 1, SESSION_CREDENTIAL_ACCESS 1) |
| Chứng minh của các nút thắt | điểm bất động trên toàn mô hình ở 67 trên 67 |
| Số task lớn nhất dùng chung một cạnh nút thắt | 20 |
| Tập cắt tối thiểu theo task / số task có tập cắt | 18 / 18 |
| Tập cắt phân biệt / số cạnh phân biệt trong các tập cắt | 18 / 26 |
| Chứng minh của các tập cắt | điểm bất động trên toàn mô hình ở 18 trên 18 |

Table 9.?dc liệt kê các tập cắt tối thiểu hai cạnh đã xác minh của hai đại diện Demo3 (Section 4.12.3); mỗi tập làm Domain Admins không còn đến được trong H = 8 khi gỡ cả hai cạnh, trong khi gỡ riêng từng cạnh thì không, và mọi tập đều được chứng minh bằng điểm bất động trên toàn mô hình. “GPO” là GPO RLAD-DEMO3-KG-3X2. Các quan hệ MemberOf tới Domain Admins, và quan hệ thành viên cho DUNG.USER quyền AdminTo, là quan hệ hỗ trợ và không bao giờ là nút thắt hành động.

Table 9.?dc: Các tập cắt tối thiểu hai cạnh đã xác minh của các đại diện Demo3

| Cặp | Cạnh 1 | Cạnh 2 | ΔP(goal) |
|---|---|---|---|
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN02 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | GPO_APPLY_HOST: GPO → RLAD-WIN02 | 0.4171 |
| RLN3.SVCB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.4171 |
| RLN3.SVCB | GPO_APPLY_HOST: GPO → RLAD-WIN01 | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | 0.4171 |
| DUNG.USER | SESSION_CREDENTIAL_ACCESS: RLAD-WIN02 → RLN3.DAB | SESSION_CREDENTIAL_ACCESS: RLAD-WIN01 → RLN3.DAA | 0.8365 |

# APPENDIX E - NGUỒN GỐC DEMO3

Hai job phân tích sâu của Demo3 ban đầu được tạo dưới một ảnh chụp planner-v1. Sau khi sửa thành planner-v2, planner v2 đã độc lập chọn đúng hai cấu hình task đó với cùng vai trò đại diện. Không cần huấn luyện lại vì toàn bộ định danh phân tích sâu vẫn hợp lệ. Table 9.?eo và Table 9.?ej cho các định danh, và Table 9.?d cho bản ghi các job Demo1 và Demo2 được báo cáo ở Section 4.12.1.

Table 9.?eo: Các định danh dataset và overview của Demo3

| Mục | Giá trị |
|---|---|
| ZIP (SHA-256) | bf13d6ba6d844bedb61b0678009d73ee80dfd4d41349e2c91d16f0ee763e53d0 |
| Bộ thu thập SharpHound / định dạng dữ liệu | 2.17.1.0 / version 6 |
| Định danh overview / hợp đồng | f5157cad486c24bc92a60e3b91d99a9c / goal-a-v4-dataset-overview-v1 |
| Phạm vi | 37 điểm vào đang bật (loại 3 bị vô hiệu hóa) × 1 đích Domain Admins; các cặp cùng domain; H = 8; FULL_PROFILE |
| Độ bao phủ | 37 trên 37 cặp đã có kết luận |
| Manifest bằng chứng (SHA-256) | b862f0586f38741cf1bd76ad718b663e76ae341a5c27e1a987cdedf57088e1e8 |

Table 9.?ej: Bản ghi các job phân tích sâu của Demo3

| Mục | Đại diện nút thắt chính | Đại diện kiểm soát bypass |
|---|---|---|
| Cặp | RLN3.SVCB → Domain Admins | DUNG.USER → Domain Admins |
| Định danh job | fa2a94988ae54617ae4441a8b7aa9629 | 177e0789f23e447582cc5cdfda1fa6ef |
| Phiên bản planner khi tạo job | goal-a-v4-structural-planner-v1 | goal-a-v4-structural-planner-v1 |
| Vai trò dưới planner v2 | đại diện nút thắt chính (không đổi) | đại diện kiểm soát bypass (không đổi) |
| d* / số hành động trong không gian | 5 / 11 | 2 / 14 |
| Hợp đồng Q-policy / episode / seed Q | T2 Staged / 200,000 / 1 | T2 Staged / 200,000 / 1 |
| Digest Q (T2 cuối, tiền tố) | 6632c4d159ccf077… | 90828aa4cdaea25b… |
| Kiểm tra định danh so với môi trường chạy đã đóng băng | 17 trên 17 đạt | 17 trên 17 đạt |
| Phân loại | bằng chứng Demo kỹ thuật, không thuộc 615 lần chạy đã đăng ký | bằng chứng Demo kỹ thuật, không thuộc 615 lần chạy đã đăng ký |

Table 9.?d: Bản ghi các job Demo của bản phát hành T2

| Mục | Demo1 | Demo2 |
|---|---|---|
| SHA-256 của ZIP (tiền tố…hậu tố) | ffd4c550…b480 | 0cd16471…7232 |
| Điểm vào → đích | RLD1.ENTRY → Domain Admins | RLD2.ENTRY → Domain Admins |
| Hợp đồng Q-policy | T2 Staged (200,000 episode) | T2 Staged (200,000 episode) |
| Định danh job (lần chạy sẵn sàng) | d4108c4808fc0f456bb0d91371ff0aaa | 0ad1dc9560e18245efa1ecb6c43a159b |
| Digest Q (T2 cuối, tiền tố) | 378576bca5fe47ea… | 4f9f4e7501d907e2… |
| Thời gian chạy (lần chạy sẵn sàng) | 222.3 s | 60.9 s |
| Return T2 / Dijkstra / DP | 56.4938 / 50.3272 / 56.4938 | 27.2155 / 24.3299 / 27.3943 |
| Dự phòng trạng thái chưa thấy | 0 trên 13 quyết định | 0 trên 13 quyết định |

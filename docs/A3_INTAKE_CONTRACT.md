# Hợp đồng tiếp nhận A3 — chờ leader duyệt ground truth

Phạm vi sửa P0: tiếp nhận dataset nhất quán; phân biệt readiness R1 và risk; export theo config; model Kerberoast phiên bản mới. Không tiếp tục refactor Phase 2–7.

## Quyết định đã chốt với người dùng

A3: tài khoản domain thật, enabled, đã được kiểm soát trực tiếp có thể yêu cầu service ticket. Action Kerberoast vẫn giả định credential recovery thành công để chuyển sang kiểm soát đích. Không coi SPN là bằng chứng đã thu được password. Phiên bản `a3-domain-auth-v1` giới hạn trong cùng domain có ObjectIdentifier/DomainSID đối chiếu được. Không tự suy luận trust/cross-domain, tài khoản disabled, computer hay group là credential user hợp lệ. A1/KAP giữ `a1-capabilities-v2`.

Danh sách scenario chưa được leader chốt. GPO mới có object, chưa có transition GPO abuse. Không dùng SH.COLLECTOR làm entry mặc định. MemberOf là quyền hiệu lực, không phải attack action. Session quan sát không chứng minh credential recovery.

## Ground truth cần leader điền trước collection

| Trường | Bằng chứng cần cung cấp |
|---|---|
| Snapshot ID | A3_VULNERABLE / A3_REMEDIATED, thời điểm và thay đổi có chủ đích |
| Collector | Account, host, version, methods, quyền đọc và collection errors |
| Scenario | ID, mục đích correctness hay benchmark, goal mode |
| Entry | Account thật, ObjectIdentifier, bằng chứng low privilege và quyền kiểm soát ban đầu |
| Target | Tên thật, SID/GUID, lý do là Tier-0 |
| Từng bước | Source/target thật, quyền cấu hình, chứng cứ quan sát, effect mô hình và giả định |
| Availability | Máy phải online, DNS/LDAP/SMB/RPC, session cần tồn tại |
| Đối chứng | Cùng điều kiện thu, khác biệt chủ đích và ngoài dự kiến |

Không điền SID, probability, effort hoặc quan hệ AD giả để vượt gate. ACL/Kerberoast/GPO trong đề xuất không đồng nghĩa đã được duyệt hoặc đã được mô hình hỗ trợ đầy đủ.

## Tiếp nhận và xác minh

Giữ ZIP raw nguyên vẹn, JSON trích xuất có hash, manifest identity/stage và metadata collection. Import BloodHound trong database sạch do nhóm lab quản lý, xác nhận đường và quyền entry. Sau đó chạy validation, graph/action catalog và planner đối chiếu ground truth trong cùng horizon. Kết quả hết ngân sách là chưa kết luận; không có đường trong horizon không chứng minh không có đường ở mọi horizon.

R1 không cần risk parameters. Risk experiment cần profile có scope và bằng chứng/review, snapshot reviewed, scenario đúng kỳ vọng và có lựa chọn đến cùng target. Chưa đủ bằng chứng thì giữ pending. Việc chạy được R1 không chứng minh A3 đủ điều kiện làm kết quả cuối.

## Protocol đề xuất, chưa phải kết quả đo

Chốt trước danh sách seed, episodes, horizon, budget states/time và timeout handling cho từng scenario. Training tách greedy evaluation (epsilon=0, không sửa Q-table). Giữ cả seed thất bại và inconclusive. Báo success rate, successful path length, return, runtime; cost chỉ khi đã định nghĩa. So sánh BFS/Dijkstra/Q-learning trên cùng entry, target, goal/horizon và báo rõ objective khác nhau. Chưa tuyên bố convergence nếu không có criterion.

WEF timebox 2–3 giờ; nếu chưa ổn, lưu EVTX gốc và bản sao CSV/JSON có nhãn manual collection. Không chặn kiểm tra graph bằng WEF khi graph không dùng log; các kết luận dựa trên log phải chờ bằng chứng.

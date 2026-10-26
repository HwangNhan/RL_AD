# Mô Hình Hóa Dữ Liệu SharpHound Sang Môi Trường Học Tăng Cường (Data → Graph → Action)

Tài liệu này giải thích chi tiết quá trình chuẩn hóa và chuyển đổi dữ liệu Active Directory thực tế (thu thập bởi SharpHound) thành mô hình toán học và môi trường mô phỏng Học tăng cường (Reinforcement Learning - RL) trong khuôn khổ đồ án: **"Ứng dụng học tăng cường trong xác định nút thắt bảo mật môi trường Active Directory"** (RL-ADPath).

---

## 1. Kiến Trúc Pipeline Tổng Thể: SharpHound → RL Environment

Pipeline xử lý dữ liệu hoạt động theo quy trình một chiều, có thể kiểm chứng độc lập và bảo toàn dữ liệu gốc:

```
[ SharpHound ZIP Archive ]
           │ (Kiểm tra SHA-256 hash & manifest cấu trúc JSON)
           ▼
[ SharpHound Normalization ]
           │ (Loại bỏ trùng lặp, lọc entity: Users, Groups, Computers, Domains, GPOs, OUs)
           ▼
[ NetworkX Attack Graph (MultiDiGraph) ]
           │ Nodes: SIDs thực tế + Display Names + Node Types + Object Properties
           │ Edges: Quan hệ quan sát được (MemberOf, AdminTo, ACLCapability, HasSPN, Session)
           ▼
[ Action Catalog Extraction ]
           │ Lập danh mục hành động khả dĩ với preconditions & effects độc lập
           ▼
[ ADState & Custom RL Environment (AttackPathEnv) ]
           │ State: (controlled_principals, obtained_tickets, added_memberships, elapsed_steps)
           │ Goal Modes: OBJECT_CONTROL | MEMBERSHIP_REACHED | TGS_ACQUIRED
           │ Reward Engine: R1_GOAL_STEP_V1
           ▼
[ Q-Learning Policy / BFS / Dijkstra / Replay Validation ]
```

---

## 2. Mô Hình Trạng Thái Và Hành Động (State & Action Model)

### 2.1. Cấu Trúc Trạng Thái (`ADState`)

Trong môi trường `AttackPathEnv`, trạng thái được mô hình hóa dưới dạng bộ 4 phần tử bất biến (`FrozenADState`):

1. **`controlled_principals: frozenset[str]`**: Tập hợp các SID mà attacker đang trực tiếp kiểm soát (compromised).
2. **`obtained_tickets: frozenset[str]`**: Tập hợp các SID của tài khoản dịch vụ đã bị yêu cầu vé Kerberos TGS (Service Ticket).
3. **`added_memberships: frozenset[tuple[str, str]]`**: Tập hợp các cặp `(principal_sid, group_sid)` được thêm vào group qua quyền `AddMember` trong suốt kịch bản.
4. **`elapsed_steps: int`**: Số bước hữu hạn đã thực hiện trong horizon ($H$).

### 2.2. Nguyên Tắc Bất Khả Xâm Phạm Về Ngữ Nghĩa (Semantic Invariants)

Hệ thống tuân thủ nghiêm ngặt hai ranh giới phân biệt bảo mật quan trọng:

> [!IMPORTANT]
> **1. Quyền Thành Viên Không Đồng Nghĩa Với Quyền Kiểm Soát Đối Tượng (`Membership != Object Control`)**
> Khi thực hiện hành động `ADD_MEMBER`, đối tượng `(actor, group)` chỉ được ghi nhận vào `added_memberships`. Đối tượng group **tuyệt đối không** bị đưa vào `controlled_principals`. Attacker chỉ có thể thụ hưởng quyền hạn của group thông qua quan hệ thành viên bắc cầu (`effective_privileges`), chứ không có quyền tùy ý sửa đổi hay hủy hoại đối tượng group nếu không có các ACE kiểm soát trực tiếp (`GenericAll`, `WriteDacl`, `Owns`).

> [!IMPORTANT]
> **2. Vé Kerberos TGS Không Đồng Nghĩa Với Quyền Kiểm Soát Tài Khoản (`TGS Ticket != Account Control`)**
> Khi thực hiện hành động `KERBEROAST`, tài khoản dịch vụ mục tiêu chỉ được thêm vào `obtained_tickets`. Hệ thống **tuyệt đối không** đưa tài khoản dịch vụ vào `controlled_principals`. Dữ liệu snapshot tĩnh chỉ ghi nhận sự tồn tại của SPN; việc bẻ khóa mật khẩu offline (offline password cracking) phụ thuộc hoàn toàn vào độ phức tạp của mật khẩu và năng lực tính toán bên ngoài AD, do đó không được tự tiện suy diễn là đã chiếm quyền tài khoản.

---

## 3. Bản Giải Thích Chi Tiết Hai Kịch Bản A3 Thực Tế

### 3.1. Kịch Bản 1: ACL Abuse (`a3_acl_addmember`)

- **Bối cảnh thực tế**: Tài khoản người dùng ủy quyền được cấu hình thêm quyền ghi thành viên vào nhóm mục tiêu.
- **Snapshot tham chiếu**: `A3_ACL_ABUSE_835df651ac2b71bf` (SHA-256: `835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5`).

| Thuộc tính phân tích | Chi tiết mô hình hóa |
|---|---|
| **Dữ liệu quan sát (Observed)** | `nhan2.user` (`S-1-5-21-1466586123-1960960237-480500863-1139`) sở hữu ACE `AddMember` trên nhóm `GG_A3_ACL_Target` (`S-1-5-21-1466586123-1960960237-480500863-1151`) trong file `groups.json` (record index 48). |
| **Hành động mô hình (Modeled Action)** | `ADD_MEMBER` (Action ID: `20781638b88e05878e2b83b7a4a184a4c6cda3b3`). |
| **Tiền điều kiện (Preconditions)** | 1. Attacker trực tiếp kiểm soát `nhan2.user` hoặc thông qua bao đóng `MemberOf`.<br>2. `nhan2.user` chưa phải là thành viên trực tiếp của `GG_A3_ACL_Target`. |
| **Hiệu ứng trạng thái (Effects)** | Thêm cặp `(nhan2.user, GG_A3_ACL_Target)` vào `state.added_memberships`. `GG_A3_ACL_Target` **không** được thêm vào `state.controlled_principals`. |
| **Mục tiêu đạt được (Goal Mode)** | `MEMBERSHIP_REACHED` (Direct membership). Không chấp nhận mục tiêu `OBJECT_CONTROL`. |
| **Nguồn bằng chứng (Evidence Source)** | SharpHound Collector v2.16.0, phương pháp `DCOnly`, snapshot timestamp `2026-10-18T06:36:11.0455153Z`. |
| **Giả định mô hình (Assumptions)** | Hành vi gọi API Directory Services để thêm thành viên thành công dựa trên ACE hợp lệ đã quan sát; không giả lập khai thác bypass hay crash dịch vụ. |
| **Giới hạn & Suy diễn bị loại bỏ** | Không suy diễn tỷ lệ phát hiện SIEM; không suy diễn chiếm đoạt đối tượng nhóm (No group object control); không suy diễn khai thác ngoài phạm vi ACE. |

---

### 3.2. Kịch Bản 2: Kerberoasting TGS Request (`a3_kerberoast_tgs`)

- **Bối cảnh thực tế**: Tài khoản dịch vụ SQL được đăng ký Service Principal Name (SPN), cho phép bất kỳ domain user nào cũng có thể gửi yêu cầu Kerberos TGS ticket.
- **Snapshot tham chiếu**: `A3_KERBEROAST_27b8bf1928f4b778` (SHA-256: `27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11`).

| Thuộc tính phân tích | Chi tiết mô hình hóa |
|---|---|
| **Dữ liệu quan sát (Observed)** | Tài khoản `svc_sql` (`S-1-5-21-1466586123-1960960237-480500863-1116`) có `hasspn = true` và mảng `serviceprincipalnames = ["MSSQLSvc/rlad-sql.ad.rladpath.com:1433"]` trong file `users.json` (record index 9). Tài khoản `dung.admin` là domain user đang được kích hoạt (`enabled = true`). |
| **Hành động mô hình (Modeled Action)** | `KERBEROAST` (Action ID: `22cd8fa12a47fecfde2621273412349c0213404a`). |
| **Tiền điều kiện (Preconditions)** | 1. Attacker kiểm soát một tài khoản người dùng cùng Domain đang kích hoạt (`enabled = true`).<br>2. Vé TGS của tài khoản dịch vụ mục tiêu chưa có trong `state.obtained_tickets`. |
| **Hiệu ứng trạng thái (Effects)** | Thêm `svc_sql` vào `state.obtained_tickets`. `svc_sql` **không** được thêm vào `state.controlled_principals`. |
| **Mục tiêu đạt được (Goal Mode)** | `TGS_ACQUIRED` (hoặc `TICKET_OBTAINED`). Không kích hoạt mục tiêu `OBJECT_CONTROL`. |
| **Nguồn bằng chứng (Evidence Source)** | SharpHound Collector v2.16.0, phương pháp `DCOnly`, snapshot timestamp `2026-10-18T06:49:11.3984277Z`. |
| **Giả định mô hình (Assumptions)** | Attacker sử dụng Kerberos protocol request tiêu chuẩn để lấy Service Ticket từ Domain Controller. |
| **Giới hạn & Suy diễn bị loại bỏ** | **Tuyệt đối không suy diễn bẻ khóa mật khẩu thành công (offline cracking)**; không suy diễn thu hồi mật khẩu plaintext (no credential recovery); không cấp quyền kiểm soát tài khoản `svc_sql`. |

---

## 4. Ma Trận Chuyển Đổi Năng Lực (Capabilities) Sang Hành Động (Actions)

Bảng tổng hợp ánh xạ từ quan hệ/thuộc tính quan sát sang hành động mô hình hóa trong hệ thống:

| Thuộc tính SharpHound | Quan hệ Graph | Quyền / Chi tiết | Hành động Mô hình | Hiệu ứng trạng thái | Goal Mode tương ứng |
|---|---|---|---|---|---|
| `Aces[RightName="AddMember"]` | `ACLCapability` | `AddMember` | `ADD_MEMBER` | `added_memberships += {(src, dst)}` | `MEMBERSHIP_REACHED` |
| `Properties[serviceprincipalnames]` | `HasSPN` | `hasspn=True` | `KERBEROAST` | `obtained_tickets += {dst}` | `TGS_ACQUIRED` |
| `Aces[RightName="GenericAll"]` | `ACLCapability` | `GenericAll` | `CONTROL_OBJECT` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |
| `Aces[RightName="WriteDacl"]` | `ACLCapability` | `WriteDacl` | `CONTROL_OBJECT` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |
| `Aces[RightName="WriteOwner"]` | `ACLCapability` | `WriteOwner` | `CONTROL_OBJECT` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |
| `Aces[RightName="Owns"]` | `ACLCapability` | `Owns` | `CONTROL_OBJECT` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |
| `LocalGroups[Administrators]` | `AdminTo` | `AdminAccess` | `ADMIN_ACCESS` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |
| `Domain[GetChanges+GetChangesAll]` | `DCSyncCapability`| `DCSync` | `DIRECTORY_REPLICATION_ACCESS` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |
| `Aces[RightName="AddKeyCredentialLink"]`| `ACLCapability` | `ShadowCredentials`| `KEY_CREDENTIAL_ACCESS` | `controlled_principals += {dst}` | `OBJECT_CONTROL` |

---

## 5. Bằng Chứng Dữ Liệu Và Artifact Xuất Bản

Toàn bộ 1,494 hành động của 4 snapshot A3 đã được trích xuất, giải thích và kiểm chứng nguồn gốc (provenance) đầy đủ:

1. **JSON Artifact**: [outputs/review2_current/model_explanation.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_current/model_explanation.json) (4.2 MB, 1,494 bản ghi chi tiết từng hành động).
2. **CSV Artifact**: [outputs/review2_current/model_explanation.csv](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_current/model_explanation.csv) (2.8 MB, bảng dữ liệu phẳng phục vụ tra cứu nhanh).
3. **Kiểm thử tự động xác minh**:
   - `tests/test_addmember_semantics.py`
   - `tests/test_kerberoast_semantics.py`
   - `tests/test_review2_explanation.py`
   - `tests/test_goal_semantics.py`

Tất cả các kiểm thử trên đảm bảo 100% rằng hệ thống không bao giờ tự ý gán quyền chiếm đoạt đối tượng khi chỉ mới thực hiện hành động thêm thành viên nhóm hoặc thu thập vé TGS.

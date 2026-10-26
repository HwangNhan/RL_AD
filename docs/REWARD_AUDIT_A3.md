# Kiểm Định Hợp Đồng Hàm Thưởng (Reward Audit) Trong Môi Trường AD

Tài liệu này công bố chi tiết về thiết kế, thứ tự ưu tiên, phân rã toán học và các ranh giới phương pháp luận của hàm thưởng (reward function) được sử dụng để huấn luyện mô hình Q-learning trong hệ sinh thái RL-ADPath.

---

## 1. Định Danh Và Phiên Bản Hợp Đồng Thưởng

Cấu hình thưởng sản xuất được quản lý chính thức với định danh và metadata sau:

- **Tên hồ sơ (Profile)**: `R1_GOAL_STEP_V1`
- **Phiên bản (Version)**: `R1-v1` (Tương thích ngược: `R1`)
- **Trạng thái tham số (Parameter Status)**: `designed objective` (Mục tiêu thiết kế có định hướng)
- **Trạng thái bằng chứng (Evidence Status)**: `model assumption` (Giả định mô hình toán học)
- **Nguồn tham số**: Các hằng số thiết kế lịch sử trong `AttackPathEnv`, bảo toàn baseline số học để đảm bảo tính tái lập.
- **Mã định danh hàm băm (Fingerprint)**: `b6407dd576f17f1399fb89c77dd0a33e03dcbfddc08fb8b9178bfcca88d43d05`

### Bảng Trọng Số Thưởng / Phạt

| Thành phần | Ký hiệu | Giá trị | Ý nghĩa toán học và hành vi |
|---|---|---|---|
| **Goal Reward** | $R_{\text{goal}}$ | `+100.0` | Thưởng khi agent đạt trạng thái thỏa mãn mục tiêu bài toán (`is_goal == True`). |
| **Step Penalty** | $R_{\text{step}}$ | `-1.0` | Phạt chi phí trên mỗi bước đi hợp lệ, khuyến khích tìm đường ngắn nhất trong horizon. |
| **Dead-end Penalty** | $R_{\text{dead\_end}}$ | `-10.0` | Phạt nặng khi agent đi vào trạng thái bế tắc (không còn hành động hợp lệ nào để tiếp tục). |
| **Invalid Action Penalty** | $R_{\text{invalid}}$ | `-5.0` | Phạt khi agent chọn hành động không thỏa mãn tiền điều kiện (hành động không hợp lệ). |

---

## 2. Thứ Tự Ưu Tiên Và Logic Độc Quyền (Exclusive Priority Branching)

Hàm thưởng được tính toán trong phương thức `compute_reward` và giải trình qua `reward_breakdown` theo thứ tự ưu tiên nghiêm ngặt:

```
                  [ Agent thực hiện action ]
                              │
                    ┌─────────┴─────────┐
                    │ Action có hợp lệ? │
                    └─────────┬─────────┘
                       Không  │  Có
        ┌─────────────────────┘  └─────────────────────┐
        ▼                                              ▼
[ 1. INVALID ACTION ]                        ┌───────────────────┐
  Reward: -5.0                               │ Đạt Target/Goal?  │
  (Tiêu tốn 1 bước ngân sách,                └─────────┬─────────┘
   giữ nguyên control state)                     Có    │  Không
                                ┌──────────────────────┘  └──────────────────────┐
                                ▼                                                ▼
                        [ 2. GOAL REACHED ]                            ┌───────────────────┐
                          Reward: +100.0                               │ Trạng thái bế tắc │
                          (Kết thúc tập - Terminated)                  │    (Dead End)?    │
                                                                       └─────────┬─────────┘
                                                                            Có   │  Không
                                                       ┌─────────────────────────┘  └─────────────┐
                                                       ▼                                          ▼
                                               [ 3. DEAD END ]                            [ 4. STEP PENALTY ]
                                                 Reward: -10.0                              Reward: -1.0
                                                 (Kết thúc tập - Terminated)                (Chuyển sang bước tiếp theo)
```

> [!IMPORTANT]
> **Quy Tắc Nhánh Độc Quyền (Exclusive Branching)**:
> Hệ thống áp dụng phân nhánh độc quyền, **không cộng dồn các khoản phạt**. Một bước đi chỉ nhận đúng 1 giá trị thưởng duy nhất thuộc 1 trong 4 nhánh trên. Ví dụ: khi đạt mục tiêu (`reached_target == True`), agent nhận đúng `+100.0`, không bị trừ thêm step penalty `-1.0`.

---

## 3. Phân Rã Thưởng (Reward Breakdown) Và Bảo Toàn Tổng Lợi Nhuận

Trong mỗi bước chuyển trạng thái, hệ thống trích xuất cấu trúc phân rã phục vụ kiểm toán:

```json
{
  "base_component": -1.0,
  "goal_component": 0.0,
  "invalid_dead_end_component": 0.0,
  "total": -1.0,
  "profile": "R1_GOAL_STEP_V1",
  "version": "R1-v1",
  "parameter_status": "designed objective",
  "source": "AttackPathEnv historical designed constants; preserved numerical baseline"
}
```

- **Tính bất biến**: `total = base_component + goal_component + invalid_dead_end_component`.
- **Tổng lợi nhuận tập (Episode Return)**: Tổng các giá trị `total` trong suốt episode chính xác bằng giá trị tích lũy chiết khấu $\sum_{t} \gamma^t R_t$.

---

## 4. Phân Định Ranh Giới Giữa Thưởng, Đánh Giá Nút Thắt Và Nhật Ký Sự Kiện

Để đảm bảo tính liêm chính học thuật, hệ thống phân biệt rạch ròi 3 khái niệm:

1. **Hàm Thưởng (Reward Function)**:
   - Chỉ dùng làm tín hiệu phản hồi để policy học cách điều hướng từ nút xuất phát đến nút đích trong không gian đồ thị.
   - Không phản ánh xác suất bị phát hiện thực tế hay mức độ rủi ro bảo mật đo lường được trong đời thực.
2. **Metric Đánh Giá Nút Thắt (Bottleneck / Choke Point Metrics)**:
   - Được đánh giá hoàn toàn độc lập với hàm thưởng RL.
   - Sử dụng các tiêu chí cấu trúc đồ thị: tỷ lệ triệt tiêu đường đi sau can thiệp (invalidated path coverage), tính khả thi của đường thay thế (alternative path reachability), và quy mô vết cắt (cut size).
3. **Nhật Ký Sự Kiện (Event Evidence & Audit Logs)**:
   - Các Event ID thực tế thu thập từ Domain Controller (Event 4728/4729: thêm/xóa thành viên nhóm; Event 5136: sửa đổi thuộc tính thư mục; Event 4769: yêu cầu vé Kerberos TGS).
   - Dùng để xác thực nguồn gốc thực tế của hành vi (provenance verification).
   - **Tuyệt đối không biến đổi trực tiếp số Event ID thành trọng số thưởng** (No naive mapping from Event IDs to scalar rewards). Sự xuất hiện của event không đồng nghĩa 100% với việc hệ thống phòng thủ đã phát hiện, và việc thiếu vắng event không chứng minh xác suất phát hiện bằng 0.

---

## 5. Tình Trạng Kiểm Định Risk-Aware Environment (`RiskEnv`)

- **Thực trạng**: Module `RiskEnv` trước đây chỉ được thiết kế cho mô hình phẳng đơn giản. Cấu trúc trạng thái 4 chiều mới của A3 (`ADState`: `controlled_principals`, `obtained_tickets`, `added_memberships`, `remaining_steps`) đòi hỏi mô hình chuyển đổi xác suất và cơ chế tuần tự hóa phức tạp hơn.
- **Quyết định bảo mật**: Để tránh đưa ra các giả định rủi ro thiếu căn cứ khoa học, các tham số rủi ro của `RiskEnv` được giữ ở chế độ **`pending/disabled`** trong phạm vi Review 2. Hệ thống kiên quyết **không sử dụng nhãn "lab calibrated"** khi chưa có dữ liệu đo lường xác suất thực nghiệm đầy đủ từ hệ thống SIEM/EDR.

---

## 6. Tham Chiếu Artifact

Hợp đồng thưởng máy đọc được lưu trữ tại: [outputs/review2_current/reward_contract.json](file:///c:/Users/NguyenNhan/Desktop/A1/outputs/review2_current/reward_contract.json).
Kiểm thử tính đúng của hàm thưởng: `tests/test_t1_time_state_contract.py` và `tests/test_goal_semantics.py`.

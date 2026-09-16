# Thành viên 3 — hợp đồng MDP và bàn giao mới

## Kết quả đã chạy

Ba seed 42/123/999, mỗi seed 30.720 bước và 1.000 episode đánh giá synthetic.
Win rate trung bình 89,9% (CI seed-bootstrap 89,4–90,5%); reward trung bình
75,305 (CI 74,33–76,475); độ dài episode trung bình 4,596 (CI 4,576–4,620).
Snapshot: member3_multi_seed_summary.json. 28/28 unit test đạt.
Artifact đầy đủ: runs/member3_final/. Kết quả dùng failure_prob=0 theo dataset
mặc định; ba nhánh xác suất được kiểm tra riêng bằng unit test.

## Observation, outcome và timeout

- Observation có `remaining_steps`: float32 shape (1,), từ 1 xuống 0.
- Chỉ kiểm soát target cấu hình mới thắng; Domain Admin tại nút khác là tiến triển.
- Thắng +100, SOC -100, deadlock -100 là terminal, ưu tiên hơn timeout.
- Chưa terminal tại max_steps: truncated=True, reward được thay bằng -200
  (không cộng dồn với reward bước/invalid). Đây là thay đổi theo yêu cầu mới.
- Raw Gymnasium giữ cờ truncated theo yêu cầu. DeadlineVecEnv dùng trong training
  bỏ TimeLimit.truncated của SB3, giữ deadline_truncated trong info, để không
  bootstrap giá trị sau deadline. Dùng trainer khác phải tái tạo quy tắc này.
- Đây là finite-horizon objective; thông lệ Gymnasium dùng termination cho
  deadline nội tại. Adapter là lựa chọn tương thích cờ API mà người dùng yêu cầu.

## Ba kết quả xác suất

Một mẫu RNG theo seed: [0,p_d) phát hiện; [p_d,p_d+p_f) thất bại kỹ thuật;
phần còn lại thành công. `failure_prob` mặc định 0, tổng p_d+p_f phải <=1.
Thất bại giữ nguyên ADState nhưng tiêu tốn một lượt, được thử lại nếu còn lượt.
Progress Check xét hiệu quả tiềm năng nên không khóa thử lại sau thất bại.
Score exploitability không tự suy ra p_f: cần dữ liệu đo hoặc giả định riêng.

## Schema cho Thành viên 2

Giữ `entry_node`, `target_node`, `actions` và các prerequisite/effect rõ ràng.
Thêm tùy chọn `nodes` (danh sách ID, giữ cả nút cô lập), `metadata` (object),
`reward_config` (object); mỗi action thêm tùy chọn `failure_prob`.
Nhiều action có cùng source/target được giữ riêng theo thứ tự ID.
Không tự suy luận effect khi thiếu trường; loader báo lỗi để tránh overgrant.
Fixture 254 nút/7 action xác nhận khả năng nạp schema, không chứng minh scalability.
File node-link SharpHound vẫn cần mapping của Thành viên 2.

```json
{
  "reward_config": {
    "alpha": 1.0,
    "beta": 10.0,
    "ease_weight": 2.0,
    "step_cost": 1.0,
    "goal": 100.0,
    "detected": -100.0,
    "timeout": -200.0
  }
}
```

Đây là phần cấu hình để ghép vào graph, không phải dataset hoàn chỉnh.
ease_weight là hệ số lambda; reward thông thường là
`-alpha*step_cost - beta*detection_prob + ease_weight*exploitability_score`.
MITRE không cung cấp các xác suất này. Phishing trong fixture được giả định là
spearphishing attachment, mã T1566.001; loader kiểm tra cú pháp mã, không phải
tra cứu toàn bộ catalog ATT&CK. Raw CSV cũ có nhãn T1558.003b chưa được sửa nguồn;
cần tách variant_id trước khi dùng để sinh action qua loader mới.

## Huấn luyện và thống kê

```bash
python train_maskable_ppo.py --output-dir runs/member3_final --eval-episodes 1000
python train_maskable_ppo.py --dataset datasets/ad_graph_scored.json --seeds 42 123 999 --output-dir runs/member3_scored
python -m unittest discover
```

Mặc định chạy ba training seed độc lập 42/123/999. --seed chạy riêng một seed.
Mỗi seed có model, reward CSV, biểu đồ, evaluation.json và optimal_attack_paths.json
chứa mọi episode (cả thất bại), không lựa kết quả đẹp. Tên file paths không phải
khẳng định tối ưu. Evaluation seed blocks khác nhau và tách seed huấn luyện.

Gốc output có model đại diện của seed đầu (không chọn theo kết quả test), biểu đồ
đa seed với CI pointwise và multi_seed_summary.json. CI percentile bootstrap
trên trung bình của từng training seed cho win_rate, mean_reward và
mean_episode_length; SD là độ lệch giữa các training seed. Ba seed là ít, CI
không bảo đảm ổn định, không gộp 3000 episode thành 3000 training replicate.

## Giới hạn nghiên cứu còn lại

Graph hiện tại vẫn chỉ có một chuỗi tiến triển; không chứng minh ưu thế RL.
Tích các xác suất sống sót độc lập có thể biến thành tổng -log(1-p), nên tính
phi tuyến đơn thuần không chứng minh Dijkstra không xử lý được rủi ro.
Cần graph đa đường đã xác minh, so sánh công bằng và ablation reward/mask.
research_benchmark.py hiện từ chối p_f>0 vì baseline đường cố định chưa xử lý retry;
không xuất benchmark sai cho mô hình mở rộng.

Model/báo cáo cũ không tương thích observation mới và goal mới; phải huấn luyện
lại. Các báo cáo audit trước là lịch sử, không phải trạng thái refactor hiện tại.

Tham khảo: https://gymnasium.farama.org/main/tutorials/handling_time_limits/
và https://attack.mitre.org/techniques/T1566/001/ .

## Bổ sung: Greedy Stealth Baseline và Graph Đa Nhánh

### Baseline thứ 4: Greedy Stealth Agent

`research_benchmark.py` nay có 4 baseline:

| Baseline | Logic | Vai trò chứng minh |
|---|---|---|
| MaskablePPO | Học chính sách | Đối tượng đánh giá chính |
| Dijkstra | Tối thiểu số hop | RL khác "đường ngắn nhất ngây thơ" |
| Random Masked | Chọn đều trong action hợp lệ | RL có học được không |
| **Greedy Stealth** | Chọn action có `p_d` thấp nhất tại mỗi bước | RL tầm nhìn dài hạn hơn "tham lam cục bộ" |

Greedy Stealth không cần huấn luyện. Nguồn tham chiếu: Zeng et al. 2019
(Survey of Attack Graph Analysis); Tianfield attack graph risk modeling.

### Giao diện mới: `get_action_p_d()` và `cumulative_survival()`

`ADAttackEnv` nay có 2 method public:
- `get_action_p_d(action_index) -> float`: Trả `detection_probability` của action.
- `cumulative_survival(action_indices) -> float`: Tích (1-p_d) của chuỗi action.

Dùng cho Greedy Stealth và metric `mean_cumulative_pd` trong benchmark output.

### Dataset đa nhánh: `ad_graph_multipath.json`

`datasets/ad_graph_multipath.json` — 5 node, 7 action, 2 tuyến đến Domain_Controller:
- **Nhánh A (Noisy):** Internet→WS→Staging_Server→DC. Bước cuối `p_d=0.85`.
- **Nhánh B (Stealth):** Internet→WS→Server→Server(priv)→DC. Mỗi bước `p_d≤0.15`.

Tại bước rẽ (WS sau Kerberoasting), Greedy Stealth chọn nhánh A vì `p_d_entry=0.05 < 0.10`.
PPO train trên γ=0.99 có thể học chọn nhánh B nhờ tầm nhìn toàn chuỗi.

### Metric bổ sung: `mean_cumulative_pd`

Benchmark output giờ có `mean_cumulative_pd` cho mỗi policy — tích lũy rủi ro
theo đường đi thực sự được chọn. Đây là bằng chứng trực tiếp tàng hình hơn
thay vì suy luận gián tiếp từ reward.

### Thay đổi CSV

`datasets/technique_scoring_reference_large.csv`: đổi tên cột
`exploitability_score_empirical` → `exploitability_score_simulated` và
`detection_probability_empirical` → `detection_probability_simulated` để
phản ánh đúng nguồn gốc mô phỏng synthetic, không phải đo thực nghiệm.

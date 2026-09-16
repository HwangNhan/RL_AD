> Contract tham chiếu: [MEMBER3_REFACTOR.md](../reports/MEMBER3_REFACTOR.md). Nội dung kỹ thuật trong đó (reward formula, MDP contract, training settings) là nguồn sự thật duy nhất khi mâu thuẫn với README.

# datasets/ — Tổ chức file

Thư mục này chứa hai loại file mục đích khác nhau:

| Loại | File | Mục đích |
|---|---|---|
| **Dataset demo** | 3 file bên dưới | Minh hoạ pipeline, thay bằng dữ liệu thật khi lab sẵn sàng |
| **Fixture pytest** | `ad_graph_synthetic.json`, `ad_graph_scored.json`, `test_deadlock.json` | Input cố định cho test suite — **KHÔNG xoá, KHÔNG đổi tên** |

---

## Bộ 1 — AD Environment Data

**`sharphound_sample_large.json`**

Mô phỏng output SharpHound từ một AD domain `CORP.LOCAL` với 186 users, 48 computers, 5 groups, 8 ACE edges. Dùng để:
- Quí (Member 2) luyện code `prepare_ad_graph.py` chuẩn hoá NetworkX trước khi lab Dũng sẵn sàng
- Toàn nhóm hình dung cấu trúc user/computer/group/misconfig sẽ trông như thế nào

File này **không load trực tiếp** vào `ad_attack_env.py` (cần qua `prepare_ad_graph.py` trước).

**Khi có lab thật:** thay file này bằng output SharpHound thật, giữ nguyên cấu trúc field.

---

## Bộ 2 — Attack Log & Reward Scoring

**`attack_log_and_scoring.json`**

File này chứa log thô của 550 lần chạy (`raw_trials`) và bảng tổng hợp điểm số (`scoring_summary`). Bảng tổng hợp được tính tự động từ dữ liệu thô:
- `exploitability_score` (s_e): tỉ lệ `exploit_success = True`
- `detection_probability` (p_d): tỉ lệ `soc_alert_triggered = True`

Hai con số này nạp thẳng vào reward function của Nhân (Member 3):
```
R_step = -1 - 10·p_d + 2·s_e
```

**Khi có lab thật:** thay bằng log SOC thật, tính toán lại phần scoring_summary tự động.

---

## Bộ 3 — RL Graph Scenario

**`ad_graph_multipath.json`**

Graph MDP sẵn sàng nạp thẳng vào `ad_attack_env.py`:
- 5 nodes, 7 actions, 2 tuyến đến `Domain_Controller`
- **Nhánh A (Noisy):** `WS → Staging_Server → DC` — bước cuối `p_d=0.85` (bẫy)
- **Nhánh B (Stealth):** `WS → Server → Server(priv) → DC` — mỗi bước `p_d ≤ 0.15`
- Scores (p_d, s_e) ánh xạ từ Bộ 2

Dùng cho benchmark 4-baseline (PPO, Dijkstra, Greedy Stealth, Random). Thiết kế cố ý để Greedy Stealth bị bẫy vào nhánh Noisy, trong khi PPO (γ=0.99) học được tuyến Stealth tốt hơn toàn cục.

**Khi có lab thật:** nạp graph thật từ output của Quí, dùng format này.

---

## Fixture pytest — KHÔNG được sửa/xoá

Ba file này là **input cố định** của test suite (`test_ad_attack_env.py`, `test_research_pipeline.py`). Test import trực tiếp theo path — đổi tên hoặc xoá sẽ làm test fail ngay.

| File | Mục đích fixture |
|---|---|
| `ad_graph_synthetic.json` | Graph 4-node/6-action cơ bản. Phishing `p_d=0.10`, các giá trị khác về 0. Dùng cho regression test env contract. |
| `ad_graph_scored.json` | Cùng topology nhưng `detection_prob` và `exploitability_score` mô phỏng. |
| `test_deadlock.json` | Cùng topology với tất cả edges bị vô hiệu hoá. Kiểm tra deadlock detection. |

> [!CAUTION]
> Các giá trị `p_d=0` và `s_e=0` trong `ad_graph_synthetic.json` là **fixture trung tính cho test**, không phải ước tính xác suất thực. Không trích số này vào báo cáo.

---

## Luồng pipeline

```
Bộ 1 (sharphound_sample_large.json)
  → prepare_ad_graph.py (chuẩn hoá NetworkX)
  → [Map sang ADAction format]
  → Bộ 3 (ad_graph_multipath.json hoặc graph thật)
        ↑
  Bộ 2 (attack_log_and_scoring.json) cấp p_d và s_e
        ↓
  train_maskable_ppo.py → research_benchmark.py (4 baseline)
```

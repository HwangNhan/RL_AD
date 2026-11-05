# baseline_alignment_v1: Q so với baseline truyền thống của đề cương (holdout, 2026-11-04)

Amendment lập **sau** holdout; lý do và thời điểm ghi trong `AMENDMENT.md`. Plan `plan.yaml` (sha `7efe5f11204ca6398d627919548f31775b177abe8f0dd2e1ce845f5d2703ba43`) được khóa trước kết quả baseline đầu tiên.

**Phạm vi và điều kiện:**
- Q không được train lại: mọi giá trị đọc từ `final_evaluation_v1/final_runs.jsonl.gz` (615 run).
- Hai baseline là tất định: mỗi task×manifest chỉ đánh giá 1 lần, không nhân thành nhiều seed.
- Holdout giữ nguyên: 41 entry × 3 manifest (20261111/12/13), 10 nhóm cấu trúc, cùng exact evaluator, cùng cách gộp và KTC 95% theo nhóm.
- Luật Q thắng giữ nguyên: chênh lệch nghiêng về Q, KTC 95% không chứa 0, và Q tốt hơn ở ≥ 6/10 nhóm.

## Định nghĩa
- **Traditional static fewest-hop Dijkstra:**
  - Mọi edge có cost bằng 1; chỉ đọc topology, start và goal.
  - Khi có nhiều đường ít hop nhất, chọn đường có chuỗi edge identity nhỏ nhất theo thứ tự từ điển.
  - Lập đường một lần, không lập lại; gặp failure thì dừng (static-abort).
- **Traditional topology-only Greedy:**
  - Chọn action hợp lệ làm h(successor) nhỏ nhất, với h là số hop từ state tới goal; hòa thì chọn theo edge identity.
  - Sau failure, chọn lại trong các action hợp lệ còn lại.
  - Không đọc ps/pf/pd, reward, Q hay DP. Kiểm chứng bằng AST và 7 test.

## Bảng chính (`main_benchmark.csv`)

| Metric | Q-learning (C5) | Dijkstra ít hop | Greedy topology | So với Dijkstra ít hop | So với Greedy topology |
|---|---|---|---|---|---|
| Expected return | **50,56** | 37,79 | 42,81 | **Q** +12,77 [3,92; 21,63], 10/0/0 | không rõ +7,75 [−0,42; 15,92], 8/0/2 |
| P(goal) | **0,643** | 0,527 | 0,601 | **Q** +0,116 [0,044; 0,188], 10/0/0 | không rõ +0,042 [−0,019; 0,103], 7/0/3 |
| P(detected), thấp là tốt | **0,204** | 0,250 | 0,289 | **Q** −0,046 [0,007; 0,085], 9/0/1 | **Q** −0,085 [0,039; 0,131], 10/0/0 |
| Expected actions | 3,53 | **2,42** | 2,82 | Dijkstra (0/0/10) | Greedy (0/0/10) |
| Cold latency | **0,0095 s** | 0,25 s | 0,097 s | **Q** 10/0/0 | không rõ (8/0/2) |
| Warm / cached latency | 65 µs | **≈ 0,04 µs** (đường lưu) | 36 ms | Dijkstra (0/0/10) | **Q** 10/0/0 |
| Serving RAM (lạnh) | 5,9 MiB | 17,7 MiB | **0,25 MiB** | không rõ (8/0/2, KTC chứa 0) | Greedy (0/0/10) |
| Serving RAM (đường đã lưu) | 5,9 MiB | **≈ 159 byte** | — | Dijkstra (0/0/10) | — |
| Training time | 40 s / task / seed | **0** | **0** | Dijkstra | Greedy |
| Choke top-3 delta_V | **22,79** | 18,30 | 18,30 | **Q** +4,50 [1,93; 7,07], 8/2/0 | **Q** +4,50 [1,93; 7,07], 8/2/0 |
| Choke top-3 delta_P_goal | **0,234** | 0,208 | 0,208 | **Q** +0,026 [0,008; 0,045], 6/3/1 | **Q** +0,026, 6/3/1 |
| Alternative-edge coverage | **0,538** | 0,300 | 0,300 | **Q** +0,238 [0,119; 0,357], 10/0/0 | **Q** +0,238, 10/0/0 |
| Tỷ lệ entry không còn đường tới goal | 0,301 | 0,300 | 0,300 | không rõ (1/9/0) | không rõ (1/9/0) |

Các bộ ba số là số nhóm Q thắng/hòa/thua. Khoảng trong ngoặc vuông là KTC 95% của chênh lệch nghiêng về Q. Với P(detected), latency, RAM và training time, chênh lệch dương nghĩa là giá trị của Q thấp hơn đối thủ.

**Ghi chú:**
- **Chọn edge choke giống hệt nhau:** ở 123/123 task×manifest, top-3 của Greedy topology trùng top-3 của Dijkstra ít hop. Greedy đi đúng đường fewest-hop từ state đầu, nên 3 edge được đi nhiều nhất của nó chính là 3 edge của đường đó. Hai policy chỉ khác nhau sau khi có failure.
- Không baseline nào cần padding ở top-3 (0/123).
- DP trước khi gỡ edge trùng với lần chạy cuối ở 123/123.
- Dijkstra ít hop không vượt DP ở task nào (0/123), khác với Dijkstra trọng số xác suất trước đây.

## Q thắng thật (`rl_strengths_traditional.csv`)
- **So với Dijkstra ít hop (7 metric):**
  - expected return
  - P(goal)
  - P(detected), thấp hơn
  - cold latency
  - choke delta_V
  - choke delta_P_goal
  - alternative-edge coverage
- **So với Greedy topology (5 metric):**
  - P(detected), thấp hơn
  - warm latency
  - choke delta_V
  - choke delta_P_goal
  - alternative-edge coverage

## Q thua hoặc chưa xác nhận (`limitations_traditional.csv`)
- **Expected actions:** thua cả hai (3,53 so với 2,42 và 2,82). Q đi tiếp sau failure và không dừng giữa chừng.
- **Training time:** khoảng 40 s mỗi task, trong khi hai baseline không cần train.
- **Cached latency và RAM khi đường đã lưu:** Dijkstra ít hop thắng.
- **Serving RAM so với Greedy topology:** Greedy thắng (0,25 MiB so với 5,9 MiB).
- **Chưa xác nhận so với Greedy topology:** expected return (+7,75), P(goal) (+0,042), cold latency. Cả ba nghiêng về Q nhưng KTC chứa 0.
- **Chưa xác nhận so với Dijkstra ít hop:** serving RAM lạnh (Q nhỏ hơn, nhưng KTC chứa 0).
- **Tỷ lệ entry bị cắt đường tới goal:** gần như hòa.

## So sánh với baseline mạnh dùng xác suất (bổ sung, tái sử dụng final_evaluation_v1, không chạy lại)

| Metric | Q | Dijkstra −ln(ps) | Greedy theo ps | DP |
|---|---|---|---|---|
| Expected return | 50,56 | **54,07** (Q thua) | 48,15 | 60,39 |
| P(goal) | 0,643 | 0,653 | 0,616 | 0,722 |
| P(detected) | 0,204 | **0,168** | 0,198 | 0,173 |
| Choke delta_V | 22,79 | **25,38** | 20,82 | — |

Kết luận cũ giữ nguyên. Với baseline biết xác suất, Q chỉ thắng ở: cold latency và RAM lạnh (so với Dijkstra −ln ps); choke delta_P_goal và coverage (so với Greedy theo ps).

## Integrity (`integrity_before.json`, `integrity_after.json`)
- Không đổi: 32/32 file khóa cũ, mọi input (gồm `final_runs.jsonl.gz` và báo cáo cũ), toàn bộ `final_evaluation_v1/`, các file alignment.
- Không train lại Q; không mở entry mới.
- 123/123 job hoàn tất, 0 vi phạm invariant.
- Thời gian: 12 phút wall (khoảng 1,1 giờ worker). RAM đỉnh 531 MiB.
- Test: 7 test baseline truyền thống; bộ test liên quan 84/84 pass.

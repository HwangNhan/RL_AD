# Amendment baseline_alignment_v1: căn chỉnh baseline với đề cương

**Thời điểm lập:** 2026-11-04 (Asia/Ho_Chi_Minh), **sau** khi holdout final_evaluation_v1 đã chạy xong và đã có báo cáo (`outputs/review3/R3_FINAL_RL_RESULTS.md`, R3_OVERNIGHT_RESULTS mục 58). Thời điểm này được công khai, vì amendment được lập sau khi đã thấy kết quả holdout.

## Lý do
- Đề cương đăng ký so sánh RL với **Dijkstra đường ngắn nhất truyền thống**: đường ít hop nhất, kiểu BloodHound allShortestPaths. Các plan reward_reference_v1 đã ghi đối thủ này là "static Dijkstra by step count ('static_hop'), the registered proposal opponent".
- Baseline của final_evaluation_v1 lại là **Dijkstra trọng số xác suất** (w = −ln ps) và **Greedy dùng xác suất** (chọn ps cao nhất). Cả hai đọc xác suất thành công của toàn graph, mạnh hơn baseline đã đăng ký và **không khớp** với đề cương.
- Amendment này **bổ sung** hai baseline truyền thống, đúng định nghĩa trong đề cương:
  1. **Traditional static fewest-hop Dijkstra**
  2. **Traditional topology-only Greedy**

## Những gì không đổi
- **Q đã freeze:** grounded-v2 C5, tức goal-aware filtered Q-learning. Không train lại, không chạy lại 615 run Q, không đổi cách xếp hạng occupancy. Mọi giá trị Q được đọc từ `final_evaluation_v1/final_runs.jsonl.gz`.
- **Thiết lập holdout giữ nguyên:**
  - 41 entry holdout; manifest 20261111, 20261112, 20261113 (sinh lại và kiểm SHA); seed Q 101–105.
  - Reward, transition, horizon, exact evaluator, budget top-3, allowlist, cách gộp và nhóm (10 nhóm cấu trúc).
- **Kết quả probability-aware cũ giữ nguyên:** Dijkstra −ln ps, Dijkstra fallback, Greedy theo xác suất và DP. Chúng được dùng làm **đối chứng mạnh bổ sung**; không xóa, không sửa. `R3_FINAL_RL_RESULTS.md` vẫn là báo cáo "strong-comparator" trước amendment.

## Cam kết chống chọn sau khi xem kết quả
- **Khóa trước kết quả baseline mới đầu tiên:** định nghĩa của hai baseline, tie-break theo stable edge identity, cách đo, luật thắng và file input đều được khóa trong `plan.yaml`.
- Sau khi có kết quả, **không** chọn lại hay sửa baseline.
- **Công khai một việc đã xảy ra trước amendment.** Root_cause_v1 đã tính một chẩn đoán "fewest-hop static Dijkstra" **trên development** (45 task×manifest; Q hơn +12,50). Chẩn đoán đó dùng tie-break theo thứ tự action id, khác tie-break khóa ở đây. **Trên holdout chưa từng tính** bất kỳ baseline truyền thống nào trước amendment này.
- **Luật Q thắng giữ đúng như final:** chênh lệch nghiêng về Q, KTC 95% theo 10 nhóm không chứa 0, và Q tốt hơn ở ≥ 6/10 nhóm.

# RL-ADPath grounded-v2: báo cáo đánh giá cuối (2026-11-04)

- **Plan:** `final_evaluation_v1/plan.yaml`, sha `578ceb28db2994e03c16aab3ed55bc52ec35fd3ab9da1bf9657cb6c77fa04b7a`. Khóa trước mọi kết quả.
- **Freeze:** `freeze.yaml` (Phase 0, PHASE0_INTEGRITY_OK).
- **Phạm vi:** counterfactual trên bản sao graph mô phỏng ADSynth. Không có khuyến nghị hay thao tác sửa nào trên Active Directory thật.

## 1. Phương pháp cuối: **Goal-aware filtered Q-learning (grounded-v2 C5)**
- **Dyna-Q bị loại ở smoke:** **DYNA_Q_NO_WINNER**. Cả D5, D20 và D50 đều rớt cả tầng A lẫn tầng B. Phase 3 không chạy.
  - Mean DP−Q: D5 21,72; D20 18,02; D50 17,07, so với C5 13,01.
  - Mean return: 44,7 / 48,4 / 49,3, so với Dijkstra 58,7.
  - Lỗi ước lượng ở action đã thử đủ giảm, từ 40,0 xuống còn 7,9–28,0. Nhưng lỗi do action tối ưu được thử quá ít tăng, từ 35,7 lên 39,6–97,3.
- **Chốt phương pháp:** C5 được chốt lúc 2026-11-04 19:26:23 +0700, **trước** khi job holdout đầu tiên chạy. Sau đó không đổi.

## 2. Reward và transition (không đổi)
- **Reward** `reward_profile_rigaki_goel_v1`: mỗi action −1; tới goal +100 (bước cuối ròng +99); bị phát hiện −50 (ròng −51).
- **Transition:** với mỗi edge, pf, pd ~ U(0; 0,2), lấy mẫu một lần cho mỗi manifest; ps = 1 − pf − pd.
  - Failure: không kết thúc episode, edge đó bị chặn đến hết episode.
  - Detection: kết thúc episode.
- **Horizon:** H = d* + 1.
- **Filter:** goal-aware reachability filter.
- **Baseline chính:** Dijkstra **trọng số xác suất** w = −ln(ps), static-abort. Đây **không phải** Dijkstra fewest-hop.

## 3. Kết quả development (đã khóa từ trước, nhắc lại)
- **Pilot 225 run** (15 task, 8 nhóm, 3 manifest, seed 1–5): NO_OVERALL_RETURN_WIN. Q 50,64 so với Dijkstra 56,78 (−6,14; 0/8 nhóm); Q thắng Greedy 8/8 nhóm.
- **Choke top-3:** CHOKE_REMEDIATION_NO_WIN. delta_V của Q 12,01 so với Dijkstra 13,10 và Greedy 6,71.
- **Các lần sửa đều không đạt:** td_repair, q_afterstate, q_advantage_occupancy và Dyna-Q đều cho NO_WINNER / NO_WIN.

## 4. Holdout cuối
- **Thiết lập:** 41 entry báo cáo × 3 manifest đăng ký trước (20261111/12/13, có SHA) × seed 101–105.
  - 615 run RL; 123/123 job hoàn tất.
  - 10 nhóm cấu trúc, tính trước khi chạy.
  - Gộp kết quả theo thứ tự: seed → task → nhóm theo manifest → manifest → trung bình không trọng số của 10 nhóm.
- **Thống kê:** khoảng tin cậy 95% là t-interval trên chênh lệch của 10 nhóm (t₀.₉₇₅,₉ = 2,262).

### A. Bảng benchmark đầy đủ (`complete_benchmark.csv`)

| Metric | RL (C5) | Dijkstra static-abort | Dijkstra fallback | Greedy | DP oracle | Thắng so với Dijkstra | Thắng so với Greedy | Phạm vi |
|---|---|---|---|---|---|---|---|---|
| Expected return | 50,565 | **54,066** | 52,361 | 48,149 | 60,391 | Dijkstra (−3,50 [−6,73; −0,27]; nhóm 1/0/9) | không rõ (+2,42 [−0,92; 5,75]; 7/0/3) | chất lượng danh nghĩa |
| P(goal) | 0,643 | 0,653 | 0,653 | 0,616 | 0,722 | không rõ (−0,010 [−0,033; 0,013]; 2/0/8) | không rõ (+0,027 [−0,001; 0,054]; 7/0/3) | chất lượng danh nghĩa |
| P(detected) | 0,204 | **0,168** | 0,197 | 0,198 | 0,173 | Dijkstra (1/0/9) | không rõ (4/0/6) | mức kín đáo |
| Expected actions | 3,533 | **2,797** | 3,083 | 3,601 | 3,115 | Dijkstra (0/0/10) | không rõ (6/0/4) | công sức |
| Cold inference latency | **0,0095 s** | 3,720 s | — | 0,953 s | — | **RL** (10/0/0) | không rõ (8/0/2) | RL: unpickle + quyết định đầu; Dijkstra: lập đường |
| Warm / cached latency mỗi quyết định | 65 µs | **≈ 0,04 µs** (đọc đường đã lưu) | — | 80 ms | — | Dijkstra (0/0/10) | không rõ (10/0/0; khoảng tin cậy chứa 0) | đã nạp vào bộ nhớ |
| Peak serving RAM (lạnh) | **5,9 MiB** | 290,0 MiB (lập đường) | — | **1,9 MiB** | — | **RL** (10/0/0) | Greedy (1/0/9) | RAM phục vụ, không gồm RAM train |
| Serving RAM khi Dijkstra đã lưu đường | 5,9 MiB | **≈ 159 byte** | — | — | — | Dijkstra (0/0/10) | — | đường tĩnh đã lưu |
| Training time | 40,0 s mỗi task/seed | **0** | — | **0** | — | Dijkstra | Greedy | baseline không cần train |
| Choke top-3 delta_V | 22,79 | **25,38** | — | 20,82 | — | Dijkstra (2/2/6) | không rõ (+1,97 [−0,15; 4,09]; 6/2/2) | counterfactual |
| Choke top-3 delta_P_goal | 0,234 | **0,254** | — | 0,221 | — | Dijkstra (0/3/7) | **RL** (+0,013 [0,001; 0,024]; 6/3/1) | counterfactual |
| Alternative-edge coverage | 0,538 | **0,742** | — | 0,428 | — | Dijkstra (1/0/9) | **RL** (+0,110 [0,023; 0,197]; 8/0/2) | counterfactual |
| Tỷ lệ entry không còn đường tới goal (top-3) | 0,301 | 0,300 | — | 0,300 | — | không rõ (1/9/0) | không rõ (1/9/0) | counterfactual |

Bộ ba số trong cột thắng/thua là số nhóm RL thắng / hòa / thua. Ô "Thắng" ghi **RL** chỉ khi đạt luật đã khóa: chênh lệch nghiêng về RL, khoảng tin cậy 95% không chứa 0, và RL tốt hơn ở ≥ 6/10 nhóm. Ô ghi tên đối thủ khi điều kiện ngược lại thỏa; các trường hợp còn lại ghi "không rõ".

**Hội tụ.** Return exact của policy tại các mốc 1k / 5k / 10k / 25k / 50k episode lần lượt là 38,0 / 45,3 / 47,2 / 49,0 / 50,6. Return vẫn còn tăng ở mốc 50k.

### B. Bảng điểm RL thắng thật trên holdout (`rl_strengths.csv`)

| Điểm RL làm tốt | RL | Đối thủ | Mức cải thiện (KTC 95%) | Điều kiện áp dụng | Ý nghĩa thực tiễn |
|---|---|---|---|---|---|
| Độ trễ suy luận lạnh | 0,0095 s | Dijkstra −ln(ps): 3,72 s | 3,71 s [2,49; 4,93]; 10/10 nhóm | Chỉ khi Dijkstra phải **lập đường từ đầu**. Nếu Dijkstra đã lưu đường thì nhanh hơn RL. RL phải trả trước khoảng 40 s train | Có lợi khi phải ra quyết định cho nhiều state hoặc task mới mà không lưu sẵn đường |
| RAM phục vụ (lạnh) | 5,9 MiB | Dijkstra −ln(ps): 290 MiB lúc lập đường | 284 MiB [190; 379]; 10/10 nhóm | Chỉ so với lúc Dijkstra **lập đường**. Một đường đã lưu chỉ chiếm vài trăm byte. Không tính RAM lúc train | Có lợi khi máy phục vụ hạn chế RAM và không thể lưu sẵn đường |
| Mức giảm P(goal) của attacker tối ưu sau khi gỡ top-3 edge | 0,234 | Greedy: 0,221 | +0,013 [0,001; 0,024]; 6/10 nhóm (3 hòa) | Kiểm chứng counterfactual trên bản sao graph; budget 3 edge | Thứ hạng choke point của RL tốt hơn Greedy, nhưng không tốt hơn Dijkstra |
| Độ phủ tuyến tấn công tối ưu của top-3 edge | 0,538 | Greedy: 0,428 | +0,110 [0,023; 0,197]; 8/10 nhóm | Như trên | Như trên |

### C. Bảng giới hạn (`limitations.csv`, không xóa)

| Chỉ số RL chưa thắng | Kết quả | Nguyên nhân | Cách diễn giải |
|---|---|---|---|
| Expected return so với Dijkstra | thua −3,50 [−6,73; −0,27]; 1/10 nhóm | Q còn cách DP tối ưu; Dijkstra biết chính xác ps của toàn graph; static-abort được phép dừng (root_cause_v1) | RL không thay được planner biết đủ xác suất |
| Expected return so với Greedy | +2,42, KTC chứa 0; 7/10 nhóm | Phương sai giữa các nhóm lớn | Trên holdout **chưa được xác nhận** là vượt Greedy (development: 8/8 nhóm) |
| P(goal) so với Dijkstra / Greedy | −0,010 / +0,027, KTC đều chứa 0 | như trên | Không có khác biệt được xác nhận |
| P(detected) so với Dijkstra | thua −0,036; 1/10 nhóm | Q thực hiện nhiều action hơn | RL **không** kín đáo hơn |
| Expected actions so với Dijkstra | thua −0,74; 0/10 nhóm | Đi tiếp sau failure, không dừng giữa chừng | RL tốn công hơn |
| Latency khi đã nạp sẵn, so với Dijkstra có đường lưu sẵn | thua (65 µs so với ≈ 0) | Đọc đường đã lưu gần như không tốn gì | Lợi thế latency chỉ có khi Dijkstra lập đường từ đầu |
| RAM phục vụ so với Greedy; so với Dijkstra có đường lưu sẵn | thua (5,9 MiB so với 1,9 MiB / ≈ 0) | Q-table lớn hơn | Lợi thế RAM chỉ có so với lúc Dijkstra lập đường |
| Training time | 40 s mỗi task/seed, baseline 0 | RL phải train | Chi phí bắt buộc trả trước |
| Choke delta_V, delta_P_goal, coverage so với Dijkstra | thua | Đường Dijkstra trỏ thẳng vào goal; occupancy ưu tiên edge đầu đường | Dijkstra xác định choke point tốt hơn RL |
| Choke delta_V so với Greedy | +1,97, KTC chứa 0 | phương sai | Chưa xác nhận |
| Tỷ lệ entry bị cắt đường tới goal | ≈ hòa (0,301 / 0,300 / 0,300) | — | Không có khác biệt |

## 5. Câu được phép dùng trong luận văn
Câu soạn sẵn "Phương pháp RL vượt Greedy về expected return, xác suất đạt mục tiêu và hiệu quả xác định choke point…" **không được dùng**: holdout không xác nhận expected return, P(goal) và delta_V so với Greedy. Câu dành cho trường hợp Dyna thắng cũng không áp dụng. Câu được phép, chỉ gồm các điểm có trong bảng B:

> "Trên 41 entry holdout, goal-aware filtered Q-learning có độ trễ suy luận lạnh (0,0095 s so với 3,72 s) và RAM phục vụ khi phải lập đường từ đầu (5,9 MiB so với 290 MiB) thấp hơn Dijkstra trọng số xác suất; lợi thế này không còn khi Dijkstra đã lưu sẵn đường, và RL cần khoảng 40 s train cho mỗi task. Khi dùng để xếp hạng choke point, RL tốt hơn Greedy về mức giảm xác suất đạt mục tiêu (+0,013) và độ phủ tuyến tấn công tối ưu (+0,11). RL không vượt Dijkstra trọng số xác suất về expected return, xác suất đạt mục tiêu, xác suất bị phát hiện, số action hay hiệu quả xác định choke point, và holdout không xác nhận RL vượt Greedy về expected return."

**Không được viết:** "Q-learning tốt hơn Dijkstra toàn diện"; "RL kín đáo hơn"; "nhanh hơn ~390 lần" mà không nói đó là so với Dijkstra lập đường lạnh; "thực tiễn tốt hơn" mà không nêu điều kiện triển khai.

## 6. Ý nghĩa thực tiễn
**RL phù hợp hơn khi:**
- cần ra quyết định nhiều lần sau khi đã train, cho nhiều state khác nhau;
- RAM phục vụ hạn chế và không thể lưu sẵn đường;
- policy phải phản ứng tuần tự với failure (policy RL có điều kiện theo state);
- chấp nhận trả trước khoảng 40 s train cho mỗi task.

**Dijkstra trọng số xác suất phù hợp hơn khi:**
- graph và xác suất đã biết đầy đủ;
- chỉ cần một đường tĩnh;
- đường có thể lưu sẵn;
- không muốn trả chi phí train.

Trong thí nghiệm này, Dijkstra cũng cho return, P(detected) và chất lượng choke point tốt hơn.

## 7. Integrity và reproducibility
- `integrity_report.json`:
  - Không đổi: 32/32 file khóa cũ, file của pipeline cuối, freeze.
  - Holdout đủ 123/123 job. Không ghi Q-table, checkpoint hay trace.
  - Phương pháp được chốt trước holdout; không tuning trên holdout.
- **3 vi phạm invariant**, đều là `baselines_not_above_dp`, ở 20261112 với các task 1052/1108/1308 (cùng một nhóm cấu trúc):
  - Dijkstra static-abort đạt 58,807, vượt DP oracle 58,724.
  - Nguyên nhân đã kiểm chứng: DP oracle không được dừng chủ động, còn static-abort thì được. DP **có** quyền dừng đạt 60,405 ≥ 58,807.
  - Giữ nguyên cả 3 dòng, không loại dòng nào. DP chỉ được dùng làm cận trên cho các policy **không dừng**.
  - Các invariant của RL (Q ≤ DP, đẳng thức exact) đều đạt ở 615/615 run.
- **Tái lập:**
  - Manifest holdout sinh tất định từ seed và được kiểm SHA trong mọi worker.
  - Q của C5 train bằng trainer đã khóa (đường checkpoint cho Q-table trùng SHA với đường của pilot).
  - Dữ liệu từng dòng: `final_runs.jsonl.gz`.
  - Code: `scripts/reward_grounded_v2_final.py`, `scripts/reward_grounded_v2_final_report.py`, `src/rladpath/training/q_trainer_dyna_v1.py`.

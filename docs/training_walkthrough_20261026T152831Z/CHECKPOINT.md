# CHECKPOINT — training walkthrough (20261026T152831Z)

**Trạng thái:** hoàn thành phần viết. Chỉ đọc + tạo tài liệu mới trong thư mục này. Không ghi đè tài liệu cũ (`docs/RL_ADPATH_*.md` giữ nguyên).

## Đã đọc (trực tiếp trong lượt này)
- Rules/README: `.agents/rules/rl-adpath.md`, `README.md`, `RESET_NOTE.md`, `CURRENT_STATE_HANDOFF.md`.
- Code: `training/q_trainer.py` (toàn bộ), `training/state_keys.py`, `experiment_v2/env_v3.py` (outcome/sampled_transition/decision_key), `pilot_v22.py` (`q_chooser`, `nominal_replay`), `tuning_v22.py` (`train`, `evaluate_seed`), `capstone_evidence.py` (`train_with_diagnostics`), `choke.py` (xếp hạng), `graph/capability_graph.py` (node→session), `snapshot_importer.py` (`inspect_zip`), `task_evidence.py`, `overlay_v22.py`/`overlay_v22_ext.py` (docstring/template), `rl_development.py`, `convert_adsynth_to_sharphound.py` (đầu file); grep: `unified_v22.py`, `online_v22.py`, `service.py` (route), `src/` (không có thư viện GPU).
- Config: `v2_2.yaml`, `v2_2_action_risk.yaml`, `v2_2_risk_freeze.yaml`, `v2_2_q_config_frozen_v1.yaml`, `v2_2_pilot.yaml`, `v2_2_pilot_gate_amendment_v1.yaml`, `v2_2_tuning_plan_v1.yaml`, `v2_3_tuning_plan_v1.yaml`, `v2_2_generation_plan.yaml`, `v2_2_fixture_status.yaml`, hai `amendment.yaml`.
- Artifact: `V2_STATUS`, `V2_1_STATUS`, `V2_2_VERDICT`, `PILOT_VERDICT`, `ARCHIVE_MANIFEST`, `review2_release/current.json`; `tuning_result`, `confirmation_result`, `extension_result`, `risk_sensitivity`, dev `adaptive_gate_audit`, V2.3 `confirmation_result` và `capacity_audit_summary`; run `bb3f3f65` (đã đọc ở lượt trước + lại hôm nay), thống kê 20 run, hai run AD Lab (`d6fa6fde`, `060a501d`); bộ A3 (`dataset-manifest`, `source-inventory`, `endpoint-result`, `summary.json`) và đếm đối tượng trong ZIP AD Lab (đọc tại chỗ, không import).
- Hash đã tính bằng `Get-FileHash` (chỉ đọc): `q_trainer.py`, `v22.py`, `env_v3.py`, `adaptive_gate.py`, `tuning_v22.py`, `pilot_v22.py`, 5 file config.

## Đã tạo
`FULL_TRAINING_WALKTHROUGH.md`, `TRAINING_PRESENTATION_3_MIN.md` (kèm 10 câu phản biện), `SOURCE_AND_EVIDENCE_MAP.md`, `UNVERIFIED_AND_INCONSISTENCIES.md`, `CHECKPOINT.md`.

## Còn thiếu / nên đọc tiếp (nếu cần sâu hơn)
- `attack_path_env.py` / `security_aware_env.py` từng dòng (effect ADD_MEMBER/roast) — U-7.
- `progress.json`/`worker.log` của hai run không có kết quả — U-5.
- `a3_real_v2` outputs, pipeline R1 (`run_pipeline.py`) và `docs/REVIEW2_DATA_TO_RL.md` đầy đủ.
- Chạy UI thật để kiểm lại mô tả tab (U-8) — cần phiên riêng, không thuộc lượt chỉ-đọc này.
- Sơ đồ Mermaid chưa được render thử trong trình xem Markdown.

## Không làm
Không sửa source/config/hash/artifact/dataset; không train/tuning/sinh graph/benchmark/restart; không tiếp cận AD thật; không chạy test.

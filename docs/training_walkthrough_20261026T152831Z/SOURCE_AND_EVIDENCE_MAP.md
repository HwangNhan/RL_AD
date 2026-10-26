# Ánh xạ nội dung ↔ code / config / artifact

> Chỉ liệt kê những gì **đã đọc trực tiếp** trong lần audit này. "Field" là khóa JSON/YAML cụ thể. Số có hậu tố `[bb3f]` lấy từ `outputs/analysis_runs/bb3f3f65d03c43a3947ea15e2fe12bfe/`.

## A. Code

| Nội dung trong walkthrough | File | Hàm / class / vị trí |
|---|---|---|
| Upload, retry commit, 201/409/422/503, worker | `src/rladpath/api/service.py` | `upload_dataset` (~165), `/api/analysis/auto` (1576), `Popen auto_analysis` (1514) |
| Kiểm tra ZIP, ngân sách, hash ổn định | `src/rladpath/data/snapshot_importer.py` | `inspect_zip` (72–158), `import_snapshot`, `commit_rename`, `remove_owned` |
| Intake | `src/rladpath/api/intake.py` | `admit` |
| JSON SharpHound → graph | `src/rladpath/graph/capability_graph.py` | node (16–56), MemberOf (67–87), AdminTo (89–99), ACL (101–140), DCSync (142–151), HasSession (153–…) |
| Graph → action | `src/rladpath/actions/action_model.py` | action catalog (AdminTo→ADMIN_ACCESS, …) |
| State | `src/rladpath/domain/state.py` (`ADState.canonical_sort_key`, 50–57), `domain/security_state.py` (46–54) | |
| Khóa quyết định `decision-v3` | `src/rladpath/experiment_v2/env_v3.py:104` ; `src/rladpath/training/state_keys.py` | `decision_key` |
| Transition, reward | `src/rladpath/experiment_v2/env_v3.py` | `outcome` (40–75), `outcome_distribution` (77–82), `sampled_transition` (88–102), `abandon` (84–86) |
| Công thức phát hiện, env V2.2 | `src/rladpath/experiment_v2/v22.py` | `detection_probability`, `SecurityAwareEnvV22`, `make_env22`, `audit_task22` |
| Hành động hợp lệ | `src/rladpath/env/security_aware_env.py`, `env/attack_path_env.py` | `legal_actions`, `get_available_actions`, `transition`, `is_goal` |
| **Vòng lặp train** | `src/rladpath/training/q_trainer.py` | `train_q_learning`: RNG (72–80), ε-greedy (141–147), `sampled_transition` (170), `visits`/`rate` (178–179), cập nhật standard (181–195), reverse replay (234–247), ε decay (270), trace (287–316) |
| Lời gọi train sản phẩm | `src/rladpath/experiment_v2/capstone_evidence.py` | `train_with_diagnostics` (19–58): `rng_protocol='split-v1'`, `state_representation='decision-v3'`, curve 10 điểm, tiêu chí ổn định |
| Lời gọi train nghiên cứu | `src/rladpath/experiment_v2/tuning_v22.py` | `train` (45–55), `Reference`, `evaluate_seed` (72–109), `cluster_gate` (113…) |
| Chooser Q, fallback, replay | `src/rladpath/experiment_v2/pilot_v22.py` | `q_chooser` (105–119), `dp_chooser`, `nominal_replay` (126–138), `replan_value` |
| Baseline | `src/rladpath/experiment_v2/policies.py`, `online_v22.py` | `static_bfs_path`, `static_dijkstra_path`, `exact_profile`, `replan_controller` |
| DP oracle, gate | `src/rladpath/experiment_v2/adaptive_gate.py` | `solve_with_action_values`, `policy_switch_states`, hằng số ngưỡng |
| Chọn task | `src/rladpath/experiment_v2/auto_task_selection.py` | `stratified_targets`, `prescreen`, `survey`, `select_task` |
| Workflow tự động | `src/rladpath/experiment_v2/auto_analysis.py` | `build_gate`, `training_summary` (≈166) |
| Unified | `src/rladpath/experiment_v2/unified_v22.py` | vòng seed (196–198), `run_methods` (W/T/L), `choke_point_entries` |
| Tái dùng bằng chứng | `src/rladpath/experiment_v2/task_evidence.py` | `identity`, `PRODUCER_SOURCES`, `PRODUCER_CONFIGS` |
| Ground truth choke | `src/rladpath/evaluation/choke_point_ground_truth.py` ; `choke_point_targets.py` | `candidate_identity`, counterfactual, eligibility |
| Xếp hạng theo policy (nghiên cứu) | `src/rladpath/experiment_v2/choke.py` | `rollout_evidence` (110–126), `ranking_from_evidence` (102–107), `score_ranking` |
| Legacy path có rollout evidence | `src/rladpath/experiment_v2/online_v22.py` | dòng 191–192 |
| Overlay V2.2 / extension | `src/rladpath/experiment_v2/overlay_v22.py`, `overlay_v22_ext.py` | `TEMPLATES` (t1–t3; t4–t6) |
| Converter | `scripts/convert_adsynth_to_sharphound.py` | `CONVERTER_VERSION = '2.2.0'`, `ZIP_FIXED_TIME` |
| API nghiên cứu cho UI | `src/rladpath/rl_development.py` | `build`, `STAGES` (`CONTRACT RL_DEVELOPMENT_V1`) |
| Amendment | `src/rladpath/amendments.py` ; `configs/amendments/*/amendment.yaml` | |

## B. Config

| Nội dung | File | Field |
|---|---|---|
| Reward, ngưỡng gate, baseline, DP | `configs/v2_2.yaml` | `reward.*`, `env.alert_threshold`, `env.soc_block_penalty`, `gate.*`, `baselines.*`, `exact_dp.max_states` |
| Bảng rủi ro | `configs/v2_2_action_risk.yaml` | `p_max`, `actions[].success_probability/detection_probability/alert_sensitivity/effort_cost/alert_increment/retryable`, `calibrated`, `parameter_status` |
| Khóa risk | `configs/v2_2_risk_freeze.yaml` | `frozen_files.*.sha256`, `risk_model_status`, `sha256` (content hash `2b274b39…`) |
| Candidate C | `configs/v2_2_q_config_frozen_v1.yaml` | `q_learning.*`, `selection.scores`, `references.*`, `sha256` dòng 100 (`56b4205c…`) |
| Pilot | `configs/v2_2_pilot.yaml` | `training_seeds [11–15]`, `q_learning.episodes = 3000`, `gate.*` |
| Amendment gate | `configs/v2_2_pilot_gate_amendment_v1.yaml` | `gate.*`, `aggregate_rule`, `fallback_semantics` |
| Tuning A–D | `configs/v2_2_tuning_plan_v1.yaml` | `candidates`, `selection_order`, `selection_forbidden_inputs`, `tuning_training_seeds`, `confirmation_training_seeds` |
| Fixture claim | `configs/v2_2_fixture_status.yaml` | `primary_claims`, `fixtures.*` |
| Sinh dữ liệu V2.2 | `configs/v2_2_generation_plan.yaml` | `development_seeds`, `holdout_candidate_seeds`, `forbidden_seeds`, `overlay_templates`, `adsynth.source_path` |
| Structural extension | `configs/v2_2_structural_extension_plan_v1.yaml` | templates t4–t6, `development_seeds`, `holdout_*` |
| V2.3 | `configs/v2_3_tuning_plan_v1.yaml` | `exact_reachable_states`, `candidates.*.budget`, `episodes_per_cluster`, `locked_files` |

## C. Artifact

| Kết quả / nội dung | Đường dẫn | Field |
|---|---|---|
| Run mẫu | `outputs/analysis_runs/bb3f3f65…/result.json` | `analysis_level`, `adaptive_gate`, `methods.*`, `win_tie_loss`, `choke_points`, `training_summary`, `integrity` |
| Chọn task [bb3f] | `…/task_selection.json` | `selected`, `considered_pairs`, `search_budgets`, `tie_break_digest` |
| Thời gian [bb3f] | `…/timings.json` | `spans`, `total_seconds = 234,817` |
| Manifest [bb3f] | `…/manifest.json` | `source_zip_sha256`, `started_at 2026-10-26T08:05:29Z` |
| 20 run lịch sử | `outputs/analysis_runs/*/manifest.json` + `result.json` | `source_filename`, `analysis_level`, `comparison_status` |
| Run AD Lab thật | `…/d6fa6fde…`, `…/060a501d…` | `graph_summary 342/1051/739`, `adaptive_gate.reasons`, `choke_points` |
| V2 | `outputs/v2/V2_STATUS.json` | `status`, `reason` |
| V2.1 | `outputs/v2_1/V2_1_STATUS.json` | `conclusion`, `totals`, `inconclusive_pairs`, `hash_recheck` |
| Dev gate V2.2 | `outputs/v2_2/dev/20261024T090427Z/adaptive_gate_audit.json` | `acceptance.all_primary`, `rows[]` |
| Sensitivity | `outputs/v2_2/sensitivity/20261024T091403Z/risk_sensitivity.json` | `profiles`, `checks`, `pass` |
| Pilot | `outputs/v2_2/pilot/PILOT_VERDICT.json` | `verdict`, `comparisons_seed_cluster`, `q_over_dp_range`, `failed_conditions` |
| Tuning | `outputs/v2_2/tuning/20261024T092558Z/tuning_result.json` | `candidates.*.episodes`, `amended_gate_pass`, `selection_scores`, `selected` |
| Confirmation | `…/confirmation_result.json` | `training_seeds`, `pass`, `clusters` |
| Extension | `outputs/v2_2/extension/20261024T100057Z/extension_result.json` | `graph.*`, `q_validation[].seeds[]`, `gate.means`, `choke_validation[]` |
| V2.2 verdict | `outputs/v2_2/V2_2_VERDICT.json` | `verdicts`, `policy_value`, `choke_ranking_t4_t6`, `q_configuration.sha256` |
| V2.3 | `outputs/v2_3/ARCHIVE_MANIFEST.json`; `…/confirmation/20261024T104201Z/confirmation_result.json` ; `…/capacity_audit/…/capacity_audit_summary.json` | `promotion_status`, `status`, `clusters[].gate.checks`, `comparison_with_v2_2` |
| Review 2 | `outputs/review2_release/current.json` | `run_id r2_d2c38f663033`, `manifest_sha256` |
| AD Lab (A3) | `A3/A3_REAL_V2_COMPLETE_20261023/manifests/{dataset-manifest,source-inventory}.json`; `scenarios/acl/raw/sharphound/acl_abuse/*.zip` | `domain`, `collection_tool`, `collection_mode`, `assembler_host`, `sources[]`; số đối tượng mỗi file JSON |
| Reset | `RESET_NOTE.md` | những gì đã xóa |

## D. Frontend

`frontend/src/pages/{DataPage,AnalysisHistoryPage,EvidencePage,OverviewPage,RlDevelopmentPage,Review2Page,UnifiedAnalysisProgressPage}.tsx`, `components/unified/{UnifiedResultView,ChokePointList,UnifiedResultGraph,UnifiedProgressView,UnifiedRunner}.tsx`, `services/{unified-analysis,rl-development}.ts`, `state/LiveProvider.tsx`, `components/layout/Layout.tsx`. (Đọc code; chưa chạy UI.)

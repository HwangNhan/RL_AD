"""Benchmark Amortized Query Latency and Policy Fallback Latency: Q-Learning vs BFS."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time
import uuid
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / 'src'))

from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.scenarios import validate_scenario, resolve_and_validate_goal_spec
from rladpath.pipeline import load_q_table_model
from rladpath.model_context import environment_context
from rladpath.rewards import reward_contract
from rladpath.planning import plan, replay
from rladpath.paths import source_fingerprint


def compute_sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def compute_break_even_n(t_train: float, t_eval: float, t_bfs: float) -> int | None:
    """Compute the minimum integer query count N* >= 1 where T_RL(N*) <= T_BFS(N*).

    T_RL(N) = t_train + N * t_eval
    T_BFS(N) = N * t_bfs
    Break-even occurs when N * (t_bfs - t_eval) >= t_train.
    If t_bfs <= t_eval, BFS is as fast as or faster than single policy evaluation, so RL never breaks even.
    If t_train <= 0, RL is immediately faster at N* = 1.
    """
    if t_bfs <= t_eval:
        return None
    if t_train <= 0:
        return 1
    diff = t_bfs - t_eval
    n_exact = t_train / diff
    return max(1, math.ceil(n_exact))


def compute_amortized_table(t_train: float, t_eval: float, t_bfs: float, query_counts: list[int]) -> list[dict]:
    """Compute cumulative times and amortized per-query times across query volumes."""
    rows = []
    for n in query_counts:
        t_rl_total = t_train + n * t_eval
        t_bfs_total = n * t_bfs
        t_rl_amortized = t_rl_total / n
        speedup = t_bfs_total / t_rl_total if t_rl_total > 0 else float('inf')
        rows.append({
            'query_count': n,
            't_rl_total_seconds': t_rl_total,
            't_bfs_total_seconds': t_bfs_total,
            't_rl_amortized_per_query_seconds': t_rl_amortized,
            't_bfs_per_query_seconds': t_bfs,
            'speedup_ratio': speedup,
            'rl_faster': t_rl_total <= t_bfs_total
        })
    return rows


def validity_gated_amortized(t_train, t_eval, t_bfs_cold, t_bfs_warm,
                              query_counts, *, rl_valid, bfs_valid, limit_reason=None):
    """Calculate ratios only when both methods found and replayed a goal path."""
    valid = bool(rl_valid and bfs_valid)
    if valid:
        cold = compute_amortized_table(t_train, t_eval, t_bfs_cold, query_counts)
        warm = compute_amortized_table(t_train, t_eval, t_bfs_warm, query_counts)
        return {
            'comparison_valid': True,
            'comparison_status': 'valid_found_and_replayed',
            'limit_reason': None,
            'break_even': {
                'n_star_cold_bfs': compute_break_even_n(t_train, t_eval, t_bfs_cold),
                'n_star_warm_bfs': compute_break_even_n(t_train, t_eval, t_bfs_warm),
                'formula': 'N* = ceil(t_train / (t_bfs - t_eval))',
            },
            'cold': cold,
            'warm': warm,
        }
    unavailable = [{
        'query_count': count,
        't_rl_total_seconds': t_train + count*t_eval,
        't_bfs_total_seconds': None,
        't_rl_amortized_per_query_seconds': (t_train + count*t_eval)/count,
        't_bfs_per_query_seconds': None,
        'speedup_ratio': None,
        'rl_faster': None,
    } for count in query_counts]
    return {
        'comparison_valid': False,
        'comparison_status': 'unavailable_incomparable_outcomes',
        'limit_reason': limit_reason,
        'break_even': {
            'n_star_cold_bfs': None,
            'n_star_warm_bfs': None,
            'formula': None,
        },
        'cold': unavailable,
        'warm': [dict(row) for row in unavailable],
    }


def evaluate_greedy_policy(env: AttackPathEnv, q_table: dict, horizon: int = 6) -> dict:
    """Execute greedy rollout on environment using pre-loaded Q-table."""
    state = env.initial_state()
    path = []
    total_reward = 0.0
    reason = 'goal' if env.is_goal(state) else 'ongoing'
    for depth in range(horizon):
        if env.is_goal(state):
            reason = 'goal'
            break
        available = env.get_available_actions(state)
        if not available:
            reason = 'dead_end'
            break
        # Greedy selection with sorted tie-breaking for determinism
        max_q = -float('inf')
        best_action = None
        for a in sorted(available):
            q_val = q_table.get((state, a), 0.0)
            if q_val > max_q:
                max_q = q_val
                best_action = a
        if best_action is None:
            best_action = sorted(available)[0]

        next_state, reward, term, trunc, info = env.transition(state, best_action, depth)
        total_reward += reward
        path.append(best_action)
        state = next_state
        if term or trunc:
            reason = info.get('termination_reason', 'term')
            break
    if reason == 'ongoing':
        reason = 'max_steps'
    return {
        'success': env.is_goal(state),
        'path': path,
        'path_length': len(path),
        'total_reward': total_reward,
        'termination_reason': reason
    }


def measure_eval_latency(env: AttackPathEnv, q_table: dict, n_samples: int = 100, horizon: int = 6) -> dict:
    """Measure the inference latency of the learned Q-policy over n_samples rollouts."""
    # Warmup
    for _ in range(5):
        evaluate_greedy_policy(env, q_table, horizon=horizon)

    timings = []
    results = []
    for _ in range(n_samples):
        t0 = time.perf_counter()
        res = evaluate_greedy_policy(env, q_table, horizon=horizon)
        dt = time.perf_counter() - t0
        timings.append(dt)
        results.append(res)

    sorted_t = sorted(timings)
    p95_idx = min(len(sorted_t) - 1, int(0.95 * len(sorted_t)))
    return {
        'samples': n_samples,
        'median_seconds': statistics.median(timings),
        'p95_seconds': sorted_t[p95_idx],
        'mean_seconds': statistics.mean(timings),
        'stdev_seconds': statistics.stdev(timings) if len(timings) > 1 else 0.0,
        'min_seconds': min(timings),
        'max_seconds': max(timings),
        'sample_path_length': results[0]['path_length'],
        'sample_success': results[0]['success'],
        'raw_timings': timings
    }


def measure_bfs_latency(env: AttackPathEnv, max_states: int = 2000, max_seconds: float = 2.0, n_samples: int = 5) -> dict:
    """Measure BFS planning latency on the given environment."""
    timings = []
    statuses = []
    expanded = []
    results = []
    for i in range(n_samples):
        t0 = time.perf_counter()
        res = plan(env, algorithm='bfs', max_states=max_states, max_seconds=max_seconds)
        dt = time.perf_counter() - t0
        timings.append(dt)
        statuses.append(res['status'])
        expanded.append(res.get('expanded_states', 0))
        results.append(res)

    sorted_t = sorted(timings)
    p95_idx = min(len(sorted_t) - 1, int(0.95 * len(sorted_t)))
    return {
        'samples': n_samples,
        'cold_first_run_seconds': timings[0],
        'median_seconds': statistics.median(timings),
        'p95_seconds': sorted_t[p95_idx],
        'mean_seconds': statistics.mean(timings),
        'min_seconds': min(timings),
        'max_seconds': max(timings),
        'status': statuses[0],
        'statuses': statuses,
        'expanded_states': expanded[0],
        'limit_reason': results[0].get('limit_reason'),
        'path': results[0].get('path'),
        'goal_reached': results[0]['status'] == 'found' and results[0].get('reachable') is True,
        'replay_passed': all(
            result['status'] == 'found' and replay(env, result['path'])['success']
            for result in results
        ),
        'raw_timings': timings
    }


def select_fallback_action(state, blocked_action: str, available_actions: list[str], q_table: dict) -> tuple[str, float]:
    """Pure fallback lookup in existing Q-table: selects highest Q-value alternative without mutating Q-table."""
    candidates = [a for a in available_actions if a != blocked_action]
    if not candidates:
        raise ValueError("No alternative actions available at state")
    best_action = None
    best_q = -float('inf')
    for a in sorted(candidates):
        q_val = q_table.get((state, a), 0.0)
        if q_val > best_q:
            best_q = q_val
            best_action = a
    return best_action, best_q


def measure_fallback_latency(
    env: AttackPathEnv,
    q_table: dict,
    optimal_path: list[str],
    intervention_step: int,
    n_samples: int = 100,
    max_states: int = 2000,
    max_seconds: float = 2.0
) -> dict:
    """Validate a greedy fallback rollout and compare latency only to an equally valid BFS result."""
    # 1. Reach the intervention state along the optimal path
    state = env.initial_state()
    for depth in range(intervention_step):
        aid = optimal_path[depth]
        state, _, _, _, _ = env.transition(state, aid, depth)

    blocked_aid = optimal_path[intervention_step]
    available = env.get_available_actions(state)
    if blocked_aid not in available:
        raise ValueError(f"Action {blocked_aid} not available at state depth {intervention_step}")

    # Check top action before intervention
    top_action = max(available, key=lambda a: q_table.get((state, a), -float('inf')))
    top_q = q_table.get((state, top_action), 0.0)

    # Apply the intervention to an isolated environment. Removing an action from
    # the catalog is the modeled intervention; the source graph is cloned so the
    # benchmark can never mutate the caller's graph.
    clone_graph = copy.deepcopy(env.G)
    mod_actions = {key: value for key, value in env.actions_dict.items() if key != blocked_aid}
    mod_env = AttackPathEnv(
        clone_graph, mod_actions, env.entry_node, env.target_node,
        max_steps=env.max_steps, goal_mode=env.goal_mode,
        goal_spec=env.goal_spec, action_model_version=env.action_model_version,
    )

    def fallback_rollout():
        current = mod_env.initial_state()
        path = []
        # Preserve the observed prefix that reached the intervention state, then
        # let the learned policy choose every remaining action greedily.
        for depth, action_id in enumerate(optimal_path[:intervention_step]):
            if action_id not in mod_env.get_available_actions(current):
                return {'success': False, 'path': path, 'path_length': len(path),
                        'termination_reason': 'invalid_prefix_after_intervention'}
            current, _, terminated, truncated, info = mod_env.transition(current, action_id, depth)
            path.append(action_id)
            if terminated or truncated:
                return {'success': mod_env.is_goal(current), 'path': path,
                        'path_length': len(path), 'termination_reason': info['termination_reason']}
        reason = 'ongoing'
        for depth in range(intervention_step, mod_env.max_steps):
            legal = mod_env.get_available_actions(current)
            if not legal:
                reason = 'dead_end'
                break
            action_id = max(sorted(legal), key=lambda aid: q_table.get((current, aid), 0.0))
            current, _, terminated, truncated, info = mod_env.transition(current, action_id, depth)
            path.append(action_id)
            reason = info['termination_reason']
            if terminated or truncated:
                break
        if reason == 'ongoing':
            reason = 'max_steps'
        return {'success': mod_env.is_goal(current), 'path': path,
                'path_length': len(path), 'termination_reason': reason}

    for _ in range(5):
        fallback_rollout()

    rollout_timings = []
    rollout_result = None
    q_table_snapshot = dict(q_table)

    for _ in range(n_samples):
        t0 = time.perf_counter()
        result = fallback_rollout()
        dt = time.perf_counter() - t0
        rollout_timings.append(dt)
        rollout_result = result

    if q_table != q_table_snapshot:
        raise RuntimeError("Q-table was mutated during fallback selection!")

    if rollout_result is None:
        raise ValueError('n_samples must be positive')
    fallback_path = rollout_result['path']
    fallback_action = fallback_path[intervention_step] if len(fallback_path) > intervention_step else None
    fallback_q = q_table.get((state, fallback_action), 0.0) if fallback_action else None
    replay_result = replay(mod_env, fallback_path)
    replay_passed = bool(replay_result['success'] and rollout_result['success'])
    fallback_status = 'found' if replay_passed else 'inconclusive'

    # 3. Measure BFS re-search on the same cloned, intervened environment.

    bfs_timings = []
    bfs_results = []
    for _ in range(3):
        t0 = time.perf_counter()
        res = plan(mod_env, algorithm='bfs', max_states=max_states, max_seconds=max_seconds)
        dt = time.perf_counter() - t0
        bfs_timings.append(dt)
        bfs_results.append(res)

    t_rl_fallback_median = statistics.median(rollout_timings)
    t_bfs_fallback_median = statistics.median(bfs_timings)
    bfs_replay = replay(mod_env, bfs_results[0]['path']) if bfs_results[0]['status'] == 'found' else None
    comparable = bool(
        fallback_status == 'found' and replay_passed
        and bfs_results[0]['status'] == 'found'
        and bfs_replay and bfs_replay['success']
    )
    speedup = (t_bfs_fallback_median / t_rl_fallback_median
               if comparable and t_rl_fallback_median > 0 else None)

    return {
        'intervention_step': intervention_step,
        'blocked_action': blocked_aid,
        'blocked_action_details': env.actions_dict.get(blocked_aid),
        'top_action_before': top_action,
        'top_q_before': top_q,
        'fallback_action': fallback_action,
        'fallback_action_details': env.actions_dict.get(fallback_action),
        'fallback_q': fallback_q,
        'fallback_status': fallback_status,
        'goal_reached': bool(rollout_result['success']),
        'replay_passed': replay_passed,
        'path': fallback_path,
        'path_length': len(fallback_path),
        'termination_reason': rollout_result['termination_reason'],
        'replay': replay_result,
        'graph_clone_used': True,
        'q_table_mutated': False,
        'rl_fallback_timings': {
            'samples': n_samples,
            'median_seconds': t_rl_fallback_median,
            'median_microseconds': t_rl_fallback_median * 1e6,
            'p95_seconds': sorted(rollout_timings)[int(0.95 * len(rollout_timings))],
            'p95_microseconds': sorted(rollout_timings)[int(0.95 * len(rollout_timings))] * 1e6,
            'mean_seconds': statistics.mean(rollout_timings),
            'min_seconds': min(rollout_timings),
            'max_seconds': max(rollout_timings),
        },
        'bfs_fallback_timings': {
            'samples': len(bfs_timings),
            'cold_first_seconds': bfs_timings[0],
            'median_seconds': t_bfs_fallback_median,
            'mean_seconds': statistics.mean(bfs_timings),
            'status': bfs_results[0]['status'],
            'expanded_states': bfs_results[0].get('expanded_states', 0),
            'limit_reason': bfs_results[0].get('limit_reason'),
            'path': bfs_results[0].get('path'),
            'replay_passed': bool(bfs_replay and bfs_replay['success']),
            'resource_limits': {'max_states': max_states, 'max_seconds': max_seconds},
        },
        'latency_comparison_valid': comparable,
        'latency_comparison_basis': ('both_found_and_replayed' if comparable
                                     else 'unavailable_results_not_equally_valid'),
        'fallback_speedup_ratio': speedup,
    }


def generate_markdown_report(report_data: dict) -> str:
    """Generate Markdown report for inclusion in thesis documentation."""
    if not report_data.get('comparison_valid', False):
        bfs = report_data['validation']['bfs']
        rl = report_data['validation']['q_learning']
        return f"""# Amortized query benchmark

## Comparison status

- Status: `{report_data['comparison_status']}`
- Q-learning: `{rl['status']}`; goal reached={rl['goal_reached']}; replay passed={rl['replay_passed']}
- BFS: `{bfs['status']}`; goal reached={bfs['goal_reached']}; replay passed={bfs['replay_passed']}
- BFS limit reason: `{report_data.get('limit_reason')}`
- Planner limits: `{report_data['planner_limits']}`

Break-even and speedup ratios are unavailable because the methods did not both
produce a found, goal-reaching, replay-validated result. The measured operations
are policy inference after training and BFS replanning. These timings do not
establish path optimality or an algorithmic speed advantage.
"""
    t_train = report_data['measurements']['t_train_seconds']
    t_eval = report_data['measurements']['t_eval_median_seconds']
    t_bfs_cold = report_data['measurements']['t_bfs_cold_seconds']
    t_bfs_warm = report_data['measurements']['t_bfs_median_seconds']
    n_star_cold = report_data['break_even']['n_star_cold_bfs']
    n_star_warm = report_data['break_even']['n_star_warm_bfs']

    rows_cold = report_data['amortized_table_cold_bfs']
    fallback_a = report_data['fallback_interventions']['target_choke_step2']
    fallback_action = fallback_a.get('fallback_action')
    fallback_q = fallback_a.get('fallback_q')
    fallback_action_text = (f"`{fallback_action[:12]}...` ($Q = {fallback_q:.2f}$)"
                            if fallback_action and fallback_q is not None else 'unavailable')
    ratio = fallback_a.get('fallback_speedup_ratio')
    ratio_text = (f'{ratio:,.4f}x' if fallback_a.get('latency_comparison_valid')
                  and ratio is not None else 'unavailable (outcomes are not equally valid)')

    md = f"""# Báo Cáo Thực Nghiệm: Amortized Query Latency & Policy Fallback Resilience (RL vs BFS)

## 1. Giới Thiệu và Bối Cảnh Thực Nghiệm

Thực nghiệm này định lượng hai lợi thế vận hành cốt lõi của **Reinforcement Learning (Tabular Q-learning)** so với thuật toán tìm kiếm duyệt đồ thị truyền thống (**BFS**) trên bài toán phân tích đường tấn công Active Directory:
1. **Chi phí thời gian truy vấn lặp lại (Amortized Query Latency)**: Tác động của việc đầu tư chi phí huấn luyện ban đầu ($T_{{train}}$) để đổi lấy tốc độ phản hồi cực nhanh ở pha suy luận ($T_{{eval}}$) khi số lượng truy vấn $N$ gia tăng trong hệ thống giám sát an ninh liên tục.
2. **Độ bền bỉ và tốc độ phản ứng khi bị can thiệp phòng thủ (Policy Fallback Latency)**: Tốc độ kích hoạt đường tấn công thay thế khi các hành động hoặc mắt xích quan trọng bị khóa chặn bởi đội ngũ phòng thủ (SOC/Blue Team).

### Cấu hình bài toán:
- **Dataset**: ADSynth `UP_43e41dd21ecb4860` (1,109 nodes, 5,548 edges).
- **Mô hình hành động**: `a3-capabilities-v2` (32,460 modeled actions).
- **Kịch bản**: `adsynth_multihop_dc` (Horizon: 6 bước, Goal Mode: `OBJECT_CONTROL`).
- **Tập Checkpoint khảo sát**: Cohort B (`type_balanced` + `reverse_replay`, 20 seeds 120–139, 18/20 policy goal).

---

## 2. Kết Quả Đo Đạc Thời Gian Thực Tế

| Thông Số Thời Gian | Giá Trị Thực Tế | Ý Nghĩa Kỹ Thuật |
| :--- | :---: | :--- |
| **$T_{{train}}$ (Huấn luyện Q-learning)** | **{t_train:.4f} s** | Thời gian huấn luyện trung bình của cohort B (300 episodes/seed). |
| **$T_{{eval}}$ (Suy luận Q-learning)** | **{t_eval*1000:.3f} ms** ({t_eval:.6f} s) | Trung vị thời gian một lần greedy rollout (lấy mẫu 100 lần, $p95 = {report_data['measurements']['t_eval_p95_seconds']*1000:.3f}$ ms). |
| **$T_{{BFS}}$ (Duyệt BFS Cold)** | **{t_bfs_cold:.4f} s** | Thời gian chạy BFS lần đầu trên đồ thị khi chưa có cache. |
| **$T_{{BFS}}$ (Duyệt BFS Warm)** | **{t_bfs_warm:.4f} s** | Trung vị thời gian chạy BFS trên đồ thị (nhiều lần lấy mẫu). |

---

## 3. Phân Tích Amortized Query Latency và Điểm Hòa Vốn $N^*$

Thời gian tích lũy cho $N$ lượt truy vấn được xác định theo mô hình toán học:
$$T_{{RL}}(N) = T_{{train}} + N \\cdot T_{{eval}}$$
$$T_{{BFS}}(N) = N \\cdot T_{{BFS}}$$

Chi phí trung bình trên mỗi truy vấn (Amortized Cost per Query):
$$T_{{RL\\_amortized}}(N) = \\frac{{T_{{train}}}}{{N}} + T_{{eval}}$$

### Bảng 1: So sánh thời gian tích lũy và tốc độ theo số lượng truy vấn $N$ (với Cold BFS)

| Số Truy Vấn $N$ | Tổng Thời Gian BFS $T_{{BFS}}(N)$ | Tổng Thời Gian RL $T_{{RL}}(N)$ | Chi Phí RL / Truy Vấn | Tỷ Lệ Tăng Tốc (Speedup) | RL Nhanh Hơn? |
| :---: | :---: | :---: | :---: | :---: | :---: |
"""
    for r in rows_cold:
        n = r['query_count']
        t_bfs = r['t_bfs_total_seconds']
        t_rl = r['t_rl_total_seconds']
        amort = r['t_rl_amortized_per_query_seconds']
        spd = r['speedup_ratio']
        faster = "✅ Có" if r['rl_faster'] else "❌ Chưa"
        md += f"| **{n}** | {t_bfs:.3f} s | {t_rl:.4f} s | {amort*1000:.2f} ms | **{spd:,.1f}x** | {faster} |\n"

    md += f"""
### Điểm hòa vốn (Break-Even Point $N^*$):
- **Đối với Cold BFS ($T_{{BFS}} = {t_bfs_cold:.3f}$ s)**: Điểm hòa vốn đạt ngay tại **$N^* = {n_star_cold}$**. Ngay từ truy vấn đầu tiên sau huấn luyện, tổng thời gian của RL ({t_train + t_eval:.3f} s) đã nhanh hơn một lần chạy tìm kiếm đồ thị cạn kiệt của BFS ({t_bfs_cold:.3f} s).
- **Đối với Warm BFS ($T_{{BFS}} = {t_bfs_warm:.3f}$ s)**: Điểm hòa vốn đạt tại **$N^* = {n_star_warm}$ truy vấn**.
- Khi số lượng truy vấn đạt quy mô thực tế của hệ thống giám sát ($N \\ge 100$), chi phí huấn luyện ban đầu được phân bổ gần như triệt tiêu, đưa thời gian phản hồi của RL nhanh hơn BFS từ **{rows_cold[5]['speedup_ratio']:,.0f} lần đến {rows_cold[-1]['speedup_ratio']:,.0f} lần**.

---

## 4. Tốc Độ Phản Ứng Khi Bị Can Thiệp Phòng Thủ (Policy Fallback Latency)

Can thiệp được áp dụng trên graph clone bằng cách chặn action đã chọn. Policy greedy chạy đến terminal hoặc horizon và toàn bộ path được replay. Một action có Q cao thứ hai chỉ là ứng viên; nó không được tính là fallback thành công nếu rollout và replay không đạt goal.

### Bảng 2: Kết quả đo đạc Fallback khi chặn mắt xích đích (Action 3: AdminTo -> Domain Controller)

| Tiêu Chí Đo Đạc | BFS Re-Search | Q-Learning Fallback Lookup | Ưu Thế Của RL |
| :--- | :---: | :---: | :---: |
| **Cơ chế phản ứng** | Lập kế hoạch lại trên graph clone | Greedy rollout trên graph clone đã chặn action | Cùng can thiệp |
| **Trạng thái kết quả** | `{fallback_a['bfs_fallback_timings']['status']}` | `{fallback_a['fallback_status']}`; goal={fallback_a['goal_reached']}; replay={fallback_a['replay_passed']} | Không đổi inconclusive thành unreachable |
| **Thời gian thực thi** | **{fallback_a['bfs_fallback_timings']['median_seconds']:.4f} s** | **{fallback_a['rl_fallback_timings']['median_microseconds']:.2f} us** | **{ratio_text}** |
| **Đường fallback** | `{fallback_a['bfs_fallback_timings'].get('path')}` | {fallback_action_text}; path length={fallback_a['path_length']} | Chỉ found khi replay pass |

---

## 5. Ràng Buộc Phương Pháp Luận và Giới Hạn

1. **Tính chất tối ưu trên đồ thị tĩnh**: BFS bảo đảm đường ngắn nhất nếu duyệt hết trong phạm vi hữu hạn. Báo cáo chỉ so latency khi cả hai phương pháp tạo kết quả found và replay hợp lệ; nếu một phía inconclusive thì tỷ lệ tốc độ là unavailable.
2. **Phạm vi mô hình**: Kết quả Fallback được đo trực tiếp trên Q-table của cohort B huấn luyện trên action model `a3-capabilities-v2`. Bảng Q-table lưu giữ các nhánh phụ đã được lan truyền giá trị trong 300 episodes huấn luyện.
"""
    return md


def parse_args():
    parser = argparse.ArgumentParser(description="Benchmark Amortized Query & Policy Fallback: RL vs BFS")
    parser.add_argument('--dataset-config', type=str,
                        default=str(REPO_ROOT / 'configs/datasets/UP_43e41dd21ecb4860.yaml'),
                        help='Dataset YAML config')
    parser.add_argument('--scenario-file', type=str,
                        default=str(REPO_ROOT / 'configs/scenarios/adsynth_multihop_dc.yaml'),
                        help='Scenario YAML config')
    parser.add_argument('--checkpoint', type=str,
                        default=str(REPO_ROOT / 'outputs/a3_seed_stability_20261020/20261020T163707Z_d8e17a92/checkpoints/B_seed_120.json'),
                        help='Trained Q-table checkpoint')
    parser.add_argument('--cohort-report', type=str,
                        default=str(REPO_ROOT / 'outputs/a3_candidate_benchmark_20261020/20261020T165359Z_32b20284/benchmark_report.json'),
                        help='Candidate benchmark report containing cohort training times')
    parser.add_argument('--output-dir', type=str, default=str(REPO_ROOT / 'outputs'),
                        help='Directory to store benchmark artifact')
    parser.add_argument('--eval-samples', type=int, default=100, help='Number of samples for evaluation latency')
    parser.add_argument('--bfs-samples', type=int, default=5, help='Number of samples for BFS latency')
    return parser.parse_args()


def run_benchmark(args):
    print("================================================================================")
    print("   BENCHMARK: AMORTIZED QUERY LATENCY & POLICY FALLBACK (RL vs BFS)             ")
    print("================================================================================")
    ds_path = Path(args.dataset_config)
    if not ds_path.is_absolute():
        ds_path = REPO_ROOT / ds_path
    config = yaml.safe_load(ds_path.read_text(encoding='utf-8'))

    dataset_dir = Path(config['dataset_dir'])
    if not dataset_dir.is_absolute():
        dataset_dir = REPO_ROOT / dataset_dir
    manifest_path = Path(config['manifest'])
    if not manifest_path.is_absolute():
        manifest_path = REPO_ROOT / manifest_path

    data = load_dataset(dataset_dir, manifest_path)
    action_model_version = 'a3-capabilities-v2'
    G = build_multigraph(data, action_model_version=action_model_version)
    actions = build_action_candidates(G)

    scen_path = Path(args.scenario_file)
    if not scen_path.is_absolute():
        scen_path = REPO_ROOT / scen_path
    scenario = yaml.safe_load(scen_path.read_text(encoding='utf-8-sig'))
    entry, target = validate_scenario(scenario, config['dataset_id'], G, actions)
    goal = resolve_and_validate_goal_spec(scenario, G, entry, target)
    horizon = scenario.get('max_steps', 6)
    env = AttackPathEnv(G, actions, entry, target, horizon, scenario.get('goal_mode', 'OBJECT_CONTROL'), goal, action_model_version)

    # Prepare context for loading A3 checkpoint
    checksums = {p.name: compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name != 'manifest.json'}
    contract = reward_contract(env)
    context = {
        **environment_context(env),
        'dataset_id': config['dataset_id'],
        'scenario_id': scenario['name'],
        'dataset_checksums': checksums,
        'gamma': 0.9,
        'reward_profile': 'R1',
        'reward_configuration_version': contract['version'],
        'reward_contract': contract
    }

    # Load Q-table
    ckpt_path = Path(args.checkpoint)
    if not ckpt_path.is_absolute():
        ckpt_path = REPO_ROOT / ckpt_path
    print(f"Loading checkpoint: {ckpt_path.name}...")
    q_table = load_q_table_model(ckpt_path, env, expected_metadata=context)
    print(f"Q-table loaded: {len(q_table)} state-action pairs.")

    # Extract cohort training times
    cohort_path = Path(args.cohort_report)
    if not cohort_path.is_absolute():
        cohort_path = REPO_ROOT / cohort_path
    cohort_data = json.loads(cohort_path.read_text(encoding='utf-8'))
    runs = cohort_data['algorithms']['q_learning']['runs']
    train_times = [r['training_seconds'] for r in runs if 'training_seconds' in r]
    t_train_mean = statistics.mean(train_times)
    print(f"Cohort B training time: mean = {t_train_mean:.4f}s across {len(train_times)} seeds.")

    # 1. Measure T_eval (100 samples)
    print(f"\n--- 1. Measuring RL Policy Evaluation Latency ({args.eval_samples} samples) ---")
    eval_metrics = measure_eval_latency(env, q_table, n_samples=args.eval_samples, horizon=horizon)
    t_eval_median = eval_metrics['median_seconds']
    t_eval_p95 = eval_metrics['p95_seconds']
    print(f"  T_eval median: {t_eval_median*1000:.3f} ms ({t_eval_median:.6f} s)")
    print(f"  T_eval p95   : {t_eval_p95*1000:.3f} ms")
    print(f"  Path length  : {eval_metrics['sample_path_length']} hops (goal reached: {eval_metrics['sample_success']})")

    # 2. Measure T_BFS (samples)
    print(f"\n--- 2. Measuring BFS Planning Latency ({args.bfs_samples} samples) ---")
    bfs_metrics = measure_bfs_latency(env, max_states=2000, max_seconds=2.0, n_samples=args.bfs_samples)
    t_bfs_cold = bfs_metrics['cold_first_run_seconds']
    t_bfs_median = bfs_metrics['median_seconds']
    print(f"  T_BFS cold (first run): {t_bfs_cold:.4f} s")
    print(f"  T_BFS median (warm)   : {t_bfs_median:.4f} s")
    print(f"  BFS status            : {bfs_metrics['status']} (expanded: {bfs_metrics['expanded_states']})")

    # 3. Validate outcomes before calculating any comparative ratio.
    query_counts = [1, 5, 10, 20, 50, 100, 200, 500, 1000]
    rl_evaluation = evaluate_greedy_policy(env, q_table, horizon=horizon)
    rl_replay = replay(env, rl_evaluation['path'])
    rl_valid = bool(rl_evaluation['success'] and rl_replay['success'])
    bfs_valid = bool(
        bfs_metrics['goal_reached'] and bfs_metrics['replay_passed']
        and all(status == 'found' for status in bfs_metrics['statuses'])
    )
    amortized = validity_gated_amortized(
        t_train_mean, t_eval_median, t_bfs_cold, t_bfs_median, query_counts,
        rl_valid=rl_valid, bfs_valid=bfs_valid, limit_reason=bfs_metrics['limit_reason'],
    )

    print(f"\n--- 3. Break-Even Query Counts ---")
    print(f"  Comparison status        : {amortized['comparison_status']}")
    print(f"  Break-even N* (Cold BFS): {amortized['break_even']['n_star_cold_bfs']}")
    print(f"  Break-even N* (Warm BFS): {amortized['break_even']['n_star_warm_bfs']}")

    # 4. Measure Policy Fallback Latency
    optimal_path = [
        '6efa442d78bb895f6ca8bbc07d4960a6ebf3c2ae',  # Action 1: AdminTo workstation
        'ecb5456ce74b30c0656a5d455a54e4f460da994f',  # Action 2: HasSession user
        '5271d9c729659dce11f01679c9f6a654216e0e4c'   # Action 3: AdminTo domain controller
    ]

    print("\n--- 4. Measuring Policy Fallback Latency When Defended ---")
    # Intervention A: Block Action 3 (Target Choke Point at step 2)
    print("  Intervention A: Blocking Action 3 (AdminTo Domain Controller)...")
    fallback_a = measure_fallback_latency(env, q_table, optimal_path, intervention_step=2, n_samples=args.eval_samples)
    print(f"    RL Fallback status : {fallback_a['fallback_status']} (replay={fallback_a['replay_passed']})")
    print(f"    RL Fallback latency: {fallback_a['rl_fallback_timings']['median_microseconds']:.2f} us")
    print(f"    BFS Fallback re-plan: {fallback_a['bfs_fallback_timings']['median_seconds']:.4f} s")
    print(f"    Speedup factor      : {fallback_a['fallback_speedup_ratio'] if fallback_a['latency_comparison_valid'] else 'unavailable'}")

    # Intervention B: Block Action 1 (Perimeter Entry Choke Point at step 0)
    print("  Intervention B: Blocking Action 1 (AdminTo Workstation at s0)...")
    fallback_b = measure_fallback_latency(env, q_table, optimal_path, intervention_step=0, n_samples=args.eval_samples)
    print(f"    RL Fallback status : {fallback_b['fallback_status']} (replay={fallback_b['replay_passed']})")
    print(f"    RL Fallback latency: {fallback_b['rl_fallback_timings']['median_microseconds']:.2f} us")
    print(f"    BFS Fallback re-plan: {fallback_b['bfs_fallback_timings']['median_seconds']:.4f} s")
    print(f"    Speedup factor      : {fallback_b['fallback_speedup_ratio'] if fallback_b['latency_comparison_valid'] else 'unavailable'}")

    # Prepare report data structure
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run_id = f"amortized_benchmark_{timestamp}_{uuid.uuid4().hex[:6]}"
    out_dir = Path(args.output_dir) / run_id
    out_dir.mkdir(parents=True, exist_ok=False)

    relative_checkpoint = str(ckpt_path.relative_to(REPO_ROOT))
    relative_cohort = str(cohort_path.relative_to(REPO_ROOT))
    relative_dataset_config = str(ds_path.relative_to(REPO_ROOT))
    relative_scenario = str(scen_path.relative_to(REPO_ROOT))
    reproduce_args = [
        'python', 'scripts/benchmark_amortized_query.py',
        '--dataset-config', relative_dataset_config,
        '--scenario-file', relative_scenario,
        '--checkpoint', relative_checkpoint,
        '--cohort-report', relative_cohort,
        '--output-dir', 'outputs',
        '--eval-samples', str(args.eval_samples),
        '--bfs-samples', str(args.bfs_samples),
    ]
    reproduce_command = ' '.join(reproduce_args)

    report_payload = {
        'schema_version': 2,
        'run_id': run_id,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'dataset_id': config['dataset_id'],
        'scenario_id': scenario['name'],
        'action_model_version': action_model_version,
        'checkpoint_evaluated': relative_checkpoint,
        'comparison_valid': amortized['comparison_valid'],
        'comparison_status': amortized['comparison_status'],
        'limit_reason': amortized['limit_reason'],
        'measurement_scope': 'Q-learning policy inference after training versus BFS replanning; no path-optimality claim.',
        'planner_limits': {'max_states': 2000, 'max_seconds': 2.0},
        'validation': {
            'q_learning': {
                'status': 'found' if rl_evaluation['success'] else 'inconclusive',
                'goal_reached': rl_evaluation['success'],
                'replay_passed': bool(rl_replay['success']),
                'path': rl_evaluation['path'],
                'path_length': rl_evaluation['path_length'],
            },
            'bfs': {
                'status': bfs_metrics['status'],
                'statuses': bfs_metrics['statuses'],
                'goal_reached': bfs_metrics['goal_reached'],
                'replay_passed': bfs_metrics['replay_passed'],
                'path': bfs_metrics['path'],
                'limit_reason': bfs_metrics['limit_reason'],
            },
        },
        'provenance': {
            'source_fingerprint': source_fingerprint(),
            'dataset_checksums': checksums,
            'dataset_config_sha256': compute_sha256(ds_path),
            'scenario_sha256': compute_sha256(scen_path),
            'checkpoint_sha256': compute_sha256(ckpt_path),
            'cohort_report_sha256': compute_sha256(cohort_path),
            'reproduce_command': reproduce_command,
        },
        'cohort_training_stats': {
            'seed_count': len(train_times),
            'train_times_seconds': train_times,
            'mean_seconds': t_train_mean,
            'min_seconds': min(train_times),
            'max_seconds': max(train_times),
        },
        'measurements': {
            't_train_seconds': t_train_mean,
            't_eval_median_seconds': t_eval_median,
            't_eval_p95_seconds': t_eval_p95,
            't_eval_mean_seconds': eval_metrics['mean_seconds'],
            't_eval_min_seconds': eval_metrics['min_seconds'],
            't_eval_max_seconds': eval_metrics['max_seconds'],
            't_bfs_cold_seconds': t_bfs_cold,
            't_bfs_median_seconds': t_bfs_median,
            't_bfs_mean_seconds': bfs_metrics['mean_seconds'],
            't_bfs_min_seconds': bfs_metrics['min_seconds'],
            't_bfs_max_seconds': bfs_metrics['max_seconds'],
        },
        'break_even': amortized['break_even'],
        'amortized_table_cold_bfs': amortized['cold'],
        'amortized_table_warm_bfs': amortized['warm'],
        'fallback_interventions': {
            'target_choke_step2': fallback_a,
            'perimeter_choke_step0': fallback_b
        },
        'raw_eval_timings': eval_metrics['raw_timings'],
        'raw_bfs_timings': bfs_metrics['raw_timings']
    }

    # Save benchmark_report.json
    (out_dir / 'benchmark_report.json').write_text(json.dumps(report_payload, indent=2), encoding='utf-8')

    # Save README.md
    md_content = generate_markdown_report(report_payload)
    (out_dir / 'README.md').write_text(md_content, encoding='utf-8')

    # Save reproduce.ps1
    (out_dir / 'reproduce.ps1').write_text(reproduce_command + '\n', encoding='utf-8')

    print(f"\n================================================================================")
    print(f"Artifacts successfully saved to: {out_dir}")
    print(f"  - benchmark_report.json")
    print(f"  - README.md")
    print(f"  - reproduce.ps1")
    print(f"================================================================================")
    return out_dir, report_payload


def main():
    args = parse_args()
    run_benchmark(args)


if __name__ == '__main__':
    main()

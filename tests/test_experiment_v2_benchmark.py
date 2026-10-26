import math
import sys
from pathlib import Path

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import benchmark as bm
from rladpath.experiment_v2 import choke as ck
from rladpath.experiment_v2 import tasks as tk
from test_experiment_v2 import make_env, params

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def quiet():
    return params(success=0.95, detect=0.1, effort=1.0, alert=1)


def diamond():
    """E -> A, then A -> B -> T or A -> C -> T (a real branching point at A)."""
    edges = [('E', 'A'), ('A', 'B'), ('A', 'C'), ('B', 'T'), ('C', 'T')]
    return make_env(edges, {e: quiet() for e in edges})


def test_paired_stats_are_exact_for_constant_differences_and_symmetric_for_equal_samples():
    a = [10.0, 12.0, 14.0, 16.0]
    stats = bm.paired_stats(a, [x - 2.0 for x in a], n_boot=500)
    assert stats['mean_diff'] == pytest.approx(2.0) and stats['paired_se'] == pytest.approx(0.0)
    assert stats['ci95'] == (2.0, 2.0) and stats['a_better_share'] == 1.0
    equal = bm.paired_stats(a, a, n_boot=100)
    assert equal['mean_diff'] == 0.0 and equal['z'] == 0.0
    with pytest.raises(ValueError):
        bm.paired_stats([1.0], [1.0, 2.0])


def test_exact_tests_over_four_tasks_cannot_reach_p_below_0_125():
    same_sign = [5.6, 5.7, 5.5, 0.01]
    assert bm.sign_flip_p(same_sign) == pytest.approx(2 / 16)
    wilcoxon = bm.wilcoxon_exact_p(same_sign)
    assert wilcoxon['p'] == pytest.approx(0.125) and wilcoxon['min_attainable_p'] == pytest.approx(0.125)
    mixed = bm.wilcoxon_exact_p([1.0, -2.0, 3.0, -4.0])
    assert mixed['p'] > 0.5
    assert bm.wilcoxon_exact_p([0.0, 0.0])['p'] == 1.0


def test_task_bootstrap_ci_brackets_the_mean():
    low, high = bm.task_bootstrap_ci([1.0, 2.0, 3.0, 4.0], n_boot=2000)
    assert low <= 2.5 <= high and high - low > 0


def test_block_probability_depends_on_k_and_threshold_and_ignores_the_final_action():
    env, ids = make_env([('E', 'A'), ('A', 'T')], {('E', 'A'): params(detect=0.5, alert=1),
                                                  ('A', 'T'): params(detect=0.5, alert=1)})
    path = [ids[('E', 'A')], ids[('A', 'T')]]
    spec = {a: env.get_action_params(a) for a in path}
    assert tk.block_probability(path, spec, 0.0, 1) == pytest.approx(0.5)      # block after first detection
    assert tk.block_probability(path, spec, 0.0, 2) == pytest.approx(0.0)      # needs two detections; last step cannot block
    assert tk.block_probability(path[:1], spec, 0.0, 1) == pytest.approx(0.0)  # a single action reaches the goal
    env2, ids2 = make_env([('E', 'A'), ('A', 'B'), ('B', 'T')], {e: params(detect=0.4, alert=1) for e in
                                                                [('E', 'A'), ('A', 'B'), ('B', 'T')]})
    path2 = [ids2[e] for e in [('E', 'A'), ('A', 'B'), ('B', 'T')]]
    spec2 = {a: env2.get_action_params(a) for a in path2}
    low_k = tk.block_probability(path2, spec2, 0.0, 2)
    high_k = tk.block_probability(path2, spec2, 1.5, 2)
    assert high_k > low_k > 0


def test_branching_point_requires_two_next_actions_from_a_shared_non_entry_state():
    env, _ = diamond()
    result = gt.enumerate_minimal_paths(env.base_env, {'max_states': 20000, 'max_seconds': 5, 'max_raw_paths': 20000})
    points = tk.branching_points(env.base_env, result['paths'])
    assert len(points) == 1 and len(points[0]['next_actions']) == 2
    fork_at_entry, _ = make_env([('E', 'B'), ('E', 'C'), ('B', 'T'), ('C', 'T')],
                                {e: quiet() for e in [('E', 'B'), ('E', 'C'), ('B', 'T'), ('C', 'T')]})
    paths = gt.enumerate_minimal_paths(fork_at_entry.base_env, {'max_states': 20000, 'max_seconds': 5,
                                                                'max_raw_paths': 20000})['paths']
    assert len(paths) == 2 and tk.branching_points(fork_at_entry.base_env, paths) == []  # entry state is excluded


def test_graph_baselines_agree_on_the_shared_first_hop_and_global_betweenness_does_not():
    env, ids = diamond()
    dg = ck.dependency_graph(env.G, env.actions_dict)
    entry_edge_key = next(iter(dg['E']['A']['keys']))
    assert ck.entry_target_betweenness(dg, 'E', 'T')[entry_edge_key] == 1.0
    assert set(ck.minimum_cut_keys(dg, 'E', 'T')) == {entry_edge_key}
    cut_internal = ck.minimum_cut_keys(dg, 'E', 'T', uncuttable_target='A')
    assert entry_edge_key not in cut_internal
    assert set(ck.global_edge_betweenness(dg)) >= {entry_edge_key}


def test_ranking_metrics_use_the_standard_denominators():
    ranking = [{'key': k} for k in ('a', 'b', 'c', 'd', 'e')]
    metrics = ck.score_ranking(ranking, {'c'})
    assert metrics['first_positive_rank'] == 3 and metrics['precision_at_1'] == 0.0
    assert metrics['precision_at_3'] == pytest.approx(1 / 3) and metrics['recall_at_3'] == 1.0
    assert metrics['hit_at_1'] == 0.0 and metrics['hit_at_5'] == 1.0
    assert ck.score_ranking(ranking, set())['scored'] is False
    assert ck.score_ranking([], {'c'})['first_positive_rank'] is None


def test_policy_evidence_counts_only_successful_episodes_and_minimizes_paths():
    from rladpath.experiment_v2 import policies as pol
    env, ids = diamond()
    path = [ids[('E', 'A')], ids[('A', 'B')], ids[('B', 'T')]]
    evidence = ck.rollout_evidence(env, pol.StaticPath(env, path, 'static'), list(range(200)))
    assert evidence and all(item['actions'] == path for item in evidence)
    assert sum(item['weight'] for item in evidence) <= 200
    ranking = ck.ranking_from_evidence(env.base_env, evidence)
    assert ranking and all(r['identity']['subtype'] == 'permission_dependency' for r in ranking)


def test_lock_detects_any_modification_after_locking_including_the_covered_tables(tmp_path):
    import run_v2
    names = ('table_a.yaml', 'table_b.yaml')
    for name in names:
        (tmp_path / name).write_text('rows: 1\n', encoding='utf-8')
    cfg = {'version': 'x', 'env': {'k_alert': 1.5}, 'status': 'locked', 'locked_files': run_v2.file_hashes(tmp_path, names)}
    cfg['config_sha256'] = run_v2.locked_hash(cfg)
    assert run_v2.verify_lock(cfg, tmp_path, names) == cfg['config_sha256']
    with pytest.raises(SystemExit):  # config content changed
        run_v2.verify_lock({**cfg, 'env': {'k_alert': 0.5}}, tmp_path, names)
    with pytest.raises(SystemExit):  # not locked
        run_v2.verify_lock({**cfg, 'status': 'draft'}, tmp_path, names)
    without = {k: v for k, v in cfg.items() if k != 'locked_files'}
    without['config_sha256'] = run_v2.locked_hash(without)
    with pytest.raises(SystemExit, match='does not cover'):  # old config-only lock is not accepted any more
        run_v2.verify_lock(without, tmp_path, names)
    (tmp_path / 'table_b.yaml').write_text('rows: 2\n', encoding='utf-8')  # a covered table edited after locking
    with pytest.raises(SystemExit, match='changed after locking'):
        run_v2.verify_lock(cfg, tmp_path, names)


def test_the_repository_config_is_locked_and_unmodified():
    import run_v2
    cfg = run_v2.read_config()
    assert cfg['status'] == 'locked' and run_v2.verify_lock(cfg) == cfg['config_sha256']
    assert cfg['env']['alert_threshold'] == 2 and cfg['env']['k_alert'] == 1.5
    assert len(cfg['selected_tasks']['tasks']) == 4 and cfg['evaluation']['episodes'] == 50000
    assert cfg['calibrated'] is False
    assert set(cfg['locked_files']) == {'configs/v2_action_risk.yaml', 'configs/v2_action_risk_a3.yaml'}
    assert cfg['lock_history'][0]['previous_config_sha256'] == 'cb29e58a9c1ae5060309ee254a67a49835dad428cfe9d808b41d3356b177ac94'
    assert cfg['lock_history'][0]['previous_scheme'] == 'config_only'


def test_the_action_table_is_complete_for_every_action_type_in_the_prepared_graphs():
    from rladpath.experiment_v2.action_table import load_table
    table = load_table(ROOT / 'configs/v2_action_risk.yaml')
    keys = set(table['rows'])
    for needed in (('SESSION_CREDENTIAL_ACCESS', 'HasSession'), ('CONTROL_OBJECT', 'GenericAll'),
                   ('CONTROL_OBJECT', 'WriteOwner'), ('CONTROL_OBJECT', 'Owns'), ('ADMIN_ACCESS', 'AdminTo')):
        assert needed in keys
    assert all(row['calibrated'] is False if 'calibrated' in row else True for row in table['rows'].values())
    assert all(row.get('mitre_technique') and row.get('windows_event_id') for row in table['rows'].values())

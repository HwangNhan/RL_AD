"""GD9.1: one candidate analysed to the end, subtask by subtask, with completion kept apart. Path true does not mean analysed."""
import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import candidate_analysis as ca
from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2.choke_reporting import summarize_candidates
from test_resumable_choke import chain_graph
from test_resumable_gate import CFG, P_MAX, TABLE, expected_audit, strip
from test_resumable_routes import TASK, merge_graph
from test_resumable_search import Crash, env_for, layered

CONTEXT = {'cfg': CFG, 'table': TABLE, 'p_max': P_MAX, 'dataset_id': 'fx'}
LIMITS = {'max_states': 10 ** 6, 'max_seconds': 60.0}


def pair_of(entry, target, horizon=8):
    return {'entry': entry, 'target': target, 'horizon': horizon, 'goal_mode': 'OBJECT_CONTROL'}


def analysis(tmp_path, graph, actions, pair, name='a', gate=False, **kw):
    return ca.CandidateAnalysis(graph, actions, pair, tmp_path / name, task=TASK, priority_band='wave1_path_and_branching',
                                gate_context=CONTEXT if gate else None, **kw)


def trace(engine, states=3, limit=100_000):
    seen = []
    for _ in range(limit):
        out = engine.run_slice(states, 60)
        seen.append(out)
        if out['terminal'] or out['status'] in ('resource_error', 'cancelled_by_user'):
            return seen
    raise AssertionError('did not finish')


def test_a_candidate_with_a_proven_path_is_not_complete_until_routes_and_choke_points_are_done(tmp_path):
    graph, actions, entry, target = merge_graph()
    seen = trace(analysis(tmp_path, graph, actions, pair_of(entry, target)), states=1)
    stages = [out['subtask'] for out in seen]
    assert stages.index('reachability') < stages.index('routes') < stages.index('choke_points')
    proven = [o for o in seen if o['reachability_complete'] and not o['candidate_analysis_complete']]
    assert proven, 'there must be slices where the path is proven but the analysis is not finished'
    for o in proven:
        assert o['reachable'] is True and o['claims']['path_proven'] is True and o['status'] == 'paused_for_next_slice'
        if not o['routes_complete']:
            assert o['route_count'] is None
        if not o['choke_complete']:
            assert o['choke_point_count'] is None and o['hard_choke_point_count'] is None
    last = seen[-1]
    assert last['candidate_analysis_complete'] is True and last['status'] == 'complete_reachable' and last['choke_complete'] is True


def test_the_finished_values_equal_the_locked_engines_on_the_same_pair(tmp_path):
    graph, actions, entry, target = merge_graph()
    env = env_for(graph, actions, entry, target)
    expected = gt.label_task(env, **LIMITS)
    done = trace(analysis(tmp_path, graph, actions, pair_of(entry, target)), states=4)[-1]
    assert done['route_count'] == expected['successful_path_count']
    counts = summarize_candidates(expected['candidates'], entry)
    assert done['choke_point_count'] == counts['candidate_count'] and done['hard_choke_point_count'] == counts['hard_choke_point_count']
    assert done['choke_label']['candidates'] == expected['candidates']


def test_an_unreachable_pair_is_analysis_complete_after_reachability_alone(tmp_path):
    graph, actions, entry, target = layered(3, 2, connect_target=False)
    pair = pair_of(entry, target, graph.graph['short_horizon'])
    seen = trace(analysis(tmp_path, graph, actions, pair), states=5)
    last = seen[-1]
    assert last['status'] == 'complete_unreachable' and last['reachable'] is False and last['candidate_analysis_complete'] is True
    assert last['route_count'] == 0 and last['choke_complete'] is None and last['choke_point_count'] is None and last['adaptive_gate_complete'] is None
    assert {o['subtask'] for o in seen} == {'reachability'}


def test_with_the_gate_requested_a_path_true_candidate_is_not_complete_until_the_gate_has_concluded(tmp_path):
    f = fx.alert_switch()
    expected = expected_audit(f)
    seen = trace(analysis(tmp_path, f['graph'], f['actions'], pair_of(f['entry'], f['target'], f['horizon']), gate=True), states=3)
    gate_slices = [o for o in seen if o['subtask'] == 'adaptive_gate']
    assert gate_slices and all(o['adaptive_gate_pass'] is None and o['adaptive_gate_complete'] is False for o in gate_slices[:-1] if not o['terminal'])
    midway = [o for o in seen if o['reachability_complete'] and o['routes_complete'] and not o['adaptive_gate_complete']]
    assert midway and all(o['candidate_analysis_complete'] is False and o['reachable'] is True for o in midway)
    last = seen[-1]
    assert last['candidate_analysis_complete'] is True and last['adaptive_gate_complete'] is True
    assert last['adaptive_gate_pass'] is bool(expected['eligible_primary'] or expected['eligible_secondary'])
    assert {**strip(last['adaptive_gate_audit']), 'task_id': None} == {**expected, 'task_id': None}      # the task label is the caller's, not the gate's


def test_the_stage_order_runs_independent_choke_work_before_the_potentially_long_gate(tmp_path):
    f = fx.alert_switch()
    seen = trace(analysis(tmp_path, f['graph'], f['actions'], pair_of(f['entry'], f['target'], f['horizon']), gate=True), states=3)
    order = []
    for o in seen:
        if not order or order[-1] != o['subtask']:
            order.append(o['subtask'])
    assert order == ['reachability', 'routes', 'choke_points', 'adaptive_gate']
    assert set(order) <= set(ca.STAGES)


def test_a_restart_continues_the_current_subtask_and_finished_subtasks_are_not_repeated(tmp_path):
    graph, actions, entry, target = chain_graph()
    pair = pair_of(entry, target, 6)
    first = analysis(tmp_path, graph, actions, pair)
    for _ in range(4):
        first.run_slice(1, 60)
    states_before = first._cumulative()
    expanded = []
    second = analysis(tmp_path, graph, actions, pair, on_expand=expanded.append)
    assert second.resumed and second._cumulative() == states_before
    done = trace(second, states=3)[-1]
    whole_expanded = []
    reference = trace(analysis(tmp_path, graph, actions, pair, name='whole', on_expand=whole_expanded.append), states=10 ** 6)[-1]
    assert done['route_count'] == reference['route_count'] and done['choke_point_count'] == reference['choke_point_count']
    assert done['cumulative_states'] == reference['cumulative_states'], 'resuming did extra search work'


def test_a_crash_between_two_slices_resumes_without_losing_a_committed_subtask(tmp_path):
    graph, actions, entry, target = chain_graph()
    pair = pair_of(entry, target, 6)
    dying = analysis(tmp_path, graph, actions, pair, hooks={'after_head_replace': lambda: (_ for _ in ()).throw(Crash())})
    with pytest.raises(Crash):
        for _ in range(200):
            dying.run_slice(2, 60)
    survivor = analysis(tmp_path, graph, actions, pair)
    assert survivor.reach.head['committed_slices']
    done = trace(survivor, states=10 ** 6)[-1]
    assert done['candidate_analysis_complete'] is True and done['route_count'] >= 1


def test_a_resource_error_in_any_subtask_leaves_every_claim_unknown(tmp_path):
    graph, actions, entry, target = merge_graph()
    engine = analysis(tmp_path, graph, actions, pair_of(entry, target), resources={'free_bytes': lambda: 1})
    out = engine.run_slice(5, 60)
    assert out['status'] == 'resource_error' and out['code'] == 'insufficient_disk' and out['resumable'] is True
    assert out['reachable'] is None and out['route_count'] is None and out['choke_point_count'] is None and out['adaptive_gate_pass'] is None
    assert out['candidate_analysis_complete'] is False and out['claims'] == {'path_proven': None, 'adaptive_gate_pass': None, 'choke_points': None}


def test_the_module_never_reads_a_learned_quantity():
    from pathlib import Path
    source = Path(ca.__file__).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', 'pickle', 'eval(', 'exec('):
        assert word not in source, word

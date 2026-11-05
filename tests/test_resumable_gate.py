"""GD9.1: the adaptive gate that continues across slices. The audit of record (`v22.audit_task22` -> `adaptive_gate`) is locked and one-shot; the resumable
gate must reach the same verdict, with the same audit fields, on every V2.2 fixture, and must say `None` until it has."""
import pytest

from rladpath.experiment_v2 import adaptive_gate, v22
from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2 import resumable_gate as rg
from rladpath.experiment_v2 import resumable_search as rs
from test_resumable_search import Crash

CFG = v22.read_config()
TABLE, P_MAX = v22.load_table22(v22.ROOT / CFG['data']['action_table'])
TIMING_KEYS = ('enumeration_reused', 'dp_budget_seconds')


def task_of(f):
    return {'entry': f['entry'], 'target': f['target'], 'horizon': f['horizon'], 'goal_mode': 'OBJECT_CONTROL', 'task_id': 'gd91'}


def gate_of(tmp_path, f, name='g', **kw):
    return rg.ResumableGate(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f), 'fx', tmp_path / name, parser_version='p1', **kw)


def expected_audit(f):
    row = v22.audit_task22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f), 'fx')
    return {k: v for k, v in row.items() if k not in TIMING_KEYS}


def strip(row):
    return {k: v for k, v in row.items() if k not in TIMING_KEYS}


def finish(engine, states=5, seconds=60, limit=100_000):
    for _ in range(limit):
        out = engine.run_slice(states, seconds)
        if out.get('status') == 'complete' or out.get('terminal'):
            return out
        assert out['status'] == 'paused_for_next_slice', out
    raise AssertionError('did not finish')


@pytest.mark.parametrize('name', sorted(fx.FIXTURES))
@pytest.mark.parametrize('size', [1, 7, 10 ** 6])
def test_the_dp_table_is_identical_to_the_recursive_original_whatever_the_slice_size(tmp_path, name, size):
    f = fx.FIXTURES[name]()
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f))
    expected = adaptive_gate.solve_with_action_values(env)
    engine = rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1})
    finish(engine, states=size)
    assert engine.table == expected and engine.head['cumulative_states'] == len(expected)


def test_a_restart_continues_the_dp_and_never_recomputes_a_stored_state(tmp_path):
    f = fx.alert_switch()
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f))
    expected = adaptive_gate.solve_with_action_values(env)
    first = rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1})
    out = first.run_slice(3, 60)
    assert out['status'] == 'paused_for_next_slice' and out['states_in_slice'] == 3
    second = rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1})
    assert second.resumed and len(second.table) == 3 and second.head['cumulative_states'] == 3
    finish(second, states=4)
    assert second.table == expected and second.head['cumulative_states'] == len(expected)       # 3 + the rest: nothing solved twice


def test_a_dp_slice_honours_its_deadline_even_before_the_first_state_is_solved(tmp_path):
    class Clock:
        def __init__(self):
            self.now = 0.0

        def __call__(self):
            self.now += 0.6
            return self.now

    f = fx.alert_switch()
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f))
    engine = rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1}, clock=Clock())
    out = engine.run_slice(10 ** 6, 1.0)
    assert out['status'] == 'paused_for_next_slice' and out['states_in_slice'] == 0
    assert out['slice_stop'] == 'max_seconds' and engine.head['slice'] == 1
    assert rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1}).resumed is True


def test_a_dp_crash_before_the_head_replace_keeps_the_old_checkpoint_and_reruns_only_that_slice(tmp_path):
    f = fx.alert_switch()
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f))
    expected = adaptive_gate.solve_with_action_values(env)
    rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1}).run_slice(3, 60)
    dying = rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1}, hooks={'before_head_replace': lambda: (_ for _ in ()).throw(Crash())})
    with pytest.raises(Crash):
        dying.run_slice(3, 60)
    survivor = rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1})
    assert survivor.head['slice'] == 1 and len(survivor.table) == 3
    finish(survivor, states=4)
    assert survivor.table == expected


def test_a_dp_checkpoint_of_other_inputs_or_a_damaged_one_is_refused(tmp_path):
    f = fx.alert_switch()
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f))
    rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1}).run_slice(2, 60)
    with pytest.raises(rs.SearchError) as other:
        rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 2})
    assert other.value.code == 'fingerprint_mismatch'
    head = tmp_path / 'dp' / 'head.json'
    head.write_bytes(head.read_bytes()[:50])
    with pytest.raises(rs.SearchError) as damaged:
        rg.ResumableDP(env, tmp_path / 'dp', identity={'k': 1})
    assert damaged.value.code == 'checkpoint_corrupt'


@pytest.mark.parametrize('name', sorted(fx.FIXTURES))
def test_the_gate_verdict_and_audit_equal_the_locked_audit_on_every_fixture(tmp_path, name):
    f = fx.FIXTURES[name]()
    expected = expected_audit(f)
    done = finish(gate_of(tmp_path, f), states=6)
    assert done['gate_complete'] is True and strip(done['audit']) == expected
    assert done['pass'] is bool(expected['eligible_primary'] or expected['eligible_secondary'])


def single_route_task():
    """A single-route chain: the locked gate rejects it (no second route group), so the False verdict is exercised too."""
    from test_resumable_choke import chain_graph
    graph, actions, entry, target = chain_graph()
    return {'graph': graph, 'actions': actions, 'entry': entry, 'target': target, 'horizon': 6}


def test_the_rejecting_verdict_equals_the_locked_audit_and_both_outcomes_occur(tmp_path):
    f = single_route_task()
    expected = expected_audit(f)
    assert expected['eligible_primary'] is False and expected['eligible_secondary'] is False and expected['rejection_reason']
    done = finish(gate_of(tmp_path, f, name='chain'), states=5)
    assert done['pass'] is False and strip(done['audit']) == expected and done['reasons'] == [expected['rejection_reason']]
    assert finish(gate_of(tmp_path, fx.alert_switch(), name='switch'), states=50)['pass'] is True


def test_the_gate_is_null_until_everything_is_complete_and_a_limit_is_never_a_verdict(tmp_path):
    f = fx.alert_switch()
    gate = gate_of(tmp_path, f)
    seen = []
    while True:
        out = gate.run_slice(2, 60)
        seen.append((out['stage'], out['pass'], out['gate_complete']))
        if out['gate_complete']:
            break
    assert seen[-1][1] in (True, False) and all(p is None and not c for _, p, c in seen[:-1])
    assert {stage for stage, _, _ in seen} >= {'routes', 'dp', 'done'} and len(seen) > 3


def test_a_resource_error_leaves_the_gate_unknown(tmp_path):
    f = fx.alert_switch()
    out = gate_of(tmp_path, f, resources={'free_bytes': lambda: 1}).run_slice(5, 60)
    assert out['status'] == 'resource_error' and out['pass'] is None and out['gate_complete'] is False and out['code'] == 'insufficient_disk'


def test_a_restarted_gate_resumes_the_stage_it_was_in_and_does_not_redo_a_finished_stage(tmp_path):
    f = fx.alert_switch()
    expected = expected_audit(f)
    first = gate_of(tmp_path, f)
    for _ in range(3):
        first.run_slice(2, 60)
    routes_done = first.routes_engine.head['terminal']
    restarted = gate_of(tmp_path, f)
    assert restarted.stage() in ('routes', 'dp')
    expanded_routes = restarted.routes_engine.head['cumulative_states']
    done = finish(restarted, states=3)
    assert strip(done['audit']) == expected
    assert (not routes_done) or restarted.routes_engine.head['cumulative_states'] == expanded_routes
    again = gate_of(tmp_path, f)
    assert again.stage() == 'done' and again.run_slice(1, 1)['pass'] == done['pass']          # a finished gate is answered from its sealed verdict


def test_a_candidate_with_complete_routes_hands_them_over_instead_of_enumerating_again(tmp_path):
    from rladpath.evaluation import choke_point_ground_truth as gt
    from rladpath.env.attack_path_env import AttackPathEnv
    f = fx.alert_switch()
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task_of(f))
    plain = AttackPathEnv(f['graph'], env.actions_dict, f['entry'], f['target'], f['horizon'], 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    found = gt.enumerate_minimal_paths(plain, {'max_states': 20000, 'max_seconds': 8.0})
    routes = {'status': 'complete_reachable', 'routes_complete': True, 'routes': found['paths'],
              'identity': {'graph_fingerprint': gt.graph_fingerprint(plain.G), 'catalog_fingerprint': gt.catalog_fingerprint(plain.actions_dict),
                           'entry': f['entry'], 'target': f['target'], 'horizon': int(f['horizon']), 'goal_mode': 'OBJECT_CONTROL'}}
    gate = gate_of(tmp_path, f, routes=routes)
    assert gate.routes_engine is None and gate.stage() == 'dp'
    assert strip(finish(gate, states=50)['audit']) == expected_audit(f)


def test_the_locked_dp_function_is_restored_after_the_audit_and_the_gate_uses_no_rng(tmp_path):
    from pathlib import Path
    original = adaptive_gate.solve_with_action_values
    finish(gate_of(tmp_path, fx.alert_switch()), states=50)
    assert adaptive_gate.solve_with_action_values is original
    source = Path(rg.__file__).read_text(encoding='utf-8').lower()
    for word in ('import random', 'numpy', 'q_table', 'qtable', 'q_learning', 'trainer', 'pickle', 'eval(', 'exec('):
        assert word not in source, word

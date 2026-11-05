"""GD9: continuous exact search. A limit is the size of ONE slice; the frontier and the visited set are checkpointed after every slice and the
next slice continues from them -- it never searches again from the initial state.

Audit finding (GD8): `choke_point_ground_truth._raw_paths` is a recursive DFS that starts from the initial state on every call and keeps no
frontier or visited set on disk, so a deeper retry round re-expanded everything the previous round had already seen. The first test pins that.
"""
import json
import shutil
from pathlib import Path

import pytest

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import auto_task_selection as sel
from rladpath.experiment_v2 import resumable_search as rs
from rladpath.experiment_v2.fixtures_v22 import build_graph

ACTION_MODEL = 'a3-capabilities-v2'


def env_for(graph, actions, entry, target, horizon=8, goal='OBJECT_CONTROL'):
    return AttackPathEnv(graph, actions, entry, target, horizon, goal, action_model_version=ACTION_MODEL)


def layered(layers=3, width=3, connect_target=True):
    """Layer i controls every node of layer i+1: many orders reach the same sets, so the search space is wide but finite."""
    # `connect_target=False` builds a graph where the target IS relevant (so the dependency slice keeps every layer) but the route is longer
    # than the horizon: a wide search that can only end by exhausting its frontier. engine() picks that shorter horizon up automatically.
    short = not connect_target
    if short:
        layers += 2
        connect_target = True
    nodes, edges = {'T': 'User'}, []
    for i in range(layers):
        for j in range(width):
            nodes[f'L{i}_{j}'] = 'User'
    for i in range(layers - 1):
        edges += [(f'L{i}_{a}', f'L{i + 1}_{b}', 'ACLCapability', 'GenericAll') for a in range(width) for b in range(width)]
    if connect_target:
        edges += [(f'L{layers - 1}_{a}', 'T', 'ACLCapability', 'GenericAll') for a in range(width)]
    graph, actions = build_graph(nodes, edges)
    if short:
        graph.graph['short_horizon'] = layers - 1
    return graph, actions, 'L0_0', 'T'


def engine(tmp_path, graph, actions, entry, target, name='s', **kw):
    horizon = kw.pop('horizon', graph.graph.get('short_horizon', 8))
    return rs.ResumableSearch(env_for(graph, actions, entry, target, horizon), tmp_path / name,
                              task={'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}, **kw)


class Crash(BaseException):
    """The process dying: nothing after it runs."""


class Ticker:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.001
        return self.t


# ------------------------------------------------------------------------------------- audit of GD8


def test_audit_gd8_a_deeper_round_re_expands_what_the_previous_round_already_saw(monkeypatch):
    """Characterisation of the GD8 one-shot exact search (kept as evidence, it asserts the restart): round two repeats the expansions of round
    one. The desired behaviour is pinned by `test_continuous_survey_*` in test_auto_exhaustive_continuous.py, which was red before wiring."""
    graph, actions, entry, target = layered(4, 3)
    seen = []
    original = AttackPathEnv.get_available_actions

    def spy(self, state=None):
        seen.append((gt._core(state), id(self) and None))
        return original(self, state)
    monkeypatch.setattr(AttackPathEnv, 'get_available_actions', spy)
    candidate = {'entry': entry, 'target': target, 'goal_mode': 'OBJECT_CONTROL', 'horizon': 8}
    sel.survey(graph, actions, candidate, budgets={'max_states_per_pair': 30, 'max_seconds_per_pair': 5.0}, limits={'max_states': 30, 'max_seconds': 5.0})
    first = {core for core, _ in seen}
    seen.clear()
    sel.survey(graph, actions, candidate, budgets={'max_states_per_pair': 60, 'max_seconds_per_pair': 5.0}, limits={'max_states': 60, 'max_seconds': 5.0})
    again = {core for core, _ in seen}
    assert first & again, 'GD8 audit finding: the second round re-expands states the first round had already closed (restart from the initial state)'
    assert gt._core(env_for(graph, actions, entry, target).initial_state()) in first & again


# ------------------------------------------------------------------------------------- slices continue, never restart


def test_slice_two_continues_from_the_frontier_of_slice_one_and_never_re_expands_a_closed_state(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    expanded = []
    search = engine(tmp_path, graph, actions, entry, target, on_expand=expanded.append)
    first = search.run_slice(max_states=5, max_seconds=60)
    assert first['status'] == 'paused_for_next_slice' and first['slice'] == 1 and first['states_in_slice'] == 5
    closed_first = list(expanded)
    second = search.run_slice(max_states=5, max_seconds=60)
    assert second['slice'] == 2 and second['cumulative_states'] == 10
    assert len(set(expanded)) == len(expanded), 'a state was expanded twice'
    assert not (set(closed_first) & set(expanded[len(closed_first):]))


def test_a_new_process_continues_exactly_where_the_committed_slice_stopped(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    one = engine(tmp_path, graph, actions, entry, target)
    one.run_slice(max_states=6, max_seconds=60)
    expanded = []
    two = engine(tmp_path, graph, actions, entry, target, on_expand=expanded.append)
    assert two.resumed is True and two.head['slice'] == 1 and two.head['cumulative_states'] == 6
    result = two.run(max_states=6, max_seconds=60)
    assert result['status'] == 'complete_unreachable'
    uninterrupted = engine(tmp_path, graph, actions, entry, target, name='whole')
    whole = uninterrupted.run(max_states=10 ** 6, max_seconds=60)
    assert result['cumulative_states'] == whole['cumulative_states'], 'resume expanded a different number of states than one uninterrupted run'


def test_reachable_is_found_in_a_later_slice_and_the_route_replays(tmp_path):
    graph, actions, entry, target = layered(3, 3)
    search = engine(tmp_path, graph, actions, entry, target)
    seen = []
    while True:
        outcome = search.run_slice(max_states=4, max_seconds=60)
        seen.append(outcome['status'])
        if outcome['status'] != 'paused_for_next_slice':
            break
    assert seen[-1] == 'complete_reachable' and len(seen) > 1
    route = outcome['route']
    assert route['replay_valid'] is True and route['minimality_proven'] is False and route['actions']
    env = env_for(graph, actions, entry, target)
    assert gt._succeeds(env, route['actions']), 'the route found in a later slice does not replay on the full environment'


def test_unreachable_only_when_the_frontier_is_exhausted(tmp_path):
    graph, actions, entry, target = layered(3, 2, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target)
    statuses = []
    while True:
        outcome = search.run_slice(max_states=3, max_seconds=60)
        statuses.append(outcome['status'])
        if outcome['status'] != 'paused_for_next_slice':
            break
    assert statuses[-1] == 'complete_unreachable' and set(statuses[:-1]) == {'paused_for_next_slice'}
    assert outcome['frontier_size'] == 0 and outcome['route'] is None


def test_the_slice_state_limit_and_time_limit_are_not_terminal(tmp_path):
    graph, actions, entry, target = layered(3, 3)
    by_states = engine(tmp_path, graph, actions, entry, target, name='a').run_slice(max_states=2, max_seconds=60)
    assert by_states['status'] == 'paused_for_next_slice' and by_states['slice_stop'] == 'max_states' and by_states['terminal'] is False
    clock = Ticker()
    by_time = engine(tmp_path, graph, actions, entry, target, name='b', clock=clock).run_slice(max_states=10 ** 6, max_seconds=0.0025)
    assert by_time['status'] == 'paused_for_next_slice' and by_time['slice_stop'] == 'max_seconds' and by_time['terminal'] is False
    assert by_time['claims'] == {'reachable': None, 'search_complete': False}                      # nothing is claimed yet


def test_a_search_far_beyond_the_old_300k_limit_style_ceiling_keeps_going_slice_after_slice(tmp_path):
    graph, actions, entry, target = layered(4, 3, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target)
    slices = 0
    while search.run_slice(max_states=3, max_seconds=60)['status'] == 'paused_for_next_slice':
        slices += 1
        assert slices < 10_000
    assert slices > 10 and search.head['status'] in ('complete_reachable', 'complete_unreachable')


# ------------------------------------------------------------------------------------- durability


def test_a_committed_slice_is_not_run_again_after_a_crash(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target)
    search.run_slice(max_states=5, max_seconds=60)
    expanded = []
    again = engine(tmp_path, graph, actions, entry, target, on_expand=expanded.append)
    again.run_slice(max_states=5, max_seconds=60)
    assert again.head['slice'] == 2 and again.head['committed_slices'] == [1, 2]
    assert len(expanded) == 5


def test_a_crash_before_the_head_is_replaced_keeps_the_old_checkpoint_and_reruns_only_that_slice(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    first = engine(tmp_path, graph, actions, entry, target)
    first.run_slice(max_states=5, max_seconds=60)
    before = (tmp_path / 's' / 'head.json').read_bytes()
    dying = engine(tmp_path, graph, actions, entry, target, hooks={'before_head_replace': lambda: (_ for _ in ()).throw(Crash())})
    with pytest.raises(Crash):
        dying.run_slice(max_states=5, max_seconds=60)
    assert (tmp_path / 's' / 'head.json').read_bytes() == before                                      # the old checkpoint survived
    assert not list((tmp_path / 's').glob('*.tmp'))
    expanded = []
    survivor = engine(tmp_path, graph, actions, entry, target, on_expand=expanded.append)
    assert survivor.head['slice'] == 1
    survivor.run_slice(max_states=5, max_seconds=60)
    assert survivor.head['slice'] == 2 and len(expanded) == 5                                          # only the uncommitted slice ran again


def test_a_crash_after_the_head_is_replaced_keeps_the_new_checkpoint(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    dying = engine(tmp_path, graph, actions, entry, target, hooks={'after_head_replace': lambda: (_ for _ in ()).throw(Crash())})
    with pytest.raises(Crash):
        dying.run_slice(max_states=5, max_seconds=60)
    expanded = []
    survivor = engine(tmp_path, graph, actions, entry, target, on_expand=expanded.append)
    assert survivor.head['slice'] == 1 and survivor.head['cumulative_states'] == 5
    survivor.run_slice(max_states=5, max_seconds=60)
    assert survivor.head['slice'] == 2 and len(expanded) == 5


def corrupt(path, how):
    data = path.read_bytes()
    if how == 'truncate':
        path.write_bytes(data[:len(data) // 2])
    elif how == 'checksum':
        body = json.loads(data)
        key = 'cumulative_states' if 'cumulative_states' in body['body'] else 'expanded'
        body['body'][key] = body['body'][key] + 1
        path.write_text(json.dumps(body), encoding='utf-8')


@pytest.mark.parametrize('which', ['head.json', 'segment'])
@pytest.mark.parametrize('how', ['truncate', 'checksum'])
def test_a_truncated_or_edited_checkpoint_is_refused(tmp_path, which, how):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    engine(tmp_path, graph, actions, entry, target).run_slice(max_states=5, max_seconds=60)
    directory = tmp_path / 's'
    target_file = directory / 'head.json' if which == 'head.json' else sorted(directory.glob('slice_*.json'))[0]
    corrupt(target_file, how)
    with pytest.raises(rs.SearchError) as raised:
        engine(tmp_path, graph, actions, entry, target)
    assert raised.value.code == 'checkpoint_corrupt'


def test_a_different_graph_catalog_task_or_engine_is_refused_not_resumed(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    engine(tmp_path, graph, actions, entry, target).run_slice(max_states=5, max_seconds=60)
    other_graph, other_actions, _, _ = layered(3, 2, connect_target=False)
    for args in ((other_graph, other_actions, entry, target),):
        with pytest.raises(rs.SearchError) as raised:
            engine(tmp_path, *args)
        assert raised.value.code == 'fingerprint_mismatch' and 'graph_fingerprint' in raised.value.fields
    with pytest.raises(rs.SearchError) as raised:                                                       # same graph, other horizon
        engine(tmp_path, graph, actions, entry, target, horizon=5)
    assert raised.value.code == 'fingerprint_mismatch' and 'horizon' in raised.value.fields
    with pytest.raises(rs.SearchError) as raised:                                                       # other target
        engine(tmp_path, graph, actions, entry, 'L2_0')
    assert 'target' in raised.value.fields
    changed = {name: dict(a) for name, a in actions.items()}
    first = next(iter(changed))
    changed[first]['target'] = 'L1_1' if changed[first]['target'] != 'L1_1' else 'L1_2'
    with pytest.raises(rs.SearchError) as raised:
        engine(tmp_path, graph, changed, entry, target)
    assert 'catalog_fingerprint' in raised.value.fields
    with pytest.raises(rs.SearchError) as raised:                                                       # other action-model / parser
        rs.ResumableSearch(env_for(graph, actions, entry, target), tmp_path / 's',
                           task={'dataset_id': 'DS', 'parser_version': 'p2', 'action_model_version': ACTION_MODEL})
    assert 'parser_version' in raised.value.fields


def test_an_incompatible_engine_version_asks_for_an_upgrade_and_never_resumes_silently(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    engine(tmp_path, graph, actions, entry, target).run_slice(max_states=5, max_seconds=60)
    head = tmp_path / 's' / 'head.json'
    stored = json.loads(head.read_text(encoding='utf-8'))
    stored['body']['engine_version'] = 'resumable-layered-v0'
    stored['sha256'] = rs.body_digest(stored['body'])
    head.write_text(json.dumps(stored), encoding='utf-8')
    with pytest.raises(rs.SearchError) as raised:
        engine(tmp_path, graph, actions, entry, target)
    assert raised.value.code == 'checkpoint_upgrade_required'


def test_the_serialisation_is_deterministic_and_independent_of_memory_addresses(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    for name in ('x', 'y'):
        engine(tmp_path, graph, actions, entry, target, name=name, clock=Ticker()).run(max_states=4, max_seconds=60, max_slices=3)
    for file in sorted((tmp_path / 'x').glob('*.json')):
        assert file.read_bytes() == (tmp_path / 'y' / file.name).read_bytes(), file.name
    text = (tmp_path / 'x' / 'head.json').read_text(encoding='utf-8')
    assert '0x' not in text and 'object at' not in text and 'pickle' not in text


def test_the_checkpoint_carries_everything_the_contract_lists(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target, priority_band='wave1_path_and_branching')
    search.run_slice(max_states=5, max_seconds=60)
    head = json.loads((tmp_path / 's' / 'head.json').read_text(encoding='utf-8'))['body']
    for key in ('schema', 'engine_version', 'selector_version', 'universe_version', 'graph_fingerprint', 'catalog_fingerprint', 'parser_version',
                'action_model_version', 'task_fingerprint', 'entry', 'target', 'goal_mode', 'horizon', 'method', 'direction', 'priority_band', 'slice',
                'frontier_size', 'visited_count', 'cumulative_states', 'cumulative_transitions', 'cumulative_elapsed_seconds', 'committed_slices',
                'witness', 'terminal', 'status', 'pause_reason', 'termination', 'segments'):
        assert key in head, key
    segment = json.loads(sorted((tmp_path / 's').glob('slice_*.json'))[0].read_text(encoding='utf-8'))
    assert {'frontier', 'new_visited', 'depth_of_frontier'} <= set(segment['body'])
    assert segment['sha256'] and head['priority_band'] == 'wave1_path_and_branching'


# ------------------------------------------------------------------------------------- cancel, resource, termination


def test_cancel_keeps_a_valid_checkpoint_and_the_search_resumes(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    flag = {'on': False}
    search = engine(tmp_path, graph, actions, entry, target, cancel_check=lambda: flag['on'], check_every=1)
    search.run_slice(max_states=3, max_seconds=60)
    flag['on'] = True
    cancelled = search.run_slice(max_states=50, max_seconds=60)
    assert cancelled['status'] == 'cancelled_by_user' and cancelled['terminal'] is False and cancelled['resumable'] is True
    flag['on'] = False
    reopened = engine(tmp_path, graph, actions, entry, target)
    assert reopened.run(max_states=10 ** 6, max_seconds=60)['status'] == 'complete_unreachable'


def test_a_result_found_in_the_same_slice_as_a_cancel_request_wins(tmp_path):
    graph, actions, entry, target = layered(2, 2)
    flag = {'on': False}
    search = engine(tmp_path, graph, actions, entry, target, on_expand=lambda core: flag.__setitem__('on', True), cancel_check=lambda: flag['on'],
                    check_every=10_000)
    outcome = search.run_slice(max_states=10 ** 6, max_seconds=60)
    assert flag['on'] is True and outcome['status'] == 'complete_reachable'
    assert search.run_slice(max_states=1, max_seconds=60)['status'] == 'complete_reachable'            # terminal stays terminal, never cancelled


def test_insufficient_disk_is_a_resource_error_with_the_last_valid_checkpoint_and_no_scientific_claim(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target, resources={'free_bytes': lambda: 1})
    outcome = search.run_slice(max_states=5, max_seconds=60)
    assert outcome['status'] == 'resource_error' and outcome['code'] == 'insufficient_disk'
    assert outcome['claims'] == {'reachable': None, 'search_complete': False} and outcome['terminal'] is False
    assert outcome['resumable'] is True and outcome['last_valid_checkpoint'] is None and outcome['action']
    assert not (tmp_path / 's' / 'head.json').exists() or json.loads((tmp_path / 's' / 'head.json').read_text(encoding='utf-8'))['body']['slice'] == 0


def test_memory_pressure_pauses_at_a_slice_boundary_and_is_never_unreachable(tmp_path):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target)
    search.run_slice(max_states=4, max_seconds=60)
    pressured = engine(tmp_path, graph, actions, entry, target, resources={'available_memory_fraction': lambda: 0.001})
    outcome = pressured.run_slice(max_states=4, max_seconds=60)
    assert outcome['status'] == 'resource_error' and outcome['code'] == 'memory_pressure'
    assert outcome['last_valid_checkpoint']['slice'] == 1 and outcome['status'] != 'complete_unreachable'
    assert outcome['claims']['reachable'] is None


def test_a_checkpoint_write_failure_is_reported_and_keeps_the_previous_checkpoint(tmp_path, monkeypatch):
    graph, actions, entry, target = layered(3, 3, connect_target=False)
    search = engine(tmp_path, graph, actions, entry, target)
    search.run_slice(max_states=4, max_seconds=60)
    before = (tmp_path / 's' / 'head.json').read_bytes()

    def broken(path, body):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(rs, 'write_sealed', broken)
    outcome = search.run_slice(max_states=4, max_seconds=60)
    assert outcome['status'] == 'resource_error' and outcome['code'] == 'checkpoint_write_failed' and outcome['claims']['reachable'] is None
    assert (tmp_path / 's' / 'head.json').read_bytes() == before


def test_a_graph_with_cycles_terminates(tmp_path):
    nodes = {'A': 'User', 'B': 'User', 'C': 'User', 'T': 'User', 'Z': 'User'}
    edges = [('A', 'B', 'ACLCapability', 'GenericAll'), ('B', 'C', 'ACLCapability', 'GenericAll'), ('C', 'A', 'ACLCapability', 'GenericAll'),
             ('B', 'A', 'ACLCapability', 'GenericAll'), ('C', 'B', 'ACLCapability', 'GenericAll'), ('C', 'T', 'ACLCapability', 'GenericAll')]      # A->B->C->T is three steps: the horizon of two makes it unreachable
    graph, actions = build_graph(nodes, edges)
    outcome = engine(tmp_path, graph, actions, 'A', 'T', horizon=2).run(max_states=5, max_seconds=60, max_slices=1000)
    assert outcome['status'] == 'complete_unreachable' and outcome['cumulative_states'] < 100


def test_termination_is_analysed_per_goal_mode_and_unproven_modes_still_run(tmp_path):
    graph, actions, entry, target = layered(2, 2)
    proven = rs.termination_analysis(env_for(graph, actions, entry, target, 6))
    assert proven['status'] == 'termination_proven' and proven['basis'] and proven['state_identity'] and proven['horizon'] == 6
    odd = env_for(graph, actions, entry, target, 6)
    odd.GOAL_MODES = frozenset({'TGS_ACQUIRED'})                                  # a goal mode the finite-horizon argument does not cover
    assert rs.termination_analysis(odd)['status'] == 'termination_not_proven'
    search = rs.ResumableSearch(odd, tmp_path / 'odd', task={'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL})
    assert search.head['termination']['status'] == 'termination_not_proven'
    assert search.run_slice(max_states=2, max_seconds=60)['status'] in ('paused_for_next_slice', 'complete_reachable', 'complete_unreachable')


def test_a_state_that_cannot_be_serialised_is_refused(tmp_path):
    with pytest.raises(rs.SearchError) as raised:
        rs.state_key(('a', object()))
    assert raised.value.code == 'unsupported_state_serialization'


def test_the_decision_matches_the_exact_enumerator_on_seeded_random_graphs(tmp_path):
    """Reachability from the resumable search equals `enumerate_minimal_paths` (the protected exact search), slice size notwithstanding."""
    import random
    rng = random.Random(20260428)
    reachable = unreachable = 0
    for case in range(25):
        n = rng.randint(4, 9)
        nodes = {f'N{i}': rng.choice(['User', 'User', 'Group', 'Computer']) for i in range(n)}
        edges = [(f'N{a}', f'N{b}', rng.choice(['ACLCapability', 'MemberOf']), 'GenericAll') for a in range(n) for b in range(n)
                 if a != b and rng.random() < 0.18]
        edges = [(s, t, r, w) if r == 'ACLCapability' else (s, t, r) for s, t, r, w in edges]
        graph, actions = build_graph(nodes, edges)
        horizon = rng.randint(2, 6)
        env = env_for(graph, actions, 'N0', f'N{n - 1}', horizon)
        expected = gt.enumerate_minimal_paths(env, {'max_states': 50000, 'max_seconds': 20.0})['status']
        assert expected in ('complete_reachable', 'complete_unreachable')
        slices = rng.choice([1, 3, 10 ** 6])
        found = rs.ResumableSearch(env, tmp_path / f'r{case}', task={'dataset_id': 'DS', 'parser_version': 'p', 'action_model_version': ACTION_MODEL}
                                   ).run(max_states=slices, max_seconds=60)
        assert found['status'] == expected, (case, expected, found['status'])
        reachable += expected == 'complete_reachable'
        unreachable += expected == 'complete_unreachable'
    assert reachable and unreachable                                                                   # both outcomes were exercised


def test_the_search_never_reads_a_learned_quantity():
    source = (Path(rs.__file__)).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', 'pickle', 'eval(', 'exec('):
        assert word not in source, word

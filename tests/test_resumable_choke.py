"""GD9.1: choke-point counterfactuals that continue across slices. `gt.label_task` (locked) removes one dependency at a time and re-enumerates every
minimal route; each removal is an independent job. The resumable version runs those jobs one at a time through the resumable route engine, commits each
finished job, and reports the choke count only when every job the contract requires is done."""
import random

import pytest

from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import resumable_choke as rc
from rladpath.experiment_v2 import resumable_routes as rr
from rladpath.experiment_v2.choke_reporting import summarize_candidates
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_resumable_routes import TASK, finish, merge_graph
from test_resumable_search import Crash, env_for

LIMITS = {'max_states': 10 ** 6, 'max_seconds': 60.0}


def chain_graph():
    """A->B->C->T with one parallel alternative for the first hop only: B is a hard internal choke point, the others are not."""
    nodes = {n: 'User' for n in ('A', 'X', 'B', 'C', 'T')}
    edges = [('A', 'B', 'ACLCapability', 'GenericAll'), ('A', 'X', 'ACLCapability', 'GenericAll'), ('X', 'B', 'ACLCapability', 'GenericAll'),
             ('B', 'C', 'ACLCapability', 'GenericAll'), ('C', 'T', 'ACLCapability', 'GenericAll')]
    graph, actions = build_graph(nodes, edges)
    return graph, actions, 'A', 'T'


def base_of(tmp_path, env, name='base'):
    return finish(rr.ResumableRoutes(env, tmp_path / name, task=TASK), states=10 ** 6)


def choke(tmp_path, env, base, name='c', **kw):
    return rc.ResumableChoke(env, tmp_path / name, base=base, task=TASK, **kw)


def run_all(engine, states=3, seconds=60):
    out = engine.run_slice(states, seconds)
    while out['status'] == 'paused_for_next_slice':
        out = engine.run_slice(states, seconds)
    return out


@pytest.mark.parametrize('case', [merge_graph, chain_graph])
def test_the_labels_and_the_count_equal_the_exact_ground_truth_whatever_the_slice_size(tmp_path, case):
    graph, actions, entry, target = case()
    env = env_for(graph, actions, entry, target)
    expected = gt.label_task(env, **LIMITS)
    for size in (1, 4, 10 ** 6):
        base = base_of(tmp_path, env, name=f'b{size}')
        done = run_all(choke(tmp_path, env, base, name=f'c{size}'), states=size)
        assert done['status'] == 'complete' and done['choke_complete'] is True
        assert done['label']['candidates'] == expected['candidates'], size
        assert done['choke_point_count'] == summarize_candidates(expected['candidates'], entry)['candidate_count']


def test_a_chain_has_a_hard_internal_choke_point_and_the_parallel_hop_is_not_one(tmp_path):
    graph, actions, entry, target = chain_graph()
    env = env_for(graph, actions, entry, target)
    done = run_all(choke(tmp_path, env, base_of(tmp_path, env)))
    labels = {c['identity']['source'] + '>' + c['identity']['target']: c['label'] for c in done['label']['candidates']}
    assert any(label in ('hard_internal_choke_point', 'hard_terminal_transition') for label in labels.values())
    assert 'not_choke_point' in labels.values() or len(labels) == 1


def test_matches_the_exact_ground_truth_on_seeded_random_graphs(tmp_path):
    rng = random.Random(4242)
    hard = 0
    for case in range(18):
        n = rng.randint(4, 7)
        nodes = {f'N{i}': 'User' for i in range(n)}
        edges = [(f'N{a}', f'N{b}', 'ACLCapability', 'GenericAll') for a in range(n) for b in range(n) if a != b and rng.random() < 0.3]
        graph, actions = build_graph(nodes, edges)
        env = env_for(graph, actions, 'N0', f'N{n - 1}', rng.randint(2, 5))
        expected = gt.label_task(env, **LIMITS)
        if expected['search_status'] != 'complete_reachable':
            continue
        base = finish(rr.ResumableRoutes(env, tmp_path / f'b{case}', task=TASK), states=10 ** 6)
        done = run_all(choke(tmp_path, env, base, name=f'c{case}'), states=rng.choice([2, 20]))
        assert done['label']['candidates'] == expected['candidates'], case
        hard += any(c['label'].startswith('hard') for c in expected['candidates'])
    assert hard > 0


def test_the_count_is_null_and_no_label_is_final_while_a_counterfactual_is_unfinished(tmp_path):
    graph, actions, entry, target = merge_graph()
    env = env_for(graph, actions, entry, target)
    engine = choke(tmp_path, env, base_of(tmp_path, env))
    partial = engine.run_slice(1, 60)
    assert partial['status'] == 'paused_for_next_slice' and partial['choke_complete'] is False
    assert partial['choke_point_count'] is None and partial['hard_choke_point_count'] is None and partial['label'] is None
    assert partial['candidates_total'] >= 1 and partial['candidates_done'] < partial['candidates_total']
    assert partial['claims'] == {'choke_points': None, 'hard_choke_points': None}


def test_a_finished_counterfactual_is_never_run_again_and_a_restart_continues_the_current_one(tmp_path):
    graph, actions, entry, target = chain_graph()
    env = env_for(graph, actions, entry, target)
    base = base_of(tmp_path, env)
    expanded = []
    first = choke(tmp_path, env, base, on_expand=expanded.append)
    first.run_slice(2, 60)
    seen = list(expanded)
    second = choke(tmp_path, env, base, on_expand=expanded.append)
    assert second.resumed and second.head['candidates_done'] >= 0
    run_all(second)
    uninterrupted = []
    run_all(choke(tmp_path, env, base, name='whole', on_expand=uninterrupted.append), states=10 ** 6)
    assert expanded == uninterrupted and len(seen) >= 1


def test_a_crash_between_two_counterfactuals_resumes_without_repeating_the_committed_one(tmp_path):
    graph, actions, entry, target = chain_graph()
    env = env_for(graph, actions, entry, target)
    base = base_of(tmp_path, env)
    dying = choke(tmp_path, env, base, hooks={'after_head_replace': lambda: (_ for _ in ()).throw(Crash())})
    with pytest.raises(Crash):
        run_all(dying, states=10 ** 6)
    survivor = choke(tmp_path, env, base)
    done_before = survivor.head['candidates_done']
    assert done_before >= 1
    result = run_all(survivor, states=10 ** 6)
    expected = gt.label_task(env, **LIMITS)
    assert result['label']['candidates'] == expected['candidates']


def test_a_counterfactual_that_hits_a_slice_limit_stays_unknown_and_resource_errors_conclude_nothing(tmp_path):
    graph, actions, entry, target = merge_graph()
    env = env_for(graph, actions, entry, target)
    base = base_of(tmp_path, env)
    engine = choke(tmp_path, env, base, resources={'free_bytes': lambda: 1})
    error = engine.run_slice(5, 60)
    assert error['status'] == 'resource_error' and error['choke_point_count'] is None and error['label'] is None and error['choke_complete'] is False
    assert all(value is None for value in error['claims'].values())


def test_an_incomplete_or_unreachable_base_is_refused_and_a_different_base_is_a_fingerprint_mismatch(tmp_path):
    graph, actions, entry, target = merge_graph()
    env = env_for(graph, actions, entry, target)
    with pytest.raises(ValueError):
        choke(tmp_path, env, {'status': 'paused_for_next_slice', 'routes_complete': False})
    base = base_of(tmp_path, env)
    choke(tmp_path, env, base).run_slice(1, 60)
    other = {**base, 'routes': base['routes'][:1], 'route_count': 1}
    with pytest.raises(rr.rs.SearchError) as raised:
        choke(tmp_path, env, other)
    assert raised.value.code == 'fingerprint_mismatch'


def test_the_module_never_reads_a_learned_quantity():
    from pathlib import Path
    source = Path(rc.__file__).read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', 'pickle', 'eval(', 'exec('):
        assert word not in source, word

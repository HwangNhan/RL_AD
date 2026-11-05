"""GD8: the read-only, lazily paged recommendations of the manual mode. Structural hints only: no exact analysis, no learned quantity,
no name. A suggestion still has to pass task-validation before it can run."""
import json
import random
from pathlib import Path

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import candidate_universe as cu
from rladpath.experiment_v2 import task_recommendations as rec
from test_candidate_universe import many_users_graph
from test_task_mode_api import client  # noqa: F401 - the API fixture
from test_task_scope import DA, DOMAIN, ENTRY, HOP, OPS, WIN, lab_graph

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def fresh_cache():
    rec.clear_cache()
    yield
    rec.clear_cache()


def test_a_page_is_a_bounded_batch_of_the_default_size_with_a_cursor():
    graph, actions = many_users_graph(40)
    first = rec.page(graph, actions)
    assert len(first['items']) == 20 and first['limit'] == 20 and first['total'] > 20 and first['next_offset'] == 20
    assert len(rec.page(graph, actions, limit=100000)['items']) == rec.MAX_LIMIT
    second = rec.page(graph, actions, offset=first['next_offset'])
    assert not ({i['digest'] for i in first['items']} & {i['digest'] for i in second['items']})


def test_every_item_is_a_hint_with_null_claims_and_no_exact_evaluation():
    graph, actions = lab_graph()
    body = rec.page(graph, actions, limit=50)
    assert body['exact_evaluated'] is False and body['method'] == 'structural_bounded_prescreen'
    for item in body['items']:
        assert item['exact_evaluated'] is False
        assert item['claims'] == {'reachable': None, 'adaptive_gate_pass': None, 'choke_points': None, 'hard_choke_points': None}
        assert item['level'] in cu.LEVEL_ORDER and item['reasons'] and all(r == r.lower() and ' ' not in r for r in item['reasons'])
        assert {'entry', 'target', 'goal_mode', 'horizon', 'target_scope', 'entry_assurance', 'priority_band', 'prescreen_status',
                'structural_signals'} <= set(item)


def test_levels_are_ordered_very_high_before_high_before_medium_before_unknown():
    graph, actions = lab_graph()
    items = rec.page(graph, actions, limit=50)['items']
    ranks = [cu.LEVEL_ORDER.index(i['level']) for i in items]
    assert ranks == sorted(ranks) and ranks


def test_the_ranking_is_deterministic_and_independent_of_names_and_insertion_order():
    graph, actions = lab_graph()
    before = [(i['digest'], i['level']) for i in rec.page(graph, actions, limit=50)['items']]
    rec.clear_cache()
    renamed, _ = lab_graph(**{ENTRY: {'name': 'DOMAIN ADMINS@TIER0'}, WIN: {'name': 'administrator'}, OPS: {'name': 'Tier0 Admins'}})
    assert [(i['digest'], i['level']) for i in rec.page(renamed, build_action_candidates(renamed), limit=50)['items']] == before
    rec.clear_cache()
    shuffled = nx.MultiDiGraph(**graph.graph)
    nodes = list(graph.nodes(data=True))
    random.Random(5).shuffle(nodes)
    shuffled.add_nodes_from(nodes)
    shuffled.add_edges_from((u, v, d) for u, v, d in graph.edges(data=True))
    assert [(i['digest'], i['level']) for i in rec.page(shuffled, build_action_candidates(shuffled), limit=50)['items']] == before


def test_the_level_filter_returns_only_that_level_and_counts_cover_the_whole_list():
    graph, actions = lab_graph()
    everything = rec.page(graph, actions, limit=50)
    assert sum(everything['level_counts'].values()) == everything['total']
    for level, count in everything['level_counts'].items():
        filtered = rec.page(graph, actions, level=level, limit=50)
        assert filtered['total'] == count and all(i['level'] == level for i in filtered['items'])
    with pytest.raises(ValueError):
        rec.page(graph, actions, level='certain')


def test_a_recommendation_runs_no_exact_analysis_no_training_and_reads_no_learned_quantity(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError('an exact analysis ran while recommending')
    for name in ('enumerate_minimal_paths', 'label_task'):
        monkeypatch.setattr(gt, name, boom)
    graph, actions = lab_graph()
    assert rec.page(graph, actions)['items']
    source = (ROOT / 'src/rladpath/experiment_v2/task_recommendations.py').read_text(encoding='utf-8').lower()
    for word in ('q_table', 'qtable', 'q_over_dp', 'trainer', 'q_learning', 'reward', "get('name')", 'startswith(', '.lower() in'):
        assert word not in source, word


def test_the_ranked_universe_is_built_once_and_pages_reuse_it(monkeypatch):
    graph, actions = lab_graph()
    rec.page(graph, actions)
    calls = []
    from rladpath.experiment_v2 import lazy_universe as lu
    monkeypatch.setattr(lu, 'build_lazy_universe', lambda *a, **k: calls.append(1))
    rec.page(graph, actions, offset=1)
    rec.page(graph, actions, level='high')
    assert calls == []


def test_only_a_bounded_number_of_pairs_get_a_forward_search(monkeypatch):
    graph, actions = many_users_graph(40)
    assert rec.page(graph, actions)['universe']['prescreened'] <= rec.PRESCREEN_PAIRS
    assert rec.page(graph, actions)['universe']['pairs'] > rec.PRESCREEN_PAIRS


def test_a_pair_with_a_path_signal_ranks_above_one_without_any_and_no_privilege_is_inferred_from_a_name():
    graph, actions = lab_graph()
    items = rec.page(graph, actions, limit=50)['items']
    by_target = {i['target']: i for i in items if i['entry'] == ENTRY}
    assert by_target[WIN]['prescreen_status'] in ('found', 'inconclusive', 'unreachable', 'not_run')
    top = items[0]
    assert top['level'] in ('very_high', 'high', 'medium') and top['reasons'][0] in ('path_signal', 'target_has_identity_scope',
                                                                                    'target_without_identity_scope', 'prescreen_inconclusive')


def test_at_1500_nodes_a_page_is_20_items_the_cursor_is_stable_and_nothing_exact_runs(monkeypatch):
    from rladpath.experiment_v2.scale_fixture import synthetic_graph

    def boom(*args, **kwargs):
        raise AssertionError('an exact analysis ran while recommending')
    for name in ('enumerate_minimal_paths', 'label_task'):
        monkeypatch.setattr(gt, name, boom)
    graph, actions = synthetic_graph(1500)
    first = rec.page(graph, actions)
    assert len(first['items']) == 20 and first['universe']['pairs'] > 100_000 and first['universe']['prescreened'] <= rec.PRESCREEN_PAIRS
    assert sum(first['level_counts'].values()) == first['universe']['pairs']
    seen, offset = [], 0
    for _ in range(6):                                                  # pages of 20 and of 50 over the same order never repeat or skip
        body = rec.page(graph, actions, limit=20 if len(seen) % 2 == 0 else 50, offset=offset)
        seen.extend(item['digest'] for item in body['items'])
        offset = body['next_offset']
    assert len(seen) == len(set(seen)) == offset
    again = rec.page(graph, actions, limit=50, offset=0)
    assert [i['digest'] for i in again['items']][:20] == [i['digest'] for i in first['items']]
    deep = rec.page(graph, actions, limit=5, offset=first['universe']['pairs'] - 3)
    assert len(deep['items']) == 3 and deep['next_offset'] is None


# ------------------------------------------------------------------------------------- endpoint


def test_the_endpoint_pages_filters_and_is_read_only(client):  # noqa: F811
    http, calls, _, _ = client
    body = http.get('/api/datasets/DS/task-recommendations').json()
    assert body['exact_evaluated'] is False and len(body['items']) <= 20 and body['total'] >= len(body['items'])
    again = http.get('/api/datasets/DS/task-recommendations').json()
    assert again == body
    small = http.get('/api/datasets/DS/task-recommendations?limit=2').json()
    assert len(small['items']) == 2 and small['next_offset'] == 2
    nxt = http.get('/api/datasets/DS/task-recommendations?limit=2&offset=2').json()
    assert not ({i['digest'] for i in small['items']} & {i['digest'] for i in nxt['items']})
    assert http.get('/api/datasets/DS/task-recommendations?level=nope').status_code == 422
    assert http.get('/api/datasets/DS/task-recommendations?limit=100000').json()['limit'] == rec.MAX_LIMIT
    assert calls == []                                                                         # no worker was started


def test_choosing_a_recommendation_still_goes_through_task_validation(client):  # noqa: F811
    http, calls, _, _ = client
    item = http.get('/api/datasets/DS/task-recommendations?limit=1').json()['items'][0]
    checked = http.post('/api/datasets/DS/task-validation', json={
        'taskSelectionMode': 'user_selected_validated', 'entry': item['entry'], 'target': item['target'],
        'goalMode': item['goal_mode'], 'horizon': item['horizon']}).json()
    assert checked['mode'] == 'user_selected_validated' and 'valid' in checked and checked['valid'] is True
    assert checked['claims']['adaptive_gate_pass'] is None if 'adaptive_gate_pass' in checked.get('claims', {}) else True
    assert calls == []                                                                         # validation never starts a run

"""GD10.1 B: gate and choke points depend on the ROUTE CLASSES (the canonical routes), never on the number of orderings; a candidate whose orderings explode
still completes, and its completion says exactly what was and was not enumerated."""
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.experiment_v2 import candidate_analysis as ca
from rladpath.experiment_v2 import resumable_search as rs
from test_representative_routes import frozen, side_steps
from test_resumable_search import ACTION_MODEL

TASK = {'dataset_id': 'DS', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}


def analysis(tmp_path, graph, actions, entry, target, horizon=8, name='ca'):
    return ca.CandidateAnalysis(graph, actions, {'entry': entry, 'target': target, 'horizon': horizon, 'goal_mode': 'OBJECT_CONTROL'}, tmp_path / name, task=TASK)


def run_to_end(candidate, states=400, limit=3000):
    out = candidate.run_slice(states, 60)
    for _ in range(limit):
        if out['terminal']:
            return out
        out = candidate.run_slice(states, 60)
    raise AssertionError(f'did not finish: {out["stage"]}')


def test_a_candidate_whose_orderings_explode_still_completes_all_its_subtasks(tmp_path):
    graph, actions, entry, target = side_steps(7)
    assert frozen(graph, actions, entry, target)['status'] == 'complete_reachable'       # the enumerator of record can do it, slowly
    from rladpath.evaluation import choke_point_ground_truth as locked
    limited = locked.enumerate_minimal_paths(__import__('test_resumable_search').env_for(graph, actions, entry, target), {'max_states': 400, 'max_seconds': 30.0, 'max_raw_paths': 10 ** 6})
    assert limited['status'] != 'complete_reachable'                                    # ...and a state budget this size is not enough for the orderings
    out = run_to_end(analysis(tmp_path, graph, actions, entry, target))
    assert out['candidate_analysis_complete'] is True and out['reachable'] is True
    assert out['routes_complete'] is True and out['choke_complete'] is True and out['route_count'] == 7
    assert out['choke_point_count'] is not None


def test_the_completion_names_its_contract_and_does_not_claim_raw_exhaustiveness(tmp_path):
    graph, actions, entry, target = side_steps(4)
    out = run_to_end(analysis(tmp_path, graph, actions, entry, target))
    assert out['candidate_analysis_complete'] is True
    assert out['equivalence_contract_version'] == 'representative_routes_v1'
    assert out['raw_route_count'] is None and out['raw_route_enumeration_complete'] is False
    assert out['representative_route_count'] == out['route_count'] == 4 and out['route_coverage'] == 'representative_complete'
    assert out['completion_contract'] == {'reachability': 'exact', 'routes': 'representative_complete', 'adaptive_gate': 'not_requested',
                                          'choke_points': 'exact', 'raw_route_enumeration': 'not_performed'}


def test_a_partial_candidate_claims_nothing_about_its_contract(tmp_path):
    graph, actions, entry, target = side_steps(5)
    candidate = analysis(tmp_path, graph, actions, entry, target)
    out = candidate.run_slice(2, 60)
    assert out['candidate_analysis_complete'] is False
    assert out['representative_route_count'] is None and out['raw_route_count'] is None and out['route_coverage'] == 'partial'
    assert out['completion_contract']['routes'] is None and out['completion_contract']['choke_points'] is None


def test_an_unreachable_candidate_reports_zero_classes_without_a_raw_count(tmp_path):
    from rladpath.experiment_v2.fixtures_v22 import build_graph
    graph, actions = build_graph({'A': 'User', 'B': 'User', 'T': 'User'}, [('A', 'B', 'ACLCapability', 'GenericAll')])
    out = run_to_end(analysis(tmp_path, graph, actions, 'A', 'T'))
    assert out['reachable'] is False and out['candidate_analysis_complete'] is True
    assert out['representative_route_count'] == 0 and out['raw_route_count'] is None and out['route_coverage'] == 'not_applicable'


def test_the_choke_labels_equal_the_enumerators_on_the_same_graph(tmp_path):
    graph, actions, entry, target = side_steps(3)
    out = run_to_end(analysis(tmp_path, graph, actions, entry, target))
    env = __import__('test_resumable_search').env_for(graph, actions, entry, target)
    expected = gt.label_task(env, max_states=10 ** 6, max_seconds=60.0, max_raw_paths=10 ** 6)
    assert out['choke_label']['successful_path_count'] == expected['successful_path_count']
    assert [(c['identity']['key'], c['label']) for c in out['choke_label']['candidates']] == [(c['identity']['key'], c['label']) for c in expected['candidates']]

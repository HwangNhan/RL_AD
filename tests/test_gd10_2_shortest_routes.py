"""GD10.2: class-only persistence without weakening the minimal-route contract.

All fixtures are synthetic. The reachability search proves a shortest lower bound, but
the route contract also retains longer paths with no successful proper subsequence.
The engine must persist representative classes, not raw member paths.
"""
import json

from rladpath.experiment_v2 import candidate_analysis as ca
from rladpath.experiment_v2.fixtures_v22 import build_graph
from test_representative_routes import side_steps
from test_resumable_search import ACTION_MODEL


TASK = {'dataset_id': 'SYNTHETIC', 'parser_version': 'p1', 'action_model_version': ACTION_MODEL}


def _run(candidate, limit=100):
    out = candidate.run_slice(1000, 30)
    for _ in range(limit):
        if out['candidate_analysis_complete']:
            return out
        out = candidate.run_slice(1000, 30)
    raise AssertionError((out['stage'], out['cumulative_states']))


def test_candidate_routes_keep_the_proven_shortest_depth_as_a_lower_bound(tmp_path):
    graph, actions, entry, target = side_steps(9)
    pair = {'entry': entry, 'target': target, 'horizon': 8, 'goal_mode': 'OBJECT_CONTROL'}
    candidate = ca.CandidateAnalysis(graph, actions, pair, tmp_path / 'candidate', task=TASK)

    out = _run(candidate)

    assert out['candidate_analysis_complete'] is True
    assert out['representative_route_count'] == 9
    assert candidate.routes.head['shortest_depth'] == 2


def test_a_longer_route_is_kept_when_it_has_no_successful_proper_subsequence(tmp_path):
    nodes = {name: 'User' for name in ('ENTRY', 'A', 'B', 'C', 'GOAL')}
    graph, actions = build_graph(nodes, [
        ('ENTRY', 'A', 'ACLCapability', 'GenericAll'),
        ('A', 'GOAL', 'ACLCapability', 'GenericAll'),
        ('ENTRY', 'B', 'ACLCapability', 'GenericAll'),
        ('B', 'C', 'ACLCapability', 'GenericAll'),
        ('C', 'GOAL', 'ACLCapability', 'GenericAll'),
    ])
    pair = {'entry': 'ENTRY', 'target': 'GOAL', 'horizon': 5, 'goal_mode': 'OBJECT_CONTROL'}
    candidate = ca.CandidateAnalysis(graph, actions, pair, tmp_path / 'candidate', task=TASK)
    out = _run(candidate)
    lengths = sorted(len(route['actions']) for route in candidate._routes_result()['routes'])
    assert out['representative_route_count'] == 2 and lengths == [2, 3]


def test_representative_checkpoint_persists_classes_not_raw_member_paths(tmp_path):
    graph, actions, entry, target = side_steps(7)
    pair = {'entry': entry, 'target': target, 'horizon': 8, 'goal_mode': 'OBJECT_CONTROL'}
    candidate = ca.CandidateAnalysis(graph, actions, pair, tmp_path / 'candidate', task=TASK)
    out = _run(candidate)
    assert out['representative_route_count'] == 7

    route_dir = tmp_path / 'candidate' / 'routes'
    head = json.loads((route_dir / 'head.json').read_text(encoding='utf-8'))['body']
    bodies = [json.loads((route_dir / row['file']).read_text(encoding='utf-8'))['body'] for row in head['segments']]
    assert all(body.get('new_raw') == [] for body in bodies)
    assert sum(len(body.get('new_entries', [])) for body in bodies) == 7


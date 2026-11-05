import json
from pathlib import Path

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.evaluation import choke_point_evaluator as ev
from rladpath.evaluation import choke_point_predictor as pr

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_KEYS = {'schema', 'method', 'task_id', 'seed', 'evidence_scope', 'successful_path_count', 'replay_validity',
               'candidates', 'secondary_candidates'}
CANDIDATE_KEYS = {'rank', 'identity', 'key', 'subtype', 'score', 'coverage', 'visit_frequency', 'path_centrality',
                  'evidence_action_ids'}


def make_env(edges, nodes='ABCT'):
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for name in ('E', *nodes):
        graph.add_node(name, name=name, type='User' if name == 'E' else 'Computer', enabled=True, domain_sid='D')
    for source, target in edges:
        graph.add_edge(source, target, relation='AdminTo')
    return AttackPathEnv(graph, build_action_candidates(graph), 'E', 'T', 4, 'OBJECT_CONTROL',
                         action_model_version='a3-capabilities-v2')


def shared_choke():
    return make_env([('E', 'C'), ('C', 'A'), ('C', 'B'), ('A', 'T'), ('B', 'T')], 'ABCT')


def evidence_for(env):
    result = pr.plan(env, 'dijkstra')
    other = pr.planner_k_diverse_prediction(env, 'x', 'dijkstra', 3)
    return result, other


class FrozenAgent:
    def __init__(self, q_table):
        self.q_table = q_table


def test_planner_prediction_has_the_shared_schema():
    prediction = pr.planner_prediction(pr.task_env(shared_choke()), 'task-1', 'dijkstra')
    assert SCHEMA_KEYS <= set(prediction) and prediction['evidence_scope'] == 'single_path'
    assert prediction['replay_validity'] == 1.0 and prediction['successful_path_count'] == 1
    assert prediction['candidates'] and CANDIDATE_KEYS <= set(prediction['candidates'][0])
    assert [c['rank'] for c in prediction['candidates']] == list(range(1, len(prediction['candidates']) + 1))
    assert all(c['subtype'] == 'permission_dependency' for c in prediction['candidates'])


def test_inconclusive_planner_stays_inconclusive_and_ranks_nothing():
    prediction = pr.planner_prediction(shared_choke(), 'task-1', 'dijkstra', max_states=1)
    assert prediction['outcome'] == 'inconclusive' and prediction['candidates'] == []
    assert prediction['replay_validity'] is None


def test_unreached_or_failed_rollouts_never_become_evidence():
    env = pr.task_env(shared_choke())
    empty = pr.q_learning_prediction(env, 't', FrozenAgent({}), seed=1, rollouts=5, epsilon=0.0)
    assert empty['action_counts']['learned'] == 0 and empty['action_counts']['fallback'] > 0
    assert empty['successful_rollouts'] + sum(empty['rejected_rollouts'].values()) == 5
    short = AttackPathEnv(env.G, env.actions_dict, 'E', 'T', 1, 'OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    nothing = pr.q_learning_prediction(short, 't', FrozenAgent({}), seed=1, rollouts=5, epsilon=0.0)
    assert nothing['outcome'] == 'no_successful_rollout' and nothing['candidates'] == []
    assert nothing['rejected_rollouts'] == {'not_goal': 5}


def test_fallback_actions_are_counted_apart_from_learned_actions():
    env = pr.task_env(shared_choke())
    state = env.initial_state()
    action = sorted(env.get_available_actions(state))[0]
    prediction = pr.q_learning_prediction(env, 't', FrozenAgent({(state, action): 1.0}), seed=3, rollouts=10, epsilon=0.0)
    counts = prediction['action_counts']
    assert counts['learned'] >= 10 and counts['exploration'] == 0
    assert prediction['fallback_fraction'] == pytest.approx(counts['fallback'] / sum(counts.values()))


def test_ranking_is_deterministic_and_independent_of_evidence_order():
    env = pr.task_env(shared_choke())
    prediction = pr.planner_k_diverse_prediction(env, 't', 'dijkstra', 3)
    evidence = [{'actions': p['actions'], 'weight': 1} for p in [
        {'actions': a} for a in _all_paths(env)]]
    first, _ = pr.rank_candidates(env, evidence)
    second, _ = pr.rank_candidates(env, list(reversed(evidence)))
    assert [c['key'] for c in first] == [c['key'] for c in second]
    assert [c['rank'] for c in first] == sorted(c['rank'] for c in first)
    assert prediction['candidates'] == pr.planner_k_diverse_prediction(env, 't', 'dijkstra', 3)['candidates']


def _all_paths(env):
    paths = []

    def walk(state, path, depth):
        for action in sorted(env.get_available_actions(state)):
            following, _, term, trunc, info = env.transition(state, action, depth)
            if info['reached_target']:
                paths.append(path + [action])
            elif not (term or trunc) and depth + 1 < env.max_steps:
                walk(following, path + [action], depth + 1)
    walk(env.initial_state(), [], 0)
    return [p for p in paths if pr.minimize_path(env, p) == p]


def test_shared_hub_ranks_first_when_every_route_uses_it():
    env = pr.task_env(shared_choke())
    primary, _ = pr.rank_candidates(env, [{'actions': p, 'weight': 1} for p in _all_paths(env)])
    top = primary[0]['identity']
    assert (top['source'], top['target']) == ('E', 'C') and primary[0]['coverage'] == 1.0


@pytest.mark.parametrize('positives,ceiling', [(1, 1 / 3), (2, 2 / 3), (3, 1.0), (7, 1.0)])
def test_precision_at_3_ceiling_with_few_positives(positives, ceiling):
    assert ev.precision_ceiling(positives) == pytest.approx(ceiling)
    keys = [f'k{i}' for i in range(10)]
    perfect = ev.task_metrics(keys, set(keys[:positives]))
    assert perfect['precision_at_3'] == pytest.approx(ceiling) and perfect['precision_at_3_ceiling'] == pytest.approx(ceiling)
    assert perfect['recall_at_3'] == pytest.approx(min(positives, 3) / positives)


def test_metrics_report_first_positive_rank_and_misses():
    metrics = ev.task_metrics(['a', 'b', 'c', 'd'], {'c'})
    assert metrics['first_positive_rank'] == 3 and metrics['hit_at_1'] == 0.0 and metrics['hit_at_3'] == 1.0
    assert ev.task_metrics(['a', 'b', 'c', 'd'], {'d'})['hit_at_3'] == 0.0
    assert ev.task_metrics([], {'x'})['first_positive_rank'] is None
    assert ev.task_metrics(['a'], set()) is None


def test_test_split_labels_are_sealed(tmp_path):
    path = tmp_path / 'gt.json'
    path.write_text(json.dumps([{'task_id': 't', 'split': 'train', 'candidates': []}]), encoding='utf-8')
    store = ev.DevelopmentLabels(path)
    with pytest.raises(ev.SealedSplitError):
        store.positives('t', 'test')
    path.write_text(json.dumps([{'task_id': 't', 'split': 'test', 'candidates': []}]), encoding='utf-8')
    with pytest.raises(ev.SealedSplitError):
        ev.DevelopmentLabels(path)


def test_sources_contain_no_task_identity_and_tuning_runner_never_labels_the_test_split():
    for relative in ('src/rladpath/evaluation/choke_point_predictor.py', 'src/rladpath/evaluation/choke_point_evaluator.py',
                     'scripts/run_choke_point_predictor.py'):
        text = (ROOT / relative).read_text(encoding='utf-8')
        assert 'cpv2_' not in text and 'S-1-5-21' not in text, relative
    runner = (ROOT / 'scripts/run_choke_point_predictor.py').read_text(encoding='utf-8')
    assert "'tuning_splits': ['train', 'development']" in runner
    assert 'label_task' not in runner and "'test_tasks'" not in runner and 'test_tasks' not in runner


def test_short_lists_are_not_padded_and_precision_still_divides_by_k():
    prediction = pr.planner_prediction(pr.task_env(shared_choke()), 't', 'dijkstra')
    assert prediction['returned_candidate_count'] == len(prediction['candidates']) < prediction['top_k']
    assert prediction['no_evidence_padding'] is True and prediction['candidate_shortfall_reason']
    only = prediction['extended_ranking_keys'][0]
    metrics = ev.task_metrics(prediction['extended_ranking_keys'][:prediction['top_k']], {only})
    assert metrics['precision_at_3'] == pytest.approx(1 / 3) and metrics['precision_at_3_ceiling'] == pytest.approx(1 / 3)
    assert len(prediction['candidates']) <= prediction['top_k']


def test_no_candidate_prediction_reports_a_shortfall_reason():
    prediction = pr.planner_prediction(shared_choke(), 't', 'dijkstra', max_states=1)
    assert prediction['returned_candidate_count'] == 0
    assert prediction['candidate_shortfall_reason'] == 'planner_inconclusive'


def test_primary_greedy_evaluation_contains_no_exploratory_action_and_rejects_epsilon():
    env = pr.task_env(shared_choke())
    state = env.initial_state()
    q = {(state, a): 1.0 for a in env.get_available_actions(state)}
    primary = pr.q_learning_prediction(env, 't', FrozenAgent(q), seed=1, rollouts=8, epsilon=0.0, eval_seeds=(1, 2))
    assert primary['action_counts']['exploration'] == 0 and primary['evaluation_mode'] == 'primary_greedy'
    assert primary['method'] == 'q_learning' and primary['excluded_from_primary_metrics'] is False
    with pytest.raises(ValueError):
        pr.q_learning_prediction(env, 't', FrozenAgent(q), seed=1, rollouts=8, epsilon=0.1)


def test_diagnostic_epsilon_is_labelled_and_kept_out_of_the_primary_method_name():
    env = pr.task_env(shared_choke())
    diagnostic = pr.q_learning_prediction(env, 't', FrozenAgent({}), seed=1, rollouts=30, epsilon=0.5,
                                          mode='exploratory_evidence')
    assert diagnostic['method'] == 'q_learning_exploratory' and diagnostic['excluded_from_primary_metrics'] is True
    assert diagnostic['action_counts']['exploration'] > 0


def test_minimized_path_is_replayed_and_records_before_after_counts():
    env = pr.task_env(shared_choke())
    longest = max(_all_paths(env), key=len)
    padded = longest + longest[:1]
    assert pr.minimize_checked(env, padded) is not None
    prediction = pr.q_learning_prediction(env, 't', FrozenAgent({}), seed=2, rollouts=40, epsilon=0.0)
    for item in prediction['minimization']:
        assert item['actions_after'] <= item['actions_before']


def test_baselines_are_counted_once_not_once_per_training_seed():
    sys_path = str(ROOT)
    import sys
    sys.path.insert(0, sys_path)
    from scripts.run_choke_point_predictor import task_level, metric_rows
    rows = [{'method': m, 'task_id': 't', 'split': 'train', 'seed': s, 'cluster': 'c', 'positive_count': 1,
             'precision_at_1': 1.0, 'precision_at_3': 1 / 3, 'precision_at_3_ceiling': 1 / 3, 'recall_at_3': 1.0,
             'hit_at_1': 1.0, 'hit_at_3': 1.0, 'replay_validity': 1.0, 'returned_candidate_count': 1,
             'ranked_candidates': 1, 'first_positive_rank': 1}
            for m, seeds in (('dijkstra', [None]), ('q_learning', [1, 2, 3])) for s in seeds]
    levels = {r['method']: r for r in task_level(rows)}
    assert levels['dijkstra']['samples'] == 1 and levels['dijkstra']['aggregation_level'] == 'single_deterministic_run'
    assert levels['q_learning']['samples'] == 3 and levels['q_learning']['aggregation_level'] == 'task_mean_over_training_seeds'
    assert len([r for r in task_level(rows) if r['method'] == 'dijkstra']) == 1

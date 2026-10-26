import json

import pytest
from fastapi import HTTPException

from rladpath.api import service as api
from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.training.r3_analysis import run_r3_analysis


def _env():
    graph, actions, parameters, metadata = create_security_aware_benchmark_graph()
    return SecurityAwareEnv(
        graph, actions, metadata['entry_node'], metadata['target_node'], max_steps=3,
        action_security_params=parameters, semantics_version='security-mdp-v3', seed=9,
    )


def test_r3_report_exports_real_evaluation_replay_planner_scores_and_contract(tmp_path):
    report = run_r3_analysis(
        _env(), tmp_path, dataset_id='LOCKED_DATASET',
        dataset_checksums={'input.json': 'a' * 64}, scenario_id='LOCKED_TASK',
        seeds=[31], episodes=2, alpha=.2, gamma=.9,
        epsilon_start=1, epsilon_min=.05, epsilon_decay=.985,
        max_states=5000, planner_seconds=2,
    )
    run = report['runs'][0]
    assert run['evaluation_seed_count'] == 20
    assert len(run['evaluation_seeds']) == 20
    assert run['replay_passed_count'] + run['replay_failed_count'] == run['successful_evaluations']
    assert run['failed_trace_count'] == 20 - run['successful_evaluations']
    for name in ('bfs', 'dijkstra'):
        planner = report[name]
        if planner['status'] == 'found':
            assert planner['replay']['success'] is True
            assert planner['score']['valid'] is True
            assert planner['score']['total_reward'] is not None
            assert planner['score']['discounted_return'] is not None
            assert planner['score']['total_cost'] is not None
            assert planner['score']['termination_reason'] == 'goal'
    contract = report['comparison']['shared_contract']
    assert contract['dataset_id'] == 'LOCKED_DATASET'
    assert contract['reward_profile'] == 'R3_SECURITY_AWARE_V1'
    assert contract['transition_semantics'] == 'security-mdp-v3'
    assert contract['path_score_mode'] == 'deterministic expected transition'
    assert contract['policy_aggregate_mode'] == '20 locked stochastic rollouts per training seed'
    representative = report['representative_successful_path']
    if representative:
        assert representative['trace_replay_verified'] is True
        assert representative['evaluation_seed'] in run['evaluation_seeds']
        assert report['comparison']['methods']['q_learning']['representative_path_score']['valid'] is True
    assert report['risk_profile_id'] == 'balanced'
    if report['bfs']['path_length'] == 1:
        assert report['task_role'] == 'smoke_integration'


def test_superseded_review2_acceptance_is_not_published(monkeypatch, tmp_path):
    final = tmp_path / 'outputs' / 'review2_final'
    final.mkdir(parents=True)
    (final / 'FINAL_ACCEPTANCE.json').write_text(
        json.dumps({'result_status': 'superseded_by_audit'}), encoding='utf-8'
    )
    monkeypatch.setattr(api, 'ROOT', tmp_path)
    with pytest.raises(HTTPException) as error:
        api.get_review2_acceptance()
    assert error.value.status_code == 410


def test_r3_readiness_requires_parameter_coverage_for_the_actual_catalog():
    config = {'action_model_version': 'a3-capabilities-v2'}
    supported = {'a': {'type': 'ADD_MEMBER', 'capability': 'AddMember'}}
    assert api._r3_readiness(config, supported)['r3Supported'] is True
    unsupported = {
        **supported,
        'b': {'type': 'UNSUPPORTED_EDGE', 'capability': 'UnsupportedEdge'},
    }
    readiness = api._r3_readiness(config, unsupported)
    assert readiness['r3Supported'] is False
    assert readiness['r3ParameterCoverage'] == {
        'supported': 1, 'total': 2, 'unsupported': ['UNSUPPORTED_EDGE']
    }
    assert 'UNSUPPORTED_EDGE' in readiness['r3UnavailableReason']


import json
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pytest
from fastapi import HTTPException

import run_pipeline
from rladpath import pipeline
from rladpath.api import service as api
from rladpath.benchmark.security_aware_benchmark import create_security_aware_benchmark_graph
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.training.r3_analysis import checkpoint_context, run_r3_analysis
from rladpath.training.security_model import decode_model, encode_model


ROOT = Path(__file__).resolve().parents[1]


def test_cli_accepts_r3_flags_and_preserves_r1_default(monkeypatch):
    captured = []
    monkeypatch.setattr(run_pipeline, 'run', lambda args, root: captured.append(args))
    common = ['analyze', '--dataset-config', 'configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml',
              '--scenario-file', 'configs/scenarios/a3_real_v2_acl_addmember.yaml']
    assert run_pipeline.main(common) == 0
    assert captured[-1].reward_profile == 'R1'
    assert captured[-1].risk_profile_id is None
    assert run_pipeline.main(common + ['--reward-profile', 'R3_SECURITY_AWARE_V1',
                                       '--risk-profile-id', 'balanced']) == 0
    assert captured[-1].reward_profile == 'R3_SECURITY_AWARE_V1'
    assert captured[-1].risk_profile_id == 'balanced'


def test_cli_rejects_r3_non_analyze_and_unknown_profile():
    assert run_pipeline.main([
        'train', '--dataset-config', 'configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml',
        '--scenario-file', 'configs/scenarios/a3_real_v2_acl_addmember.yaml',
        '--reward-profile', 'R3_SECURITY_AWARE_V1',
    ]) == 1
    with pytest.raises(SystemExit):
        run_pipeline.main([
            'analyze', '--dataset-config', 'configs/datasets/A3_REAL_V2_ACL_ABUSE.yaml',
            '--scenario-file', 'configs/scenarios/a3_real_v2_acl_addmember.yaml',
            '--reward-profile', 'R3_SECURITY_AWARE_V1', '--risk-profile-id', 'unknown',
        ])


def test_pipeline_rejects_r3_a1_and_legacy_configs(monkeypatch):
    args = SimpleNamespace(
        reward_profile='R3_SECURITY_AWARE_V1', command='analyze', risk_config=None,
        cost_config=None, model_file=None, risk_profile_id='balanced',
        remediation_limit=3,
    )
    monkeypatch.setattr(pipeline, 'config_for', lambda _args, _root: {
        'action_model_version': 'a1-capabilities-v2'
    })
    with pytest.raises(ValueError, match='a3-capabilities-v2'):
        pipeline.run(args, ROOT)
    for field in ('risk_config', 'cost_config', 'model_file'):
        changed = SimpleNamespace(**vars(args))
        setattr(changed, field, 'legacy.yaml')
        with pytest.raises(ValueError, match='cannot use legacy'):
            pipeline.run(changed, ROOT)


class _ImmediateExecutor:
    def __init__(self): self.calls = []
    def submit(self, function, *args):
        self.calls.append((function, args))
        return SimpleNamespace()


def test_api_r3_defaults_balanced_and_emits_explicit_cli(monkeypatch, tmp_path):
    executor = _ImmediateExecutor()
    monkeypatch.setattr(api, 'EXECUTOR', executor)
    monkeypatch.setattr(api, 'JOBS_DIR', tmp_path / 'jobs')
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    monkeypatch.setattr(api, 'get_dataset_config', lambda _dataset_id: ({
        'stage': 'AD_SNAPSHOT', 'action_model_version': 'a3-capabilities-v2'
    }, tmp_path / 'adsynth.yaml'))
    monkeypatch.setattr(api, 'selected', lambda _request: (
        tmp_path / 'adsynth.yaml', {'path': 'scenario.yaml'}, graph,
        {'a': {'id': 'a', 'type': 'ADMIN_ACCESS'}},
    ))
    request = api.TrainingRequest(
        datasetId='ADSYNTH', scenarioId='adsynth_task',
        algorithm='analysis', rewardProfile='R3_SECURITY_AWARE_V1', episodes=1, maxSteps=10,
    )
    job = api.start_training(request)
    command = job['command']
    assert command[command.index('--reward-profile') + 1] == 'R3_SECURITY_AWARE_V1'
    assert command[command.index('--risk-profile-id') + 1] == 'balanced'
    assert job['resolved_parameters']['riskProfileId'] == 'balanced'
    api.SLOTS.release()
    api.ACTIVE.discard(job['run_id'])


def test_api_temporarily_rejects_a3_training():
    with pytest.raises(HTTPException, match='A3 đang tạm dừng') as caught:
        api.start_training(api.TrainingRequest(
            datasetId='A3_REAL_V2_ACL_ABUSE', scenarioId='a3_real_v2_acl_addmember',
            algorithm='analysis', rewardProfile='R3_SECURITY_AWARE_V1', maxSteps=10,
        ))
    assert caught.value.status_code == 422


def test_api_rejects_r3_wrong_algorithm_and_non_a3():
    with pytest.raises(HTTPException, match='algorithm=analysis'):
        api.start_training(api.TrainingRequest(
            datasetId='A3_REAL_V2_ACL_ABUSE', scenarioId='a3_real_v2_acl_addmember',
            algorithm='qlearning', rewardProfile='R3_SECURITY_AWARE_V1', maxSteps=10,
        ))


def test_api_rejects_r3_non_a3_dataset(monkeypatch):
    graph = nx.MultiDiGraph(action_model_version='a1-capabilities-v2')
    monkeypatch.setattr(api, 'get_dataset_config', lambda _dataset_id: ({
        'stage': 'A1', 'action_model_version': 'a1-capabilities-v2'
    }, ROOT / 'config.yaml'))
    monkeypatch.setattr(api, 'selected', lambda req: (
        ROOT / 'config.yaml', {'path': 'scenario.yaml'}, graph, {}
    ))
    with pytest.raises(HTTPException, match='a3-capabilities-v2'):
        api.start_training(api.TrainingRequest(
            datasetId='A1', scenarioId='scenario', algorithm='analysis',
            rewardProfile='R3_SECURITY_AWARE_V1', maxSteps=10,
        ))


def _benchmark_env():
    graph, actions, parameters, metadata = create_security_aware_benchmark_graph()
    return SecurityAwareEnv(
        graph, actions, metadata['entry_node'], metadata['target_node'], max_steps=3,
        action_security_params=parameters, semantics_version='security-mdp-v3', seed=4,
    )


@pytest.mark.parametrize('field,replacement', [
    ('dataset_id', 'other'), ('task_spec', {'task_id': 'other'}), ('entry', 'other'),
    ('target', 'other'), ('goal_mode', 'other'), ('goal_spec', {'other': True}),
    ('horizon', 99), ('reward_hash', 'other'), ('risk_parameter_hash', 'other'),
    ('risk_profile_id', 'strict_risk_budget'), ('action_model_version', 'other'),
    ('state_schema_version', 2), ('environment_semantics_version', 'other'),
    ('hyperparameters', {'alpha': 1}),
])
def test_r3_checkpoint_context_mismatch_is_rejected(field, replacement):
    env = _benchmark_env()
    context = checkpoint_context(
        env, dataset_id='dataset', dataset_checksums={'x.json': 'a' * 64},
        scenario_id='task', hyperparameters={'alpha': .1}, training_seed=1,
        training_budget=1, rng_protocol='split-v1', risk_parameter_hash='risk',
    )
    record = encode_model({}, context)
    changed = {**context, field: replacement}
    with pytest.raises(ValueError, match='context mismatch'):
        decode_model(record, changed)


def test_r3_orchestration_uses_independent_models_loaded_evaluation_and_replay(tmp_path):
    env = _benchmark_env()
    report = run_r3_analysis(
        env, tmp_path, dataset_id='dataset', dataset_checksums={'x.json': 'a' * 64},
        scenario_id='task', seeds=[7, 8], episodes=1, alpha=.1, gamma=.9,
        epsilon_start=1, epsilon_min=.05, epsilon_decay=.995,
        max_states=5000, planner_seconds=2,
    )
    assert report['summary']['independent_model_count'] == 2
    assert {row['seed'] for row in report['runs']} == {7, 8}
    assert all(row['checkpoint_roundtrip_verified'] for row in report['runs'])
    assert all(row['trace_replay_verified'] for row in report['runs'])
    contexts = [
        json.loads((tmp_path / f'security_q_table_seed_{seed}.json').read_text())['context']
        for seed in (7, 8)
    ]
    assert contexts[0]['training_seed'] == 7 and contexts[1]['training_seed'] == 8
    assert contexts[0]['training_budget'] == contexts[1]['training_budget'] == {'episodes': 1}


def test_r3_planner_resource_exhaustion_remains_inconclusive(tmp_path):
    env = _benchmark_env()
    report = run_r3_analysis(
        env, tmp_path, dataset_id='dataset', dataset_checksums={'x.json': 'a' * 64},
        scenario_id='task', seeds=[7], episodes=1, alpha=.1, gamma=.9,
        epsilon_start=1, epsilon_min=.05, epsilon_decay=.995,
        max_states=1, planner_seconds=2,
    )
    assert report['dijkstra']['status'] == 'inconclusive'
    assert report['dijkstra']['reachable'] is None


def test_real_a3_registration_is_retained_while_rl_training_is_paused():
    config, path = api.get_dataset_config('A3_REAL_V2_ACL_ABUSE')
    assert path.name == 'A3_REAL_V2_ACL_ABUSE.yaml'
    assert config['stage'] == 'A3'
    readiness = api.rl_training_readiness(config, action_count=1)
    assert readiness['trainingAvailable'] is False
    assert readiness['trainingPolicy'] == 'adsynth_primary_a3_paused_v1'
    assert 'ADSynth' in readiness['trainingUnavailableReason']

"""T2 Demo engineering release (rl_goal_a_v4_t2_engineering_release_v1, RELEASE_DECISION.json): new Demo jobs use the
production contract goal-a-v4-demo-q-policy-t2-staged-v1 (200,000 episodes, 0.5/sqrt(n) for episodes 1-50,000 then
0.1/sqrt(n), C5 Frozen reward). The worker takes the episode budget from the Q-policy contract, never from the C5 config.
Post-hoc engineering decision with a published limitation; the 615 runs stay C5."""
import json
import re

import pytest
import yaml

from rladpath.api import grounded_v4_api, grounded_v4_worker
from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.api import grounded_v4_q_policy as qp
from rladpath.api.grounded_v4_api import _object_digest
from rladpath.paths import CODE_ROOT
from rladpath.training import q_trainer_staged as qs
from goal_a_v4_demo_fixtures import E, T, branch
from test_goal_a_v4_demo_fixed_h8 import HP, _start_env, _store
from test_goal_a_v4_gpo import S, make_base

T2 = 'goal-a-v4-demo-q-policy-t2-staged-v1'
T2_EXP = 'goal-a-v4-demo-q-policy-exp-t2-staged'
K4 = ['goal-a-v4-demo-q-policy-exp-k4-a', 'goal-a-v4-demo-q-policy-exp-k4-b', 'goal-a-v4-demo-q-policy-exp-k4-c']
CLAIM = re.compile(r'scientifically confirmed|always wins|globally superior|confirmed superior', re.I)


# ------------------------------------------------------------------ contract and default
def test_new_demo_jobs_default_to_the_t2_production_contract():
    assert qp.T2_PRODUCTION_CONTRACT == T2 and T2 in qp.CONTRACTS
    assert demo.Q_POLICY_CONTRACT == T2 and grounded_v4_api.Q_POLICY_CONTRACT == T2
    assert qp.CONTRACTS[T2] == qp.CONTRACTS[qp.C5_CONTRACT]                      # inference unchanged


def test_t2_production_training_contract_states_the_release_and_its_limitation():
    t = qp.training_contract(T2)
    assert t['policyLabel'] == 'T2 Staged' and t['rewardContract'] == 'C5 Frozen' and t['algorithm'] == 'tabular Q-learning'
    assert (t['alphaSchedule'], t['phaseBoundary'], t['phase1Alpha'], t['phase2Alpha'], t['episodes'], t['totalEpisodes']) == \
        (qs.SCHEDULE, 50000, '0.5/sqrt(n)', '0.1/sqrt(n)', 200000, 200000)
    assert t['validationStatus'] == 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT'
    assert t['validation'] == 'development-frozen, no fresh confirmatory holdout'
    assert t['releaseDecision'] == 'T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION'
    assert '10.7' in t['knownLimitation'] and 'RELEASE_DECISION.json' in t['knownLimitation']
    assert 'post-hoc' in t['releaseNote'] and 'not fresh confirmatory evidence' in t['releaseNote']
    assert not CLAIM.search(json.dumps(t))
    assert qp.resolve_hyperparameters(T2, HP) == qp.resolve_hyperparameters(T2_EXP, HP)


def test_c5_k1_k4_and_experimental_t2_contracts_are_unchanged():
    assert qp.training_contract(qp.C5_CONTRACT)['episodes'] == 50000 and qp.training_contract(qp.C5_CONTRACT)['alphaCoefficient'] == 0.5
    assert qp.training_contract(qp.K1_CONTRACT)['episodes'] == 50000 and qp.training_contract(qp.K1_CONTRACT)['alphaCoefficient'] == 0.1
    for c in K4:
        assert qp.training_contract(c)['episodes'] == 50000
    assert qp.training_contract(T2_EXP)['policyLabel'] == 'T2 Staged (experimental)'


# ------------------------------------------------------------------ worker takes the episodes from the contract
def _worker_request(tmp_path):
    loaded = {'users': []}
    dataset = tmp_path / 'dataset.json'
    dataset.write_text(json.dumps({'datasetSha256': 'a' * 64, 'loadedSha256': _object_digest(loaded), 'loaded': loaded}))
    return {'dataset_id': 'a' * 64, 'dataset_path': str(dataset), 'entry': 'u', 'target': 'g', 'cache_key': 'b' * 64}


@pytest.mark.parametrize('contract,episodes', [(T2, 200000), (qp.C5_CONTRACT, 50000), (qp.K1_CONTRACT, 50000), (K4[0], 50000)])
def test_worker_uses_the_episode_budget_of_the_q_policy_contract(tmp_path, monkeypatch, contract, episodes):
    seen = {}
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', contract)
    monkeypatch.setattr(grounded_v4_worker, 'facts_from_sharphound', lambda data: object())
    monkeypatch.setattr(grounded_v4_worker, 'analyze_demo', lambda *a, **k: seen.update(k) or {'status': 'no_path_within_horizon'})
    grounded_v4_worker.execute(_worker_request(tmp_path), tmp_path)
    assert seen['episodes'] == episodes
    config = yaml.safe_load((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))
    assert config['episodes'] == 50000                                         # the C5 config is unchanged and not used for T2


# ------------------------------------------------------------------ the real Demo analysis trains both phases
@pytest.fixture(scope='module')
def t2_result():
    return demo.analyze_demo(branch(), E, T, dataset_sha256='a' * 64, manifest_seed=7, q_seed=3, hp=HP,
                             episodes=qp.training_contract(T2)['episodes'])


def test_t2_demo_run_does_not_stop_at_the_c5_phase(t2_result):
    assert t2_result['episodes'] == 200000 and t2_result['q_policy_contract'] == T2
    assert t2_result['q_training']['episodes'] == 200000 and t2_result['q_training']['phaseBoundary'] == 50000
    cps = t2_result['q_diagnostics']['checkpoints']
    assert {'50000', '200000'} <= set(cps)
    assert cps['200000']['qSha256'] == t2_result['q_sha256'] != cps['50000']['qSha256']


def test_t2_checkpoint_50k_equals_the_c5_table(t2_result, monkeypatch):
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', qp.C5_CONTRACT)
    c5 = demo.analyze_demo(branch(), E, T, dataset_sha256='a' * 64, manifest_seed=7, q_seed=3, hp=HP, episodes=50000)
    assert t2_result['q_diagnostics']['checkpoints']['50000']['qSha256'] == c5['q_sha256']
    assert c5['q_diagnostics']['checkpoints'].keys() == {'1000', '5000', '10000', '25000', '50000'}   # C5 checkpoints unchanged
    for m in ('dijkstra', 'greedy', 'dp'):
        assert t2_result['metrics'][m] == c5['metrics'][m]
    assert t2_result['metrics']['q']['return'] <= t2_result['metrics']['dp']['return'] + 1e-9


# ------------------------------------------------------------------ cache, API, header, export
def test_the_t2_cache_is_separate_from_c5_k1_k4_and_the_experimental_t2(tmp_path, monkeypatch):
    _, config_sha = _start_env(tmp_path, monkeypatch)
    keys, ids = {}, {}
    for c in (T2, T2_EXP, qp.C5_CONTRACT, qp.K1_CONTRACT, *K4):
        monkeypatch.setattr(grounded_v4_api, 'Q_POLICY_CONTRACT', c)
        ids[c] = grounded_v4_api.demo_contract_identity()
        keys[c] = grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                                      config_sha256=config_sha, source_sha256='b' * 64)
    assert len(set(keys.values())) == 7
    assert ids[T2]['q_policy_contract'] == T2 and ids[T2]['q_training']['episodes'] == 200000


def test_start_job_records_the_t2_contract_and_200k_episodes(tmp_path, monkeypatch):
    monkeypatch.setattr(grounded_v4_api, '_store_root', lambda: tmp_path)
    monkeypatch.setattr(grounded_v4_api, '_read_dataset', lambda dataset: {'loaded': {}})
    monkeypatch.setattr(grounded_v4_api, 'facts_from_sharphound', lambda loaded: make_base().gpo_facts)
    monkeypatch.setattr(grounded_v4_api, '_source_digest', lambda: 'b' * 64)
    monkeypatch.setattr(grounded_v4_api, '_spawn_worker', lambda directory: None)
    res = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    request = json.loads((tmp_path / 'jobs' / res['analysisId'] / 'request.json').read_text())
    assert request['episodes'] == 200000 and request['q_policy_contract'] == T2
    assert request['q_training']['policyLabel'] == 'T2 Staged' and request['q_training']['episodes'] == 200000


def test_header_history_and_exports_show_t2(tmp_path, monkeypatch, t2_result):
    job = '7' * 32
    _store(tmp_path, monkeypatch, job, t2_result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'q_policy_contract': T2,
                                                   'q_training': qp.training_contract(T2), 'episodes': 200000})
    row = grounded_v4_api.status(job)
    view = row['task']['qTraining']
    assert (view['policyLabel'], view['episodes'], view['validation'], view['provenance']) == \
        ('T2 Staged', 200000, 'development-frozen, no fresh confirmatory holdout', 'stored')
    assert '10.7' in view['knownLimitation'] and view['releaseDecision'] == 'T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION'
    j = grounded_v4_api.export(job, 'json')
    assert (j['q_policy_label'], j['q_schedule'], j['phase_boundary'], j['total_episodes'], j['validation_status']) == \
        ('T2 Staged', qs.SCHEDULE, 50000, 200000, 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT')
    assert j['release_decision'] == 'T2_DEMO_ENGINEERING_RELEASE_WITH_LIMITATION' and '10.7' in j['known_limitation']
    for fmt in ('csv', 'md'):
        body = grounded_v4_api.export(job, fmt).body.decode('utf8')
        assert 'T2 Staged' in body and T2 in body and not CLAIM.search(body)


@pytest.mark.parametrize('contract,label', [(qp.C5_CONTRACT, 'C5 legacy · 0.5/sqrt(n)'), (qp.K1_CONTRACT, 'K1'),
                                            (K4[0], 'K4-A Hybrid (experimental)')])
def test_historical_jobs_still_open_with_their_own_policy(tmp_path, monkeypatch, contract, label):
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', contract)
    result = demo.analyze_demo(branch(), E, T, dataset_sha256='a' * 64, manifest_seed=7, q_seed=3, hp=HP, episodes=30)
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', T2)
    if contract == qp.C5_CONTRACT:
        result = {k: v for k, v in result.items() if k != 'q_training'}
    job = '8' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'q_policy_contract': contract})
    directory = tmp_path / 'jobs' / job
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    row = grounded_v4_api.status(job)
    assert row['status'] == 'completed' and row['task']['qTraining']['policyLabel'] == label
    assert grounded_v4_api.export(job, 'json')['q_policy_label'] == label
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before


# ------------------------------------------------------------------ the 615 stay C5
def test_the_615_registered_runs_stay_c5():
    from rladpath.api.goal_a_v4_integrity import verify_release
    v = verify_release()
    assert v.get('ok', True) and v.get('run_count') == 615
    research = (CODE_ROOT / 'src/rladpath/env/goal_a_v4/analysis.py').read_text(encoding='utf8')
    assert 'grounded_v4_demo_analysis' not in research and 'q_trainer_staged' not in research and 'grounded_v4_q_policy' not in research
    config = yaml.safe_load((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))
    assert config['hyper_parameters']['alpha'] == 0.5 and config['episodes'] == 50000

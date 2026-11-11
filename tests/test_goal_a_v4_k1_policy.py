"""K1 Demo integration (rl_goal_a_v4_k1_demo_integration_v1): new Demo jobs train with the development-frozen K1 Q policy
(C5 hyper-parameters with the visit-schedule coefficient 0.5 -> 0.1, i.e. alpha_n = 0.1 / sqrt(n)), on the unchanged C5
Frozen reward, H = 8 and the four-method set. C5 stays readable as the legacy contract; historical jobs are never rewritten.
Synthetic fixtures, plus one ADSynth development task (tracked dataset) to reproduce a frozen K1 Q SHA."""
import hashlib
import json
import math
import re
from pathlib import Path

import pytest
import yaml
from fastapi import HTTPException

from rladpath.api import grounded_v4_api, grounded_v4_worker
from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.api import grounded_v4_q_policy as qp
from rladpath.env.goal_a_v3 import exact
from rladpath.paths import CODE_ROOT
from rladpath.training import q_trainer
from rladpath.training.grounded_telemetry_v2 import q_sha256
from goal_a_v4_demo_fixtures import E, T, branch, chain
from test_goal_a_v4_demo_fixed_h8 import HP, _VERIFIED, _start_env, _store, _write_cache, run
from test_goal_a_v4_gpo import S, make_base
from test_goal_a_v4_q_policy import env_of

K1 = 'goal-a-v4-demo-q-policy-k1-v1'
C5 = 'goal-a-v4-demo-q-policy-c5-v1'
PLAN = 'outputs/review3/rl_goal_a_v4_final_technical_closure_v1/DEVELOPMENT_PLAN.json'
PLAN_SHA = '1a57b4cad0cbeb0e676f7ed737beea77ca86baad1c1f8696ddca3d9f88835706'
FROZEN = yaml.safe_load((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))
FOUR = ['q', 'dijkstra', 'greedy', 'dp']
@pytest.fixture(autouse=True)
def _k1_contract(monkeypatch):
    """K1 is an experimental contract since rl_goal_a_v4_k4_hybrid_v1 (NO_HYBRID_PROMOTION returned the Demo default to C5).
    These tests exercise K1 jobs, so they pin the K1 contract in the analysis and the API; the default is tested in
    test_goal_a_v4_k4_hybrid.py."""
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', K1)
    monkeypatch.setattr(grounded_v4_api, 'Q_POLICY_CONTRACT', K1)


FIXED_ALPHA = re.compile(r'fixed[ _-]*(?:learning[ _-]*rate|alpha|step)|(?:alpha|learning[ _-]*rate)[ _-]*(?:is[ _-]*)?fixed', re.I)


# ------------------------------------------------------------------ 1-3, 6: the contract and the effective learning rate
@pytest.mark.parametrize('n,expected', [(1, 0.5), (25, 0.1), (100, 0.05)])
def test_c5_effective_alpha_is_half_over_root_visit_count(n, expected):
    assert qp.effective_alpha(C5, n) == pytest.approx(expected, abs=1e-15)


@pytest.mark.parametrize('n,expected', [(1, 0.1), (25, 0.02), (100, 0.01)])
def test_k1_effective_alpha_is_a_tenth_over_root_visit_count(n, expected):
    assert qp.effective_alpha(K1, n) == pytest.approx(expected, abs=1e-15)


def test_effective_alpha_is_exactly_the_locked_trainer_formula():
    """The locked trainer computes rate = alpha / sqrt(visits[(state, action)]) for alpha_schedule 'visit'."""
    source = Path(q_trainer.__file__).read_text(encoding='utf8')
    assert "rate = alpha if alpha_schedule == 'fixed' else alpha / math.sqrt(visits[(s_key, action)])" in source
    for contract in (C5, K1):
        hp = qp.resolve_hyperparameters(contract, FROZEN['hyper_parameters'])
        for n in (1, 2, 7, 25, 100, 10_063):
            assert qp.effective_alpha(contract, n) == hp['alpha'] / math.sqrt(n)


def test_k1_contract_declares_its_frozen_provenance_and_keeps_the_visit_schedule():
    assert qp.K1_CONTRACT == K1 and qp.C5_CONTRACT == C5
    k = qp.training_contract(K1)
    assert k['rewardContract'] == 'C5 Frozen' and k['alphaCoefficient'] == 0.1 and k['alphaSchedule'] == 'visit'
    assert k['effectiveAlphaFormula'] == '0.1 / sqrt(visit_count)' and k['episodes'] == 50000
    assert k['validationStatus'] == 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT' and k['frozenCandidate'] == 'K1'
    assert k['sourcePlan'] == PLAN and k['sourcePlanSha256'] == PLAN_SHA
    c = qp.training_contract(C5)
    assert c['alphaCoefficient'] == 0.5 and c['alphaSchedule'] == 'visit' and c['effectiveAlphaFormula'] == '0.5 / sqrt(visit_count)'
    assert c['rewardContract'] == 'C5 Frozen'
    # the copy cannot change the module's contract
    k['alphaCoefficient'] = 9
    assert qp.training_contract(K1)['alphaCoefficient'] == 0.1


def test_the_c5_inference_contract_is_unchanged_and_k1_uses_the_same_inference():
    assert qp.CONTRACTS[C5] == {
        'trainingFilter': qp.FILTER_C5, 'filter': qp.FILTER_C5,
        'actionSource': 'training view: goal-filtered real legal actions (never a failed edge) + STOP when the env allows it',
        'untriedActions': 'zero_default: a legal action without an update has Q = 0.0 (row default)',
        'unseenStateFallback': 'smallest_action_id over the same action set',
        'tieBreak': 'smallest action id', 'stop': 'STOP is a candidate; Q(STOP) is its row value (0.0 if absent)'}
    assert qp.CONTRACTS[K1] == qp.CONTRACTS[C5]


def test_resolver_copies_overrides_only_alpha_and_never_mutates_its_input():
    frozen = FROZEN['hyper_parameters']
    before = json.dumps(frozen, sort_keys=True)
    c5 = qp.resolve_hyperparameters(C5, frozen)
    k1 = qp.resolve_hyperparameters(K1, frozen)
    assert json.dumps(frozen, sort_keys=True) == before
    assert c5 == frozen and c5 is not frozen and c5['alpha'] == 0.5
    assert k1['alpha'] == 0.1 and k1['alpha_schedule'] == 'visit'
    assert {k: v for k, v in k1.items() if k != 'alpha'} == {k: v for k, v in frozen.items() if k != 'alpha'}
    assert [k for k in frozen if repr(frozen[k]) != repr(k1[k])] == ['alpha']   # value- and type-identical elsewhere
    k1['gamma'] = 0.0
    assert qp.resolve_hyperparameters(K1, frozen)['gamma'] == 1.0


def test_resolver_fails_closed_on_anything_but_the_frozen_c5_hyper_parameters():
    for bad in ({**HP, 'alpha': 0.1}, {**HP, 'alpha_schedule': 'fixed'}, {**HP, 'epsilon_min': 0.3}, {k: v for k, v in HP.items() if k != 'gamma'}):
        with pytest.raises(ValueError):
            qp.resolve_hyperparameters(K1, bad)
    with pytest.raises(KeyError):
        qp.resolve_hyperparameters('goal-a-v4-demo-q-policy-unknown', HP)


def test_the_frozen_config_still_has_the_c5_values_and_the_k1_episode_count():
    assert FROZEN['hyper_parameters'] == qp.C5_FROZEN_HYPERPARAMETERS == HP
    assert FROZEN['episodes'] == qp.training_contract(K1)['episodes'] == 50000


# ------------------------------------------------------------------ 4-5: new Demo jobs train K1
def test_k1_jobs_use_the_k1_contract():
    assert demo.Q_POLICY_CONTRACT == K1 == grounded_v4_api.Q_POLICY_CONTRACT     # pinned by the fixture
    result = run(branch())
    assert result['q_policy_contract'] == K1 and result['q_diagnostics']['policyContract'] == K1
    t = result['q_training']
    assert t['policyContract'] == K1 and t['alphaCoefficient'] == 0.1 and t['alphaSchedule'] == 'visit'
    assert t['hyperParameters'] == {**HP, 'alpha': 0.1} and t['episodes'] == result['episodes']
    assert result['reward_contract'] == 'C5 Frozen' and result['horizon'] == 8 and result['methods'] == FOUR


def _spy(monkeypatch):
    calls = []
    real = qp.locked_trainer.train_q_learning

    def spy(view, seeds, **kw):
        calls.append(kw)
        return real(view, seeds, **kw)
    monkeypatch.setattr(qp.locked_trainer, 'train_q_learning', spy)
    return calls


def test_the_trainer_of_a_new_job_receives_alpha_0_1_with_the_visit_schedule(monkeypatch):
    calls = _spy(monkeypatch)
    run(branch())
    assert len(calls) == 1
    kw = calls[0]
    assert kw['alpha'] == 0.1 and kw['alpha_schedule'] == 'visit'
    assert {k: kw[k] for k in HP if k != 'alpha'} == {k: v for k, v in HP.items() if k != 'alpha'}
    assert kw['rng_protocol'] == 'split-v1' and kw['state_representation'] == 'decision-v3'


def test_the_worker_trains_k1_from_the_frozen_c5_config(tmp_path, monkeypatch):
    """The real worker path (frozen C5 config file -> analyze_demo -> locked trainer), with a short episode budget."""
    calls = _spy(monkeypatch)
    config = yaml.safe_load((CODE_ROOT / 'configs/grounded_v2_c5_freeze.yaml').read_text(encoding='utf8'))
    config['episodes'] = 10
    (tmp_path / 'configs').mkdir()
    (tmp_path / 'configs/grounded_v2_c5_freeze.yaml').write_text(yaml.safe_dump(config))
    loaded = {'users': []}
    (tmp_path / 'dataset.json').write_text(json.dumps({'datasetSha256': 'a' * 64, 'loadedSha256': grounded_v4_api._object_digest(loaded), 'loaded': loaded}))
    monkeypatch.setattr(grounded_v4_worker, 'CODE_ROOT', tmp_path)
    monkeypatch.setattr(grounded_v4_worker, 'facts_from_sharphound', lambda data: make_base().gpo_facts)
    result = grounded_v4_worker.execute({'dataset_id': 'a' * 64, 'dataset_path': str(tmp_path / 'dataset.json'), 'entry': S['entry'],
                                         'target': S['target'], 'cache_key': 'b' * 64}, tmp_path)
    assert result['status'] == 'complete' and result['q_policy_contract'] == K1
    assert [c['alpha'] for c in calls] == [0.1] and calls[0]['alpha_schedule'] == 'visit'
    assert result['q_training']['hyperParameters']['alpha'] == 0.1


# ------------------------------------------------------------------ 7: the reward is the C5 Frozen reward, byte for byte
REWARD_SET = ['configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml',
              'src/rladpath/env/reward_grounded_v2.py', 'src/rladpath/env/reward_reference.py',
              'src/rladpath/env/reward_reference_exact.py', 'src/rladpath/env/reward_reference_fast_eval.py',
              'src/rladpath/env/grounded_transition_v2.py', 'src/rladpath/env/attack_path_env.py',
              'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/env/goal_a_v3/exact.py',
              'src/rladpath/env/goal_a_v3/model.py', 'src/rladpath/env/goal_a_v4/task_profiles.py',
              'src/rladpath/training/q_trainer.py', 'src/rladpath/training/q_trainer_counted.py',
              'src/rladpath/training/grounded_q_trainer_v2.py', 'src/rladpath/training/state_keys.py',
              'src/rladpath/actions/action_model.py']
# Digest of the 17 reward / C5 / transition / evaluator / trainer files of INTEGRITY_BEFORE (closure v1), with CRLF read as
# LF so that a clean checkout with core.autocrlf=true gives the same value.
REWARD_DIGEST_LF = '9122ebd6f4611d6b9844b30ffa4627d8b1e665618d6c942b3c9ae3bf80db606f'


def test_the_reward_sources_are_unchanged():
    files = {p: hashlib.sha256((CODE_ROOT / p).read_bytes().replace(b'\r\n', b'\n')).hexdigest() for p in REWARD_SET}
    assert hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() == REWARD_DIGEST_LF


def test_k1_changes_only_q_learning_the_reward_and_every_baseline_are_identical(monkeypatch):
    k1 = run(branch())
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', C5)
    c5 = run(branch())
    assert c5['q_policy_contract'] == C5 and c5['q_training']['hyperParameters']['alpha'] == 0.5
    for m in ('dijkstra', 'greedy', 'dp'):
        assert k1['metrics'][m] == c5['metrics'][m]
    assert k1['manifest_sha256'] == c5['manifest_sha256'] and k1['model_sha256'] == c5['model_sha256']
    assert k1['method_environment'] == c5['method_environment']
    assert k1['choke_verification']['baseline'] == c5['choke_verification']['baseline']


# ------------------------------------------------------------------ 8: reproduces a frozen K1 development run
ADSYNTH = CODE_ROOT / 'datasets/ad_final_adsynth_v2.jsonl'
ADSYNTH_SHA = '5859eabef9403d5a201e91fcb2fadd5a06e70e4170daf357fc470aac076898b7'
# Development task D09 (DEVELOPMENT_SET.csv of qpolicy_v2), candidate K1, seed 2: logs/runs/dev_shard*.jsonl of the closure.
D09 = ('S-1-5-21-883232822-274137685-4173207997-1013', 'S-1-5-21-883232822-274137685-4173207997-512')
D09_K1_SEED2_Q_SHA = 'e71a00d7dc2232c6240d32207bd84cc488b31067c2f4825b3f8066152cefea5f'
D09_K1_SEED2_RETURN = 65.27923351354652


def test_the_k1_contract_reproduces_a_frozen_k1_development_run_bit_for_bit():
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
    from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
    facts, _ = facts_from_adsynth(ADSYNTH)
    task = build_research_task(facts, *D09, dataset_sha256=ADSYNTH_SHA, profile=FULL_PROFILE, manifest_seed=20261104)
    assert task['status'] == 'valid' and task['horizon'] == 8
    env = make_env(facts, *D09, task)
    hp = qp.resolve_hyperparameters(K1, FROZEN['hyper_parameters'])
    table, _ = qp.train(env, 2, hp, qp.training_contract(K1)['episodes'], filter_mode=qp.CONTRACTS[K1]['trainingFilter'])
    assert q_sha256(table) == D09_K1_SEED2_Q_SHA
    m = exact.evaluate(env, qp.make_policy(env, table, K1))
    assert m['return'] == D09_K1_SEED2_RETURN and m['return'] <= exact.solve(env)['value'] + 1e-9


# ------------------------------------------------------------------ 9-11: cache separation and sharing
def _key(config_sha):
    return grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                               config_sha256=config_sha, source_sha256='b' * 64)


def test_the_cache_identity_pins_policy_reward_method_set_horizon_and_training():
    identity = grounded_v4_api.demo_contract_identity()
    assert identity['q_policy_contract'] == K1 and identity['reward_contract'] == 'C5 Frozen'
    assert identity['method_set_contract'] == 'goal-a-v4-demo-four-method-v1' and identity['horizon'] == 8
    assert identity['q_training'] == {'alphaCoefficient': 0.1, 'alphaSchedule': 'visit', 'episodes': 50000}
    assert 'selection_mode' not in json.dumps(identity) and 'selectionMode' not in json.dumps(identity)
    assert 'src/rladpath/api/grounded_v4_q_policy.py' in Path(grounded_v4_api.__file__).read_text(encoding='utf8')


def test_a_c5_cache_entry_is_never_a_hit_for_a_k1_job(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    k1_key = _key(config_sha)
    monkeypatch.setattr(grounded_v4_api, 'Q_POLICY_CONTRACT', C5)
    c5_key = _key(config_sha)
    assert c5_key != k1_key
    _write_cache(tmp_path, c5_key, {'cache_key': c5_key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
                                    'method_set_contract': demo.METHOD_SET_CONTRACT, 'q_policy_contract': C5, **_VERIFIED,
                                    'metrics': {m: {'return': 1.0} for m in FOUR}, 'witness': [], 'actions': {}})
    monkeypatch.setattr(grounded_v4_api, 'Q_POLICY_CONTRACT', K1)
    res = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert res['cache'] == 'miss' and spawned == [res['analysisId']]
    assert json.loads((tmp_path / 'jobs' / res['analysisId'] / 'request.json').read_text())['q_policy_contract'] == K1


def test_a_c5_result_under_the_k1_key_fails_closed(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = _key(config_sha)
    _write_cache(tmp_path, key, {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
                                 'method_set_contract': demo.METHOD_SET_CONTRACT, 'q_policy_contract': C5, **_VERIFIED,
                                 'metrics': {m: {} for m in FOUR}})
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target']))
    assert error.value.detail == {'code': 'cache_corrupt', 'reason': 'q_policy_contract_mismatch'} and spawned == []


def _k1_result(key):
    return {'cache_key': key, 'status': 'complete', 'horizon': 8, 'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
            'method_set_contract': demo.METHOD_SET_CONTRACT, 'q_policy_contract': K1, 'reward_contract': 'C5 Frozen',
            'q_training': {**qp.training_contract(K1), 'hyperParameters': {**HP, 'alpha': 0.1}, 'episodes': 50000},
            **_VERIFIED, 'metrics': {m: {'return': 1.0} for m in FOUR}, 'witness': [], 'actions': {}}


def test_a_k1_job_misses_first_then_hits_and_automatic_and_manual_share_the_scientific_cache(tmp_path, monkeypatch):
    spawned, config_sha = _start_env(tmp_path, monkeypatch)
    key = _key(config_sha)
    first = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                   selectionMode='auto', selectionProfile='ACL_PROFILE'))
    assert first['cache'] == 'miss' and spawned == [first['analysisId']]
    request = json.loads((tmp_path / 'jobs' / first['analysisId'] / 'request.json').read_text())
    assert request['cache_key'] == key and request['q_policy_contract'] == K1 and request['q_training']['alphaCoefficient'] == 0.1
    _write_cache(tmp_path, key, _k1_result(key))
    grounded_v4_api._WORKERS.clear()
    second = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                    selectionMode='auto', selectionProfile='ACL_PROFILE'))
    third = grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId='a' * 64, entry=S['entry'], target=S['target'],
                                                                   selectionMode='manual', selectionProfile='ACL_PROFILE'))
    assert second['cache'] == third['cache'] == 'hit' and spawned == [first['analysisId']]
    for res, mode in ((second, 'auto'), (third, 'manual')):
        task = grounded_v4_api.status(res['analysisId'])['task']
        assert task['selectionMode'] == mode and task['qPolicyContract'] == K1 and task['qTraining']['policyLabel'] == 'K1'


# ------------------------------------------------------------------ 12-14: historical jobs, API, UI text and exports
def _historical(tmp_path, monkeypatch, job, contract):
    current = run(branch())
    stored = {k: v for k, v in current.items() if k not in ('q_training', 'reward_contract')}
    if contract:
        stored['q_policy_contract'] = contract
    else:
        stored.pop('q_policy_contract')
    _store(tmp_path, monkeypatch, job, stored, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
                                                 'method_set_contract': demo.METHOD_SET_CONTRACT,
                                                 **({'q_policy_contract': contract} if contract else {})})
    return tmp_path / 'jobs' / job


@pytest.mark.parametrize('contract', [C5, None])
def test_a_historical_c5_job_still_opens_as_c5_legacy_and_is_never_rewritten(tmp_path, monkeypatch, contract):
    directory = _historical(tmp_path, monkeypatch, '6' * 32, contract)
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    row = grounded_v4_api.status('6' * 32)
    assert row['status'] == 'completed'
    q = row['task']['qTraining']
    assert q['policyLabel'] == 'C5 legacy · 0.5/sqrt(n)' and q['rewardLabel'] == 'C5 Frozen'
    assert q['effectiveAlphaFormula'] == '0.5 / sqrt(visit_count)' and q['alphaCoefficient'] == 0.5
    assert q['provenance'] == 'derived: historical job without a stored training contract'
    body = grounded_v4_api.export('6' * 32, 'json')
    assert body['q_policy_label'] == 'C5 legacy · 0.5/sqrt(n)' and body['reward_contract'] == 'C5 Frozen'
    assert body['learning_rate'] == '0.5 / sqrt(visit count)'
    grounded_v4_api.export('6' * 32, 'md')
    grounded_v4_api.export('6' * 32, 'csv')
    grounded_v4_api.history()
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before


def test_api_and_every_export_of_a_k1_job_carry_the_contract_and_the_alpha_formula(tmp_path, monkeypatch):
    result = run(branch())
    job = '7' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION,
                                                 'method_set_contract': demo.METHOD_SET_CONTRACT, 'q_policy_contract': K1,
                                                 'q_training': qp.training_contract(K1)})
    q = grounded_v4_api.status(job)['task']['qTraining']
    assert (q['policyLabel'], q['rewardLabel'], q['learningRate'], q['episodes'], q['validation']) == (
        'K1', 'C5 Frozen', '0.1 / sqrt(visit count)', result['episodes'], 'Development-frozen; no fresh confirmatory holdout')
    assert q['provenance'] == 'stored'
    body = grounded_v4_api.export(job, 'json')
    assert body['q_policy_contract'] == K1 and body['q_training']['alphaCoefficient'] == 0.1
    assert (body['q_policy_label'], body['reward_contract'], body['learning_rate'], body['validation_status']) == (
        'K1', 'C5 Frozen', '0.1 / sqrt(visit count)', 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT')
    csv = grounded_v4_api.export(job, 'csv').body.decode()
    header, first = csv.splitlines()[0].split(','), csv.splitlines()[1].split(',')
    for col, value in (('q_policy_contract', K1), ('q_policy_label', 'K1'), ('reward_contract', 'C5 Frozen'),
                       ('learning_rate', '0.1 / sqrt(visit count)'), ('validation_status', 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT')):
        assert first[header.index(col)] == value
    md = grounded_v4_api.export(job, 'md').body.decode()
    for line in (f'| q_policy_contract | `{K1}` |', '| q_policy_label | `K1` |', '| reward_contract | `C5 Frozen` |',
                 '| learning_rate | `0.1 / sqrt(visit count)` |', '| validation_status | `DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT` |'):
        assert line in md
    for text in (json.dumps(body), csv, md):
        assert not FIXED_ALPHA.search(text)


def test_no_source_or_export_text_calls_the_k1_learning_rate_fixed():
    for module in (qp, demo, grounded_v4_api):
        text = Path(module.__file__).read_text(encoding='utf8')
        assert not FIXED_ALPHA.search(text), module.__name__
    assert not FIXED_ALPHA.search(json.dumps(qp.training_contract(K1)))


# ------------------------------------------------------------------ 15-16: Q <= DP, instrumentation-neutral
@pytest.mark.parametrize('facts', [branch(), chain(2), chain(3)])
def test_k1_q_never_exceeds_dp(facts):
    result = run(facts, episodes=60)
    assert result['metrics']['q']['return'] <= result['metrics']['dp']['return'] + 1e-9


def test_k1_instrumentation_on_or_off_gives_the_same_q_table():
    env = env_of(branch())
    hp = qp.resolve_hyperparameters(K1, HP)
    plain, _ = q_trainer.train_q_learning(qp.DemoTrainView(env), [3], episodes_per_seed=120, rng_protocol='split-v1',
                                          state_representation='decision-v3', **{k: hp[k] for k in HP})
    off, _ = qp.train(env, 3, hp, 120, filter_mode='c5')
    on, tel = qp.train(env, 3, hp, 120, filter_mode='c5', checkpoints=(10, 60, 120))
    assert q_sha256(plain) == q_sha256(off) == q_sha256(on) == q_sha256(tel['checkpoints'][120])
    c5, _ = qp.train(env, 3, HP, 120, filter_mode='c5')
    assert q_sha256(c5) != q_sha256(on)   # the coefficient really reaches the trainer

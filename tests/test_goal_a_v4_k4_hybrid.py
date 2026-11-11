"""K4 Hybrid (rl_goal_a_v4_k4_hybrid_v1, PREREGISTERED_PLAN.json): schedule hybrid-c5-k1-v1,
alpha_n = (0.1 + 0.4 / (1 + n / N0)) / sqrt(n) on the C5 shared update count. The locked trainers are not edited; the hybrid
trainer re-implements their c5_shared path and must reproduce C5 / K1 bit for bit with schedule 'visit'. Synthetic fixtures,
plus the tracked ADSynth development task D09 for frozen Q SHAs."""
import json
import math
import random
import re
from pathlib import Path

import pytest

from rladpath.api import grounded_v4_api
from rladpath.api import grounded_v4_demo_analysis as demo
from rladpath.api import grounded_v4_q_policy as qp
from rladpath.env.goal_a_v3 import exact
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID
from rladpath.paths import CODE_ROOT
from rladpath.training import q_trainer
from rladpath.training import q_trainer_hybrid as qh
from rladpath.training.grounded_telemetry_v2 import q_sha256
from goal_a_v4_demo_fixtures import branch, chain
from test_goal_a_v4_demo_fixed_h8 import HP, _start_env, _store, run
from test_goal_a_v4_gpo import S
from test_goal_a_v4_k1_policy import ADSYNTH, ADSYNTH_SHA, D09, D09_K1_SEED2_Q_SHA, REWARD_DIGEST_LF, REWARD_SET
from test_goal_a_v4_q_policy import env_of

N0S = {'K4-A': 100, 'K4-B': 500, 'K4-C': 2000}
EXP = {'K4-A': 'goal-a-v4-demo-q-policy-exp-k4-a', 'K4-B': 'goal-a-v4-demo-q-policy-exp-k4-b', 'K4-C': 'goal-a-v4-demo-q-policy-exp-k4-c'}
SCHEDULE = 'hybrid-c5-k1-v1'
# Closure development evidence (logs/runs/dev_shard*.jsonl): D09, seed 2, K0 (= C5, locked trainer).
D09_C5_SEED2_Q_SHA = 'b9a11c6efed33b13c4ed966ba61ac3cf1980c6b80de1f08e2ef05a7e0c8abfbb'


def formula(n, n0):
    return (0.1 + 0.4 / (1.0 + n / n0)) / math.sqrt(n)


# ------------------------------------------------------------------ 1-4: the pure step-size function
@pytest.mark.parametrize('n0', [100, 500, 2000])
@pytest.mark.parametrize('n', [1, 25, 100, 1000, 7700])
def test_hybrid_alpha_is_the_locked_formula(n, n0):
    assert qh.SCHEDULE == SCHEDULE
    assert qh.hybrid_alpha(n, n0) == formula(n, n0)
    assert qh.hybrid_alpha(n, n0) == qh.hybrid_alpha(n, n0)          # deterministic


def test_hybrid_alpha_literal_values():
    assert qh.hybrid_alpha(1, 100) == pytest.approx(0.1 + 0.4 / 1.01, abs=1e-15)
    assert qh.hybrid_alpha(100, 100) == pytest.approx(0.3 / 10, abs=1e-15)
    assert qh.hybrid_alpha(7700, 2000) == pytest.approx((0.1 + 0.4 / (1 + 3.85)) / math.sqrt(7700), abs=1e-15)


@pytest.mark.parametrize('n0', [100, 500, 2000])
def test_k1_le_k4_le_c5_at_the_same_count(n0):
    for n in list(range(1, 3000)) + [7700, 10 ** 5, 10 ** 7]:
        k1, k4, c5 = 0.1 / math.sqrt(n), qh.hybrid_alpha(n, n0), 0.5 / math.sqrt(n)
        assert k1 <= k4 <= c5


@pytest.mark.parametrize('n0', [100, 500, 2000])
def test_small_counts_are_closer_to_c5_and_large_counts_tend_to_k1(n0):
    for n in range(1, n0):                                   # coefficient > 0.3 exactly when n < N0
        k4 = qh.hybrid_alpha(n, n0)
        assert abs(k4 - 0.5 / math.sqrt(n)) < abs(k4 - 0.1 / math.sqrt(n))
    for factor in (10 ** 3, 10 ** 6):
        n = factor * n0
        coefficient = qh.hybrid_alpha(n, n0) * math.sqrt(n)
        assert 0.1 < coefficient <= 0.1 + 0.4 / factor + 1e-15


@pytest.mark.parametrize('n,n0', [(0, 100), (-1, 100), (1.5, 100), (True, 100), (1, 0), (1, -5), (1, float('inf')), (1, float('nan'))])
def test_hybrid_alpha_rejects_invalid_counts_and_n0(n, n0):
    with pytest.raises(ValueError):
        qh.hybrid_alpha(n, n0)


def test_hybrid_alpha_reads_no_global_state():
    import ast
    tree = ast.parse(Path(qh.__file__).read_text(encoding='utf8'))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'hybrid_alpha')
    assert not [n for n in ast.walk(fn) if isinstance(n, (ast.Global, ast.Nonlocal))]
    names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    assert names <= {'visit_count', 'transition_n0', 'math', 'bool', 'int', 'float', 'isinstance', 'ValueError', 'type'}


# ------------------------------------------------------------------ 5-6, 9: C5 / K1 unchanged; same RNG consumption
def _kw(hp, n0=None):
    return dict(alpha=hp.get('alpha', 0.5), gamma=hp['gamma'], epsilon_start=hp['epsilon_start'], epsilon_min=hp['epsilon_min'],
                epsilon_decay=hp['epsilon_decay'], alpha_schedule=hp['alpha_schedule'], transition_n0=n0, exploration=hp['exploration'],
                reverse_episode_replay=hp['reverse_episode_replay'], reverse_replay_passes=hp['reverse_replay_passes'])


@pytest.mark.parametrize('alpha', [0.5, 0.1])
@pytest.mark.parametrize('facts_fn', [branch, lambda: chain(3)])
def test_hybrid_trainer_with_visit_reproduces_the_locked_trainer_bit_for_bit(alpha, facts_fn):
    env = env_of(facts_fn())
    hp = {**HP, 'alpha': alpha}
    locked, _ = qp.train(env, 3, hp, 300, filter_mode='c5')                       # locked q_trainer (C5 / K1 path)
    view = qp.DemoTrainView(env, 'c5')
    hybrid, _ = qh.train_hybrid(view, 3, episodes=300, **_kw(hp))
    assert q_sha256(hybrid) == q_sha256(locked)


def _d09_env():
    from rladpath.env.goal_a_v4.facts import facts_from_adsynth
    from rladpath.env.goal_a_v4.mdp import build_research_task, make_env
    from rladpath.env.goal_a_v4.task_profiles import FULL_PROFILE
    facts, _ = facts_from_adsynth(ADSYNTH)
    task = build_research_task(facts, *D09, dataset_sha256=ADSYNTH_SHA, profile=FULL_PROFILE, manifest_seed=20261104)
    return make_env(facts, *D09, task)


def test_hybrid_trainer_with_visit_reproduces_the_frozen_c5_and_k1_development_q_sha():
    env = _d09_env()
    for alpha, expected in ((0.5, D09_C5_SEED2_Q_SHA), (0.1, D09_K1_SEED2_Q_SHA)):
        table, _ = qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 2, episodes=50000, **_kw({**HP, 'alpha': alpha}))
        assert q_sha256(table) == expected, alpha


class _Counting(random.Random):
    draws = {}

    def __init__(self, seed=None):
        self._name = str(seed)
        super().__init__(seed)

    def random(self):
        _Counting.draws[self._name] = _Counting.draws.get(self._name, 0) + 1
        return super().random()

    def choice(self, seq):
        _Counting.draws[self._name + ':choice'] = _Counting.draws.get(self._name + ':choice', 0) + 1
        return super().choice(seq)


def test_hybrid_trainer_consumes_the_same_rng_draws_as_the_locked_trainer(monkeypatch):
    env = env_of(branch())
    monkeypatch.setattr(random, 'Random', _Counting)
    _Counting.draws = {}
    qp.train(env, 5, HP, 200, filter_mode='c5')
    locked = dict(_Counting.draws)
    _Counting.draws = {}
    qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 5, episodes=200, **_kw(HP))
    assert locked and _Counting.draws == locked


# ------------------------------------------------------------------ 7-8: instrumentation and the shared count
def test_k4_instrumentation_on_or_off_gives_the_same_q_sha():
    env = env_of(branch())
    hp = qp.resolve_hyperparameters(EXP['K4-B'], HP)
    off, _ = qp.train(env, 3, hp, 200, filter_mode='c5')
    on, tel = qp.train(env, 3, hp, 200, filter_mode='c5', checkpoints=(50, 200))
    plain, _ = qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 3, episodes=200, **_kw(hp, 500))
    assert q_sha256(off) == q_sha256(on) == q_sha256(plain) == q_sha256(tel['checkpoints'][200])
    c5, _ = qp.train(env, 3, HP, 200, filter_mode='c5')
    assert q_sha256(c5) != q_sha256(on)                      # the schedule really reaches the trainer


def test_reverse_replay_uses_the_shared_count(monkeypatch):
    env = env_of(chain(3))
    seen = []
    real = qh.hybrid_alpha

    def spy(n, n0):
        seen.append(n)
        return real(n, n0)
    monkeypatch.setattr(qh, 'hybrid_alpha', spy)
    monkeypatch.setattr(qh, 'alpha_telemetry', lambda *a, **k: {})   # count only the training updates' step sizes
    _, tel = qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 1, episodes=40, **_kw({**HP, 'alpha_schedule': SCHEDULE}, 100))
    assert tel['counter_mode'] == 'c5_shared' and tel['exploration_counts'] is tel['lr_counts']
    assert tel['online_q_updates'] > 0 and tel['replay_q_updates'] > 0
    assert sum(tel['lr_counts'].values()) == tel['online_q_updates'] + tel['replay_q_updates'] == len(seen)
    # every count value 1..final appears exactly once per pair: replay continues the online counter, it never restarts
    assert sorted(seen) == sorted(k for v in tel['lr_counts'].values() for k in range(1, v + 1))


def test_the_trainer_validates_schedule_and_n0():
    env = env_of(branch())
    with pytest.raises(ValueError):
        qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 1, episodes=5, **_kw({**HP, 'alpha_schedule': SCHEDULE}, None))
    with pytest.raises(ValueError):
        qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 1, episodes=5, **_kw(HP, 100))
    with pytest.raises(ValueError):
        qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 1, episodes=5, **_kw({**HP, 'alpha_schedule': 'fixed'}))


def test_alpha_telemetry_describes_the_final_counts():
    env = env_of(branch())
    _, tel = qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 1, episodes=120, **_kw({**HP, 'alpha_schedule': SCHEDULE}, 100))
    a = qh.alpha_telemetry(tel['lr_counts'], SCHEDULE, 100)
    alphas = sorted(qh.hybrid_alpha(n, 100) for n in tel['lr_counts'].values() if n > 0)
    assert a['schedule'] == SCHEDULE and a['transitionN0'] == 100 and a['pairs'] == len(alphas)
    assert a['min'] == alphas[0] and a['max'] == alphas[-1] and a['median'] == pytest.approx(alphas[len(alphas) // 2] if len(alphas) % 2 else (alphas[len(alphas) // 2 - 1] + alphas[len(alphas) // 2]) / 2)
    assert a['nearC5Pairs'] == sum(1 for n in tel['lr_counts'].values() if 0 < n and 0.1 + 0.4 / (1 + n / 100) >= 0.45)
    assert a['nearK1Pairs'] == sum(1 for n in tel['lr_counts'].values() if 0 < n and 0.1 + 0.4 / (1 + n / 100) <= 0.14)


# ------------------------------------------------------------------ 10-12: reward, baselines, Q <= DP
def test_the_reward_and_trainer_sources_are_unchanged():
    import hashlib
    files = {p: hashlib.sha256((CODE_ROOT / p).read_bytes().replace(b'\r\n', b'\n')).hexdigest() for p in REWARD_SET}
    assert hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() == REWARD_DIGEST_LF


@pytest.mark.parametrize('label', list(EXP))
def test_k4_changes_only_q_learning_baselines_are_identical(monkeypatch, label):
    c5 = run(branch(), episodes=60)
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', EXP[label])
    k4 = run(branch(), episodes=60)
    assert k4['q_policy_contract'] == EXP[label] and k4['q_training']['hyperParameters']['transition_n0'] == N0S[label]
    for m in ('dijkstra', 'greedy', 'dp'):
        assert k4['metrics'][m] == c5['metrics'][m]
    assert k4['choke_verification']['baseline'] == c5['choke_verification']['baseline']
    assert k4['metrics']['q']['return'] <= k4['metrics']['dp']['return'] + 1e-9


@pytest.mark.parametrize('facts_fn', [branch, lambda: chain(2), lambda: chain(3)])
@pytest.mark.parametrize('n0', [100, 500, 2000])
def test_k4_q_never_exceeds_dp(facts_fn, n0):
    env = env_of(facts_fn())
    table, _ = qh.train_hybrid(qp.DemoTrainView(env, 'c5'), 2, episodes=150, **_kw({**HP, 'alpha_schedule': SCHEDULE}, n0))
    assert exact.evaluate(env, qp.make_policy(env, table, qp.C5_CONTRACT))['return'] <= exact.solve(env)['value'] + 1e-9


# ------------------------------------------------------------------ 13-15: contracts, cache, historical jobs
@pytest.mark.parametrize('label', list(EXP))
def test_k4_training_contract_records_schedule_and_n0(label):
    t = qp.training_contract(EXP[label])
    assert t['alphaSchedule'] == SCHEDULE and t['transitionN0'] == N0S[label] and t['rewardContract'] == 'C5 Frozen'
    assert t['effectiveAlphaFormula'] == '(0.1 + 0.4 / (1 + n / N0)) / sqrt(n)' and t['episodes'] == 50000
    assert t['validationStatus'] == 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT'
    hp = qp.resolve_hyperparameters(EXP[label], HP)
    assert hp['alpha_schedule'] == SCHEDULE and hp['transition_n0'] == N0S[label]
    assert {k: v for k, v in hp.items() if k not in ('alpha', 'alpha_schedule', 'transition_n0')} == \
        {k: v for k, v in HP.items() if k not in ('alpha', 'alpha_schedule')}
    assert qp.CONTRACTS[EXP[label]] == qp.CONTRACTS[qp.C5_CONTRACT]                  # inference unchanged


def test_k4_does_not_change_the_c5_or_k1_training_contracts():
    assert qp.training_contract(qp.C5_CONTRACT)['alphaCoefficient'] == 0.5
    assert qp.training_contract(qp.K1_CONTRACT)['alphaCoefficient'] == 0.1
    assert qp.resolve_hyperparameters(qp.C5_CONTRACT, HP) == HP
    assert qp.resolve_hyperparameters(qp.K1_CONTRACT, HP) == {**HP, 'alpha': 0.1}


def test_the_cache_identity_separates_c5_k1_and_k4(tmp_path, monkeypatch):
    _, config_sha = _start_env(tmp_path, monkeypatch)
    keys, identities = {}, {}
    for contract in (qp.C5_CONTRACT, qp.K1_CONTRACT, *EXP.values()):
        monkeypatch.setattr(grounded_v4_api, 'Q_POLICY_CONTRACT', contract)
        identities[contract] = grounded_v4_api.demo_contract_identity()
        keys[contract] = grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                                             config_sha256=config_sha, source_sha256='b' * 64)
    assert len(set(keys.values())) == 5
    for label, contract in EXP.items():
        assert identities[contract]['q_training'] == {'alphaSchedule': SCHEDULE, 'transitionN0': N0S[label], 'episodes': 50000}
    assert 'src/rladpath/training/q_trainer_hybrid.py' in Path(grounded_v4_api.__file__).read_text(encoding='utf8')


@pytest.mark.parametrize('contract,label', [(qp.C5_CONTRACT, 'C5 legacy · 0.5/sqrt(n)'), (qp.K1_CONTRACT, 'K1')])
def test_historical_c5_and_k1_jobs_still_open_with_their_own_label(tmp_path, monkeypatch, contract, label):
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', contract)
    result = run(branch())
    if contract == qp.C5_CONTRACT:
        result = {k: v for k, v in result.items() if k != 'q_training'}             # C5 jobs never stored one
    job = 'e' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'q_policy_contract': contract})
    directory = tmp_path / 'jobs' / job
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    row = grounded_v4_api.status(job)
    assert row['status'] == 'completed' and row['task']['qTraining']['policyLabel'] == label
    assert grounded_v4_api.export(job, 'json')['q_policy_label'] == label
    grounded_v4_api.export(job, 'csv')
    grounded_v4_api.export(job, 'md')
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before


# ------------------------------------------------------------------ 16: no Demo / SID / name / dataset hard-coding
def test_no_demo_sid_name_or_dataset_sha_is_hard_coded_in_the_production_policy():
    pattern = re.compile(r'RLD\d|S-1-5-21|Demo[12]\b|MultiRoute|SAFE_SVC|TIER0|TESTLAB|RLADPATH\.COM|89a29495|ffd4c550|0cd16471|5859eabe', re.I)
    for module in (qh, qp, demo, grounded_v4_api):
        text = Path(module.__file__).read_text(encoding='utf8')
        assert not pattern.search(text), (module.__name__, pattern.search(text))


# ------------------------------------------------------------------ fallback after NO_HYBRID_PROMOTION (plan section "selection")
def _default_is_not_k1_or_k4(demo_module, api_module):
    experimental = {qp.K1_CONTRACT, *EXP.values()}
    return demo_module.Q_POLICY_CONTRACT not in experimental and api_module.Q_POLICY_CONTRACT not in experimental


def test_after_no_hybrid_promotion_k1_and_k4_stay_experimental(monkeypatch):
    # NO_HYBRID_PROMOTION returned the Demo default to C5; since rl_goal_a_v4_t2_engineering_release_v1 the default is the T2
    # production contract (test_goal_a_v4_t2_release.py). What this test keeps: neither K1 nor any K4 is the default.
    assert _default_is_not_k1_or_k4(demo, grounded_v4_api)
    assert demo.Q_POLICY_CONTRACT == qp.T2_PRODUCTION_CONTRACT
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', qp.C5_CONTRACT)
    result = run(branch())
    assert result['q_policy_contract'] == qp.C5_CONTRACT and result['q_training']['hyperParameters'] == HP
    # K1 and every K4 candidate remain available contracts, none of them the default; no production K4 contract exists
    assert qp.K1_CONTRACT in qp.CONTRACTS and all(c in qp.CONTRACTS for c in EXP.values())
    assert 'goal-a-v4-demo-q-policy-k4-hybrid-v1' not in qp.CONTRACTS
    assert all('experimental' in qp.training_contract(c)['policyLabel'] for c in EXP.values())
    # negative control: a K1 default would be detected
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', qp.K1_CONTRACT)
    assert not _default_is_not_k1_or_k4(demo, grounded_v4_api)

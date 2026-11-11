"""T2 Staged C5 -> K1 (rl_goal_a_v4_t2_staged_v1): one Q-table, 200,000 episodes; step-size coefficient 0.5 for episodes
1-50,000 and 0.1 for episodes 50,001-200,000, on the C5 shared update count (alpha = c(episode) / sqrt(n)). The locked
trainers are not edited; q_trainer_staged re-implements their c5_shared path in one loop. Synthetic fixtures (runs of 52,000
episodes cross the phase boundary; one 200,000-episode run), plus the tracked ADSynth task D09 for frozen Q SHAs."""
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
from rladpath.training import q_trainer_staged as qs
from rladpath.training.grounded_telemetry_v2 import q_sha256
from goal_a_v4_demo_fixtures import branch, chain
from test_goal_a_v4_demo_fixed_h8 import HP, _start_env, _store, run
from test_goal_a_v4_gpo import S
from test_goal_a_v4_k1_policy import D09_K1_SEED2_Q_SHA, REWARD_DIGEST_LF, REWARD_SET
from test_goal_a_v4_k4_hybrid import D09_C5_SEED2_Q_SHA, _d09_env
from test_goal_a_v4_q_policy import env_of

SCHEDULE = 'staged-c5-50k-k1-150k-v1'
T2 = 'goal-a-v4-demo-q-policy-exp-t2-staged'
T2_PRODUCTION = 'goal-a-v4-demo-q-policy-t2-staged-v1'
SHORT = 52000                     # crosses the phase boundary at 50,000 / 50,001
KW = dict(gamma=HP['gamma'], epsilon_start=HP['epsilon_start'], epsilon_min=HP['epsilon_min'], epsilon_decay=HP['epsilon_decay'],
          exploration=HP['exploration'], reverse_episode_replay=HP['reverse_episode_replay'],
          reverse_replay_passes=HP['reverse_replay_passes'])


def _train(env, seed, episodes, checkpoints=(), counters=False, observer=None):
    seen = {}

    def keep(episode, table, info):
        seen[episode] = (table, info)
        if observer:
            observer(episode, table, info)
    table, tel = qs.train_staged(qp.DemoTrainView(env, 'c5'), seed, episodes=episodes, **KW, checkpoint_episodes=checkpoints,
                                 checkpoint_observer=keep if checkpoints else None, checkpoint_counters=counters)
    return table, tel, seen


@pytest.fixture(scope='module')
def boundary_run():
    """T2 on the branch fixture for 52,000 episodes with checkpoints and counters at 49,999 / 50,000 / 50,001 / 52,000."""
    return _train(env_of(branch()), 4, SHORT, checkpoints=(0, 49999, 50000, 50001, SHORT), counters=True)


@pytest.fixture(scope='module')
def full_run():
    """T2 on the branch fixture for the full 200,000 episodes (both phases complete)."""
    return _train(env_of(branch()), 2, qs.TOTAL_EPISODES, checkpoints=(50000, 200000), counters=True)


# ------------------------------------------------------------------ 1-5: the pure schedule
def test_schedule_constants():
    assert qs.SCHEDULE == SCHEDULE and qs.PHASE_BOUNDARY == 50000 and qs.TOTAL_EPISODES == 200000
    assert (qs.PHASE1_COEFFICIENT, qs.PHASE2_COEFFICIENT) == (0.5, 0.1)


@pytest.mark.parametrize('episode,coefficient', [(1, 0.5), (2, 0.5), (25000, 0.5), (50000, 0.5), (50001, 0.1), (50002, 0.1),
                                                 (150000, 0.1), (199999, 0.1), (200000, 0.1)])
def test_alpha_coefficient_for_episode(episode, coefficient):              # 1-4
    assert qs.alpha_coefficient_for_episode(episode) == coefficient
    assert qs.phase_of_episode(episode) == (1 if episode <= 50000 else 2)


def test_there_is_no_third_phase():                                         # 5
    values = [qs.alpha_coefficient_for_episode(e) for e in range(1, qs.TOTAL_EPISODES + 1)]
    assert set(values) == {0.5, 0.1}
    switches = [e for e in range(2, qs.TOTAL_EPISODES + 1) if values[e - 1] != values[e - 2]]
    assert switches == [50001]
    assert {qs.phase_of_episode(e) for e in range(1, qs.TOTAL_EPISODES + 1)} == {1, 2}


@pytest.mark.parametrize('episode', [0, -1, 200001, 10 ** 9, 1.0, 50000.5, True, None, '1'])
def test_episodes_outside_the_schedule_are_rejected(episode):
    with pytest.raises(ValueError):
        qs.alpha_coefficient_for_episode(episode)


def test_the_trainer_rejects_a_budget_beyond_the_schedule():
    with pytest.raises(ValueError):
        qs.train_staged(qp.DemoTrainView(env_of(branch()), 'c5'), 1, episodes=qs.TOTAL_EPISODES + 1, **KW)
    with pytest.raises(ValueError):
        qs.train_staged(qp.DemoTrainView(env_of(branch()), 'c5'), 1, episodes=0, **KW)


def test_every_update_uses_the_coefficient_of_its_episode(monkeypatch):
    """The trainer asks the pure function once per episode, for episodes 1..N in order, and uses its value."""
    asked = []
    real = qs.alpha_coefficient_for_episode

    def spy(e):
        asked.append(e)
        return real(e)
    monkeypatch.setattr(qs, 'alpha_coefficient_for_episode', spy)
    _, tel, _ = _train(env_of(chain(2)), 1, 50003)
    assert asked == list(range(1, 50004))
    assert tel['phases'] == [
        {'phase': 1, 'firstEpisode': 1, 'lastEpisode': 50000, 'alphaCoefficient': 0.5, 'episodesTrained': 50000},
        {'phase': 2, 'firstEpisode': 50001, 'lastEpisode': 200000, 'alphaCoefficient': 0.1, 'episodesTrained': 3}]
    assert tel['phase_updates'][1] > 0 and tel['phase_updates'][2] > 0
    assert tel['phase_updates'][1] + tel['phase_updates'][2] == tel['total_q_updates']


def test_phase_two_steps_are_one_fifth_of_phase_one_at_the_same_count(monkeypatch):
    rates = []
    real = qs._rate

    def spy(coefficient, n):
        r = real(coefficient, n)
        rates.append((coefficient, n, r))
        return r
    monkeypatch.setattr(qs, '_rate', spy)
    _train(env_of(chain(2)), 1, 50002)
    assert {c for c, _, _ in rates} == {0.5, 0.1}
    for c, n, r in rates:
        assert r == c / math.sqrt(n)


# ------------------------------------------------------------------ 6-11: nothing is reset at 50,001
def test_visit_counts_are_not_reset_at_the_boundary(boundary_run):          # 6
    _, tel, seen = boundary_run
    before, after = seen[50000][1]['counters']['lr_counts'], seen[50001][1]['counters']['lr_counts']
    assert before and all(after[k] >= v for k, v in before.items())
    assert sum(after.values()) > sum(before.values())
    assert sum(tel['lr_counts'].values()) == tel['online_q_updates'] + tel['replay_q_updates']


def test_q_table_is_not_reset_at_the_boundary(boundary_run):                 # 7
    _, _, seen = boundary_run
    t50, t51 = seen[50000][0], seen[50001][0]
    assert set(t50) <= set(t51)
    assert seen[50000][1]['objects']['q_table'] == seen[50001][1]['objects']['q_table'] == seen[SHORT][1]['objects']['q_table']
    # one more episode moves a few entries by a small step; the rest stay exactly as they were
    same = sum(1 for k in t50 for a in t50[k] if t51[k][a] == t50[k][a])
    assert same > 0


def test_rng_objects_are_the_same_and_never_reseeded(boundary_run, monkeypatch):   # 8
    _, _, seen = boundary_run
    ids = [seen[e][1]['objects']['rng'] for e in (0, 49999, 50000, 50001, SHORT)]
    assert all(i == ids[0] for i in ids) and len(ids[0]) == 3
    made = []
    real = random.Random

    class Counting(real):
        def __init__(self, x=None):
            made.append(x)
            super().__init__(x)

        def seed(self, *a, **k):
            if made and len(made) > 3:
                raise AssertionError('re-seeded')
            return super().seed(*a, **k)
    monkeypatch.setattr(qs.random, 'Random', Counting)
    _train(env_of(chain(2)), 7, 50002)
    assert made == ['7:selection:split-v1', '7:outcome:split-v1', '7:exploration:split-v1']


def test_epsilon_is_not_reset(boundary_run):                                # 9
    _, _, seen = boundary_run
    eps = {e: seen[e][1]['epsilon'] for e in (49999, 50000, 50001, SHORT)}
    assert all(v == HP['epsilon_min'] for v in eps.values())                # floor 0.4 reached long before 50,000
    expected = 1.0
    for _ in range(100):
        expected = max(HP['epsilon_min'], expected * HP['epsilon_decay'])
    first = _train(env_of(branch()), 4, 100, checkpoints=(100,))[2][100][1]['epsilon']
    assert first == expected and first > HP['epsilon_min']


def test_exploration_counts_are_the_step_size_counter_and_not_reset(boundary_run):   # 10
    _, tel, seen = boundary_run
    assert tel['counter_mode'] == 'c5_shared' and tel['exploration_counts'] is tel['lr_counts']
    assert seen[50000][1]['objects']['lr_counts'] == seen[50001][1]['objects']['lr_counts'] == seen[50000][1]['objects']['exploration_counts']
    trials50, trials51 = seen[50000][1]['counters']['action_trials'], seen[50001][1]['counters']['action_trials']
    assert all(trials51[k] >= v for k, v in trials50.items())


def test_reverse_replay_count_is_not_reset(boundary_run):                   # 11
    _, tel, seen = boundary_run
    r50, r51, rend = (seen[e][1]['updates']['replay'] for e in (50000, 50001, SHORT))
    o50, o51 = (seen[e][1]['updates']['online'] for e in (50000, 50001))
    assert 0 < r50 < r51 <= rend == tel['replay_q_updates'] and o50 < o51
    assert tel['phase_updates'][2] == (rend - r50) + (tel['online_q_updates'] - o50)


def test_replay_continues_the_shared_count_in_both_phases(monkeypatch):
    seen = []
    real = qs._rate

    def spy(c, n):
        seen.append(n)
        return real(c, n)
    monkeypatch.setattr(qs, '_rate', spy)
    _, tel, _ = _train(env_of(chain(2)), 1, 50002)
    assert sorted(seen) == sorted(k for v in tel['lr_counts'].values() for k in range(1, v + 1))


# ------------------------------------------------------------------ 12-15: C5 prefix, not two runs, C5 / K1 unchanged
def test_checkpoint_50k_is_exactly_c5_50k_on_fixtures(boundary_run):        # 12
    c5, _ = qp.train(env_of(branch()), 4, HP, 50000, filter_mode='c5')
    assert q_sha256(boundary_run[2][50000][0]) == q_sha256(c5)


class _Enough(Exception):
    pass


def test_checkpoint_50k_reproduces_the_frozen_c5_q_sha_of_d09():           # 12 (frozen development evidence)
    snaps = {}

    def stop_at_50k(episode, table, info):
        snaps[episode] = table
        raise _Enough
    with pytest.raises(_Enough):
        qs.train_staged(qp.DemoTrainView(_d09_env(), 'c5'), 2, episodes=qs.TOTAL_EPISODES, **KW, checkpoint_episodes=(50000,),
                        checkpoint_observer=stop_at_50k)
    assert q_sha256(snaps[50000]) == D09_C5_SEED2_Q_SHA


def test_t2_is_not_two_independent_trainings(boundary_run):                 # 13
    env = env_of(branch())
    t2 = q_sha256(boundary_run[0])
    c5_50k, _ = qp.train(env, 4, HP, 50000, filter_mode='c5')
    c5_52k, _ = qp.train(env, 4, HP, SHORT, filter_mode='c5')
    k1_2k_fresh, _ = qp.train(env, 4, {**HP, 'alpha': 0.1}, SHORT - 50000, filter_mode='c5')
    k1_52k, _ = qp.train(env, 4, {**HP, 'alpha': 0.1}, SHORT, filter_mode='c5')
    assert t2 not in {q_sha256(c5_50k), q_sha256(c5_52k), q_sha256(k1_2k_fresh), q_sha256(k1_52k)}
    # the continuation starts from the 50,000-episode table: at the boundary nothing was emptied or re-initialised
    assert set(boundary_run[2][50000][0]) <= set(boundary_run[0])


def test_full_200k_run_crosses_into_phase_two_and_continues_c5(full_run):
    table, tel, seen = full_run
    c5_50k, _ = qp.train(env_of(branch()), 2, HP, 50000, filter_mode='c5')
    assert q_sha256(seen[50000][0]) == q_sha256(c5_50k)
    assert q_sha256(seen[200000][0]) == q_sha256(table) != q_sha256(c5_50k)
    assert tel['phases'][1]['episodesTrained'] == 150000 and seen[200000][1]['alphaCoefficient'] == 0.1
    assert seen[200000][1]['phase'] == 2 and seen[50000][1]['phase'] == 1


def test_c5_and_k1_q_sha_of_the_locked_trainer_are_unchanged():             # 14-15
    env = _d09_env()
    for alpha, expected in ((0.5, D09_C5_SEED2_Q_SHA), (0.1, D09_K1_SEED2_Q_SHA)):
        table, _ = qp.train(env, 2, {**HP, 'alpha': alpha}, 50000, filter_mode='c5')
        assert q_sha256(table) == expected, alpha


def test_c5_and_k1_training_contracts_are_unchanged():
    assert qp.training_contract(qp.C5_CONTRACT)['alphaCoefficient'] == 0.5
    assert qp.training_contract(qp.K1_CONTRACT)['alphaCoefficient'] == 0.1
    assert qp.resolve_hyperparameters(qp.C5_CONTRACT, HP) == HP
    assert qp.resolve_hyperparameters(qp.K1_CONTRACT, HP) == {**HP, 'alpha': 0.1}


# ------------------------------------------------------------------ 16-19: reward, baselines, Q <= DP, instrumentation
def test_the_reward_and_trainer_sources_are_unchanged():                    # 16
    import hashlib
    files = {p: hashlib.sha256((CODE_ROOT / p).read_bytes().replace(b'\r\n', b'\n')).hexdigest() for p in REWARD_SET}
    assert hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest() == REWARD_DIGEST_LF


def test_t2_changes_only_q_learning_baselines_are_identical(monkeypatch):   # 17
    c5 = run(branch(), episodes=60)
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', T2)
    t2 = run(branch(), episodes=60)
    assert t2['q_policy_contract'] == T2 and t2['q_training']['hyperParameters']['alpha_schedule'] == SCHEDULE
    for m in ('dijkstra', 'greedy', 'dp'):
        assert t2['metrics'][m] == c5['metrics'][m]
    assert t2['choke_verification']['baseline'] == c5['choke_verification']['baseline']


def test_t2_q_never_exceeds_dp(boundary_run, full_run):                     # 18
    env = env_of(branch())
    dp = exact.solve(env)['value']
    for table in (boundary_run[0], full_run[0], boundary_run[2][50000][0]):
        assert exact.evaluate(env, qp.make_policy(env, table, qp.C5_CONTRACT))['return'] <= dp + 1e-9
    for facts_fn in (lambda: chain(2), lambda: chain(3)):
        e = env_of(facts_fn())
        table, _, _ = _train(e, 2, 300)
        assert exact.evaluate(e, qp.make_policy(e, table, qp.C5_CONTRACT))['return'] <= exact.solve(e)['value'] + 1e-9


def test_instrumentation_on_or_off_gives_the_same_q_sha(boundary_run):      # 19
    plain, _, _ = _train(env_of(branch()), 4, SHORT)
    assert q_sha256(plain) == q_sha256(boundary_run[0]) == q_sha256(boundary_run[2][SHORT][0])
    via_policy, tel = qp.train(env_of(branch()), 4, qp.resolve_hyperparameters(T2, HP), SHORT, filter_mode='c5',
                               checkpoints=(50000, SHORT))
    assert q_sha256(via_policy) == q_sha256(plain) == q_sha256(tel['checkpoints'][SHORT])
    assert tel['stagedTelemetry']['schedule'] == SCHEDULE


# ------------------------------------------------------------------ 20, 23: contracts, cache, historical jobs
def test_t2_training_contract_records_both_phases():
    t = qp.training_contract(T2)
    assert t['alphaSchedule'] == SCHEDULE and t['rewardContract'] == 'C5 Frozen' and t['algorithm'] == 'tabular Q-learning'
    assert (t['phase1Episodes'], t['phase1Alpha'], t['phase2Episodes'], t['phase2Alpha'], t['totalEpisodes'], t['episodes']) == \
        (50000, '0.5/sqrt(n)', 150000, '0.1/sqrt(n)', 200000, 200000)
    assert (t['phaseBoundary'], t['phase1AlphaCoefficient'], t['phase2AlphaCoefficient']) == (50000, 0.5, 0.1)
    assert t['validationStatus'] == 'DEVELOPMENT_ONLY_NO_CONFIRMATORY_HOLDOUT' and 'experimental' in t['policyLabel']
    hp = qp.resolve_hyperparameters(T2, HP)
    assert hp['alpha_schedule'] == SCHEDULE and 'alpha' not in hp
    assert {k: v for k, v in hp.items() if k != 'alpha_schedule'} == {k: v for k, v in HP.items() if k not in ('alpha', 'alpha_schedule')}
    assert qp.CONTRACTS[T2] == qp.CONTRACTS[qp.C5_CONTRACT]                  # inference unchanged
    assert qp.effective_alpha(T2, 4, episode=50000) == 0.25 and qp.effective_alpha(T2, 4, episode=50001) == 0.05
    with pytest.raises(ValueError):
        qp.effective_alpha(T2, 4)


def test_the_cache_identity_separates_c5_k1_k4_and_t2(tmp_path, monkeypatch):   # 20
    _, config_sha = _start_env(tmp_path, monkeypatch)
    contracts = (qp.C5_CONTRACT, qp.K1_CONTRACT, *qp.K4_EXPERIMENTAL, T2)
    keys, identities = {}, {}
    for contract in contracts:
        monkeypatch.setattr(grounded_v4_api, 'Q_POLICY_CONTRACT', contract)
        identities[contract] = grounded_v4_api.demo_contract_identity()
        keys[contract] = grounded_v4_api.make_cache_identity(dataset_sha256='a' * 64, entry=S['entry'], target=S['target'],
                                                             config_sha256=config_sha, source_sha256='b' * 64)
    assert len(set(keys.values())) == len(contracts) == 6
    assert identities[T2]['q_training'] == {'alphaSchedule': SCHEDULE, 'phaseBoundary': 50000, 'phase1AlphaCoefficient': 0.5,
                                            'phase2AlphaCoefficient': 0.1, 'episodes': 200000}
    assert identities[T2]['q_policy_contract'] == T2 and identities[T2]['reward_contract'] == 'C5 Frozen'
    assert 'src/rladpath/training/q_trainer_staged.py' in Path(grounded_v4_api.__file__).read_text(encoding='utf8')


@pytest.mark.parametrize('contract,label', [(qp.C5_CONTRACT, 'C5 legacy · 0.5/sqrt(n)'), (qp.K1_CONTRACT, 'K1'),
                                            ('goal-a-v4-demo-q-policy-exp-k4-a', 'K4-A Hybrid (experimental)'),
                                            (T2, 'T2 Staged (experimental)')])
def test_historical_jobs_open_with_their_own_contract(tmp_path, monkeypatch, contract, label):   # 23
    monkeypatch.setattr(demo, 'Q_POLICY_CONTRACT', contract)
    result = run(branch())
    if contract == qp.C5_CONTRACT:
        result = {k: v for k, v in result.items() if k != 'q_training'}             # C5 jobs never stored one
    job = 'f' * 32
    _store(tmp_path, monkeypatch, job, result, {'demo_contract_version': demo.DEMO_CONTRACT_VERSION, 'q_policy_contract': contract})
    directory = tmp_path / 'jobs' / job
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    row = grounded_v4_api.status(job)
    assert row['status'] == 'completed' and row['task']['qTraining']['policyLabel'] == label
    exported = grounded_v4_api.export(job, 'json')
    assert exported['q_policy_label'] == label
    if contract == T2:
        assert exported['q_schedule'] == SCHEDULE and exported['phase_boundary'] == 50000
        assert row['task']['qTraining']['phase1Alpha'] == '0.5/sqrt(n)' and row['task']['qTraining']['phase2Alpha'] == '0.1/sqrt(n)'
    grounded_v4_api.export(job, 'csv')
    grounded_v4_api.export(job, 'md')
    assert {p.name: p.read_bytes() for p in directory.iterdir()} == before


# ------------------------------------------------------------------ 21-22: no hard-coding, STOP untouched
def test_no_demo_sid_name_or_dataset_sha_is_hard_coded():                   # 21
    pattern = re.compile(r'RLD\d|S-1-5-21|Demo[12]\b|MultiRoute|SAFE_SVC|TIER0|TESTLAB|RLADPATH\.COM|89a29495|ffd4c550|0cd16471|5859eabe', re.I)
    for module in (qs, qp, demo, grounded_v4_api):
        text = Path(module.__file__).read_text(encoding='utf8')
        assert not pattern.search(text), (module.__name__, pattern.search(text))


def test_stop_is_neither_hard_coded_nor_forbidden(boundary_run):            # 22
    text = Path(qs.__file__).read_text(encoding='utf8')
    assert not re.search(r'STOP_ACTION_ID|voluntary_stop|can_stop|\bstop\b', text, re.I)
    env = env_of(branch())
    s0 = env.initial_state()
    if env.can_stop(s0):
        assert STOP_ACTION_ID in boundary_run[0][env.decision_key(s0)]      # STOP is a trained candidate like any action


# ------------------------------------------------------------------ default: the experimental T2 is never the Demo policy
# (rl_goal_a_v4_t2_engineering_release_v1: new Demo jobs use the separate production contract T2_PRODUCTION, released by a
# post-hoc engineering decision; tested in test_goal_a_v4_t2_release.py)
def test_the_experimental_t2_stays_experimental_and_the_default_is_the_production_t2():
    assert demo.Q_POLICY_CONTRACT == T2_PRODUCTION and grounded_v4_api.Q_POLICY_CONTRACT == T2_PRODUCTION
    assert T2 in qp.CONTRACTS and T2_PRODUCTION in qp.CONTRACTS and T2 != T2_PRODUCTION
    assert 'experimental' in qp.training_contract(T2)['policyLabel']

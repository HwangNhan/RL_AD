"""Same-corpus latency benchmark (scripts/overnight_rr_benchmark.py): the Q chooser and the stored-path follower are timed on ONE
common corpus of states along the static Dijkstra path, never on two policy-specific state pools."""
import pytest

import overnight_rr_benchmark as ob
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import speed_bench as sb
from rladpath.experiment_v2 import static_baselines as sbl
from test_reward_reference_exact import hand_env, U, T, X

# GenericAll has p < 1 and is retryable, so the corpus carries both retry-failure and success states
EDGES = [(U, X, 'ACLCapability', 'GenericAll'), (X, T, 'ACLCapability', 'GenericAll'), (U, T, 'ACLCapability', 'WriteDacl')]


@pytest.fixture
def setup():
    env = hand_env(EDGES, 4, target=T)
    path = sbl.plan_static_path(env, sbl.hop_weight)
    assert path
    return env, path


def recording(fn, env, seen, unpack=lambda x: x):
    def wrapped(arg):
        state = unpack(arg)
        seen.append(env.decision_key(state))
        return fn(arg)
    return wrapped


def test_both_policies_receive_the_same_canonical_state_keys_in_the_same_order(setup):
    env, path = setup
    corpus, _ = ob.static_corpus(env, path, 'test', episodes=200)
    assert len(corpus) >= 1
    q_seen, f_seen = [], []
    q_table = {}  # empty table: the chooser falls back, which is still a valid decision input
    choose_q = recording(pilot.q_chooser(env, q_table), env, q_seen)
    follow = recording(ob.path_follower(env, path), env, f_seen, unpack=lambda item: item[0])
    timed = ob.time_same_corpus(env, corpus, choose_q, follow, lambda: sb.clear_env_caches(env), rounds=2, warm_repeats=2)
    assert q_seen == f_seen  # identical inputs, identical order
    corpus_keys = [c['key'] for c in corpus]
    per_pass = len(corpus_keys)
    assert q_seen[:per_pass] == corpus_keys
    assert set(timed) == {'q_cold_ns', 'q_warm_ns', 'stored_path_cold_ns', 'stored_path_warm_ns'}
    assert all(v >= 0 for v in timed.values())


def test_corpus_is_deterministic_deduplicated_and_valid_for_both_policies(setup):
    env, path = setup
    a, breaks_a = ob.static_corpus(env, path, 'test', episodes=300)
    b, breaks_b = ob.static_corpus(env, path, 'test', episodes=300)
    assert [(c['key'], c['index']) for c in a] == [(c['key'], c['index']) for c in b] and breaks_a == breaks_b
    pairs = [(c['key'], c['index']) for c in a]
    assert len(pairs) == len(set(pairs))
    follow = ob.path_follower(env, path)
    choose_q = pilot.q_chooser(env, {})
    for c in a:
        assert env.decision_key(c['state']) == c['key']
        assert follow((c['state'], c['index'])) == path[c['index']]
        assert choose_q(c['state']) in env.legal_actions(c['state'])


def test_corpus_contains_retry_failure_states_when_the_path_action_can_fail():
    # only the GenericAll chain (p = 0.92, retryable): the path is two retryable uncertain actions
    env = hand_env(EDGES[:2], 4, target=T)
    path = sbl.plan_static_path(env, sbl.hop_weight)
    assert len(path) == 2 and all(env.get_action_params(a).retryable and env.get_action_params(a).success_probability < 1.0
                                  for a in path)
    corpus, _ = ob.static_corpus(env, path, 'test', episodes=500)
    assert sum(c['index'] == 0 for c in corpus) >= 2  # the first try and at least one state after a failed retry
    assert any(c['index'] == 1 for c in corpus)


def test_a_non_retryable_failure_ends_the_episode_and_counts_a_break(setup):
    env, path = setup  # WriteDacl, p = 0.9, not retryable: a failure leaves legal actions but breaks the path
    assert not env.get_action_params(path[0]).retryable
    corpus, breaks = ob.static_corpus(env, path, 'test', episodes=500)
    assert [c['index'] for c in corpus] == [0] and breaks > 0


def test_corpus_does_not_depend_on_timing(setup, monkeypatch):
    env, path = setup
    before = [(c['key'], c['index']) for c in ob.static_corpus(env, path, 'test', episodes=200)[0]]
    ticks = iter(range(10 ** 9, 10 ** 10, 7919))
    monkeypatch.setattr(ob.time, 'perf_counter', lambda: next(ticks) / 1e9)
    monkeypatch.setattr(ob.time, 'perf_counter_ns', lambda: next(ticks))
    after = [(c['key'], c['index']) for c in ob.static_corpus(env, path, 'test', episodes=200)[0]]
    assert before == after


PLAN = {'entries': ['1026', '1039'], 'seeds': [1, 2, 3], 'configs': {'U1': {'beta': 0.1}, 'U2': {'beta': 0.25}},
        'dataset': {'sha256': 'd' * 64}, 'locked_files': {'src/rladpath/training/q_trainer_ucb.py': 't' * 64},
        'selection': {'min_mean_gain': 1.0, 'max_task_loss': 1.0, 'min_optimal_runs': 4, 'max_mean_expected_actions': 4.0,
                      'max_train_time_ratio': 3.0, 'return_tie': 0.5}}


def write_rows(folder, u1, u2, c5=82.5, optimal=(True,) * 6, train=60.0, actions=3.5):
    import json
    rows = folder / 'rows'
    rows.mkdir(parents=True)
    keys = [(e, s) for e in PLAN['entries'] for s in PLAN['seeds']]
    for i, (e, s) in enumerate(keys):
        (rows / f'c5diag_{e}_s{s}.json').write_text(json.dumps({'kind': 'c5diag', 'entry': e, 'seed': s, 'return': c5,
                                                                 'training_seconds': 50.0}), encoding='utf-8')
        for config, value in (('U1', u1), ('U2', u2)):
            ret = value[i] if isinstance(value, list) else value
            row = {'kind': 'ucb', 'config': config, 'entry': e, 'seed': s, 'status': 'complete', 'return': ret,
                   'goal_probability': (ret + actions) / 100, 'expected_actions': actions, 'dp_full': 90.31,
                   'train_wall_seconds': train, 'diagnostic': {'chosen_is_optimal': optimal[i]}, 'plan_sha256': 'p' * 64,
                   'trainer_sha256': 't' * 64, 'dataset_sha256': 'd' * 64, 'evaluator': 'exact + pilot_v22.q_chooser',
                   'invariants': {'q_not_above_dp_full': ret <= 90.31, 'identity': True}}
            (rows / f'ucb_{config}_{e}_s{s}.json').write_text(json.dumps(row), encoding='utf-8')


@pytest.mark.parametrize('u1, u2, kw, decision', [
    (82.5, 82.5, {}, 'PILOT_FAIL_BOTH'),                      # no gain
    (84.0, 82.5, {}, 'PILOT_PASS_U1'),
    (84.0, 85.0, {}, 'PILOT_PASS_U2'),                        # higher mean return wins
    (84.0, 84.4, {'train': 151.0}, 'PILOT_FAIL_BOTH'),        # > 3 x C5 training time
    (84.0, 84.0, {'actions': 4.0}, 'PILOT_FAIL_BOTH'),        # expected actions not below 4
    (84.0, 84.0, {'optimal': (True, True, True, False, False, False)}, 'PILOT_FAIL_BOTH'),
    ([87.0, 87.0, 87.0, 81.0, 81.0, 81.0], 82.5, {}, 'PILOT_FAIL_BOTH'),  # +3 on average, but task 1039 loses 1.5
    (84.0, 91.0, {}, 'PILOT_PASS_U1'),                        # U2 above DP_full -> U2 fails
])
def test_locked_selection_rule(tmp_path, monkeypatch, u1, u2, kw, decision):
    monkeypatch.setattr(ob, 'ucb_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, u1, u2, **kw)
    assert ob.ucb_selection(tmp_path)['decision'] == decision


def test_selection_fails_a_config_with_a_missing_run(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'ucb_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, 84.0, 82.5)
    (tmp_path / 'rows' / 'ucb_U1_1039_s3.json').unlink()  # e.g. a worker killed at its timeout
    out = ob.ucb_selection(tmp_path)
    assert out['decision'] == 'PILOT_FAIL_BOTH' and not out['configs']['U1']['criteria']['1_all_runs_complete']


def test_follower_returns_none_when_the_path_action_is_not_legal(setup):
    env, path = setup
    follow = ob.path_follower(env, path)
    state = env.initial_state()
    assert follow((state, len(path))) is None  # exhausted path

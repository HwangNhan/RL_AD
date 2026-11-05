"""q_afterstate_v1: rho=0 equals the C5 trainer bit for bit; shared B per structural class with per-action residual A; no
bootstrap after a terminal; effective learning rate never above C5's; reads no DP / probability / baseline."""
import ast
import inspect
import math
import pickle

import pytest

from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.training import grounded_q_trainer_v2 as gq
from rladpath.training import q_trainer_afterstate_v1 as qa
from rladpath.training import q_trainer_counted as qc

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}


def sha(q):
    return pickle.dumps(q, protocol=4)


def view(horizon=3, env=None):
    return gq.TrainView(env or fx.make_env(horizon=horizon), True)


def parallel_env(probs=None, horizon=2):
    """E -> T by two parallel edges (same success successor, different capability) and E -> A (another successor)."""
    acts = {'p1': {'id': 'p1', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': 'E', 'target': 'T'},
            'p2': {'id': 'p2', 'type': 'CONTROL_OBJECT', 'capability': 'WriteDacl', 'source': 'E', 'target': 'T'},
            'q1': {'id': 'q1', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll', 'source': 'E', 'target': 'A'}}
    probs = probs or {'p1': (0.0, 0.0), 'p2': (0.2, 0.2), 'q1': (0.1, 0.1)}
    return gt2.GroundedEnv(fx.graph(), acts, 'E', 'T', horizon, gt2.explicit_manifest(acts, probs))


@pytest.mark.parametrize('seed', [1, 2, 3])
def test_rho_zero_reproduces_the_c5_trainer_bit_for_bit(seed):
    old = qc.train(view(), seed, HP, 400, counter_mode='c5_shared')
    new = qa.train(view(), seed, HP, 400, 0.0)
    assert sha(old[0]) == sha(new[0])
    assert old[1]['episode_returns'] == new[1]['episode_returns'] and new[1]['B'] == {}


class Spy(gq.TrainView):
    def __init__(self, env):
        super().__init__(env, True)
        self.log = []

    def sampled_transition(self, state, action_id, rng):
        offered = self.legal_actions(state)
        result = super().sampled_transition(state, action_id, rng)
        self.log.append((self._env.decision_key(state), action_id, action_id in offered, result[1], result[3]['outcome']))
        return result


def test_reward_rng_and_transition_sequence_unchanged_at_rho_zero_and_actions_stay_in_the_filter():
    a, b = Spy(fx.make_env(horizon=3)), Spy(fx.make_env(horizon=3))
    qc.train(a, 1, HP, 300, counter_mode='c5_shared')
    qa.train(b, 1, HP, 300, 0.0)
    assert a.log == b.log
    c = Spy(fx.make_env(horizon=3))
    qa.train(c, 1, HP, 300, 0.5)
    assert all(in_filter for _, _, in_filter, _, _ in c.log)


def test_same_class_actions_keep_different_residuals():
    q, tel = qa.train(view(env=parallel_env()), 1, HP, 400, 0.5)
    s0 = parallel_env().decision_key(parallel_env().initial_state())
    A, B = tel['A'], tel['B']
    assert ('control', 'T') == tel['zkey']['p1'] == tel['zkey']['p2'] and (s0, ('control', 'T')) in B
    assert A[s0]['p1'] != A[s0]['p2'] and q[s0]['p1'] != q[s0]['p2']
    assert q[s0]['p1'] == pytest.approx(B[(s0, ('control', 'T'))] + A[s0]['p1'])


def test_an_update_moves_the_shared_part_but_not_another_actions_residual_or_another_class():
    env = parallel_env({'p1': (0.0, 0.0), 'p2': (0.0, 0.0), 'q1': (0.0, 0.0)})
    q, tel = qa.train(view(env=env), 4, HP, 1, 0.5)  # one episode, first action succeeds -> goal or A
    s0 = env.decision_key(env.initial_state())
    tried = [a for a in ('p1', 'p2', 'q1') if tel['action_trials'][(s0, a)]]
    assert len(tried) == 1
    t = tried[0]
    for other in ('p1', 'p2', 'q1'):
        if other == t:
            continue
        assert tel['A'][s0].get(other, 0.0) == 0.0            # residual of an untried action untouched
        if tel['zkey'][other] == tel['zkey'][t]:
            assert q[s0][other] == tel['B'][(s0, tel['zkey'][t])] != 0.0   # it moved only through the shared part
        else:
            assert (s0, tel['zkey'][other]) not in tel['B'] and q[s0].get(other, 0.0) == 0.0   # other class unaffected


def test_effective_learning_rate_never_exceeds_c5():
    _, tel = qa.train(view(env=parallel_env(horizon=3)), 2, HP, 400, 0.75)
    assert tel['rate_violations'] == 0
    for (s, a), n in tel['lr_counts'].items():
        assert tel['class_counts'][(s, tel['zkey'][a])] >= n   # N(s,z) >= N(s,a) -> alpha_class <= alpha_action
    rho, n_a, n_z = 0.75, 9, 25
    assert rho * 0.5 / math.sqrt(n_z) + (1 - rho) * 0.5 / math.sqrt(n_a) <= 0.5 / math.sqrt(n_a)


def test_same_seed_same_sha():
    assert sha(qa.train(view(), 5, HP, 300, 0.5)[0]) == sha(qa.train(view(), 5, HP, 300, 0.5)[0])


def test_class_key_never_merges_different_remaining_steps():
    from rladpath.domain.state import ADState
    env = fx.make_env(horizon=3)
    ad = env.initial_state().ad_state
    same_ad_rem3 = gt2.GroundedState(ad)
    same_ad_rem2 = gt2.GroundedState(ADState(ad.controlled_principals, ad.added_memberships, ad.obtained_tickets, 2))
    k3, k2 = env.decision_key(same_ad_rem3), env.decision_key(same_ad_rem2)
    assert k3 != k2 and k3[0][0] == 3 and k2[0][0] == 2          # B is keyed by (decision_key, z): never merged
    _, tel = qa.train(view(horizon=3), 1, HP, 400, 0.5)
    assert all(isinstance(s[0][0], int) for s, _ in tel['B'])   # every B key carries remaining_steps


class FakeEnv:
    """Scripted, deterministic episodes; done=True with a next state that HAS legal actions and a non-zero value."""
    is_v3 = True
    max_steps = 3
    actions_dict = {'go': {'type': 'CONTROL_OBJECT', 'source': 's0', 'target': 's1'},
                    'win': {'type': 'CONTROL_OBJECT', 'source': 's1', 'target': 'G'}}

    def __init__(self, script):
        self.script, self.ep = script, -1

    def initial_state(self):
        self.ep += 1
        self.t = 0
        return 's0'

    def is_goal(self, s):
        return s == 'G'

    def legal_actions(self, s):
        return {'s0': ['go'], 's1': ['win']}.get(s, [])

    def decision_key(self, s):
        return s

    def sampled_transition(self, s, a, rng):
        step = self.script[self.ep][self.t]
        self.t += 1
        return step


def reference(script, rho, bootstrap_terminal=False):
    """Plain re-implementation of the update rule for the scripted episodes (each action is its own class)."""
    q, n = {('s0', 'go'): 0.0, ('s1', 'win'): 0.0}, {}
    def upd(key, target):
        n[key] = n.get(key, 0) + 1
        q[key] += 0.5 / math.sqrt(n[key]) * (target - q[key])
    def tgt(r, nxt, done):
        best = max([q[(nxt, a)] for a in {'s0': ['go'], 's1': ['win']}.get(nxt, [])], default=0.0)
        return r if (done and not bootstrap_terminal) or nxt not in ('s0', 's1') else r + best
    for steps in script:
        trans, s = [], 's0'
        for nxt, r, done, _ in steps:
            a = 'go' if s == 's0' else 'win'
            upd((s, a), tgt(r, nxt, done))
            trans.append((s, a, r, nxt, done))
            s = nxt
            if done:
                break
        for s_, a, r, nxt, done in reversed(trans):
            upd((s_, a), tgt(r, nxt, done))
    return q


SCRIPT = [[('s1', -1.0, False, {}), ('G', 99.0, True, {'is_goal': True, 'terminal_reason': 'goal'})],
          [('s1', -51.0, True, {'is_goal': False, 'terminal_reason': 'detected'})],     # detection: next state s1 has value
          [('s1', 99.0, True, {'is_goal': True, 'terminal_reason': 'goal'})]]           # goal terminal into a valued state


@pytest.mark.parametrize('rho', [0.0, 0.5])
def test_detection_and_goal_terminals_do_not_bootstrap(rho):
    q, _ = qa.train_afterstate(FakeEnv(SCRIPT), 1, episodes=3, alpha=0.5, gamma=1.0, epsilon_start=1.0, epsilon_min=0.4,
                               epsilon_decay=0.999, rho=rho)
    expected = reference(SCRIPT, rho)
    wrong = reference(SCRIPT, rho, bootstrap_terminal=True)
    assert q['s0']['go'] == pytest.approx(expected[('s0', 'go')], abs=1e-9)
    assert abs(expected[('s0', 'go')] - wrong[('s0', 'go')]) > 1.0


def test_trainer_reads_no_dp_probability_baseline_or_manifest():
    tree = ast.parse(inspect.getsource(qa))
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability',
                        'outcome_distribution', 'solve', 'plan_static_path', 'greedy_chooser', 'manifest_sha256', 'successor_ad'}
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
              {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not [m for m in imports if any(f in m for f in ('exact_eval', 'static_baselines', 'diagnosis', 'manifest', 'transition_v2'))]

"""q_advantage_occupancy_v1: score = reach * max(0, Q(s,a) - max other Q) on the Q policy's own states; stable ties; filler only
when there are not enough occupied edges; reads no DP / baseline / remediation; never changes the Q-table or the policy."""
import ast
import copy
import inspect

import pytest

from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.experiment_v2 import choke_ranking_advantage_v1 as ca
from rladpath.experiment_v2 import choke_ranking_v1 as cr
from rladpath.experiment_v2.pilot_v22 import q_chooser
from rladpath.training import grounded_q_trainer_v2 as gq

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}


def hand_table(env):
    s0 = env.initial_state()
    s_a = env.next_state(s0, 'a2', 'success')          # A controlled, remaining 1
    s_f = env.next_state(s0, 'a2', 'failure')          # a2 failed at E, remaining 1
    return {env.decision_key(s0): {'a1': 50.0, 'a2': 80.0},
            env.decision_key(s_a): {'a1': 60.0, 'a3': 90.0},
            env.decision_key(s_f): {'a1': 40.0}}


def test_scores_by_hand_on_the_fixture():
    env = fx.make_env()
    occ, score, _ = ca.advantage_occupancy(env, hand_table(env), q_chooser(env, hand_table(env)))
    # start: a2 (adv 80-50=30, reach 1); A: a3 (adv 90-60=30, reach 0.9); E after a2 failure: a1 alone (adv 40-0, reach 0.05)
    assert occ == pytest.approx({'a2': 1.0, 'a3': 0.9, 'a1': 0.05})
    assert score == pytest.approx({'a2': 30.0, 'a3': 27.0, 'a1': 2.0})


def test_occupancy_equals_the_old_occupancy_ranking_input():
    env = fx.make_env(horizon=3)
    q, _ = gq.train(env, 1, HP, 400)
    occ, _, _ = ca.advantage_occupancy(env, q, q_chooser(env, q))
    assert occ == pytest.approx(cr.policy_occupancy(env, q_chooser(env, q)))


def test_a_fallback_state_has_zero_advantage():
    env = fx.make_env()
    table = {env.decision_key(env.initial_state()): {'a1': 50.0, 'a2': 80.0}}   # deeper states unknown -> fallback
    _, score, states = ca.advantage_occupancy(env, table, q_chooser(env, table))
    assert all(s['advantage'] == 0.0 for s in states if s['remaining_steps'] == 1)
    assert score['a2'] == pytest.approx(30.0)


def test_ranking_order_ties_and_filler():
    keys = {'e1': 'k4', 'e2': 'k3', 'e3': 'k2', 'e4': 'k1', 'e5': 'k0'}
    score = {'e1': 5.0, 'e2': 5.0}
    occ = {'e1': 1.0, 'e2': 1.0, 'e3': 0.9}
    chosen, info = ca.rank_advantage(score, occ, keys, 3, keys.get)
    assert chosen == ['e2', 'e1', 'e3'] and info == {'positive_score': 2, 'zero_advantage_occupied': 1, 'filler': 0}
    chosen, info = ca.rank_advantage(score, occ, keys, 4, keys.get)
    assert chosen[-1] == 'e5' and info['filler'] == 1     # filler only after every occupied edge, smallest edge_key first


def test_ranking_never_changes_the_q_table_policy_or_return():
    env = fx.make_env(horizon=3)
    q, _ = gq.train(env, 1, HP, 400)
    before = copy.deepcopy(q)
    ret = ev.evaluate(env, q_chooser(env, q))['return']
    occ, score, _ = ca.advantage_occupancy(env, q, q_chooser(env, q))
    ca.rank_advantage(score, occ, env.actions_dict, 3, lambda a: env.get_action_params(a).edge_key)
    assert q == before and ev.evaluate(env, q_chooser(env, q))['return'] == ret


def test_module_reads_no_dp_baseline_remediation_or_probability_for_scoring():
    tree = ast.parse(inspect.getsource(ca))
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(tree) if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {'get_action_params', 'success_probability', 'failure_probability', 'detection_probability', 'solve',
                        'plan_static_path', 'greedy_chooser', 'remove_edges', 'delta_V', 'value', 'manifest_sha256'}
    imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
              {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not [m for m in imports if any(f in m for f in ('exact_eval', 'static_baselines', 'diagnosis', 'choke_ranking_v1'))]

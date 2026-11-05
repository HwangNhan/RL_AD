"""Evaluation and fairness of reward_profile_rigaki_goel_v1: DP / exact evaluator match the hand calculation; every policy
reads the same manifest; Dijkstra uses -ln ps; Q-learning cannot receive DP information; the old locked files are unchanged."""
import ast
import hashlib
import inspect
import math
import pickle
from pathlib import Path

import pytest
import yaml

from rladpath.env import grounded_exact_eval_v2 as ev
from rladpath.env import grounded_fixture_v2 as fx
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.experiment_v2 import grounded_static_baselines as gsb
from rladpath.experiment_v2.pilot_v22 import q_chooser
from rladpath.training import grounded_q_trainer_v2 as gq

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml'
E = fx.EXPECTED
HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'gamma': 1.0, 'epsilon_start': 1.0, 'epsilon_min': 0.4,
      'epsilon_decay': 0.999, 'reverse_episode_replay': True, 'reverse_replay_passes': 1, 'exploration': 'count_based'}


def test_dp_value_matches_the_hand_calculation():
    env = fx.make_env()
    dp = ev.solve(env)
    assert dp['value'] == pytest.approx(E['dp'], abs=1e-12)
    assert dp['choose'](env.initial_state()) == E['dp_best_start']


def test_exact_evaluator_matches_the_hand_calculation_and_the_return_identity():
    env = fx.make_env()
    result = ev.evaluate(env, ev.solve(env)['choose'])
    assert result['return'] == pytest.approx(E['dp'], abs=1e-12)
    assert result['p_goal'] == pytest.approx(E['dp_p_goal'], abs=1e-12)
    assert result['p_detected'] == pytest.approx(E['dp_p_detected'], abs=1e-12)
    assert result['expected_actions'] == pytest.approx(E['dp_expected_actions'], abs=1e-12)
    assert result['identity_error'] <= 1e-9
    assert ev.evaluate(env, ev.smallest_id_chooser(env))['return'] == pytest.approx(E['smallest_id'], abs=1e-12)


def test_evaluated_dp_policy_equals_the_dp_value_bit_for_bit():
    env = fx.make_env(horizon=3)
    dp = ev.solve(env)
    assert ev.evaluate(env, dp['choose'])['return'] == dp['value']


def test_dp_is_an_upper_bound_of_every_non_stopping_policy_on_the_fixture():
    env = fx.make_env(horizon=3)
    dp = ev.solve(env)['value']
    for choose in (ev.smallest_id_chooser(env), gsb.greedy_chooser(env)):
        assert ev.evaluate(env, choose)['return'] <= dp + 1e-9


def test_last_step_shortcut_equals_the_generic_goal_check():
    from rladpath.env.reward_reference_exact import successor_ad
    env = fx.make_env()
    for ad in (env.initial_state().ad_state, env.next_state(env.initial_state(), 'a2', 'success').ad_state):
        for a in env.available(ad):
            assert ev.completes_goal(env, ad, a) == env.base_env.is_goal(successor_ad(env.base_env, ad, a))


def test_dijkstra_uses_minus_ln_ps_and_finds_the_max_success_path():
    env = fx.make_env()
    weight = gsb.max_success_weight(env)
    assert weight('a1') == pytest.approx(-math.log(0.7)) and weight('a3') == pytest.approx(-math.log(0.98))
    assert gsb.plan_max_success_path(env) == E['dijkstra_path']


def test_static_path_stop_and_fallback_match_the_hand_calculation():
    env = fx.make_env()
    path = gsb.plan_max_success_path(env)
    assert ev.static_path_evaluate(env, path, 'stop')['return'] == pytest.approx(E['dijkstra_stop'], abs=1e-12)
    assert ev.static_path_evaluate(env, path, 'fallback')['return'] == pytest.approx(E['dijkstra_fallback'], abs=1e-12)


def test_greedy_matches_the_hand_calculation():
    env = fx.make_env()
    assert ev.evaluate(env, gsb.greedy_chooser(env))['return'] == pytest.approx(E['greedy'], abs=1e-12)


def test_every_policy_refuses_an_env_with_another_manifest():
    env = fx.make_env()
    wrong = '0' * 64
    with pytest.raises(ValueError):
        ev.solve(env, expected_manifest_sha256=wrong)
    with pytest.raises(ValueError):
        ev.evaluate(env, ev.smallest_id_chooser(env), expected_manifest_sha256=wrong)
    with pytest.raises(ValueError):
        ev.static_path_evaluate(env, ['a2', 'a3'], expected_manifest_sha256=wrong)
    with pytest.raises(ValueError):
        gsb.plan_max_success_path(env, expected_manifest_sha256=wrong)
    with pytest.raises(ValueError):
        gsb.greedy_chooser(env, expected_manifest_sha256=wrong)
    with pytest.raises(ValueError):
        gq.train(env, 1, HP, 10, expected_manifest_sha256=wrong)


def test_all_policies_read_probabilities_from_the_same_manifest():
    env = fx.make_env()
    sha = env.manifest_sha256
    view = gq.TrainView(env, filtered=True)
    assert view.manifest_sha256 == sha and view.get_action_params('a1') is env.get_action_params('a1')
    ev.solve(env, expected_manifest_sha256=sha)
    gsb.plan_max_success_path(env, expected_manifest_sha256=sha)
    gsb.greedy_chooser(env, expected_manifest_sha256=sha)


def test_changing_the_manifest_changes_every_policy_value_consistently():
    other = gt2.explicit_manifest(fx.actions(), {'a1': (0.0, 0.0), 'a2': (0.2, 0.2), 'a3': (0.2, 0.2)})
    env = fx.make_env(manifest=other)
    dp = ev.solve(env)
    assert dp['choose'](env.initial_state()) == 'a1' and dp['value'] == pytest.approx(99.0)
    assert gsb.plan_max_success_path(env) == ['a1']


def test_q_trainer_module_does_not_import_dp_or_baselines():
    tree = ast.parse(inspect.getsource(gq))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.add(node.module or '')
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    forbidden = ('grounded_exact_eval_v2', 'grounded_static_baselines', 'static_baselines', 'reward_reference_exact', 'adaptive_gate')
    assert not [n for n in names if any(f in n for f in forbidden)]


def test_q_training_is_identical_whether_or_not_dp_was_solved_first():
    first = gq.train(fx.make_env(horizon=3), 1, HP, 300)[0]
    env = fx.make_env(horizon=3)
    ev.solve(env)
    gsb.plan_max_success_path(env)
    second = gq.train(env, 1, HP, 300)[0]
    assert pickle.dumps(first, protocol=4) == pickle.dumps(second, protocol=4)


def test_q_learns_the_fixture_optimum_and_never_exceeds_dp():
    env = fx.make_env()
    q, tel = gq.train(env, 1, HP, 2000)
    result = ev.evaluate(env, q_chooser(env, q))
    assert result['return'] <= ev.solve(env)['value'] + 1e-9
    assert result['return'] == pytest.approx(E['dp'], abs=1e-9)
    assert tel['episodes_completed'] == 2000 and sum(tel['sampled_outcomes'].values()) == tel['environment_steps']


def test_q_state_keys_hold_remaining_steps_and_failed_edges():
    env = fx.make_env(horizon=3)
    q, _ = gq.train(env, 1, HP, 500)
    assert any(key[1] for key in q)                       # some key carries a failed edge
    assert {key[0][0] for key in q} >= {2, 3}             # remaining_steps is part of the key


# ---- integrity of the old locked files ------------------------------------------------------------------------------------
def test_old_locked_files_still_have_their_recorded_hashes():
    plan = yaml.safe_load(PLAN.read_text(encoding='utf-8'))
    changed = {p: s for p, s in plan['locked_dependencies'].items()
               if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != s}
    assert not changed

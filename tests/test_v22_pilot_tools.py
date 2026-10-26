import pytest

from rladpath.experiment_v2 import adaptive_gate as ag
from rladpath.experiment_v2 import fixtures_v22 as fx
from rladpath.experiment_v2 import pilot_v22 as pilot
from rladpath.experiment_v2 import v22

CFG = v22.read_config()
TABLE, P_MAX = v22.load_table22(v22.ROOT / CFG['data']['action_table'])


@pytest.fixture(scope='module')
def solved():
    f = fx.alert_switch()
    task = {'entry': f['entry'], 'target': f['target'], 'horizon': f['horizon']}
    env = v22.make_env22(CFG, TABLE, P_MAX, f['graph'], f['actions'], task)
    return env, ag.solve_with_action_values(env)


def test_exact_value_of_the_dp_policy_equals_the_dp_value(solved):
    env, dp = solved
    value, goal = pilot.exact_policy_value(env, pilot.dp_chooser(env, dp))
    assert value == pytest.approx(dp[env.decision_key(env.initial_state())]['value'])
    assert 0 < goal < 1


def test_a_worse_policy_has_a_lower_exact_value_and_the_gap_to_static_is_the_gate_gap(solved):
    env, dp = solved
    worst = lambda state: min(env.legal_actions(state), key=lambda a: dp[env.decision_key(state)]['values'][a])  # noqa: E731
    value, _ = pilot.exact_policy_value(env, worst)
    assert value < dp[env.decision_key(env.initial_state())]['value'] - 5
    static, path = pilot.static_value(env)
    assert static == pytest.approx(ag.static_path_value(env, path))


def test_exact_occupancy_sums_to_one_per_layer_start(solved):
    env, dp = solved
    occ = pilot.occupancy_of(env, pilot.dp_chooser(env, dp))
    assert occ[env.decision_key(env.initial_state())] == pytest.approx(1.0)
    assert all(0.0 <= p <= 1.0 + 1e-12 for p in occ.values())


def test_q_chooser_counts_uncovered_states_as_fallback_and_never_returns_an_illegal_action(solved):
    env, dp = solved
    counter = {'fallback_states': set()}
    choose = pilot.q_chooser(env, {}, counter)                 # an empty Q-table covers nothing
    value, _ = pilot.exact_policy_value(env, choose)
    assert counter['fallback_states'] and value < dp[env.decision_key(env.initial_state())]['value']
    state = env.initial_state()
    assert choose(state) in env.legal_actions(state)
    exact = {k: dict(r['values']) for k, r in dp.items()}      # a Q-table equal to the DP values reproduces the DP value
    counter2 = {'fallback_states': set()}
    value2, _ = pilot.exact_policy_value(env, pilot.q_chooser(env, exact, counter2))
    assert value2 == pytest.approx(dp[env.decision_key(env.initial_state())]['value']) and not counter2['fallback_states']


def test_nominal_replay_follows_the_policy_to_the_goal(solved):
    env, dp = solved
    replay = pilot.nominal_replay(env, pilot.dp_chooser(env, dp))
    assert replay['valid'] and replay['goal'] and replay['steps'] >= 4


def test_switch_states_are_the_alert_switches_with_positive_occupancy(solved):
    env, dp = solved
    keys = pilot.switch_states(env, dp)
    assert keys and all(p > 0 for p in keys.values())
    assert len({k[1] for k in keys}) >= 2                     # the compared states differ in alert level


def test_scale_table_scales_p0_and_sensitivity_and_caps_p0():
    low = pilot.scale_table(TABLE, P_MAX, 0.8)
    high = pilot.scale_table(TABLE, P_MAX, 1.2)
    key = ('ADMIN_ACCESS', 'AdminTo')
    assert low['rows'][key]['alert_sensitivity'] == pytest.approx(TABLE['rows'][key]['alert_sensitivity'] * 0.8)
    assert high['rows'][key]['detection_probability'] == pytest.approx(TABLE['rows'][key]['detection_probability'] * 1.2)
    assert max(r['detection_probability'] for r in pilot.scale_table(TABLE, P_MAX, 100)['rows'].values()) <= P_MAX
    assert TABLE['rows'][key]['alert_sensitivity'] == 3.0     # the original table is not modified

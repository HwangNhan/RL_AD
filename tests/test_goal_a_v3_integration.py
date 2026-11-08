"""Train, exact evaluation and topology baselines share the v3 decisions."""

import pytest

from rladpath.env.goal_a_v3 import adapter, baselines, choke, exact, export, training
from rladpath.env.goal_a_v3.model import STOP_ACTION_ID, remove_edges
from rladpath.training.grounded_telemetry_v2 import q_sha256

from test_goal_a_v3_stop_slicing import ADMIN, environments


HP = {'alpha': .5, 'gamma': 1., 'epsilon_start': 1., 'epsilon_min': .4,
      'epsilon_decay': .999, 'alpha_schedule': 'visit', 'exploration': 'count_based',
      'reverse_episode_replay': True, 'reverse_replay_passes': 1}


def test_filter_keeps_stop_and_excludes_it_from_graph_search():
    env, _ = environments()
    initial = env.initial_state()
    useful = next(a for a in env.real_legal_actions(initial) if env.actions_dict[a]['target'] == ADMIN)
    failed = env.next_state(initial, useful, 'failure')
    assert STOP_ACTION_ID in training.TrainView(env).legal_actions(failed)
    assert STOP_ACTION_ID not in (baselines.shortest_path(env) or [])
    assert baselines.Greedy(env)(failed) is None


def test_seed_repeat_and_q_policy_below_exact_value():
    env, _ = environments()
    first, _ = training.train(env, 1, HP, 100)
    second, _ = training.train(env, 1, HP, 100)
    assert q_sha256(first) == q_sha256(second)
    assert first[env.decision_key(env.initial_state())][STOP_ACTION_ID] == 0.0

    def choose(state):
        legal = env.legal_actions(state)
        row = first.get(env.decision_key(state), {})
        return max(legal, key=lambda action: (row.get(action, 0.0), action)) if legal else None

    assert exact.evaluate(env, choose)['return'] <= exact.solve(env)['value'] + 1e-12


def test_stop_never_appears_in_choke_candidates_or_occupancy():
    env, _ = environments()
    optimal = exact.solve(env)['choose']
    occupancy = choke.policy_occupancy(env, optimal)
    candidates = choke.edge_candidates(env)
    assert STOP_ACTION_ID not in occupancy
    assert STOP_ACTION_ID not in candidates
    selected, _ = choke.rank_edges(env, occupancy, 3, set(env.actions_dict))
    assert STOP_ACTION_ID not in selected
    assert choke.alternative_edge_coverage(env, occupancy, selected) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        remove_edges(env, {STOP_ACTION_ID})
    with pytest.raises(ValueError):
        choke.edge_candidates(env, {STOP_ACTION_ID})
    with pytest.raises(ValueError):
        choke.alternative_edge_coverage(env, occupancy, {STOP_ACTION_ID})


def test_existing_production_occupancy_handles_policy_stop():
    env, _ = environments()
    result = choke.exact_policy_occupancy(env, exact.solve(env)['choose'])
    assert STOP_ACTION_ID not in result['edge_attempt_occupancy']
    assert result['p_stop'] == pytest.approx(0.2)
    assert sum(result[k] for k in ('p_stop', 'p_goal', 'p_detected', 'p_other')) == pytest.approx(1.0)
    stop = choke.exact_policy_occupancy(env, lambda state: STOP_ACTION_ID)
    assert stop['p_stop'] == 1 and stop['expected_real_actions'] == 0 and not stop['edge_attempt_occupancy']


def test_shared_edge_key_rejects_stop():
    with pytest.raises(ValueError):
        adapter.v3_edge_key(STOP_ACTION_ID, {})


def test_shared_manifest_builder_rejects_stop():
    with pytest.raises(ValueError):
        adapter.explicit_v3_manifest({STOP_ACTION_ID: {}}, {STOP_ACTION_ID: (0.1, 0.1)})
    with pytest.raises(ValueError):
        adapter.build_v3_manifest({STOP_ACTION_ID: {}}, 1)
    with pytest.raises(ValueError):
        adapter.explicit_v3_manifest({}, {STOP_ACTION_ID: (0.1, 0.1)})
    with pytest.raises(ValueError):
        adapter.build_v3_manifest({'real': {'id': STOP_ACTION_ID}}, 1)
    env, _ = environments()
    assert adapter.build_v3_manifest(env.actions_dict, 1)['bytes'] == adapter.build_v3_manifest(env.actions_dict, 1)['bytes']


def test_export_stop_only_and_real_edge_then_stop():
    env, _ = environments()
    edge = next(iter(env.actions_dict))
    result = {'stopped': True, 'terminal_reason': 'voluntary_stop', 'p_stop': 1.0, 'real_edges': []}
    assert export.export_result_dict(env, result)['path']['real_edges'] == []
    result['real_edges'] = [edge]
    payload = export.export_result_dict(env, result)
    assert [item['id'] for item in payload['path']['real_edges']] == [edge]
    assert payload['terminal']['reason'] == 'voluntary_stop'
    for content in (export.export_result_json(env, result), export.export_result_csv(env, result), export.export_result_markdown(env, result)):
        assert STOP_ACTION_ID not in content
    with pytest.raises(ValueError):
        export.export_result_dict(env, {'real_edges': [STOP_ACTION_ID]})

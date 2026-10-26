import pytest
from test_scenario_contract import fixture
from rladpath.scenarios import validate_returned_path
from rladpath.env.attack_path_env import AttackPathEnv


def test_scenario_goal_mode_cannot_differ_from_environment():
    graph, actions, scenario = fixture()
    env = AttackPathEnv(graph, actions, 'S', 'T', goal_mode='PRIVILEGE_REACHED')
    with pytest.raises(ValueError, match='goal mode differs'):
        validate_returned_path(scenario, env, ['a'])

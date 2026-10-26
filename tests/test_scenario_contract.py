import networkx as nx
import pytest
from rladpath.scenarios import validate_scenario, validate_returned_path
from rladpath.env.attack_path_env import AttackPathEnv


def fixture():
    graph = nx.MultiDiGraph()
    graph.add_nodes_from(['S', 'T', 'OTHER'])
    actions = {'a': {'id': 'a', 'type': 'KERBEROAST', 'source': 'S', 'target': 'T', 'capability': 'hasspn'},
               'b': {'id': 'b', 'type': 'KERBEROAST', 'source': 'S', 'target': 'OTHER', 'capability': 'hasspn'}}
    scenario = {'name': 'exact', 'dataset_id': 'TEST', 'entry_node': 'S', 'target_node': 'T',
                'goal_mode': 'OBJECT_CONTROL', 'expected_reachable': True, 'status': 'toy_fixture',
                'expected_actions': [{'type': 'KERBEROAST', 'source': 'S', 'target': 'T', 'capability': 'hasspn'}]}
    return graph, actions, scenario


@pytest.mark.parametrize('field,value', [('source','OTHER'), ('target','OTHER'), ('type','ASREP_ROAST'), ('capability','wrong')])
def test_exact_action_catalog_rejects_wrong_instance(field, value):
    graph, actions, scenario = fixture()
    actions.pop('b')
    scenario['expected_actions'][0][field] = value
    with pytest.raises(ValueError, match='Expected action missing'):
        validate_scenario(scenario, 'TEST', graph, actions)


def test_exact_instance_required_on_returned_path():
    graph, actions, scenario = fixture()
    scenario['expected_actions'][0]['target'] = 'OTHER'
    validate_scenario(scenario, 'TEST', graph, actions)
    env = AttackPathEnv(graph, actions, 'S', 'T')
    with pytest.raises(ValueError, match='exact expected'):
        validate_returned_path(scenario, env, ['a'])


def test_wrong_path_endpoint_rejected():
    graph, actions, scenario = fixture()
    with pytest.raises(ValueError, match='target/goal'):
        validate_returned_path(scenario, AttackPathEnv(graph, actions, 'S', 'T'), ['b'])


def test_legacy_scenario_emits_deprecation(capsys):
    graph, actions, scenario = fixture()
    scenario.pop('expected_actions')
    scenario['expected_action'] = 'KERBEROAST'
    assert validate_scenario(scenario, 'TEST', graph, actions) == ('S', 'T')
    assert 'DEPRECATED' in capsys.readouterr().out


def test_goal_mode_validation():
    graph, actions, scenario = fixture()
    scenario['goal_mode'] = 'INVALID'
    with pytest.raises(ValueError, match='goal_mode'):
        validate_scenario(scenario, 'TEST', graph, actions)

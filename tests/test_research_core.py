import networkx as nx
import pytest
from rladpath.actions.action_model import build_action_candidates
from rladpath.planning import plan,survey,replay
from rladpath.analysis import analyze,evaluate,collection_equivalence
from rladpath.security import rank_choke_points,remediate
from rladpath.agents.qlearning import QLearningAgent
from scripts.verify_policy_choice import fixture


def test_genericwrite_user_or_computer_is_not_unconditional_object_control():
    graph=nx.MultiDiGraph()
    graph.add_node('S',type='User')
    for kind in ['User','Computer','Group']:
        graph.add_node(kind,type=kind)
        graph.add_edge('S',kind,relation='ACLCapability',rights='GenericWrite')
    actions=build_action_candidates(graph)
    assert {a['target'] for a in actions.values()}=={'Group'}


def test_scenario_names_do_not_generate_roasting_actions():
    graph=nx.MultiDiGraph();graph.add_node('web-admin-mail',type='User',enabled=True)
    assert build_action_candidates(graph)=={}


def aid(env,source,target):
    return next(k for k,a in env.actions_dict.items() if (a['source'],a['target'])==(source,target))


@pytest.mark.parametrize('kind,reachable,length', [('choice',True,2),('tight',True,2),('unreachable',False,None),('insufficient',False,None)])
def test_bounded_planner_uses_shared_control_state(kind,reachable,length):
    env=fixture(kind);result=plan(env)
    assert result['reachable'] is reachable and result['path_length']==length
    if reachable:assert replay(env,result['path'])['success']


def test_dijkstra_can_prefer_longer_lower_cost_path_and_reject_negative_cost():
    env=fixture();config={'version':'hand-v1','units':'modeled effort','by_action':{aid(env,'S','A'):5}}
    result=plan(env,'dijkstra',config)
    assert result['path_length']==3 and result['total_cost']==3
    config['by_action'][aid(env,'S','A')]=-1
    with pytest.raises(ValueError,match='nonnegative'):plan(env,'dijkstra',config)


def test_resource_limit_never_means_unreachable():
    assert plan(fixture(),max_states=1)['reachable'] is None
    assert survey(fixture(),max_states=1)['status']=='inconclusive'
    assert survey(fixture())['initial_valid_actions']==3


def test_hand_returns_and_detour_do_not_require_learning():
    env=fixture();path=[aid(env,'S','D'),aid(env,'S','A'),aid(env,'G','T')]
    assert replay(env,path)['total_reward']==98
    assert replay(env,path)['discounted_return_gamma_0_9']==pytest.approx(79.1)
    env.reset();_,_,term,_,info=env.step(path[0]);assert not term and not info['dead_end']
    with pytest.raises(ValueError,match='unavailable'):replay(env,[aid(env,'G','T')])


def test_choke_coverage_deduplicates_and_remediation_retains_alternative():
    env=fixture();short=[aid(env,'S','A'),aid(env,'G','T')];long=[aid(env,'S','B'),aid(env,'B','C'),aid(env,'C','T')]
    rank=rank_choke_points(env,[short,short,long]);assert rank['unique_paths']==2 and rank['duplicate_paths_removed']==1
    assert all(r['path_coverage']<=1 for r in rank['ranking'])
    change=next(r for r in rank['ranking'] if r['kind']=='membership')
    graph,actions=remediate(env.G,change)
    assert env.G.has_edge('A','G') and not graph.has_edge('A','G')
    after=type(env)(graph,actions,'S','T',3)
    assert plan(after)['path_length']==3


def test_real_seeds_keep_expected_failures_and_evaluation_does_not_train():
    env=fixture('insufficient');agent=QLearningAgent(env,seed=42)
    before=(agent.q_table.copy(),agent.rng.getstate())
    assert not evaluate(env,agent)['success']
    assert before==(agent.q_table,agent.rng.getstate())
    result=analyze(env,seeds=[42,43],episodes=5,remediation_limit=0)
    assert len(result['runs'])==2
    assert all(r['evaluation_status']=='evaluated_unsuccessful' for r in result['runs'])
    assert result['summary']['trained']['successful_path_length']['mean'] is None


def test_missing_collection_evidence_is_inconclusive():
    assert collection_equivalence({}, {})['status']=='inconclusive'


def test_replication_goal_does_not_imply_group_membership():
    from rladpath.env.attack_path_env import AttackPathEnv
    graph=nx.MultiDiGraph();graph.add_node('S',type='User');graph.add_node('DOMAIN',type='Domain')
    graph.add_node('DA',type='Group');graph.add_edge('S','DOMAIN',relation='DCSyncCapability')
    actions=build_action_candidates(graph)
    env=AttackPathEnv(graph,actions,'S','DOMAIN',goal_mode='REPLICATION_REACHED')
    assert plan(env)['reachable'] is True
    group=AttackPathEnv(graph,actions,'S','DA',goal_mode='PRIVILEGE_REACHED')
    assert plan(group)['reachable'] is False
    with pytest.raises(ValueError,match='Domain'):AttackPathEnv(graph,actions,'S','DA',goal_mode='REPLICATION_REACHED')

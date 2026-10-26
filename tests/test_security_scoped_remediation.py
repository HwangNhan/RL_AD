"""Synthetic in-memory security fixtures; no collected AD or measured risk claims."""
from copy import deepcopy
import csv
import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.actions.evidence import action_evidence
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.analysis import analyze
from rladpath.planning import plan, replay, survey
from rladpath.security import rank_choke_points, remediate
from rladpath.reporting import write_research_tables


def security_fixture(kind='shared_permission'):
    graph=nx.MultiDiGraph(action_model_version='a3-capabilities-v2',source_type='synthetic_fixture')
    for node in ('S','A','B','U'):
        graph.add_node(node,type='User',enabled=True,domain_sid='DOM',name=node)
    for node in ('H','H0','G'):
        graph.add_node(node,type='Group',domain_sid='DOM',name=node)
    graph.add_node('T',type='Computer',name='T')
    graph.add_node('DOM',type='Domain',name='DOM')
    if kind in ('shared_permission','independent','unreachable'):
        for actor in ('A','B'):
            graph.add_edge('S',actor,relation='ACLCapability',rights='GenericAll')
            if kind=='shared_permission':graph.add_edge(actor,'H',relation='MemberOf')
            elif kind=='independent':graph.add_edge(actor,'T',relation='AdminTo')
        if kind=='shared_permission':
            graph.add_edge('H','G',relation='ACLCapability',rights='AddMember')
            graph.add_edge('G','T',relation='AdminTo')
        entry,target,goal,horizon='S','T','OBJECT_CONTROL',3 if kind=='shared_permission' else 2
    else:
        entry,target,goal,horizon='U','G','MEMBERSHIP_REACHED',4
        if kind=='direct':holder='U'
        elif kind=='dynamic':
            graph.add_edge('U','H',relation='ACLCapability',rights='AddMember')
            holder='H'
        else:
            holder='H'
            if kind=='nested':
                graph.add_edge('U','H0',relation='MemberOf')
                graph.add_edge('H0','H',relation='MemberOf')
            else:graph.add_edge('U','H',relation='MemberOf')
        graph.add_edge(holder,'G',relation='ACLCapability',rights='AddMember,WriteOwner')
    return AttackPathEnv(graph,build_action_candidates(graph),entry,target,horizon,goal)


def add_action(env,target='G'):
    return next(a for a in env.actions_dict.values() if a['type']=='ADD_MEMBER' and a['source']=='U' and a['target']==target)


@pytest.mark.parametrize('kind',['direct','via_group','nested'])
def test_addmember_removes_holder_right_and_preserves_other_rights(kind):
    env=security_fixture(kind); action=add_action(env); original=deepcopy(env.G)
    assert plan(env)['reachable']
    graph,actions=remediate(env.G,{'kind':'action','action':action})
    holder=action['permission_holder']
    rights={r for d in graph.get_edge_data(holder,'G').values() for r in d.get('rights','').split(',')}
    assert rights=={'WriteOwner'}
    assert not any(a['type']=='ADD_MEMBER' and a['target']=='G' and a['permission_holder']==holder for a in actions.values())
    assert plan(env.clone(graph,actions))['reachable'] is False
    assert nx.utils.graphs_equal(env.G,original)
    assert list(graph.edges(data='relation')).count(('U','H0','MemberOf'))==(1 if kind=='nested' else 0)


def test_common_permission_is_aggregated_across_actor_specific_actions():
    env=security_fixture(); paths=survey(env)['paths']
    ranking=rank_choke_points(env,paths+[paths[0]])
    assert ranking['unique_paths']==2 and ranking['duplicate_paths_removed']==1
    common=next(r for r in ranking['ranking'] if r['kind']=='permission' and r['permission']['source']=='H')
    assert common['permission']==dict(source='H',target='G',relation='ACLCapability',capability='AddMember')
    assert common['paths_affected']==2 and common['path_coverage']==1
    graph,actions=remediate(env.G,common)
    assert plan(env.clone(graph,actions))['reachable'] is False
    assert not ranking['global_choke_point_claim']


def test_dynamic_membership_witness_has_provenance_and_not_graph_remediation():
    env=security_fixture('dynamic'); path=[add_action(env,'H')['id'],add_action(env)['id']]
    assert replay(env,path)['success']
    state,*_=env.transition(env.initial_state(),path[0],0)
    evidence=action_evidence(env.G,env.actions_dict[path[1]],state)
    assert evidence['membership_witness']==[dict(source='U',target='H',relation='MemberOf',origin='state_added')]
    ranking=rank_choke_points(env,[path])
    row=next(r for r in ranking['ranking'] if r['kind']=='membership' and r['edge']['target']=='H')
    assert row['remediable'] is False and row['producer_action_id']==path[0]
    with pytest.raises(ValueError,match='state|dynamic'):remediate(env.G,row)


def test_evidence_records_only_the_consumed_acl_right():
    env=security_fixture('direct'); action=add_action(env)
    env.G.add_edge('U','G',relation='ACLCapability',rights='GenericAll')
    evidence=action_evidence(env.G,action,env.initial_state())
    assert len(evidence['observed_evidence'])==1
    assert 'AddMember' in evidence['observed_evidence'][0]['rights']


def test_session_remediation_removes_session_and_keeps_unrelated_acl():
    graph=nx.MultiDiGraph();graph.add_node('C',type='Computer');graph.add_node('U',type='User')
    graph.add_edge('C','U',relation='HasSession')
    graph.add_edge('C','U',relation='ACLCapability',rights='GenericAll')
    action=next(a for a in build_action_candidates(graph).values() if a['type']=='SESSION_CREDENTIAL_ACCESS')
    reduced,actions=remediate(graph,{'kind':'action','action':action})
    assert not any(a['type']=='SESSION_CREDENTIAL_ACCESS' for a in actions.values())
    assert any(d['rights']=='GenericAll' for d in reduced.get_edge_data('C','U').values())


def test_analysis_independent_alternative_and_export(tmp_path):
    env=security_fixture('independent')
    report=analyze(env,seeds=[42],episodes=30,remediation_limit=100)
    assert report['scope']['goal_spec']==env.goal_spec
    assert report['remediation']
    for simulation in report['remediation']:
        assert simulation['candidate']['remediable']
        assert simulation['before_bfs']['reachable'] is True
        assert simulation['after_bfs']['reachable'] is True
        assert simulation['conclusion']=='alternative_found'
        assert simulation['after_dijkstra']['score']['success']
        assert simulation['scope']==report['scope']
        assert simulation['old_policy_evaluation'] is not None
    write_research_tables(tmp_path,report)
    with (tmp_path/'remediation.csv').open() as stream:
        assert list(csv.DictReader(stream))
    assert (tmp_path/'research_report.html').is_file()


def test_sample_coverage_is_not_global_cut_and_sampling_methods_are_honored():
    env=security_fixture('independent')
    report=analyze(env,seeds=[42],episodes=5,path_methods=['bfs'],max_paths=1,remediation_limit=10)
    assert report['security_choke_points']['unique_paths']==1
    assert report['security_choke_points']['sampling']['methods']==['bfs']
    assert all(r['path_coverage']==1 for r in report['security_choke_points']['ranking'])
    assert all(r['conclusion']=='alternative_found' for r in report['remediation'])


@pytest.mark.parametrize('kind,budget,status,reachable',[('unreachable',2000,'unreachable',False),
                                                      ('independent',1,'inconclusive',None)])
def test_unreachable_and_search_exhaustion_stay_distinct(kind,budget,status,reachable):
    env=security_fixture(kind)
    report=analyze(env,seeds=[42],episodes=3,max_states=budget,remediation_limit=5,
                   path_methods=['survey','bfs','dijkstra'])
    assert report['bfs']['status']==status and report['bfs']['reachable'] is reachable
    assert report['dijkstra']['status']==status
    assert report['security_choke_points']['unique_paths']==0
    assert report['remediation']==[]


def test_planner_scores_and_rl_use_same_gamma_cost_and_scope():
    env=security_fixture('independent')
    report=analyze(env,seeds=[42],episodes=50,gamma=.7,remediation_limit=0)
    for algorithm in ('bfs','dijkstra'):
        value=report[algorithm]
        assert value['score']['gamma']==.7
        assert value['score']['discounted_return']==pytest.approx(-1+.7*100)
        assert value['score']['success']==report['runs'][0]['trained']['success']
    assert report['scope']==dict(source_id='S',target_id='T',goal_mode=env.goal_mode,
        goal_spec=env.goal_spec,max_steps=2,action_model_version=env.action_model_version)


def test_incomplete_or_invalid_paths_never_enter_ranking():
    env=security_fixture('independent'); path=plan(env)['path']
    with pytest.raises(ValueError):rank_choke_points(env,[path[:1]])
    with pytest.raises(ValueError):rank_choke_points(env,[path+[path[0]]])


def test_completed_goal_at_horizon_is_in_survey():
    env=security_fixture('independent')
    result=survey(env)
    assert result['unique_paths_found']==2
    assert all(replay(env,path)['success'] for path in result['paths'])


def test_alternative_nested_witness_prevents_false_bottleneck_claim():
    env=security_fixture('nested')
    env.G.add_node('H1',type='Group',domain_sid='DOM')
    env.G.add_edge('U','H1',relation='MemberOf')
    env.G.add_edge('H1','H',relation='MemberOf')
    env=env.clone(actions_dict=build_action_candidates(env.G))
    report=analyze(env,seeds=[42],episodes=5,remediation_limit=100)
    candidate=next(row for row in report['remediation'] if row['kind']=='membership' and row['candidate']['edge']['target']=='H0')
    assert candidate['candidate']['path_coverage']==1
    assert candidate['after_bfs']['reachable'] is True
    assert candidate['sample_replay']['invalidated']==0
    assert candidate['conclusion']=='alternative_found'
    assert candidate['after_bfs']['score']['action_evidence'][0]['membership_witness'][0]['target']=='H1'


def test_post_remediation_limit_does_not_mean_blocked():
    report=analyze(security_fixture('independent'),seeds=[42],episodes=30,
                   max_states=1,path_methods=['trained'],remediation_limit=2)
    assert report['remediation']
    assert all(row['after_bfs']['reachable'] is None and row['conclusion']=='inconclusive' for row in report['remediation'])
    assert report['bfs']['limit_reason']=='max_states'


def test_cost_overrides_survive_remediation_without_unknown_deleted_action_errors():
    env=security_fixture('independent');costs={'version':'synthetic-cost-v1','units':'modeled effort',
        'by_action':{aid:2 for aid in env.actions_dict},'by_type':{'ADMIN_ACCESS':2,'CONTROL_OBJECT':2}}
    report=analyze(env,seeds=[42],episodes=5,cost_config=costs,remediation_limit=100)
    assert all(row['after_dijkstra']['total_cost']==4 for row in report['remediation'])


def test_stale_remediation_is_rejected_instead_of_reporting_successful_noop():
    env=security_fixture('direct');change={'kind':'action','action':add_action(env)}
    reduced,_=remediate(env.G,change)
    with pytest.raises(ValueError,match='no-op'):remediate(reduced,change)


def test_initial_effective_membership_goal_has_graph_witnesses():
    env=security_fixture('nested')
    env=AttackPathEnv(env.G,env.actions_dict,'U','H',4,'MEMBERSHIP_REACHED',
        goal_spec={'member_sid':'U','group_sid':'H','membership_mode':'effective'})
    ranking=rank_choke_points(env,[[]])
    assert ranking['unique_paths']==1
    assert len([r for r in ranking['ranking'] if r['kind']=='membership'])==2
    assert all(r['remediable'] for r in ranking['ranking'])


def test_dynamic_witness_retains_all_producing_actions_across_paths():
    env=security_fixture('dynamic')
    env.G.add_edge('U','H0',relation='MemberOf')
    env.G.add_edge('H0','H',relation='ACLCapability',rights='AddMember')
    env=env.clone(actions_dict=build_action_candidates(env.G))
    creators=[a['id'] for a in env.actions_dict.values() if a['type']=='ADD_MEMBER' and a['source']=='U' and a['target']=='H']
    paths=[[aid,add_action(env)['id']] for aid in creators]
    ranking=rank_choke_points(env,paths)
    witness=next(r for r in ranking['ranking'] if r['kind']=='membership' and r['edge']['target']=='H' and not r['remediable'])
    assert set(witness['producer_action_ids'])==set(creators)
    assert witness['producer_action_id'] is None


def test_replication_remediation_updates_derived_relation_and_only_required_source_right():
    graph=nx.MultiDiGraph();graph.add_node('U',type='User');graph.add_node('D',type='Domain')
    graph.add_edge('U','D',relation='ACLCapability',rights='GetChanges,GetChangesAll,WriteOwner')
    graph.add_edge('U','D',relation='DCSyncCapability')
    action=next(a for a in build_action_candidates(graph).values() if a['type']=='DIRECTORY_REPLICATION_ACCESS')
    reduced,actions=remediate(graph,{'kind':'action','action':action})
    assert not any(a['type']=='DIRECTORY_REPLICATION_ACCESS' for a in actions.values())
    assert {d['rights'] for d in reduced.get_edge_data('U','D').values()}=={'GetChanges,WriteOwner'}


def test_privilege_goal_membership_is_ranked_even_when_not_an_action_prerequisite():
    graph=nx.MultiDiGraph()
    for node,kind in [('S','User'),('A','User'),('H','Group')]:graph.add_node(node,type=kind)
    graph.add_edge('S','A',relation='ACLCapability',rights='GenericAll')
    graph.add_edge('A','H',relation='MemberOf')
    env=AttackPathEnv(graph,build_action_candidates(graph),'S','H',3,'PRIVILEGE_REACHED')
    path=plan(env)['path']
    ranking=rank_choke_points(env,[path])
    candidate=next(r for r in ranking['ranking'] if r['kind']=='membership')
    assert candidate['edge']['source']=='A' and candidate['edge']['target']=='H'
    reduced,actions=remediate(graph,candidate)
    assert plan(env.clone(reduced,actions))['reachable'] is False

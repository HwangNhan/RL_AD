"""Synthetic in-memory contract, not a fabricated AD snapshot."""
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.domain.state import ADState
from rladpath.planning import plan
from rladpath.security import remediate


def test_controlled_enabled_domain_user_can_kerberoast_only_in_new_model():
    domain='S-1-5-21-1-2-3'; user=domain+'-1001'; target=domain+'-1002'
    data={'domains':[{'ObjectIdentifier':domain,'Properties':{'name':'SYNTHETIC'}}],
          'users':[{'ObjectIdentifier':sid,'Properties':{'name':sid,'enabled':enabled,'domainsid':domain,
                    'serviceprincipalnames':['synthetic/service'] if sid==target else []}}
                   for sid,enabled in [(user,True),(target,True),(domain+'-1003',False)]],
          'groups':[],'computers':[]}
    old=build_multigraph(data)
    assert not any(a['source']==user and a['type']=='KERBEROAST' for a in build_action_candidates(old).values())
    graph=build_multigraph(data,action_model_version='a3-capabilities-v2')
    actions=build_action_candidates(graph)
    chosen=[a for a in actions.values() if a['source']==user and a['target']==target and a['type']=='KERBEROAST']
    assert len(chosen)==1
    assert not any(a['source']==domain+'-1003' and a['type']=='KERBEROAST' for a in actions.values())
    env=AttackPathEnv(graph,actions,user,target,goal_mode='TGS_ACQUIRED')
    assert plan(env)['reachable'] is True
    obj_env=AttackPathEnv(graph,actions,user,target,goal_mode='OBJECT_CONTROL')
    assert plan(obj_env)['reachable'] is False
    assert chosen[0]['id'] not in env.get_available_actions(ADState(controlled_principals=frozenset({domain})))
    assert build_action_candidates(graph)==actions
    # Derived membership never substitutes for directly controlled credentials.
    graph.add_node('group',type='Group')
    graph.add_edge('group',user,relation='MemberOf')
    assert chosen[0]['id'] not in env.get_available_actions(ADState(controlled_principals=frozenset({'group'})))
    clone, reduced = remediate(graph,{'kind':'action','action':chosen[0]})
    assert clone.graph['action_model_version']=='a3-capabilities-v2'
    assert chosen[0]['id'] not in reduced and chosen[0]['id'] in build_action_candidates(graph)
    from rladpath.actions.evidence import action_evidence
    evidence=action_evidence(graph,chosen[0],{user})
    assert not evidence['exploit_verified'] and 'directly controlled' in evidence['prerequisites'][0]


def test_unknown_domain_and_disabled_targets_do_not_get_authenticated_actions():
    data={'users':[{'ObjectIdentifier':'orphan','Properties':{'enabled':True,'hasspn':True,'domainsid':'missing'}}]}
    graph=build_multigraph(data,action_model_version='a3-capabilities-v2')
    assert not any(a['source']=='orphan' for a in build_action_candidates(graph).values())

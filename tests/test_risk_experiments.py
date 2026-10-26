from copy import deepcopy
import math
import networkx as nx
import pytest
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from rladpath.risk import RiskProfile, RiskEnv, RiskState, score_path
from rladpath.risk_analysis import exact_reference, posture_change, risk_benchmark
from rladpath.risk import model_context,restore_q_table


def example():
    graph=nx.MultiDiGraph()
    for node in ['S','A','B','C','T']:graph.add_node(node,type='Computer' if node=='T' else 'User',name=node)
    for source,target in [('S','A'),('A','T'),('S','B'),('B','C'),('C','T')]:
        graph.add_edge(source,target,relation='ACLCapability',rights='GenericAll')
    actions=build_action_candidates(graph);env=AttackPathEnv(graph,actions,'S','T',3)
    ids={(a['source'],a['target']):aid for aid,a in actions.items()}
    config={'schema_version':1,'profile_id':'synthetic-tradeoff-v1','status':'synthetic_fixture',
            'allowed_dataset_ids':['SYNTHETIC_STEALTH'],'parameter_source':'Constructed test assumptions; not AD or MITRE measurements',
            'assumption':'independent_stationary_actions','weights':{'effort':1,'detection':20,'goal_value':100,'failure_penalty':100},
            'by_type':{'CONTROL_OBJECT':{'success_probability':1,'detection_probability':.01,'effort':1}},
            'by_action':{ids['S','A']:{'success_probability':1,'detection_probability':.4,'effort':1},
                         ids['A','T']:{'success_probability':1,'detection_probability':.4,'effort':1}}}
    return env,ids,config


def test_hand_calculated_risk_and_nonlinear_utility():
    env,ids,cfg=example();profile=RiskProfile(cfg,env.actions_dict,'SYNTHETIC_STEALTH')
    short=score_path(env,[ids['S','A'],ids['A','T']],profile)
    long=score_path(env,[ids['S','B'],ids['B','C'],ids['C','T']],profile)
    assert short['cumulative_detection_probability']==pytest.approx(.64)
    assert short['path_value']==pytest.approx(21.2) # 100*.36 -2 -20*.64
    assert long['cumulative_detection_probability']==pytest.approx(1-.99**3)
    assert long['path_value']==pytest.approx(93.43588) # 100*.99**3 -3 -20*(1-.99**3)
    assert long['path_value']>short['path_value']
    with pytest.raises(ValueError,match='unavailable'):score_path(env,[ids['A','T']],profile)


def test_placeholders_and_synthetic_scope_cannot_be_used_as_lab_measurements():
    env,_,cfg=example()
    with pytest.raises(ValueError,match='scope'):RiskProfile(cfg,env.actions_dict,'A1_KAP_DEMO_01')
    cfg['status']='placeholder_unreviewed'
    with pytest.raises(ValueError,match='unreviewed'):RiskProfile(cfg,env.actions_dict,'SYNTHETIC_STEALTH')


@pytest.mark.parametrize('value',[None,-.01,1.01,float('nan'),True])
def test_invalid_probabilities_fail_closed(value):
    env,_,cfg=example();cfg['by_type']['CONTROL_OBJECT']['detection_probability']=value
    with pytest.raises(ValueError):RiskProfile(cfg,env.actions_dict,'SYNTHETIC_STEALTH')


def test_risk_state_distinguishes_same_control_with_different_techniques():
    env,ids,cfg=example()
    env.G.add_edge('S','A',relation='ACLCapability',rights='WriteDacl')
    env=AttackPathEnv(env.G,build_action_candidates(env.G),'S','T',3)
    profile=RiskProfile(cfg,env.actions_dict,'SYNTHETIC_STEALTH');risk_env=RiskEnv(env,profile)
    quiet=next(aid for aid,row in env.actions_dict.items() if row['capability']=='WriteDacl')
    start,_=risk_env.reset()
    a,noisy_reward,*_=risk_env.transition(start,ids['S','A'],0)
    b,quiet_reward,*_=risk_env.transition(start,quiet,0)
    assert a.controlled==b.controlled and noisy_reward!=quiet_reward
    assert a!=b and len({a,b})==2
    assert RiskState.from_record(a.to_record())==a
    risk_env.reset()
    next_state,reward,_,_,_=risk_env.step(ids['S','A'])
    assert next_state.controlled==frozenset({'S','A'})
    assert reward==pytest.approx(-9) # -1 effort -20*.4 risk
    before=(risk_env.get_tabular_state(),deepcopy(risk_env.history),risk_env.step_count)
    agent=QLearningAgent(risk_env,gamma=1,seed=42);agent.evaluate()
    assert before==(risk_env.get_tabular_state(),risk_env.history,risk_env.step_count)


def test_reward_telescopes_and_reference_has_matching_objective():
    env,ids,cfg=example();profile=RiskProfile(cfg,env.actions_dict,'SYNTHETIC_STEALTH');risk_env=RiskEnv(env,profile)
    risk_env.reset();total=0
    for aid in [ids['S','B'],ids['B','C'],ids['C','T']]:total+=risk_env.step(aid)[1]
    assert total==pytest.approx(93.43588)
    result=exact_reference(risk_env,max_states=500,max_seconds=2)
    assert result['status']=='optimal' and result['score']['path_length']==3
    assert exact_reference(risk_env,max_states=1)['status']=='inconclusive'


def test_posture_percent_requires_complete_search_and_nonzero_baseline():
    assert posture_change({'status':'inconclusive'},{'status':'unreachable'})['percent_reduction'] is None
    assert posture_change({'status':'optimal','score':{'expected_goal_value':0}}, {'status':'unreachable'})['percent_reduction'] is None
    assert posture_change({'status':'optimal','score':{'expected_goal_value':80}}, {'status':'optimal','score':{'expected_goal_value':20}})['percent_reduction']==75


def test_benchmark_retains_all_seeds_and_records_preregistered_diagnostics():
    env,_,cfg=example();r=risk_benchmark(env,cfg,'SYNTHETIC_STEALTH',seeds=[42,43],episodes=10,checkpoint_every=5,remediation_limit=0)
    assert [row['seed'] for row in r['runs']]==[42,43]
    assert r['risk_model']['status']=='synthetic_fixture'
    assert r['dijkstra']['score']['path_length']==3
    assert len(r['runs'][0]['checkpoints'])==2
    assert r['runs'][0]['stability']['criterion_met'] is False
    assert math.isfinite(r['runs'][0]['trained']['path_value'])


def test_model_state_roundtrip_rejects_changed_parameters_or_dataset():
    env,_,config=example();profile=RiskProfile(config,env.actions_dict,'SYNTHETIC_STEALTH')
    agent=QLearningAgent(RiskEnv(env,profile),gamma=1,seed=42);agent.train(5)
    bundle={'schema_version':1,'context':model_context(env,profile,'SYNTHETIC_STEALTH',{'input':'hash'}),
            'entries':[{'state':state.to_record(),'action_id':aid,'q':q} for (state,aid),q in agent.q_table.items()]}
    assert restore_q_table(bundle,env,profile,'SYNTHETIC_STEALTH',{'input':'hash'})==agent.q_table
    with pytest.raises(ValueError,match='context'):restore_q_table(bundle,env,profile,'SYNTHETIC_STEALTH',{'input':'changed'})
    changed=deepcopy(config);changed['weights']['detection']=30
    with pytest.raises(ValueError,match='context'):restore_q_table(bundle,env,RiskProfile(changed,env.actions_dict,'SYNTHETIC_STEALTH'),'SYNTHETIC_STEALTH',{'input':'hash'})


def test_exact_reference_includes_failure_when_declared_weights_favor_it():
    env,ids,config=example();config['weights']['failure_penalty']=0
    for edge in [('A','T'),('C','T')]:config['by_action'][ids[edge]]={'effort':100000}
    result=exact_reference(RiskEnv(env,RiskProfile(config,env.actions_dict,'SYNTHETIC_STEALTH')))
    assert result['optimality_proven']
    assert result['score']['success'] is False
    # All legal terminal episodes, including budget exhaustion, are compared.
    assert result['score']['path_value']>=result['best_successful_score']['path_value']


def test_boundary_probability_blocks_only_finite_log_baseline_not_risk_model():
    env,ids,config=example();config['by_action'][ids['S','A']]['detection_probability']=1
    report=risk_benchmark(env,config,'SYNTHETIC_STEALTH',seeds=[42],episodes=2,remediation_limit=0)
    assert report['dijkstra']['status']=='unsupported_infinite_log_cost'
    assert report['dijkstra']['reachable'] is None
    assert report['runs'][0]['status']=='completed'

"""A3 reference and observational study regressions; all fixtures created in memory."""
from dataclasses import replace
import networkx as nx
import pytest
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.agents.qlearning import QLearningAgent
from test_performance_equivalence import reference_available_actions, reference_transition


def a3_env(goal_mode='OBJECT_CONTROL', target='T', horizon=6):
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node, kind in [('D','Domain'),('D-1','User'),('D-2','User'),('D-3','User'),
                       ('G','Group'),('H','Group'),('J','Group'),('T','Computer')]:
        graph.add_node(node,type=kind,domain_sid='D',enabled=True)
    graph.nodes['D-2'].update(hasspn=True)
    graph.add_edge('D-1','G',relation='MemberOf')
    graph.add_edge('D-1','G',relation='ACLCapability',rights='AddMember')
    graph.add_edge('G','H',relation='ACLCapability',rights='AddMember')
    graph.add_edge('H','J',relation='ACLCapability',rights='AddMember')
    graph.add_edge('J','T',relation='AdminTo')
    return AttackPathEnv(graph,build_action_candidates(graph),'D-1',target,horizon,goal_mode)


def test_reference_parallel_membership_and_actor_dynamic_membership():
    env = a3_env()
    state = env.initial_state()
    assert reference_available_actions(env.G,env.actions_dict,state,True) == env.get_available_actions(state)
    state = replace(state,added_memberships=frozenset({('D-1','H'),('D-3','J')}),
                    controlled_principals=frozenset({'D-1','D-3'}),remaining_steps=5)
    assert reference_available_actions(env.G,env.actions_dict,state,True) == env.get_available_actions(state)
    j = [a for a in env.get_available_actions(state) if env.actions_dict[a]['type']=='ADD_MEMBER'
         and env.actions_dict[a]['target']=='J']
    assert j and all(env.actions_dict[a]['actor']=='D-1' for a in j)


@pytest.mark.parametrize('mode,target,horizon',[
    ('OBJECT_CONTROL','T',6),('TGS_ACQUIRED','D-2',6),
    ('MEMBERSHIP_REACHED','H',6),('OBJECT_CONTROL','T',1)])
def test_reference_a3_transitions_tickets_membership_and_terminal(mode,target,horizon):
    env = a3_env(mode,target,horizon)
    queue = [(env.initial_state(),0)]
    checked = 0
    while queue:
        state,depth = queue.pop(0)
        for aid in [*env.get_available_actions(state),'missing-action']:
            actual = env.transition(state,aid,depth)
            expected = reference_transition(env.G,env.actions_dict,state,aid,depth,env.max_steps,
                                            env.target_node,env.goal_mode,env.goal_spec)
            assert actual[:4] == expected[:4]
            assert actual[4]['termination_reason'] == expected[4]
            checked += 1
            if actual[2] or actual[3]:
                with pytest.raises(ValueError):
                    reference_transition(env.G,env.actions_dict,actual[0],aid,depth+1,env.max_steps,
                                         env.target_node,env.goal_mode,env.goal_spec)
            elif depth < 1 and aid != 'missing-action':
                queue.append((actual[0],depth+1))
    assert checked > 1


@pytest.mark.parametrize('strategy',['epsilon_greedy','count_based','type_balanced'])
def test_observation_does_not_change_learning_and_reports_posthoc_progress(strategy):
    from rladpath.training.progress_diagnostics import TrainingTrace, summarize_progress
    from rladpath.planning import plan
    env = a3_env()
    plain = QLearningAgent(env.clone(),seed=42,exploration_strategy=strategy)
    observed = QLearningAgent(env.clone(),seed=42,exploration_strategy=strategy)
    trace = TrainingTrace(observed)
    plain.train(20)
    observed.train(20,step_observer=trace)
    assert observed.q_table == plain.q_table
    assert observed.history == plain.history
    assert observed.rng.getstate() == plain.rng.getstate()
    path = plan(env)['path']
    report = summarize_progress(env,trace.rows,path,observed.q_table)
    assert report['reference_replay']['success']
    assert len(report['steps']) == len(path)
    assert report['ticket_steps'] >= 0
    assert report['ticket_steps_opening_reference_action'] == 0
    assert sum(r['episode_length'] for r in observed.history) == len(trace.rows)


def test_reference_ticket_predicate_and_dead_end():
    env = a3_env()
    ticket = next(a for a in env.get_available_actions(env.initial_state())
                  if env.actions_dict[a]['type']=='KERBEROAST')
    env.G.nodes['D-2']['enabled'] = False
    fresh = env.clone()
    assert ticket not in reference_available_actions(fresh.G,fresh.actions_dict,fresh.initial_state(),True)
    assert reference_available_actions(fresh.G,fresh.actions_dict,fresh.initial_state(),True) == fresh.get_available_actions(fresh.initial_state())
    env = a3_env()
    env.G.remove_edges_from(list(env.G.edges(keys=True)))
    env = env.clone(env.G,build_action_candidates(env.G))
    aid = env.get_available_actions(env.initial_state())[0]
    actual = env.transition(env.initial_state(),aid,0)
    expected = reference_transition(env.G,env.actions_dict,env.initial_state(),aid,0,6,'T')
    assert actual[:4] == expected[:4]
    assert expected[1:] == (-10.,True,False,'dead_end')


def test_study_loads_each_checkpoint_before_evaluation(tmp_path,monkeypatch):
    import json
    import yaml
    import scripts.train_adsynth_qlearning as runner
    from rladpath.planning import plan
    env = a3_env()
    (tmp_path/'input.json').write_text('{}')
    cfg = tmp_path/'dataset.yaml'
    cfg.write_text(yaml.safe_dump({'dataset_dir':str(tmp_path),'manifest':str(tmp_path/'manifest.yaml'),
                                   'dataset_id':'synthetic','action_model_version':'a3-capabilities-v2'}))
    task = tmp_path/'scenario.yaml'
    task.write_text(yaml.safe_dump({'name':'test','max_steps':6,'goal_mode':env.goal_mode,
                                    'expected_actions':[{'id':a} for a in plan(env)['path']]}))
    monkeypatch.setattr(runner,'load_dataset',lambda *a: {})
    monkeypatch.setattr(runner,'validate_dataset_schema',lambda *a: None)
    monkeypatch.setattr(runner,'build_multigraph',lambda *a,**kw: env.G)
    monkeypatch.setattr(runner,'validate_scenario',lambda *a: (env.entry_node,env.target_node))
    monkeypatch.setattr(runner,'resolve_and_validate_goal_spec',lambda *a: env.goal_spec)
    real_loader = runner.load_q_table_model
    calls = []
    def load(*args,**kwargs):
        calls.append(str(args[0]))
        return real_loader(*args,**kwargs)
    monkeypatch.setattr(runner,'load_q_table_model',load)
    args = runner.parse_args(['--study','--dataset-config',str(cfg),'--scenario-file',str(task),
                              '--action-model-version','a3-capabilities-v2','--episodes','2',
                              '--study-strategies','type_balanced','--output-dir',str(tmp_path/'out')])
    runner.run_exploration_study(args)
    assert len(calls)==3
    out = next((tmp_path/'out').iterdir())
    config = json.loads((out/'run_config.json').read_text())
    assert config['implementation_fingerprint']['sha256']
    assert "'a3-capabilities-v2'" in (out/'reproduce.ps1').read_text()
    summary = json.loads((out/'summary.json').read_text())
    assert all(r['evaluation_from_loaded_checkpoint'] and r['loaded_policy_equivalent']
               and r['evaluation_q_unchanged'] and r['observer_equivalence_verified']
               and r['training_observer_enabled'] is False for r in summary['type_balanced'].values())
    progress = json.loads((out/'progress_diagnostics.json').read_text())
    assert all(r['reference_replay']['success'] for r in progress['type_balanced'].values())


def test_reproduction_contains_resolved_model_and_all_training_options():
    from scripts.train_adsynth_qlearning import parse_args, reproduction_argv
    args = parse_args(['--study','--action-model-version','a3-capabilities-v2','--horizon','6',
                      '--dataset-config','configs/a space.yaml','--scenario-file','configs/task.yaml',
                      '--episodes','300','--alpha','.2','--gamma','.9','--epsilon-decay','.985'])
    command = reproduction_argv(args, 'a3-capabilities-v2', 6)
    again = parse_args(command[2:])
    for name in ('action_model_version','dataset_config','scenario_file','horizon','episodes','alpha',
                 'gamma','epsilon_start','epsilon_min','epsilon_decay','exploration','decay_mode'):
        assert getattr(again,name) == getattr(args,name)

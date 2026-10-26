import json
import pytest
from dataclasses import replace
from test_a3_model_goal_contract import fixture_model
from rladpath.agents.qlearning import QLearningAgent
from rladpath.pipeline import save_q_table_model, load_q_table_model
from scripts.benchmark_adsynth_official import checkpoint_context, successful_rl_paths


def test_runner_checkpoint_uses_canonical_a3_context_and_precision(tmp_path):
    env, original = fixture_model()
    metadata = checkpoint_context(env, original['dataset_id'], original['scenario_id'],
                                  original['dataset_checksums'], .9)
    agent = QLearningAgent(env, seed=42)
    agent.train(12)
    path = tmp_path/'q_table.json'
    save_q_table_model(path, agent.q_table, metadata)
    loaded = load_q_table_model(path, env, expected_metadata=metadata)
    assert loaded == agent.q_table
    other = QLearningAgent(env.clone())
    other.q_table = loaded
    assert other.evaluate() == agent.evaluate()
    state = json.loads(path.read_text())['entries'][0]['state']
    assert set(state) == {'state_schema_version','controlled_principals','added_memberships','obtained_tickets','remaining_steps'}
    for field, value in [('dataset_id','wrong'),('scenario_id','wrong'),('gamma',.5),
                         ('reward_configuration_version','wrong'),('state_schema_version',2)]:
        with pytest.raises(ValueError):
            load_q_table_model(path,env,expected_metadata={**metadata,field:value})


def test_rl_candidate_input_excludes_planner_and_unsuccessful_paths():
    env, _ = fixture_model()
    from rladpath.planning import plan
    path = plan(env)['path']
    assert successful_rl_paths(env,{'success':False,'path':path}) == []
    assert successful_rl_paths(env,{'success':True,'path':path}) == [path]
    with pytest.raises(ValueError):
        successful_rl_paths(env,{'success':True,'path':path[:1]})


def test_checkpoint_preserves_nonempty_memberships_tickets_and_budget(tmp_path):
    env, _ = fixture_model()
    env.G.nodes['A'].update(hasspn=True,serviceprincipalnames=['svc/a'])
    import networkx as nx
    env.G = nx.relabel_nodes(env.G, {'A':'DOM-1001', 'B':'DOM-1002'})
    from rladpath.actions.action_model import build_action_candidates
    env = env.clone(env.G,build_action_candidates(env.G))
    state = replace(env.initial_state(),remaining_steps=3,
                    added_memberships=frozenset({('S','G2')}),
                    obtained_tickets=frozenset({'DOM-1001'}))
    action = env.get_available_actions(state)[0]
    q = {(state,action):.12345678901234567}
    context = checkpoint_context(env,'synthetic','fixture',{'input':'a'*64},.9)
    path = tmp_path/'full-state.json'
    save_q_table_model(path,q,context)
    assert load_q_table_model(path,env,expected_metadata=context) == q


def test_runner_propagates_limits_and_only_rl_paths(tmp_path, monkeypatch):
    import scripts.benchmark_adsynth_official as runner
    import yaml
    env, _ = fixture_model()
    (tmp_path/'input.json').write_text('{}')
    config = tmp_path/'dataset.yaml'
    config.write_text(yaml.safe_dump({'dataset_id':'synthetic','dataset_dir':str(tmp_path),
                                     'manifest':str(tmp_path/'manifest.yaml'),'action_model_version':env.action_model_version}))
    scenario = tmp_path/'task.yaml'
    scenario.write_text(yaml.safe_dump({'name':'fixture','goal_mode':env.goal_mode,'max_steps':5}))
    monkeypatch.setattr(runner,'read_manifest',lambda *a: {})
    monkeypatch.setattr(runner,'load_dataset',lambda *a: {})
    monkeypatch.setattr(runner,'validate_dataset_schema',lambda *a: None)
    monkeypatch.setattr(runner,'build_multigraph',lambda *a,**kw: env.G)
    monkeypatch.setattr(runner,'validate_scenario',lambda *a: ('S','T'))
    monkeypatch.setattr(runner,'resolve_and_validate_goal_spec',lambda *a: env.goal_spec)
    captured = {}
    def choke(base, paths, **kw):
        captured.update(paths=paths,**kw)
        return {'methods':{}}
    monkeypatch.setattr(runner,'evaluate_choke_point_methods',choke)
    args = runner.parse_args(['--dataset-config',str(config),'--scenario-file',str(scenario),
                              '--output-dir',str(tmp_path/'out'),'--episodes','10',
                              '--max-states','17','--planner-seconds','0.5'])
    report = runner.run_benchmark(args)
    q = report['algorithms']['q_learning']
    assert captured['paths'] == ([q['path']] if q['success'] else [])
    assert captured['max_states'] == 17 and captured['max_seconds'] == .5
    assert report['metadata']['checkpoint_roundtrip_verified']
    assert report['metadata']['planner_limits'] == {'max_states':17,'max_seconds':.5}
    assert report['metadata']['timing']['q_inference_seconds'] >= 0


def test_profile_reference_index_preserves_semantics():
    from scripts.adsynth_profile import profile_environment
    env, _ = fixture_model()
    profile = profile_environment(env, max_states=6, max_transitions=12)
    assert profile['reference_equivalence'] is True
    assert profile['states'][0]['legal_count'] == 2
    assert profile['states'][0]['by_type'] == {'CONTROL_OBJECT':2}
    assert profile['transitions_checked'] > 0
    assert profile['planner_profile']['status'] == 'found'

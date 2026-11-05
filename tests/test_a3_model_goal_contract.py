"""Synthetic contract regressions through production persistence and HTTP registry."""
import copy
import json
import networkx as nx
import pytest
import yaml
import socket
import threading
import time
import urllib.request
import uvicorn
import subprocess
import sys
from pathlib import Path

from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.domain.state import ADState
from rladpath.agents.qlearning import QLearningAgent
from rladpath.actions.action_model import build_action_candidates
from rladpath.pipeline import save_q_table_model, load_q_table_model
from rladpath.planning import plan


def fixture_model():
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    for node, kind in [('S','User'),('A','User'),('B','User'),('T','Computer'),
                       ('G1','Group'),('G2','Group'),('DOM','Domain')]:
        graph.add_node(node, type=kind, enabled=True, domain_sid='DOM')
    for branch in ('A','B'):
        graph.add_edge('S', branch, relation='ACLCapability', rights='GenericAll')
        graph.add_edge(branch, 'T', relation='AdminTo')
    graph.add_edge('S','G1',relation='MemberOf')
    graph.add_edge('G1','G2',relation='MemberOf')
    actions = build_action_candidates(graph)
    env = AttackPathEnv(graph, actions, 'S', 'T', 5)
    metadata = dict(dataset_id='synthetic', scenario_id='branch', dataset_checksums={'fixture':'a'*64},
                    action_catalog_version=env.action_model_version, state_schema_version=1,
                    model_context_version=1, entry_node='S', target_node='T', max_steps=5,
                    goal_mode=env.goal_mode, goal_spec=env.goal_spec, gamma=.9,
                    reward_profile='R1', reward_configuration_version='R1-v1',
                    rewards={'goal':100.,'step':-1.,'dead_end':-10.,'invalid_action':-5.})
    return env, metadata


def test_a1_default_environment_without_endpoints_still_initializes():
    env=AttackPathEnv(nx.MultiDiGraph(),{})
    assert env.initial_state()==frozenset()
    assert not env.is_goal(env.initial_state())


def test_multibranch_persistence_policy_and_budget(tmp_path):
    env, metadata = fixture_model()
    agent = QLearningAgent(env, seed=42)
    agent.train(80)
    path = tmp_path/'model.json'
    save_q_table_model(path, agent.q_table, metadata)
    loaded = QLearningAgent(env.clone(), seed=99)
    loaded.q_table = load_q_table_model(path, loaded.env, expected_metadata=metadata)
    assert loaded.q_table == agent.q_table
    assert {s.remaining_steps for s, _ in loaded.q_table} <= {1,2,3,4,5}
    assert {4,5} <= {s.remaining_steps for s, _ in loaded.q_table}
    assert len({a for s,a in agent.q_table if s == env.initial_state()}) == 2
    assert agent.evaluate() == loaded.evaluate()
    for state, _ in agent.q_table:
        available = env.get_available_actions(state)
        assert agent.choose_action(state, available, 0) == loaded.choose_action(state, available, 0)


@pytest.mark.parametrize('field', ['goal_spec','entry_node','target_node','gamma','rewards',
    'dataset_checksums','dataset_id','action_catalog_version','state_schema_version',
    'max_steps','model_context_version','goal_mode','reward_profile','reward_configuration_version'])
@pytest.mark.parametrize('operation', ['missing','changed'])
def test_required_context_rejected(tmp_path, field, operation):
    env, metadata = fixture_model()
    path = tmp_path/'model.json'
    save_q_table_model(path, {(env.initial_state(), env.get_available_actions(env.initial_state())[0]): 1}, metadata)
    data = json.loads(path.read_text())
    if operation == 'missing': del data['training_metadata'][field]
    else: data['training_metadata'][field] = 'incompatible'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=field):
        load_q_table_model(path, env, expected_metadata=metadata)


@pytest.mark.parametrize('field,value', [
    ('state_schema_version', True), ('state_schema_version', 9),
    ('obtained_tickets',['DOM']), ('obtained_tickets',['G1']), ('obtained_tickets',['A']),
    ('obtained_tickets',[{}]), ('controlled_principals',[[]]),
    ('controlled_principals',['']), ('controlled_principals',['unknown']),
    ('controlled_principals',['S','S']), ('controlled_principals',[123]),
    ('added_memberships',[['DOM','G1']]), ('added_memberships',[[{},'G1']]),
    ('added_memberships',[['S']]), ('remaining_steps',True), ('remaining_steps',-1),
    ('remaining_steps',0), ('remaining_steps',6), ('remaining_steps',None),
    ('controlled_principals',['S','T']),
])
def test_bad_states_raise_validation_error(tmp_path, field, value):
    env, metadata = fixture_model()
    path = tmp_path/'model.json'
    save_q_table_model(path, {(env.initial_state(),env.get_available_actions(env.initial_state())[0]):1},metadata)
    data = json.loads(path.read_text())
    data['entries'][0]['state'][field] = value
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError): load_q_table_model(path,env,expected_metadata=metadata)


@pytest.mark.parametrize('mode', ['efffective', '', None])
def test_public_env_rejects_invalid_membership_mode(mode):
    env,_ = fixture_model()
    with pytest.raises(ValueError,match='membership_mode'):
        AttackPathEnv(env.G,{},'S','G2',5,'MEMBERSHIP_REACHED',goal_spec={'membership_mode':mode})


def test_tgs_target_conflict_rejected():
    env,_ = fixture_model()
    with pytest.raises(ValueError,match='conflict'):
        AttackPathEnv(env.G,{},'S','A',5,'TGS_ACQUIRED',goal_spec={'target_sid':'B'})


@pytest.mark.parametrize('mutation', ['top_version_bool','top_version_unknown','missing_budget',
    'nan','infinity','boolean_value','duplicate','unavailable','action_unhashable','missing_state',
    'missing_collection','duplicate_memberships','duplicate_tickets'])
def test_other_schema_and_decision_errors(tmp_path,mutation):
    env,metadata = fixture_model()
    path = tmp_path/'model.json'
    aid = env.get_available_actions(env.initial_state())[0]
    save_q_table_model(path,{(env.initial_state(),aid):1},metadata)
    data = json.loads(path.read_text()); row=data['entries'][0]; state=row['state']
    if mutation == 'top_version_bool': data['schema_version']=True
    elif mutation == 'top_version_unknown': data['schema_version']=99
    elif mutation == 'missing_budget': del state['remaining_steps']
    elif mutation == 'nan': row['value']=float('nan')
    elif mutation == 'infinity': row['value']=float('inf')
    elif mutation == 'boolean_value': row['value']=True
    elif mutation == 'duplicate': data['entries'].append(copy.deepcopy(row))
    elif mutation == 'unavailable': row['action_id']=next(a for a,v in env.actions_dict.items() if v['type']=='ADMIN_ACCESS')
    elif mutation == 'action_unhashable': row['action_id']={}
    elif mutation == 'missing_state': del row['state']
    elif mutation == 'missing_collection': del state['obtained_tickets']
    elif mutation == 'duplicate_memberships': state['added_memberships']=[['S','G1']]*2
    elif mutation == 'duplicate_tickets': state['obtained_tickets']=['A']*2
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError): load_q_table_model(path,env,expected_metadata=metadata)


def test_inference_provenance_is_not_compatibility(tmp_path):
    env,metadata=fixture_model(); path=tmp_path/'model.json'
    save_q_table_model(path,{},dict(metadata,seed=1,alpha=.1,episodes=80,epsilon_start=1))
    assert load_q_table_model(path,env,expected_metadata=dict(metadata,seed=99,alpha=.7,episodes=0,epsilon_start=0)) == {}


def test_valid_ticket_does_not_control_service_and_other_controlled_types_load(tmp_path):
    env,metadata=fixture_model()
    graph=env.G
    graph.add_node('DOM-1',type='User',enabled=True,domain_sid='DOM')
    graph.add_node('DOM-2',type='User',enabled=True,domain_sid='DOM',serviceprincipalnames=['svc/synthetic'])
    actions=build_action_candidates(graph)
    env=AttackPathEnv(graph,actions,'DOM-1','T',5)
    metadata.update(entry_node='DOM-1',goal_spec=env.goal_spec)
    kerb=next(a for a,v in actions.items() if v['type']=='KERBEROAST' and v['source']=='DOM-1')
    state,_,_,_,info=env.transition(env.initial_state(),kerb,0)
    assert info['valid_action']
    assert state.obtained_tickets=={'DOM-2'}
    assert 'DOM-2' not in state.controlled_principals
    # Group/Computer control is represented by this model, independently of tickets.
    state=ADState(controlled_principals=state.controlled_principals|{'S','G1','T'},
                  obtained_tickets=state.obtained_tickets,remaining_steps=4)
    env=AttackPathEnv(graph,actions,'DOM-1','B',5)
    metadata.update(target_node='B',goal_spec=env.goal_spec)
    aid=next(a for a in env.get_available_actions(state) if actions[a]['target']=='A')
    path=tmp_path/'model.json'
    save_q_table_model(path,{(state,aid):7.25},metadata)
    assert load_q_table_model(path,env,expected_metadata=metadata)=={(state,aid):7.25}


def test_analysis_clones_keep_custom_effective_goal(monkeypatch):
    from rladpath.analysis import analyze
    original,_=fixture_model(); graph=original.G
    graph.add_edge('A','G1',relation='ACLCapability',rights='AddMember')
    actions=build_action_candidates(graph)
    env=AttackPathEnv(graph,actions,'S','G2',5,'MEMBERSHIP_REACHED',
                      goal_spec={'member_sid':'A','group_sid':'G2','membership_mode':'effective'})
    assert not env.is_goal(env.initial_state())
    seen=[]; clone=AttackPathEnv.clone
    def observe(self,*args,**kwargs):
        result=clone(self,*args,**kwargs)
        seen.append((result.goal_spec,result.entry_node,result.target_node,result.max_steps,result.action_model_version))
        return result
    monkeypatch.setattr(AttackPathEnv,'clone',observe)
    report=analyze(env,seeds=[42],episodes=10,remediation_limit=1)
    assert report['dijkstra']['reachable'] is True
    assert report['goal_spec'] == env.goal_spec
    assert report['remediation']
    assert len(seen)>=2
    assert all(row==(env.goal_spec,'S','G2',5,env.action_model_version) for row in seen)


@pytest.mark.parametrize('dataset,scenario', [('A3_REAL_V2_ACL_ABUSE','a3_real_v2_acl_addmember'),('A3_REAL_V2_KERBEROAST_ENABLED','a3_real_v2_kerberoast_tgs')])
def test_production_cli_collect_rejects_corrupt_models(tmp_path,dataset,scenario):
    root=Path(__file__).resolve().parents[1]
    common=['--dataset-config',f'configs/datasets/{dataset}.yaml','--scenario-file',
            f'configs/scenarios/{scenario}.yaml','--episodes','30','--max-steps','10','--seed','42']
    def run(command,output,extra=()):
        return subprocess.run([sys.executable,str(root/'run_pipeline.py'),command,*common,
                               '--output-dir',str(output),*extra],cwd=root,capture_output=True,text=True)
    trained=run('all',tmp_path/'train')
    assert trained.returncode==0,trained.stderr
    model=next((tmp_path/'train').rglob('q_table.json'))
    collected=run('collect-paths',tmp_path/'collect',['--model-file',str(model)])
    assert collected.returncode==0,collected.stderr
    assert json.loads(next((tmp_path/'collect').rglob('learned_path.json')).read_text())['success']
    original=json.loads(model.read_text())
    for mutation in ('missing_goal','domain_ticket','gamma','checksum','entry','goal_changed'):
        data=copy.deepcopy(original)
        if mutation=='missing_goal': del data['training_metadata']['goal_spec']
        elif mutation=='domain_ticket': data['entries'][0]['state']['obtained_tickets']=['S-1-5-21-1466586123-1960960237-480500863']
        elif mutation=='gamma': data['training_metadata']['gamma']=.5
        elif mutation=='checksum': data['training_metadata']['dataset_checksums']={}
        elif mutation=='entry': data['training_metadata']['entry_node']='unknown'
        elif mutation=='goal_changed': data['training_metadata']['goal_spec']['target']='unknown'
        corrupt=tmp_path/f'{mutation}.json';corrupt.write_text(json.dumps(data))
        output=tmp_path/mutation
        rejected=run('collect-paths',output,['--model-file',str(corrupt)])
        assert rejected.returncode==1,(mutation,rejected.stdout,rejected.stderr)
        assert 'ERROR:' in rejected.stderr
        assert not list(output.rglob('learned_path.json'))
        assert all(json.loads(p.read_text())['status']=='failed' for p in output.rglob('run_metadata.json'))


@pytest.mark.parametrize('mode,reachable', [('effective',True),('direct',False)])
def test_http_registered_goal_matches_environment(tmp_path,monkeypatch,mode,reachable):
    from rladpath.api import service as api
    from snapshot_test_support import make_zip, payloads
    from rladpath.data.snapshot_importer import import_snapshot
    from rladpath.readiness import load_snapshot, preflight
    root = tmp_path
    configs = root/'configs/datasets'; configs.mkdir(parents=True)
    files=payloads()
    for kind,objects in {
        'users':[{'ObjectIdentifier':'S','Properties':{'name':'S','enabled':True}}],
        'groups':[{'ObjectIdentifier':'G1','Properties':{'name':'G1'},
                   'Members':[{'ObjectIdentifier':'S','ObjectType':'User'}]},
                  {'ObjectIdentifier':'G2','Properties':{'name':'G2'},
                   'Members':[{'ObjectIdentifier':'G1','ObjectType':'Group'}]}],
    }.items():
        files[f'synthetic_{kind}.json']=json.dumps({'data':objects,'meta':{'type':kind,'count':len(objects)}}).encode()
    snapshot=root/'snapshot'
    import_snapshot(make_zip(root/'synthetic.zip',files),snapshot,snapshot_role='standalone',dataset_id='synthetic')
    config_path=configs/'synthetic.yaml'
    config_path.write_text(yaml.safe_dump(dict(dataset_id='synthetic',stage='A3',
        dataset_dir=str(snapshot/'json'),manifest=str(snapshot/'manifest.yaml'),output_dir=str(root/'outputs'))))
    registry = root/'configs/scenarios'; registry.mkdir()
    scenario = dict(name='nested',dataset_id='synthetic',entry_node='S',target_node='G2',
        status='toy_fixture',expected_reachable=reachable,expected_actions=[],
        require_expected_actions_on_path=False,goal_mode='MEMBERSHIP_REACHED',
        goal_spec={'member_sid':'S','group_sid':'G2','membership_mode':mode})
    (registry/'nested.yaml').write_text(yaml.safe_dump(scenario))
    monkeypatch.setattr(api,'ROOT',root)
    monkeypatch.setattr(api,'CONFIG_DATASETS_DIR',configs)
    # Importer -> loader -> registry -> selected() -> real HTTP, without endpoint stubs.
    _,_,_,graph,actions=load_snapshot(config_path,root)
    reference = AttackPathEnv(graph,actions,'S','G2',5,'MEMBERSHIP_REACHED',goal_spec=scenario['goal_spec'])
    readiness=preflight(config_path,[registry/'nested.yaml'],root,max_steps=5)
    assert readiness['scenarios'][0]['goal_spec']==reference.goal_spec
    assert readiness['scenarios'][0]['dijkstra']['reachable']==reachable
    cli=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'run_pipeline.py'),'baseline',
        '--dataset-config',str(config_path),'--scenario-file',str(registry/'nested.yaml'),
        '--max-steps','5','--output-dir',str(root/'cli')],capture_output=True,text=True)
    assert cli.returncode==0,cli.stderr
    assert json.loads(next((root/'cli').rglob('shortest_path_result.json')).read_text())['reachable']==reachable
    assert json.loads(next((root/'cli').rglob('run_metadata.json')).read_text())['goal_spec']==reference.goal_spec
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api.app,host='127.0.0.1',port=port,log_level='error',
                                          loop='asyncio',interface='asgi3',ws='none'))
    thread = threading.Thread(target=server.run,daemon=True)
    thread.start()
    try:
        deadline = time.monotonic()+5
        while not server.started and thread.is_alive() and time.monotonic()<deadline:
            time.sleep(.01)
        assert server.started
        base = f'http://127.0.0.1:{port}'
        with urllib.request.urlopen(base+'/api/datasets/synthetic/scenarios') as response:
            rows = json.load(response)
        assert rows[0]['goalSpec']['membership_mode'] == mode
        for algorithm in ('dijkstra',):
            request = urllib.request.Request(base+'/api/path-analysis',
                data=json.dumps(dict(datasetId='synthetic',scenarioId='nested',maxSteps=5,algorithm=algorithm)).encode(),
                headers={'Content-Type':'application/json'})
            with urllib.request.urlopen(request) as response:
                assert json.load(response)['reachable'] == plan(reference,algorithm)['reachable'] == reachable
        for invalid in ('efffective','unsupported_goal'):
            if invalid=='efffective':scenario['goal_spec']['membership_mode']=invalid
            else:scenario['goal_mode']=invalid
            (registry/'nested.yaml').write_text(yaml.safe_dump(scenario))
            request=urllib.request.Request(base+'/api/path-analysis',
                data=json.dumps(dict(datasetId='synthetic',scenarioId='nested')).encode(),
                headers={'Content-Type':'application/json'})
            with pytest.raises(urllib.error.HTTPError) as caught:urllib.request.urlopen(request)
            with caught.value as error:
                assert error.code==422
                assert 'Invalid registered scenario' in error.read().decode()
    finally:
        server.should_exit = True
        thread.join(5)

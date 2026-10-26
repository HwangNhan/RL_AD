from pathlib import Path
import pytest
from rladpath.data.dataset_loader import load_dataset
from rladpath.data.manifest import read_manifest
from rladpath.data.semantic_diff import compare_snapshots
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates, get_stable_action_id
from rladpath.scenarios import resolve_node, validate_scenario

ROOT = Path(__file__).resolve().parents[1]


def snapshot(name):
    path = ROOT / 'datasets/A1' / name
    data = load_dataset(path / 'json')
    graph = build_multigraph(data)
    return data, graph, build_action_candidates(graph), read_manifest(path / 'manifest.yaml')


@pytest.mark.parametrize('name,nodes,edges,actions', [
    ('B0_BASELINE',316,908,632),('V1_ASREP',316,908,633),
    ('V2_KERBEROAST',316,909,633),('V3_LOCAL_ADMIN',320,932,640)])
def test_graph_counts_and_stable_action_identity(name,nodes,edges,actions):
    data, graph, catalog, _ = snapshot(name)
    assert (graph.number_of_nodes(),graph.number_of_edges(),len(catalog)) == (nodes,edges,actions)
    assert catalog == build_action_candidates(build_multigraph(dict(reversed(list(data.items())))))
    assert not any(a['type'] in ('MemberOf','PASS_THE_HASH') for a in catalog.values())
    for aid, action in catalog.items():
        assert aid == get_stable_action_id(action['source'],action['target'],action['type'],action['capability'])


@pytest.mark.parametrize('name,expected_type,added_edges', [
    ('V1_ASREP','ASREP_ROAST',0),('V2_KERBEROAST','KERBEROAST',1)])
def test_isolated_semantic_diff(name,expected_type,added_edges):
    bdata,bgraph,bactions,bmanifest = snapshot('B0_BASELINE')
    data,graph,actions,manifest = snapshot(name)
    diff = compare_snapshots(bmanifest['dataset_id'],manifest['dataset_id'],
                             bdata,data,bgraph,graph,bactions,actions,bmanifest,manifest)
    assert len(diff['actions_added']) == 1 and diff['actions_added'][0]['type'] == expected_type
    assert len(diff['edges_added']) == added_edges
    assert not diff['actions_removed'] and not diff['edges_removed']
    assert not diff['nodes_added'] and not diff['nodes_removed']
    assert not diff['unexpected_changes']
    assert diff['comparison_validity'] == 'valid'
    if added_edges:
        assert diff['edges_added'][0]['source'].endswith('-1132')
        assert diff['edges_added'][0]['relation'] == 'MemberOf'
        assert diff['edges_added'][0]['provenance'] == 'Groups.Members'


def test_v3_semantic_diff_retains_uncontrolled_changes():
    bdata,bgraph,bactions,bmanifest = snapshot('B0_BASELINE')
    data,graph,actions,manifest = snapshot('V3_LOCAL_ADMIN')
    diff = compare_snapshots(bmanifest['dataset_id'],manifest['dataset_id'],
                             bdata,data,bgraph,graph,bactions,actions,bmanifest,manifest)
    assert diff['comparison_validity'] == 'limited'
    assert len(diff['nodes_added']) == 4 and len(diff['edges_added']) == 24
    assert len(diff['actions_added']) == 8
    assert diff['unexpected_changes']
    assert all(e['source'] in graph for e in diff['edges_added'])
    machines = diff['machine_comparison']
    assert not machines['collector_equivalent']
    assert len(machines['excluded_observed_deltas']) == 8
    assert not machines['comparable_edges_added']


def test_ambiguous_name_requires_identifier():
    import networkx as nx
    graph = nx.MultiDiGraph()
    graph.add_node('SID1',name='SAME')
    graph.add_node('SID2',name='SAME')
    with pytest.raises(ValueError,match='Ambiguous'):
        resolve_node(graph,'SAME')
    assert resolve_node(graph,'SID1') == 'SID1'


def test_scenario_expected_action_and_status_are_enforced():
    _, graph, actions, _ = snapshot('V1_ASREP')
    scenario = {'name':'TEST','dataset_id':'A1_V1_ASREP','entry_node':'EXTERNAL_ATTACKER',
                'target_node':'LAB.ASREP01@AD.RLADPATH.COM','expected_action':'MISSING',
                'status':'functional_test_only','expected_reachable':True}
    with pytest.raises(ValueError,match='Expected action missing'):
        validate_scenario(scenario,'A1_V1_ASREP',graph,actions)
    scenario['expected_action']='ASREP_ROAST'
    scenario['status']='unimplemented'
    with pytest.raises(ValueError,match='Unsupported scenario status'):
        validate_scenario(scenario,'A1_V1_ASREP',graph,actions)


def test_roasting_requires_enabled_and_security_properties():
    import networkx as nx
    graph = nx.MultiDiGraph()
    graph.add_node('U',type='User',enabled=False,dontreqpreauth=True,hasspn=True)
    assert not build_action_candidates(graph)
    graph.nodes['U']['enabled']=True
    assert {a['type'] for a in build_action_candidates(graph).values()}=={'ASREP_ROAST','KERBEROAST'}
    graph.nodes['U'].update(dontreqpreauth=False,hasspn=False,serviceprincipalnames=['svc/host'])
    assert {a['type'] for a in build_action_candidates(graph).values()}=={'KERBEROAST'}

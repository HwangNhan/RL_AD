from synthetic_inputs import make_inputs
from pathlib import Path
import json
import pytest
from rladpath.readiness import preflight,load_snapshot,pending_profile,risk_readiness
from rladpath.neo4j_bridge import export_bundle,read_bundle,digest,read_http,write_http

ROOT=Path(__file__).resolve().parents[1]


def test_provisional_kap_is_integration_only_without_fabricated_risk():
    report=preflight(ROOT/'configs/datasets/a1_kap.yaml',[ROOT/'configs/scenarios/kap_combined_win02.yaml'],ROOT)
    assert report['schema_and_checksums_valid'] and not report['research_ready']
    assert report['data_maturity']=='provisional_lab_extract'
    assert report['nodes']==316 and report['actions']==642
    assert all(row['detection_probability'] is None for row in report['risk']['matrix'])


def test_synthetic_complete_profile_is_ready_and_pending_template_is_not(tmp_path):
    make_inputs(tmp_path,"synthetic_stealth")
    import yaml
    config=yaml.safe_load((tmp_path/'configs/risk/synthetic_stealth.yaml').read_text())
    report=preflight(tmp_path/'configs/datasets/synthetic_stealth.yaml',[tmp_path/'configs/scenarios/synthetic_stealth.yaml'],ROOT,config,max_steps=3)
    assert report['research_ready'] and report['has_reachable_choice']
    _,_,_,_,actions=load_snapshot(tmp_path/'configs/datasets/synthetic_stealth.yaml',ROOT)
    pending=pending_profile('SYNTHETIC_STEALTH',actions)
    assert not risk_readiness(actions,'SYNTHETIC_STEALTH',pending)['ready']
    assert all(row['effort'] is None for row in pending['by_type'].values())


def test_neo4j_csv_roundtrip_preserves_parallel_edges_and_all_properties(tmp_path):
    _,_,_,graph,_=load_snapshot(ROOT/'configs/datasets/a1_kap.yaml',ROOT)
    meta=export_bundle(graph,tmp_path/'bundle','temporary-kap')
    assert meta['neo4j_execution']=='pending_external_database'
    assert digest(read_bundle(tmp_path/'bundle'))==digest(graph)
    with pytest.raises(FileExistsError):export_bundle(graph,tmp_path/'bundle','temporary-kap')
    with (tmp_path/'bundle/nodes.csv').open('a') as f:f.write('tampered\n')
    with pytest.raises(ValueError):read_bundle(tmp_path/'bundle')


def test_neo4j_http_uses_parameters_and_rejects_partial_graph(monkeypatch):
    from rladpath import neo4j_bridge as bridge
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):return None
        def read(self,*args):return json.dumps({'results':[{'columns':['id','payload'],'data':[{'row':['S','{}']}]},
                                                           {'columns':['source','target','original_key','payload'],'data':[{'row':['S','missing','0','{}']}]}],'errors':[]}).encode()
    def open_read(request,timeout):
        statements=json.loads(request.data)['statements']
        assert all(s['statement'].startswith('MATCH') and s['parameters']['snapshot']=='test' for s in statements)
        return Response()
    monkeypatch.setattr(bridge,'urlopen',open_read)
    with pytest.raises(ValueError,match='endpoint'):read_http('http://127.0.0.1:7474','test','user','secret')
    with pytest.raises(ValueError,match='credentials'):read_http('http://user:secret@127.0.0.1','test','user','secret')


def test_neo4j_http_write_is_snapshot_scoped_idempotent_merge_without_deletes(monkeypatch):
    import networkx as nx
    from rladpath import neo4j_bridge as bridge
    graph=nx.MultiDiGraph();graph.add_node('A',name='A');graph.add_node('B',name='B')
    graph.add_edge('A','B',key=0,relation='MemberOf')
    seen=[]
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):return None
        def read(self,*args):return json.dumps({'results':[{}],'errors':[]}).encode()
    def open_write(request,timeout):
        statement=json.loads(request.data)['statements'][0]
        seen.append(statement)
        assert statement['statement'].startswith('UNWIND $rows AS row')
        assert 'DELETE' not in statement['statement'].upper()
        assert all(row['snapshot']=='snap' for row in statement['parameters']['rows'])
        return Response()
    monkeypatch.setattr(bridge,'urlopen',open_write)
    result=write_http('http://127.0.0.1:7474',graph,'snap','user','secret')
    assert result=={'snapshot_id':'snap','nodes_merged':2,'edges_merged':1,
                    'operation':'snapshot_scoped_idempotent_merge','deletes':0}
    assert len(seen)==2

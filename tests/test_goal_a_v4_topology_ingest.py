"""Synthetic ADSynth topology extraction; no research dataset is used."""
import json

from rladpath.env.goal_a_v4.topology_ingest import topology_from_adsynth


def test_extracts_original_gpo_link_direction_and_ou_block(tmp_path):
    def node(i, typ, oid, **properties):
        return {'type':'node','id':str(i),'labels':['Base',typ],
                'properties':{'objectid':oid, **properties}}
    def edge(label, start, end, **properties):
        return {'type':'relationship','label':label,'start':{'id':str(start)},
                'end':{'id':str(end)},'properties':properties}
    records=[node(1,'GPO','synthetic-gpo'),node(2,'OU','synthetic-ou'),
             node(3,'OU','synthetic-child',blocksInheritance=True),
             node(4,'Computer','synthetic-host'),edge('GpLink',1,2),
             edge('Contains',2,3),edge('Contains',3,4)]
    path=tmp_path/'synthetic.jsonl'
    path.write_text(''.join(json.dumps(x)+'\n' for x in records),encoding='utf8')
    result=topology_from_adsynth(path)
    assert result.links == (('synthetic-gpo','synthetic-ou',None),)
    assert result.contains == (('synthetic-child','synthetic-host'),('synthetic-ou','synthetic-child'))
    assert result.blocked_ous == frozenset({'synthetic-child'})


def test_preserves_explicit_disabled_and_enforced_link(tmp_path):
    records=[{'type':'node','id':'1','labels':['GPO'],'properties':{'objectid':'G'}},
             {'type':'node','id':'2','labels':['OU'],'properties':{'objectid':'O'}},
             {'type':'relationship','label':'GpLink','start':{'id':'1'},'end':{'id':'2'},
              'properties':{'enforced':True,'enabled':False}}]
    path=tmp_path/'synthetic.jsonl'; path.write_text(''.join(json.dumps(x)+'\n' for x in records),encoding='utf8')
    assert topology_from_adsynth(path).links == (('G','O',True,False),)

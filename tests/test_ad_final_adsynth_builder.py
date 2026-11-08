"""Controlled synthetic augmentation is deterministic and records its inputs."""
import importlib.util
from pathlib import Path

import pytest

spec=importlib.util.spec_from_file_location('ad_final_builder',Path(__file__).resolve().parents[1]/'scripts/build_ad_final_adsynth_v1.py')
builder=importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def raw_records(users=50):
    d='S-1-5-21-101-102-103'
    def node(i,typ,oid,**props):
        return {'type':'node','id':str(i),'labels':['Base',typ], 'properties':{'objectid':oid,**props}}
    records=[node(0,'Group',d+'-512'),node(1,'GPO','SYN-GPO'),node(2,'OU','SYN-OU'),
             node(3,'Computer',d+'-4000',enabled=True)]
    records += [node(10+i,'User',d+'-'+str(1000+i),enabled=True,hasspn=False,serviceprincipalnames=[]) for i in range(users)]
    records += [{'type':'relationship','id':'r0','label':'GpLink','properties':{},'start':{'id':'1'},'end':{'id':'2'}},
                {'type':'relationship','id':'r1','label':'Contains','properties':{},'start':{'id':'2'},'end':{'id':'3'}}]
    return records


def test_builder_is_deterministic_and_declares_synthetic_changes():
    first,info=builder.augment(raw_records(),seed=20261107)
    second,info2=builder.augment(raw_records(),seed=20261107)
    assert builder.jsonl_bytes(first)==builder.jsonl_bytes(second)
    assert info==info2 and info['a3_used'] is False
    assert len(info['acl_entries'])==14 and len(info['kerberos_entries'])==14 and len(info['gpo_entries'])==14
    assert len(set(info['acl_entries']+info['kerberos_entries']+info['gpo_entries']+info['mixed_entries']))==43
    assert info['service_user'] not in info['acl_entries']+info['kerberos_entries']+info['gpo_entries']+info['mixed_entries']
    by_oid={x['properties']['objectid']:str(x['id']) for x in first if x.get('type')=='node'}
    service,target=by_oid[info['service_user']],by_oid[info['target']]
    assert not any(x.get('label')=='MemberOf' and str(x['start']['id'])==service and str(x['end']['id'])==target for x in first if x.get('type')=='relationship')
    assert any(x.get('label')=='AddMember' and str(x['start']['id'])==service and str(x['end']['id'])==target for x in first if x.get('type')=='relationship')


def test_builder_fails_closed_on_small_pool():
    with pytest.raises(ValueError,match='pool'):
        builder.augment(raw_records(users=10),seed=20261107)

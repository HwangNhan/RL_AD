"""Synthetic SharpHound-shaped container topology, and the upload-side policy for a dangling Base ContainedBy."""
import asyncio
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi import HTTPException, Request

from rladpath.api import grounded_v4_api
from rladpath.api.grounded_v4_sharphound_policy import facts_with_warnings, tolerate_dangling_base_containment
from rladpath.env.goal_a_v4.topology_ingest import topology_from_sharphound


def test_links_child_objects_and_blocked_inheritance():
    loaded={'gpos':[{'ObjectIdentifier':'G','Properties':{}}],
            'ous':[{'ObjectIdentifier':'O','Properties':{},'Links':[{'GUID':'G','IsEnforced':False}],
                    'ChildObjects':[{'ObjectIdentifier':'C','ObjectType':'OU'}]},
                   {'ObjectIdentifier':'C','Properties':{'blocksinheritance':True},
                    'ChildObjects':[{'ObjectIdentifier':'H','ObjectType':'Computer'}]}],
            'computers':[{'ObjectIdentifier':'H','Properties':{'enabled':True}}]}
    t=topology_from_sharphound(loaded)
    assert t.links == (('G','O',False),)
    assert t.contains == (('C','H'),('O','C'))
    assert t.blocked_ous == frozenset({'C'})


# ---------------------------------------------------------------- dangling ContainedBy (real SharpHound pattern)
MISSING='A3D71E95-761F-4CE6-BF92-F9B33A1895C3'


def _loaded(extra_containers=(),ous=()):
    """Domain D contains OU O; container K is contained by D; two containers point at an unexported Base parent."""
    return {'domains':[{'ObjectIdentifier':'D','Properties':{'name':'LAB.LOCAL'}}],
            'ous':[{'ObjectIdentifier':'O','Properties':{},'ContainedBy':{'ObjectIdentifier':'D','ObjectType':'Domain'}},*ous],
            'containers':[{'ObjectIdentifier':'K','Properties':{'name':'USERS@LAB.LOCAL'},'ContainedBy':{'ObjectIdentifier':'D','ObjectType':'Domain'}},
                          {'ObjectIdentifier':'F183A72F-C4E9-4C7D-AD07-E769AA0F6C29','Properties':{'name':'OPTIONAL FEATURES@LAB.LOCAL'},
                           'ContainedBy':{'ObjectIdentifier':MISSING,'ObjectType':'Base'}},
                          {'ObjectIdentifier':'9812A92F-CB7C-4AA9-AE4D-923A03AE93A9','Properties':{'name':'QUERY-POLICIES@LAB.LOCAL'},
                           'ContainedBy':{'ObjectIdentifier':'{'+MISSING.lower()+'}','ObjectType':'Base'}},*extra_containers],
            'gpos':[],'users':[],'groups':[],'computers':[]}


def test_locked_parser_still_rejects_the_raw_upload():
    # the locked V4 parser is unchanged and stays closed-world
    with pytest.raises(ValueError,match='unknown ContainedBy object'):topology_from_sharphound(_loaded())


def test_dangling_base_containedby_does_not_fail_and_adds_no_edge():
    loaded=_loaded()
    view,warnings=tolerate_dangling_base_containment(loaded)
    t=topology_from_sharphound(view)
    assert ('D','O') in t.contains and ('D','K') in t.contains        # valid topology kept, parent present -> edge created
    assert all(MISSING not in a.upper() for a,_ in t.contains)        # no edge to the missing parent, no invented node
    assert len(t.contains)==2
    assert len(warnings)==2


def test_warning_names_source_parent_and_type_in_deterministic_order():
    _,warnings=tolerate_dangling_base_containment(_loaded())
    assert [w['objectIdentifier'] for w in warnings]==['9812A92F-CB7C-4AA9-AE4D-923A03AE93A9','F183A72F-C4E9-4C7D-AD07-E769AA0F6C29']
    assert warnings[1]=={'code':'dangling_contained_by','collection':'containers','objectIdentifier':'F183A72F-C4E9-4C7D-AD07-E769AA0F6C29',
                         'parentIdentifier':MISSING,'parentType':'Base','objectName':'OPTIONAL FEATURES@LAB.LOCAL'}
    reversed_input=_loaded();reversed_input['containers']=list(reversed(reversed_input['containers']))
    assert tolerate_dangling_base_containment(reversed_input)[1]==warnings


def test_input_is_not_mutated():
    loaded=_loaded();before=json.dumps(loaded,sort_keys=True)
    tolerate_dangling_base_containment(loaded)
    assert json.dumps(loaded,sort_keys=True)==before


def test_missing_ou_or_domain_parent_still_fails():
    bad_ou={'ObjectIdentifier':'O2','Properties':{},'ContainedBy':{'ObjectIdentifier':'NOPE','ObjectType':'Domain'}}
    with pytest.raises(ValueError,match='unknown ContainedBy object'):facts_with_warnings(_loaded(ous=[bad_ou]))
    bad_container={'ObjectIdentifier':'K2','Properties':{},'ContainedBy':{'ObjectIdentifier':'NOPE','ObjectType':'OU'}}
    view,warnings=tolerate_dangling_base_containment(_loaded(extra_containers=[bad_container]))
    assert {w['objectIdentifier'] for w in warnings}=={'F183A72F-C4E9-4C7D-AD07-E769AA0F6C29','9812A92F-CB7C-4AA9-AE4D-923A03AE93A9'}
    with pytest.raises(ValueError,match='unknown ContainedBy object'):topology_from_sharphound(view)


def test_unknown_child_object_still_fails():
    loaded=_loaded();loaded['ous'][0]['ChildObjects']=[{'ObjectIdentifier':'GHOST','ObjectType':'Computer'}]
    with pytest.raises(ValueError,match='unknown child object'):topology_from_sharphound(tolerate_dangling_base_containment(loaded)[0])


def test_unknown_linked_gpo_still_fails():
    loaded=_loaded();loaded['ous'][0]['Links']=[{'GUID':'NO-SUCH-GPO','IsEnforced':False}]
    with pytest.raises(ValueError,match='unknown linked GPO'):topology_from_sharphound(tolerate_dangling_base_containment(loaded)[0])


def test_invalid_is_enforced_still_fails():
    loaded=_loaded();loaded['gpos']=[{'ObjectIdentifier':'G','Properties':{}}]
    loaded['ous'][0]['Links']=[{'GUID':'G','IsEnforced':'yes'}]
    with pytest.raises(ValueError,match='invalid IsEnforced'):topology_from_sharphound(tolerate_dangling_base_containment(loaded)[0])


# ---------------------------------------------------------------- API: upload -> endpoints -> survey
def _zip(loaded):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        for kind in ('users','groups','computers','domains','gpos','ous','containers'):
            rows=loaded.get(kind,[])
            z.writestr('lab_'+kind+'.json',json.dumps({'meta':{'type':kind,'version':5,'count':len(rows)},'data':rows}))
    return data.getvalue()


def _request(payload):
    async def receive():return {'type':'http.request','body':payload,'more_body':False}
    return Request({'type':'http','method':'POST','path':'/','headers':[(b'content-type',b'application/zip')]},receive)


def _api_flow(payload,tmp_path,monkeypatch):
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    admitted=asyncio.run(grounded_v4_api.upload(_request(payload)))
    stored=json.loads(next((tmp_path).rglob(admitted['datasetId']+'*.json')).read_text(encoding='utf8')) \
        if any(tmp_path.rglob(admitted['datasetId']+'*.json')) else None
    endpoints=grounded_v4_api.endpoints(admitted['datasetId'])
    survey=grounded_v4_api.task_survey(admitted['datasetId'])
    return admitted,stored,endpoints,survey


def test_api_reads_upload_with_dangling_base_parent(tmp_path,monkeypatch):
    payload=_zip(_loaded())
    admitted,stored,endpoints,survey=_api_flow(payload,tmp_path,monkeypatch)
    import hashlib
    assert admitted['datasetId']==hashlib.sha256(payload).hexdigest()                     # dataset SHA = ZIP SHA, unchanged
    assert [w['objectIdentifier'] for w in endpoints['topologyWarnings']]==['9812A92F-CB7C-4AA9-AE4D-923A03AE93A9','F183A72F-C4E9-4C7D-AD07-E769AA0F6C29']
    assert survey['topologyWarnings']==endpoints['topologyWarnings']
    assert len(survey['pairs'])==survey['summary']['visitedPairs']   # per-pair rows do not drop or replace the warning
    if stored is not None:                                                                  # the stored upload keeps the raw reference
        assert any((r.get('ContainedBy') or {}).get('ObjectType')=='Base' for r in stored['loaded']['containers'])


def test_api_still_rejects_a_real_topology_error(tmp_path,monkeypatch):
    loaded=_loaded();loaded['ous'][0]['Links']=[{'GUID':'NO-SUCH-GPO','IsEnforced':False}]
    monkeypatch.setattr(grounded_v4_api,'_store_root',lambda:tmp_path)
    admitted=asyncio.run(grounded_v4_api.upload(_request(_zip(loaded))))
    with pytest.raises(HTTPException) as error:grounded_v4_api.endpoints(admitted['datasetId'])
    assert error.value.status_code==422 and error.value.detail['code']=='dataset_unreadable'


LAB_ZIP=Path(r'C:\Users\NguyenNhan\Downloads\20261020103527_BloodHound.zip')


@pytest.mark.skipif(not LAB_ZIP.is_file(),reason='lab SharpHound archive not present on this machine')
def test_real_lab_archive_is_readable(tmp_path,monkeypatch):
    admitted,_,endpoints,survey=_api_flow(LAB_ZIP.read_bytes(),tmp_path,monkeypatch)
    assert admitted['datasetId']=='a3599e71f6b4e4f07bc3deebdc2eef68a5b592fd8836f3d059133ce8043eb882'
    assert {(w['objectIdentifier'],w['parentIdentifier'],w['parentType']) for w in endpoints['topologyWarnings']}=={
        ('F183A72F-C4E9-4C7D-AD07-E769AA0F6C29',MISSING,'Base'),('9812A92F-CB7C-4AA9-AE4D-923A03AE93A9',MISSING,'Base')}
    assert endpoints['nodes'] and 'summary' in survey


LAB_ZIP_2=Path(r'C:\Users\NguyenNhan\Downloads\20261026211029_BloodHound.zip')


@pytest.mark.skipif(not LAB_ZIP_2.is_file(),reason='lab SharpHound archive not present on this machine')
def test_second_lab_archive_survey_has_no_reachable_pair_and_never_trains(tmp_path,monkeypatch):
    # Smoke test on the real lab export (not a tuning target): every eligible pair gets a row; none is trainable.
    admitted,_,endpoints,survey=_api_flow(LAB_ZIP_2.read_bytes(),tmp_path,monkeypatch)
    summary=survey['summary']
    assert (summary['eligiblePairs'],summary['visitedPairs'],summary['notSurveyedPairs'])==(34,34,0)
    assert summary['statusCounts']=={'reachable':0,'no_path_within_horizon':31,'goal_already_satisfied':3,'inconclusive':0}
    assert len(survey['pairs'])==34 and survey['recommended'] is None and survey['candidates']==[]
    assert len(endpoints['topologyWarnings'])==2 and survey['topologyWarnings']==endpoints['topologyWarnings']
    row=next(r for r in survey['pairs'] if r['entryName'].startswith('ACC.USER01@') and r['targetName'].startswith('DOMAIN ADMINS'))
    assert row['status']=='no_path_within_horizon'
    monkeypatch.setattr(grounded_v4_api,'_spawn_worker',lambda directory:pytest.fail('no worker for a pair without a path'))
    with pytest.raises(HTTPException) as error:
        grounded_v4_api.start_job(grounded_v4_api.StartRequest(datasetId=admitted['datasetId'],entry=row['entry'],target=row['target']))
    assert error.value.status_code==409 and error.value.detail['taskStatus']=='no_path_within_horizon'
    assert not (tmp_path/'jobs').exists()

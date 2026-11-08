"""V2 synthetic builder, independent of previous dataset outputs."""
import importlib.util
from pathlib import Path
import pytest

from test_ad_final_adsynth_builder import raw_records

spec=importlib.util.spec_from_file_location('builder_v2',Path(__file__).resolve().parents[1]/'scripts/build_ad_final_adsynth_v2.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


def test_v2_builder_reproducible_and_labels_each_added_relation():
    first,roles=builder.augment(raw_records(users=80),seed=20261107)
    second,again=builder.augment(raw_records(users=80),seed=20261107)
    assert builder.jsonl_bytes(first)==builder.jsonl_bytes(second) and roles==again
    added=[x for x in first if x.get('type')=='relationship' and x.get('properties',{}).get('synthetic_controlled_augmentation')]
    assert added and all(x['properties']['builder_version'] and x['properties']['scenario_role'] for x in added)
    assert all(len(roles[k])>=10 for k in ('acl','kerberos','gpo','mixed'))
    entries=set(sum((roles[k] for k in ('acl','kerberos','gpo','mixed','full')),[]))
    assert roles['acl_intermediate'] not in entries and roles['service_user'] not in entries
    by_oid={x['properties']['objectid']:str(x['id']) for x in first if x.get('type')=='node'}
    for entry in roles['acl']:
        source,target=by_oid[entry],by_oid[roles['acl_intermediate']]
        kinds={e['label'] for e in added if str(e['start']['id'])==source and str(e['end']['id'])==target}
        assert {'GenericAll','ForceChangePassword'} <= kinds


def test_v2_builder_fails_closed_for_small_pool():
    with pytest.raises(ValueError,match='pool'):builder.augment(raw_records(users=20),seed=20261107)


def test_unregistered_input_path_is_rejected_before_read(tmp_path,monkeypatch):
    import sys
    forbidden=tmp_path/'A3'/'not_read.jsonl'
    monkeypatch.setattr(sys,'argv',['builder','--input',str(forbidden),'--output',str(tmp_path/'out.jsonl'),
                                    '--metadata',str(tmp_path/'meta.json')])
    with pytest.raises(ValueError,match='frozen raw'):builder.main()
    assert not forbidden.exists() and not (tmp_path/'out.jsonl').exists()

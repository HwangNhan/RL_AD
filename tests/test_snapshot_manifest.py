import copy
from pathlib import Path
import pytest
import yaml
from snapshot_test_support import make_zip
from rladpath.data.snapshot_importer import import_snapshot
from rladpath.data.snapshot_manifest import validate_snapshot_manifest, load_snapshot_registry


@pytest.mark.parametrize('role',['baseline','acl_abuse','kerberoast','restored'])
def test_roles_and_pending(tmp_path,role):
    m=import_snapshot(make_zip(tmp_path/'source.zip'),tmp_path/'snapshot',snapshot_role=role)
    assert validate_snapshot_manifest(m)['snapshot_role']==role


@pytest.mark.parametrize('field,value',[('snapshot_role','ACL'),('stage','A1'),('dataset_id','../bad'),
    ('status','completed'),('schema_version',True),('ground_truth_review','verified')])
def test_contract_rejects_bad_fields(tmp_path,field,value):
    m=import_snapshot(make_zip(tmp_path/'source.zip'),tmp_path/'snapshot',snapshot_role='baseline')
    m[field]=value
    with pytest.raises(ValueError):validate_snapshot_manifest(m)


def test_template_is_not_a_snapshot():
    path=Path(__file__).resolve().parents[1]/'configs/templates/a3_snapshot.pending.yaml'
    value=yaml.safe_load(path.read_text(encoding='utf-8'))
    validate_snapshot_manifest(value,template=True)
    with pytest.raises(ValueError):validate_snapshot_manifest(value)


def test_registry_identity_duplicates_and_pending_not_accepted(tmp_path):
    dest=tmp_path/'snapshot';m=import_snapshot(make_zip(tmp_path/'source.zip'),dest,snapshot_role='baseline')
    config={'dataset_id':m['dataset_id'],'stage':'A3','dataset_dir':str(dest/'json'),'manifest':str(dest/'manifest.yaml'),'output_dir':'outputs/test','ui_export':False}
    path=tmp_path/'dataset.yaml';path.write_text(yaml.safe_dump(config))
    assert load_snapshot_registry([path],tmp_path)==[]
    assert load_snapshot_registry([path],tmp_path,include_pending=True)[0]['status']=='pending_review'
    second=tmp_path/'duplicate.yaml';second.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError,match='Duplicate'):load_snapshot_registry([path,second],tmp_path)
    wrong=copy.deepcopy(config);wrong['dataset_id']='WRONG';path.write_text(yaml.safe_dump(wrong))
    with pytest.raises(ValueError):load_snapshot_registry([path],tmp_path)


def test_registry_cannot_point_at_different_json_or_role(tmp_path):
    dest=tmp_path/'snapshot';m=import_snapshot(make_zip(tmp_path/'source.zip'),dest,snapshot_role='baseline')
    config={'dataset_id':m['dataset_id'],'stage':'A3','dataset_dir':str(dest/'json'),'manifest':str(dest/'manifest.yaml'),'output_dir':'outputs/test'}
    path=tmp_path/'config.yaml'
    for change in [{'snapshot_role':'restored'},{'dataset_dir':'different/json'}]:
        path.write_text(yaml.safe_dump({**config,**change}))
        with pytest.raises(ValueError):load_snapshot_registry([path],tmp_path,include_pending=True)


def test_review_status_requires_collection_and_ground_truth(tmp_path):
    m=import_snapshot(make_zip(tmp_path/'source.zip'),tmp_path/'snapshot',snapshot_role='baseline')
    m['status']='reviewed_complete'
    with pytest.raises(ValueError,match='explicit'):validate_snapshot_manifest(m)

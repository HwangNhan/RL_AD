"""Synthetic import faults plus read-only integration against existing A1."""
import json
import stat
import zipfile
from pathlib import Path
import pytest
from snapshot_test_support import make_zip, payloads
from rladpath.data.snapshot_importer import ImportLimits, inspect_zip, import_snapshot, verify_snapshot
from rladpath.data.integrity import compute_sha256
from rladpath.data.loader import load_dataset


@pytest.mark.parametrize('name', ['../x.json','/x.json','\\\\host\\share\\x.json',
    'C:\\x.json','x:stream.json','CON.json','aux.txt','COM1 .json','x. /data.json','a/../x.json'])
def test_unsafe_zip_paths(tmp_path, name):
    source=make_zip(tmp_path/'unsafe.zip',{**payloads(),name:b'{}'})
    with pytest.raises(ValueError):import_snapshot(source,tmp_path/'result',snapshot_role='acl_abuse')
    assert not (tmp_path/'result').exists()


@pytest.mark.parametrize('fault', ['duplicate','case','flatten','symlink','nested','unsupported','crc'])
def test_zip_security(tmp_path,fault):
    files=payloads()
    if fault=='case':files['SYNTHETIC_USERS.JSON']=files['synthetic_users.json']
    if fault=='flatten':files['folder/synthetic_users.json']=files['synthetic_users.json']
    if fault=='nested':files['inner.zip']=b'not even a valid ZIP'
    if fault=='unsupported':files['notes.txt']=b'do not silently ignore'
    source=make_zip(tmp_path/'bad.zip',files)
    if fault in ('duplicate','symlink'):
        with zipfile.ZipFile(source,'a') as archive:
            if fault=='duplicate':
                with pytest.warns(UserWarning):archive.writestr('synthetic_users.json',b'{}')
            else:
                info=zipfile.ZipInfo('link.json');info.create_system=3
                info.external_attr=(stat.S_IFLNK|0o777)<<16
                archive.writestr(info,b'outside')
    if fault=='crc':
        raw=source.read_bytes();source.write_bytes(raw.replace(b'"data": []',b'"data": [ ',1))
    with pytest.raises(ValueError):inspect_zip(source)


@pytest.mark.parametrize('limits',[ImportLimits(max_entries=6),ImportLimits(max_uncompressed_bytes=10),
                                  ImportLimits(max_member_bytes=10),ImportLimits(max_archive_bytes=10)])
def test_expansion_budgets(tmp_path,limits):
    with pytest.raises(ValueError):inspect_zip(make_zip(tmp_path/'budget.zip'),limits=limits)


@pytest.mark.parametrize('fault',['missing','two_types','malformed','meta_type','schema','count'])
def test_json_faults(tmp_path,fault):
    files=payloads()
    if fault=='missing':files.pop('synthetic_users.json')
    if fault=='two_types':files['second_users.json']=files['synthetic_users.json']
    if fault=='malformed':files['synthetic_users.json']=b'not JSON'
    if fault=='meta_type':files['synthetic_users.json']=b'{"data":[],"meta":{"type":"groups"}}'
    if fault=='schema':files['synthetic_users.json']=b'{"data":[{"Properties":{}}]}'
    if fault=='count':files['synthetic_users.json']=b'{"data":[],"meta":{"type":"users","count":99}}'
    with pytest.raises(ValueError):import_snapshot(make_zip(tmp_path/'bad.zip',files),tmp_path/'out',snapshot_role='baseline')
    assert not (tmp_path/'out').exists()


def test_bytes_pending_production_loader_and_no_overwrite(tmp_path):
    source=make_zip(tmp_path/'synthetic source.zip');original=source.read_bytes();dest=tmp_path/'snapshot with spaces'
    manifest=import_snapshot(source,dest,snapshot_role='kerberoast')
    assert manifest['status']==manifest['collection']['completeness']==manifest['ground_truth_review']=='pending_review'
    assert (dest/'source'/source.name).read_bytes()==original==source.read_bytes()
    for name,content in payloads().items():assert (dest/'json'/name).read_bytes()==content
    assert set(load_dataset(dest/'json'))=={'users','groups','computers','domains','gpos','ous','containers'}
    assert verify_snapshot(dest)['dataset_id']==manifest['dataset_id']
    with pytest.raises(ValueError,match='exist'):import_snapshot(source,dest,snapshot_role='kerberoast')
    assert source.read_bytes()==original


@pytest.mark.parametrize('fault',['json','zip','missing','extra','hash','report'])
def test_verify_detects_tamper(tmp_path,fault):
    import yaml
    source=make_zip(tmp_path/'source.zip');dest=tmp_path/'snapshot';import_snapshot(source,dest,snapshot_role='restored')
    if fault=='json':(dest/'json/synthetic_users.json').write_bytes(b'{"data":[]}')
    if fault=='zip':(dest/'source/source.zip').write_bytes(b'wrong')
    if fault=='missing':(dest/'json/synthetic_users.json').unlink()
    if fault=='extra':(dest/'json/extra.json').write_bytes(b'{}')
    if fault=='hash':
        p=dest/'manifest.yaml';m=yaml.safe_load(p.read_text());m['integrity']['json_sha256']['synthetic_users.json']='0'*64;p.write_text(yaml.safe_dump(m))
    if fault=='report':(dest/'metadata/import_report.json').write_text('{}')
    with pytest.raises(ValueError):verify_snapshot(dest)


def test_mid_write_failure_never_publishes(tmp_path,monkeypatch):
    import rladpath.data.snapshot_importer as module
    source=make_zip(tmp_path/'source.zip');dest=tmp_path/'snapshot'
    def broken(staging,*args,**kwargs):
        (staging/'json').mkdir();(staging/'json/partial.json').write_bytes(b'partial')
        raise OSError('simulated write failure')
    monkeypatch.setattr(module,'_write_snapshot',broken)
    with pytest.raises(OSError):import_snapshot(source,dest,snapshot_role='acl_abuse')
    assert not dest.exists()
    assert list(tmp_path.iterdir())==[source]


def test_existing_a1_zip_is_read_only_and_loader_compatible(tmp_path):
    root=Path(__file__).resolve().parents[1]
    source=root/'datasets/A1/E1_ENTERPRISE_MAIN/source/20261016011739_BloodHound.zip'
    before=compute_sha256(source);dest=tmp_path/'historical A1 import test'
    manifest=import_snapshot(source,dest,snapshot_role='acl_abuse')
    assert compute_sha256(source)==compute_sha256(dest/'source'/source.name)==before
    assert manifest['status']=='pending_review'
    assert load_dataset(dest/'json')['users']
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():assert (dest/'json'/name).read_bytes()==archive.read(name)
    verify_snapshot(dest)


def test_zip_and_json_double_edit_still_disagrees_with_raw(tmp_path):
    import yaml
    source=make_zip(tmp_path/'source.zip');dest=tmp_path/'snapshot';import_snapshot(source,dest,snapshot_role='baseline')
    data=dest/'json/synthetic_users.json';data.write_bytes(b'{"data":[]}')
    path=dest/'manifest.yaml';m=yaml.safe_load(path.read_text());m['integrity']['json_sha256'][data.name]=compute_sha256(data)
    path.write_text(yaml.safe_dump(m))
    with pytest.raises(ValueError,match='original ZIP'):verify_snapshot(dest)


def test_subfolders_optional_types_and_bom_preserve_bytes(tmp_path):
    files={'collection/'+name:b'\xef\xbb\xbf'+content for name,content in payloads().items()}
    files['collection/synthetic_sites.json']=b'{"data":[],"meta":{"type":"sites"}}'
    source=make_zip(tmp_path/'source.zip',files);dest=tmp_path/'snapshot'
    import_snapshot(source,dest,snapshot_role='restored')
    for name,content in files.items():assert (dest/'json'/Path(name).name).read_bytes()==content
    assert load_dataset(dest/'json').validated_counts['sites']==0


@pytest.mark.parametrize('metadata',[{'status':'reviewed_complete'}, {'collection':{'completeness':'reviewed_complete'}},
    {'collection':{'utc_started':'2026-10-17T12:00:00'}}, {'collection':{'collection_methods':'All'}}])
def test_metadata_does_not_bypass_review_or_contract(tmp_path,metadata):
    source=make_zip(tmp_path/'source.zip')
    with pytest.raises(ValueError):import_snapshot(source,tmp_path/'out',snapshot_role='baseline',metadata=metadata)
    assert not (tmp_path/'out').exists()


def test_protected_inputs_cannot_be_output(tmp_path):
    root=Path(__file__).resolve().parents[1]
    with pytest.raises(ValueError,match='protected'):
        import_snapshot(make_zip(tmp_path/'source.zip'),root/'datasets/A1/never-create',snapshot_role='baseline')
    assert not (root/'datasets/A1/never-create').exists()


def test_output_collision_at_publication_does_not_replace(tmp_path,monkeypatch):
    source=make_zip(tmp_path/'source.zip');dest=tmp_path/'snapshot'
    original=Path.rename
    def collision(path,target):
        Path(target).mkdir();(Path(target)/'owner.txt').write_text('belongs to another operation')
        return original(path,target)
    monkeypatch.setattr(Path,'rename',collision)
    with pytest.raises(OSError):import_snapshot(source,dest,snapshot_role='baseline')
    assert (dest/'owner.txt').read_text()=='belongs to another operation'
    assert not list(tmp_path.glob('.snapshot-staging-*'))

"""Unit tests for honest, schema-preserving ADSynth to SharpHound converter."""
import json
import hashlib
import zipfile
import pytest


def test_provenance_rejects_missing_or_inconsistent_collection_declarations():
    from rladpath.data.source_provenance import embedded_provenance
    value = {'schema_version':1,'source_type':'synthetic_adsynth','source_sha256':'a'*64,
             'generator_version':None,'converter_version':'2.1.0','empirical':False}
    raw = json.dumps({'meta':{'rladpath_provenance':value}}).encode()
    assert embedded_provenance({'one':raw,'two':raw}) == value
    with pytest.raises(ValueError,match='provenance'):
        embedded_provenance({'one':raw,'two':b'{"meta":{}}'})
    value['empirical'] = True
    with pytest.raises(ValueError,match='provenance'):
        embedded_provenance({'one':json.dumps({'meta':{'rladpath_provenance':value}}).encode()})
from pathlib import Path
from scripts.convert_adsynth_to_sharphound import convert_adsynth_to_sharphound


def test_reject_multi_domain_instead_of_assigning_first_domain(tmp_path):
    source = tmp_path/'source.json'
    source.write_text(json.dumps([
        {'type':'node','id':1,'labels':['Domain'],'properties':{'name':'A.LOCAL','objectid':'S-1-5-21-1'}},
        {'type':'node','id':2,'labels':['Domain'],'properties':{'name':'B.LOCAL','objectid':'S-1-5-21-2'}},
    ]))
    with pytest.raises(ValueError, match='multi-domain'):
        convert_adsynth_to_sharphound(source,tmp_path/'out.zip')
    assert not (tmp_path/'out.zip').exists()


@pytest.mark.parametrize('collision', ['input_zip','input_report','zip_report','existing_report'])
def test_converter_guards_all_output_paths_before_writing(tmp_path, collision):
    source = tmp_path/'input.json'
    source.write_text('[]')
    output, report = tmp_path/'out.zip', tmp_path/'report.json'
    if collision == 'input_zip': output = source
    if collision == 'input_report': report = source
    if collision == 'zip_report': report = output
    if collision == 'existing_report': report.write_text('preserve')
    with pytest.raises((ValueError,FileExistsError)):
        convert_adsynth_to_sharphound(source,output,report_path=report,
                                      overwrite=collision != 'existing_report')
    assert source.read_text() == '[]'
    if collision == 'existing_report': assert report.read_text() == 'preserve'


def test_converter_upload_preserves_synthetic_provenance(tmp_path, monkeypatch):
    from test_portability_metadata import configure
    from test_upload_workflow import live_client, upload
    source = tmp_path/'source.json'
    source.write_text(json.dumps([
        {'type':'node','id':1,'labels':['Domain'],'properties':{'name':'SYN.LOCAL','objectid':'S-1-5-21-1-2-3'}},
        {'type':'node','id':2,'labels':['User'],'properties':{'name':'U@SYN.LOCAL','objectid':'S-1-5-21-1-2-3-1001'}},
    ]))
    archive = tmp_path/'converted.zip'
    report = convert_adsynth_to_sharphound(source,archive)
    configure(monkeypatch,tmp_path/'data')
    with live_client() as client:
        response = upload(client,archive)
        assert response.status_code == 201, response.text
        record = response.json()
        assert record['sourceProvenance']['source_type'] == 'synthetic_adsynth'
        assert record['sourceProvenance']['source_sha256'] == report['source_sha256']
        assert record['sourceProvenance']['empirical'] is False
        summary = client.get('/api/datasets/'+record['id'])
        assert summary.json()['sourceProvenance'] == record['sourceProvenance']


def test_converter_minimal_correct_relation_mapping(tmp_path):
    input_file = tmp_path / "minimal.jsonl"
    output_zip = tmp_path / "out.zip"

    domain_sid = "S-1-5-21-111-222-333"
    nodes = [
        {"type": "node", "id": 1, "labels": ["Domain"], "properties": {"name": "CORP.LOCAL", "objectid": domain_sid}},
        {"type": "node", "id": 2, "labels": ["User"], "properties": {"name": "U1@CORP.LOCAL", "objectid": f"{domain_sid}-1001", "domain": "CORP.LOCAL", "domainsid": domain_sid}},
        {"type": "node", "id": 3, "labels": ["Group"], "properties": {"name": "G1@CORP.LOCAL", "objectid": f"{domain_sid}-1002", "domain": "CORP.LOCAL", "domainsid": domain_sid}},
        {"type": "node", "id": 4, "labels": ["Computer"], "properties": {"name": "C1@CORP.LOCAL", "objectid": f"{domain_sid}-1003", "domain": "CORP.LOCAL", "domainsid": domain_sid}},
    ]
    relationships = [
        {"type": "relationship", "label": "MemberOf", "start": {"id": 2}, "end": {"id": 3}},
        {"type": "relationship", "label": "AdminTo", "start": {"id": 2}, "end": {"id": 4}},
        {"type": "relationship", "label": "HasSession", "start": {"id": 4}, "end": {"id": 2}},
        {"type": "relationship", "label": "GenericAll", "start": {"id": 2}, "end": {"id": 3}},
    ]

    with open(input_file, 'w', encoding='utf-8') as f:
        for item in nodes + relationships:
            f.write(json.dumps(item) + "\n")

    report = convert_adsynth_to_sharphound(input_file, output_zip)

    assert output_zip.exists()
    assert report['converted_objects']['users'] == 1
    assert report['converted_objects']['groups'] == 1
    assert report['converted_objects']['computers'] == 1
    assert report['converted_objects']['domains'] == 1
    assert report['converted_relationships_count'] == 4

    # Verify inside zip
    with zipfile.ZipFile(output_zip) as zf:
        groups_doc = json.loads(zf.read('20261020000000_groups.json'))
        group_rec = groups_doc['data'][0]
        assert len(group_rec['Members']) == 1
        assert group_rec['Members'][0]['ObjectIdentifier'] == f"{domain_sid}-1001"
        assert len(group_rec['Aces']) == 1
        assert group_rec['Aces'][0]['RightName'] == 'GenericAll'

        computers_doc = json.loads(zf.read('20261020000000_computers.json'))
        comp_rec = computers_doc['data'][0]
        assert len(comp_rec['LocalGroups'][0]['Results']) == 1
        assert len(comp_rec['Sessions']['Results']) == 1


def test_converter_unknown_node_type_is_quarantined_not_user(tmp_path):
    input_file = tmp_path / "unknown_type.jsonl"
    output_zip = tmp_path / "out.zip"

    items = [
        {"type": "node", "id": 1, "labels": ["CustomAppService"], "properties": {"name": "APP1", "objectid": "S-1-5-999-1"}},
        {"type": "node", "id": 2, "labels": ["User"], "properties": {"name": "U1", "objectid": "S-1-5-999-2"}},
    ]
    with open(input_file, 'w', encoding='utf-8') as f:
        for item in items:
            f.write(json.dumps(item) + "\n")

    report = convert_adsynth_to_sharphound(input_file, output_zip)
    # The unknown type must NOT be counted as a user!
    assert report['converted_objects']['users'] == 1
    assert report['quarantined_nodes_count'] == 1
    assert 'CustomAppService' in report['unsupported_node_types']


def test_converter_missing_sid_and_missing_spn_preservation(tmp_path):
    input_file = tmp_path / "missing_data.jsonl"
    output_zip = tmp_path / "out.zip"

    items = [
        # Node without objectid/sid
        {"type": "node", "id": 1, "labels": ["User"], "properties": {"name": "NO_SID"}},
        # Node with hasspn=True but no serviceprincipalnames
        {"type": "node", "id": 2, "labels": ["User"], "properties": {"name": "HAS_SPN_NO_NAME", "objectid": "S-1-5-21-1-1002", "hasspn": True}},
    ]
    with open(input_file, 'w', encoding='utf-8') as f:
        for item in items:
            f.write(json.dumps(item) + "\n")

    report = convert_adsynth_to_sharphound(input_file, output_zip)
    # Missing SID must be quarantined, not given a fake S-1-5-21-999-...
    assert report['quarantined_nodes_count'] == 1
    assert report['converted_objects']['users'] == 1

    # Check that SPN was NOT fabricated
    with zipfile.ZipFile(output_zip) as zf:
        users_doc = json.loads(zf.read('20261020000000_users.json'))
        u = users_doc['data'][0]
        assert u['Properties']['hasspn'] is True
        assert u['Properties']['serviceprincipalnames'] == []  # Not fabricated!
    assert any("hasspn=True but serviceprincipalnames is empty" in w for w in report['warnings'])


def test_converter_unsupported_relation_is_reported(tmp_path):
    input_file = tmp_path / "unsupported_rel.jsonl"
    output_zip = tmp_path / "out.zip"

    items = [
        {"type": "node", "id": 1, "labels": ["User"], "properties": {"name": "U1", "objectid": "S-1-5-1"}},
        {"type": "node", "id": 2, "labels": ["User"], "properties": {"name": "U2", "objectid": "S-1-5-2"}},
        {"type": "relationship", "label": "CanCoerceAuthentication", "start": {"id": 1}, "end": {"id": 2}},
    ]
    with open(input_file, 'w', encoding='utf-8') as f:
        for item in items:
            f.write(json.dumps(item) + "\n")

    report = convert_adsynth_to_sharphound(input_file, output_zip)
    assert report['converted_relationships_count'] == 0
    assert 'CanCoerceAuthentication' in report['unsupported_relations']


def test_converter_parallel_edges_preserved(tmp_path):
    input_file = tmp_path / "parallel.jsonl"
    output_zip = tmp_path / "out.zip"

    items = [
        {"type": "node", "id": 1, "labels": ["User"], "properties": {"name": "U1", "objectid": "S-1-5-1"}},
        {"type": "node", "id": 2, "labels": ["Group"], "properties": {"name": "G1", "objectid": "S-1-5-2"}},
        {"type": "relationship", "label": "GenericAll", "start": {"id": 1}, "end": {"id": 2}},
        {"type": "relationship", "label": "WriteDacl", "start": {"id": 1}, "end": {"id": 2}},
    ]
    with open(input_file, 'w', encoding='utf-8') as f:
        for item in items:
            f.write(json.dumps(item) + "\n")

    report = convert_adsynth_to_sharphound(input_file, output_zip)
    assert report['converted_relationships_count'] == 2

    with zipfile.ZipFile(output_zip) as zf:
        groups_doc = json.loads(zf.read('20261020000000_groups.json'))
        aces = groups_doc['data'][0]['Aces']
        assert len(aces) == 2
        rights = {a['RightName'] for a in aces}
        assert rights == {'GenericAll', 'WriteDacl'}


def test_converter_source_not_modified_and_overwrite_protection(tmp_path):
    input_file = tmp_path / "source.jsonl"
    output_zip = tmp_path / "out.zip"

    content = '{"type": "node", "id": 1, "labels": ["User"], "properties": {"name": "U1", "objectid": "S-1-5-1"}}\n'
    input_file.write_text(content, encoding='utf-8')
    initial_hash = hashlib.sha256(input_file.read_bytes()).hexdigest()

    convert_adsynth_to_sharphound(input_file, output_zip)
    assert hashlib.sha256(input_file.read_bytes()).hexdigest() == initial_hash

    # Attempting to overwrite without overwrite=True must raise FileExistsError
    with pytest.raises(FileExistsError, match="already exists"):
        convert_adsynth_to_sharphound(input_file, output_zip, overwrite=False)

    # With overwrite=True, it succeeds
    report = convert_adsynth_to_sharphound(input_file, output_zip, overwrite=True)
    assert report['converted_objects']['users'] == 1


def _sample_adsynth(path, user_name='U1'):
    items = [
        {"type": "node", "id": 1, "labels": ["Domain"], "properties": {"name": "D.LOCAL", "objectid": "S-1-5-21-9"}},
        {"type": "node", "id": 2, "labels": ["User"], "properties": {"name": user_name, "objectid": "S-1-5-21-9-1001"}},
        {"type": "node", "id": 3, "labels": ["Group"], "properties": {"name": "G1", "objectid": "S-1-5-21-9-1002"}},
        {"type": "relationship", "label": "MemberOf", "start": {"id": 2}, "end": {"id": 3}},
    ]
    path.write_text(''.join(json.dumps(i) + "\n" for i in items), encoding='utf-8')


def test_conversion_is_byte_for_byte_deterministic(tmp_path):
    import time
    source = tmp_path / 'in.jsonl'
    _sample_adsynth(source)
    first = convert_adsynth_to_sharphound(source, tmp_path / 'a.zip', report_path=tmp_path / 'a.json')
    time.sleep(2.1)  # ZIP timestamps have 2-second resolution; wall-clock use would show here
    second = convert_adsynth_to_sharphound(source, tmp_path / 'b.zip', report_path=tmp_path / 'b.json')
    assert first['output_zip_sha256'] == second['output_zip_sha256']
    assert (tmp_path / 'a.zip').read_bytes() == (tmp_path / 'b.zip').read_bytes()
    with zipfile.ZipFile(tmp_path / 'a.zip') as a, zipfile.ZipFile(tmp_path / 'b.zip') as b:
        assert a.namelist() == b.namelist() == sorted(a.namelist())
        assert all(a.read(n) == b.read(n) for n in a.namelist())
        assert {i.date_time for i in a.infolist()} == {(2026, 1, 1, 0, 0, 0)}
        provenance = {json.dumps(json.loads(a.read(n))['meta']['rladpath_provenance'], sort_keys=True)
                      for n in a.namelist()}
        assert len(provenance) == 1


def test_different_source_bytes_change_provenance_and_archive_hash(tmp_path):
    one, two = tmp_path / 'one.jsonl', tmp_path / 'two.jsonl'
    _sample_adsynth(one)
    _sample_adsynth(two, user_name='U2')
    first = convert_adsynth_to_sharphound(one, tmp_path / 'a.zip')
    second = convert_adsynth_to_sharphound(two, tmp_path / 'b.zip')
    assert first['source_sha256'] != second['source_sha256']
    assert first['output_zip_sha256'] != second['output_zip_sha256']
    with zipfile.ZipFile(tmp_path / 'b.zip') as archive:
        meta = json.loads(archive.read('20261020000000_users.json'))['meta']['rladpath_provenance']
    assert meta['source_sha256'] == second['source_sha256'] and meta['converter_version'] == '2.2.0'

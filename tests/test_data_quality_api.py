"""GD6: the data-quality endpoint, the additive summary block and the parser-version honesty of an old dataset."""
import hashlib
import json
from pathlib import Path

import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.api import service as api
from rladpath.data import data_quality_report as dq
from rladpath.data.loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from test_upload_workflow import live_client

DOMAIN = 'S-1-5-21-61-62-63'
DA = f'{DOMAIN}-512'


def write_dataset(directory, highvalue=False, users_extra=()):
    directory.mkdir(parents=True, exist_ok=True)
    users = [{'ObjectIdentifier': f'{DOMAIN}-1200', 'Properties': {'name': 'U1', 'enabled': True, 'highvalue': highvalue}, 'Aces': []},
             *users_extra]
    files = {'users': users,
             'groups': [{'ObjectIdentifier': DA, 'Properties': {'name': 'DA', 'highvalue': False}, 'Aces': [], 'Members': []}],
             'computers': [], 'domains': [{'ObjectIdentifier': DOMAIN, 'Properties': {'name': 'LAB', 'highvalue': False}, 'Aces': []}],
             'gpos': [], 'ous': [], 'containers': []}
    inventory = {}
    for category, rows in files.items():
        body = json.dumps({'data': rows, 'meta': {'version': 6, 'collectorversion': '2.17.1.0'}}).encode()
        name = f'20260101_{category}.json'
        (directory / name).write_bytes(body)
        inventory[name] = hashlib.sha256(body).hexdigest()
    (directory / 'manifest.json').write_text(json.dumps(inventory), encoding='utf-8')
    return directory / 'manifest.json'


@pytest.fixture
def client(tmp_path, monkeypatch):
    registry = tmp_path / 'registry'
    registry.mkdir()
    config_path = registry / 'DS.yaml'
    config_path.write_text('dataset_id: DS\nstage: AD_SNAPSHOT\nsnapshot_role: standalone\nvisibility: private\n'
                           'action_model_version: a3-capabilities-v2\n', encoding='utf-8')
    source = tmp_path / 'source'
    manifest_path = write_dataset(source)
    config = {'dataset_id': 'DS', 'dataset_dir': str(source), 'manifest': str(manifest_path),
              'action_model_version': 'a3-capabilities-v2', 'stage': 'AD_SNAPSHOT'}
    graph = build_multigraph(load_dataset(source, manifest_path), action_model_version='a3-capabilities-v2')
    state = {'config': config, 'graph': graph, 'actions': build_action_candidates(graph)}
    monkeypatch.setattr(api, 'CONFIG_DATASETS_DIR', registry)
    monkeypatch.setattr(api, 'SCENARIOS_DIR', tmp_path / 'scenarios')
    monkeypatch.setattr(api, 'DATA_QUALITY_DIR', tmp_path / 'quality')
    monkeypatch.setattr(api, 'model', lambda dataset_id: (state['config'], config_path, {}, state['graph'], state['actions']))
    api.clear_dataset_cache()
    with live_client() as http:
        yield http, tmp_path, state


def test_the_endpoint_returns_the_report_its_summary_and_the_parser_versions(client):
    http, tmp_path, _ = client
    body = http.get('/api/datasets/DS/data-quality').json()
    assert body['report']['status'] == 'ready_with_warnings' and 'no_source_highvalue' in body['summary']['warningCodes']
    assert body['summary']['status'] == 'ready_with_warnings' and body['summary']['warningCount'] == len(body['report']['warnings'])
    assert body['effectiveParserVersion'] == api.PARSER_VERSION and body['recordedParserVersion'] is None
    assert body['report']['provenance']['member_filenames']['users'] == '20260101_users.json'
    assert (tmp_path / 'quality').is_dir() and list((tmp_path / 'quality').glob('*.quality.json'))


def test_a_source_without_highvalue_is_not_rejected(client):
    http, _, _ = client
    response = http.get('/api/datasets/DS/data-quality')
    assert response.status_code == 200 and response.json()['report']['status'] != 'blocked_invalid_source'


def test_a_source_with_highvalue_true_has_no_such_warning(client, tmp_path):
    http, _, state = client
    manifest = write_dataset(tmp_path / 'hv', highvalue=True)
    state['config'] = {**state['config'], 'dataset_dir': str(tmp_path / 'hv'), 'manifest': str(manifest)}
    state['graph'] = build_multigraph(load_dataset(tmp_path / 'hv', manifest), action_model_version='a3-capabilities-v2')
    state['actions'] = build_action_candidates(state['graph'])
    report = http.get('/api/datasets/DS/data-quality').json()['report']
    assert 'no_source_highvalue' not in {w['code'] for w in report['warnings']}
    assert report['readiness']['targets']['by_scope']['source_highvalue'] == 1


def test_the_stored_report_is_reused_and_the_source_is_not_read_again(client, monkeypatch):
    http, _, _ = client
    first = http.get('/api/datasets/DS/data-quality').json()['report']
    monkeypatch.setattr(api, 'load_dataset', lambda *a, **k: pytest.fail('a valid stored report must be reused'))
    assert http.get('/api/datasets/DS/data-quality').json()['report'] == first


def test_a_corrupt_stored_report_is_rebuilt_not_trusted(client):
    http, tmp_path, _ = client
    http.get('/api/datasets/DS/data-quality')
    stored = next((tmp_path / 'quality').glob('*.quality.json'))
    stored.write_bytes(stored.read_bytes()[:25])
    assert http.get('/api/datasets/DS/data-quality').json()['report']['status'] == 'ready_with_warnings'
    assert dq.read_report(stored)[1] is None


def test_a_report_written_under_an_older_parser_is_left_untouched(client):
    http, tmp_path, _ = client
    old = dq.report_path(tmp_path / 'quality', 'DS', 'sharphound-loader-v2')
    dq.write_report(old, dq.blocked_report('DS', 'legacy', 'kept as it was'))
    before = old.read_bytes()
    http.get('/api/datasets/DS/data-quality')
    assert old.read_bytes() == before and len(list((tmp_path / 'quality').glob('*.quality.json'))) == 2


def test_an_old_upload_built_by_new_code_reports_both_parser_versions_and_is_not_rewritten(client, monkeypatch):
    http, tmp_path, state = client
    record = tmp_path / 'upload.json'
    record.write_text(json.dumps({'parserVersion': 'sharphound-loader-v2', 'sha256': 'ab' * 32, 'sourceZipName': 'x.zip'}), encoding='utf-8')
    before = record.read_bytes()
    state['config'] = {**state['config'], 'upload_record': str(record)}
    monkeypatch.setattr(api, 'upload_record', lambda config, root=None: json.loads(record.read_text(encoding='utf-8')))
    body = http.get('/api/datasets/DS/data-quality').json()
    assert body['recordedParserVersion'] == 'sharphound-loader-v2' and body['effectiveParserVersion'] == api.PARSER_VERSION
    assert body['parserVersionMismatch'] is True and body['report']['provenance']['source_zip_sha256'] == 'ab' * 32
    assert body['report']['provenance']['parser_version'] == api.PARSER_VERSION
    assert record.read_bytes() == before


def test_a_malformed_source_is_reported_as_blocked_not_as_a_server_error(client, monkeypatch):
    http, _, _ = client
    monkeypatch.setattr(api, 'load_dataset', lambda *a, **k: (_ for _ in ()).throw(ValueError('users[0]: ObjectIdentifier must be a nonempty string')))
    body = http.get('/api/datasets/DS/data-quality').json()
    assert body['report']['status'] == 'blocked_invalid_source' and body['report']['blocked']['code'] == 'source_invalid'


def test_an_unknown_dataset_is_a_404(client):
    http, _, _ = client
    assert http.get('/api/datasets/MISSING/data-quality').status_code == 404


def test_the_summary_block_is_small_additive_and_safe_when_the_report_cannot_be_built(client, monkeypatch):
    http, _, _ = client
    block = api.data_quality_block('DS')
    assert block['dataQuality']['status'] == 'ready_with_warnings' and block['dataQualityUrl'] == '/api/datasets/DS/data-quality'
    assert block['effectiveParserVersion'] == api.PARSER_VERSION and 'parserVersionMismatch' in block
    monkeypatch.setattr(api, 'data_quality_report_for', lambda dataset_id: (_ for _ in ()).throw(RuntimeError('boom')))
    assert api.data_quality_block('DS')['dataQuality'] == {'status': 'unavailable', 'reason': 'RuntimeError'}


def test_building_the_report_runs_no_exact_search(client, monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    http, _, _ = client
    monkeypatch.setattr(gt, 'enumerate_minimal_paths', lambda *a, **k: pytest.fail('no exact search for diagnostics'))
    assert http.get('/api/datasets/DS/data-quality').status_code == 200


def test_the_new_upload_record_is_written_with_the_current_parser_version():
    from rladpath import graph_cache
    assert graph_cache.PARSER_VERSION == 'sharphound-loader-v3'
    source = (Path(api.__file__).parent / 'intake.py').read_text(encoding='utf-8')
    assert "'parserVersion': PARSER_VERSION" in source and 'sharphound-loader-v' not in source

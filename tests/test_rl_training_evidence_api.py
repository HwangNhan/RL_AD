"""RL Training Evidence Dashboard API: real evidence, fail-closed integrity, and read-only behaviour.

The expected numbers are typed here from the audited training-evidence pack, never read back from the code under test.
The evidence pack lives in outputs/; the release package carries it (scripts/build_release_package.py).
"""
from __future__ import annotations

import ast
import gzip
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlencode

import pytest

from rladpath.api import rl_training_evidence_api as evidence_api
from rladpath.paths import CODE_ROOT
from test_upload_workflow import live_client

MANIFEST = CODE_ROOT / evidence_api.MANIFEST_REL   # A checkout without the evidence pack must fail here: a release check never skips its evidence.
BASE = '/api/research/rl-training-evidence'
SECTIONS = ['summary', 'hyperparameters', 'phases', 'variants', 'development', 'learning-curve', 'holdout', 'runs', 'reproducibility', 'sources']
PACK = 'outputs/review3/final_training_evidence_v1'
G = 'outputs/reward_reference_v2_grounded'


def half_up(value, digits):
    from decimal import Decimal, ROUND_HALF_UP
    return str(Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


@pytest.fixture(autouse=True)
def fresh_cache():
    evidence_api._CACHE.update(key=None, value=None)
    yield
    evidence_api._CACHE.update(key=None, value=None)


@pytest.fixture(scope='module')
def client():
    with live_client() as c:
        yield c


class Tree:
    """A private copy of the evidence. `resign` models someone rewriting a file and its manifest consistently."""

    def __init__(self, root, monkeypatch):
        self.root, self.monkeypatch = root, monkeypatch
        manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
        for entry in manifest['files']:
            target = root / entry['path']
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(CODE_ROOT / entry['path'], target)
        self.manifest_path = root / evidence_api.MANIFEST_REL
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(MANIFEST, self.manifest_path)
        monkeypatch.setattr(evidence_api, 'EVIDENCE_ROOT', root)

    def resign(self, rel=None, mutate=None):
        manifest = json.loads(self.manifest_path.read_text(encoding='utf-8'))
        if rel:
            path = self.root / rel
            path.write_bytes(mutate(path.read_bytes()))
            data = path.read_bytes()
            entry = next(e for e in manifest['files'] if e['path'] == rel)
            entry.update(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
        self.write_manifest(json.dumps(manifest).encode())

    def write_manifest(self, data):
        self.manifest_path.write_bytes(data)
        self.monkeypatch.setattr(evidence_api, 'EXPECTED_MANIFEST_SHA256', hashlib.sha256(data).hexdigest())


@pytest.fixture
def tree(tmp_path, monkeypatch):
    return Tree(tmp_path, monkeypatch)


def replace(old, new):
    def mutate(data):
        assert old in data
        return data.replace(old, new, 1)
    return mutate


def failed(client, code, path='/summary'):
    response = client.get(BASE + path)
    assert response.status_code == 409, response.text[:300]
    body = response.json()
    assert body['code'] == code
    assert set(body) == {'code', 'message', 'file', 'expectedSha256', 'actualSha256'}
    assert 'Traceback' not in response.text and str(CODE_ROOT) not in response.text
    return body


def test_summary_reports_the_audited_counts(client):
    response = client.get(f'{BASE}/summary')
    assert response.status_code == 200
    body = response.json()
    assert body['algorithm'].startswith('Goal-aware filtered tabular Q-learning')
    assert body['trainingEpisodes'] == '50,000 per task and seed'
    counts = body['counts']
    assert (counts['hyperparameters'], counts['hyperparametersNotRecorded'], counts['phases'], counts['rejected'], counts['notRun'], counts['auditErrors']) == (53, 1, 17, 13, 6, 0)
    holdout = body['holdout']
    assert (holdout['tasks'], holdout['groups'], holdout['qRuns']) == (41, 10, 615)
    assert holdout['manifests'] == [20261111, 20261112, 20261113] and holdout['seeds'] == [101, 102, 103, 104, 105]
    assert half_up(holdout['expectedReturn'], 2) == '50.56' and half_up(holdout['pGoal'], 3) == '0.643' and half_up(holdout['pDetected'], 3) == '0.204'
    assert 'The final system is research-ready and Windows demonstration-ready, not production-ready.' in body['conclusions']
    assert body['evidence']['verified'] is True and body['evidence']['manifestSha256'] == evidence_api.EXPECTED_MANIFEST_SHA256


def test_summary_does_not_carry_the_run_table(client):
    body = client.get(f'{BASE}/summary').text
    assert len(body) < 40_000 and 'q_sha256' not in body


def test_holdout_keeps_the_locked_decisions(client):
    body = client.get(f'{BASE}/holdout').json()
    rows = {(r['metric'], r['comparator']): r for r in body['traditional']}
    assert rows['Expected return', 'Fewest-hop Dijkstra']['decision'] == 'Q_ADVANTAGE'
    assert rows['Expected return', 'Topology Greedy']['decision'] == 'RULE_NOT_MET'
    assert rows['P(goal)', 'Topology Greedy']['decision'] == 'RULE_NOT_MET'
    assert rows['Expected return', 'Fewest-hop Dijkstra']['groups_wtl'] == [10, 0, 0]
    assert all(r['comparator'] in ('Fewest-hop Dijkstra', 'Topology Greedy') for r in body['traditional'])
    assert not any('Probability' in r['comparator'] for r in body['traditional'])
    assert all(r['decision'] == 'NOT_A_COMPARISON' for r in body['oracle'])
    assert (len(body['manifests']), len(body['groups']), len(body['seeds']), len(body['tasks'])) == (3, 10, 5, 41)


def test_resources_match_the_evidence(client):
    res = client.get(f'{BASE}/holdout').json()['resources']
    assert half_up(res['trainSecondsAggregated'], 2) == '39.99' and half_up(res['trainSecondsUnweightedMean'], 2) == '35.52'
    assert half_up(res['trainHoursSum'], 2) == '6.07' and half_up(res['workerJobHoursSum'], 2) == '10.16'
    assert res['trainingPeakMiB'] == pytest.approx(292.6) and res['workerPeakMiB'] == 1552
    assert half_up(res['servingRamBytes'] / 1048576, 3) == '5.915' and half_up(res['qBytesMean'] / 1048576, 2) == '1.26'
    assert half_up(res['qBytesUnweightedMean'] / 1048576, 2) == '1.78' and half_up(res['qBytesMax'] / 1048576, 2) == '4.75'
    assert res['uniqueQSha256'] == 615 and res['jobs'] == 123 and res['wallTime'] == 'NOT_RECORDED' and res['hardware'] == 'NOT_RECORDED'


def test_development_results_stay_development(client):
    body = client.get(f'{BASE}/development').json()
    assert body['scope'] == 'development_pilot' and body['qRuns'] == 225
    assert [half_up(m['return'], 2) for m in body['methods']] == ['50.64', '56.78', '54.42', '42.28', '64.71']
    assert body['decision']['outcome'] == 'NO_OVERALL_RETURN_WIN' and half_up(body['decision']['returnDifferenceAgainstStaticAbort'], 2) == '-6.14'
    assert next(m for m in body['methods'] if m['key'] == 'dp')['role'] == 'oracle'
    telemetry = body['telemetry']
    assert half_up(telemetry['meanDpMinusQ'], 2) == '13.01' and half_up(telemetry['totalDpMinusQ'], 2) == '78.06'
    assert [half_up(s['share'] * 100, 1) for s in telemetry['lossShares']] == ['51.3', '45.8', '2.6', '0.3', '0.0']
    assert [half_up(s['share'] * 100, 1) for s in telemetry['lossByRemainingSteps']] == ['0.0', '49.3', '38.9', '11.8']


def test_learning_curve_is_not_called_a_loss_or_convergence(client):
    body = client.get(f'{BASE}/learning-curve').json()
    points = sorted((r['episodes'], r['value']) for r in body['rows'] if r['scope'] == 'holdout_aggregate')
    assert [half_up(v, 2) for _, v in points] == ['38.02', '45.25', '47.22', '48.99', '50.56']
    assert [e for e, _ in points] == [1000, 5000, 10000, 25000, 50000]
    assert 'not a loss value' in body['quantity'] and 'Mathematical convergence is not claimed' in body['statement']


def test_variants_separate_rejected_from_not_run(client):
    body = client.get(f'{BASE}/variants').json()
    assert body['counts'] == {'rejected': 13, 'notRun': 6, 'executed': 15}
    final = [v['variant'] for v in body['executed'] if v['final_disposition'].startswith('FINAL')]
    assert not any('Dyna' in name for name in final)
    assert all(v['final_disposition'] == 'REJECTED' for v in body['executed'] if 'Dyna' in v['variant'])
    assert {v['final_disposition'] for v in body['notRun']} == {'NOT_RUN'}


def test_no_response_uses_a_retired_dataset_or_leaks_a_path(client):
    for section in SECTIONS:
        response = client.get(f'{BASE}/{section}')
        assert response.status_code == 200
        assert not re.search(r'\bA3\b', response.text), section
        assert str(CODE_ROOT) not in response.text and not re.search(r'[A-Za-z]:\\\\', response.text), section
        assert 'NaN' not in response.text and 'Infinity' not in response.text, section


def query(**params):
    return f'{BASE}/runs?{urlencode(params)}'


def test_runs_page_filter_sort_and_search(client):
    first = client.get(query(page=1, pageSize=50)).json()
    assert first['total'] == 615 and len(first['rows']) == 50 and first['pages'] == 13
    assert len(client.get(query(page=13, pageSize=50)).json()['rows']) == 15
    assert client.get(query(page=14, pageSize=50)).json()['rows'] == []
    assert client.get(query(manifest=20261112)).json()['total'] == 205
    assert client.get(query(seed=101)).json()['total'] == 123
    assert client.get(query(group=8)).json()['total'] == 15
    assert client.get(query(task='1047')).json()['total'] == 15
    assert client.get(query(task='1047', seed=101, manifest=20261111)).json()['total'] == 1
    top = client.get(query(sortBy='expected_return', sortDirection='desc', pageSize=200)).json()['rows']
    assert all(a['expected_return'] >= b['expected_return'] for a, b in zip(top, top[1:]))
    sha = first['rows'][0]['q_sha256']
    assert [r['q_sha256'] for r in client.get(query(search=sha.upper())).json()['rows']] == [sha]
    assert client.get(query(search='no-such-run')).json()['total'] == 0


@pytest.mark.parametrize('params', [{'pageSize': 201}, {'pageSize': 0}, {'page': 0}, {'sortBy': '../secret'}, {'sortBy': 'q_sha256; drop'}, {'sortDirection': 'up'}, {'task': '../../etc'}, {'manifest': 'x'}, {'search': 'x' * 101}])
def test_runs_refuses_invalid_parameters(client, params):
    assert client.get(query(**params)).status_code == 422


@pytest.mark.parametrize('section,fmt', [(s, f) for s in ('summary', 'hyperparameters', 'phases', 'variants', 'development', 'learning-curve', 'holdout', 'holdout-levels', 'runs', 'reproducibility', 'sources') for f in ('json', 'csv', 'md')])
def test_export_every_section_and_format(client, section, fmt):
    response = client.get(f'{BASE}/export?section={section}&format={fmt}')
    assert response.status_code == 200 and response.text
    assert not re.search(r'\bA3\b', response.text)


def test_export_runs_has_all_rows(client):
    assert len(client.get(f'{BASE}/export?section=runs&format=json').json()['rows']) == 615
    assert client.get(f'{BASE}/export?section=runs&format=csv').text.count('\n') == 616


def test_export_refuses_paths_and_unknown_formats(client):
    assert client.get(f'{BASE}/export?section=../../secret&format=csv').status_code == 422
    assert client.get(f'{BASE}/export?section=runs&format=pickle').status_code == 422
    with_path = client.get(f'{BASE}/export?section=phases&format=md&path=../../secret')
    assert with_path.status_code == 200 and 'secret' not in with_path.text


def test_csv_export_neutralizes_formula_text():
    assert evidence_api._cell('=cmd()') == "'=cmd()" and evidence_api._cell('+22.8 and -46.7') == "'+22.8 and -46.7"
    assert evidence_api._cell('-8.04') == '-8.04' and evidence_api._cell(50.56) == '50.56'


# ---- fail closed -----------------------------------------------------------------------------------------------------------------
def test_copy_of_the_evidence_is_served(client, tree):
    assert client.get(f'{BASE}/summary').status_code == 200


def test_missing_manifest(client, tree):
    tree.manifest_path.unlink()
    assert failed(client, 'RL_TRAINING_EVIDENCE_MANIFEST_MISSING')['file'] == evidence_api.MANIFEST_REL


def test_changed_manifest_fails_against_its_pin(client, tree):
    tree.manifest_path.write_bytes(tree.manifest_path.read_bytes() + b' ')
    body = failed(client, 'RL_TRAINING_EVIDENCE_INTEGRITY_MISMATCH')
    assert body['file'] == evidence_api.MANIFEST_REL and body['expectedSha256'] == evidence_api.EXPECTED_MANIFEST_SHA256 and body['actualSha256'] != body['expectedSha256']


@pytest.mark.parametrize('section', SECTIONS + ['export?section=runs&format=csv'])
def test_changed_file_fails_every_endpoint_even_after_a_good_request(client, tree, section):
    assert client.get(f'{BASE}/summary').status_code == 200      # fills the parse cache
    rel = f'{PACK}/LEARNING_CURVES.csv'
    (tree.root / rel).write_bytes((tree.root / rel).read_bytes() + b'\n')
    body = failed(client, 'RL_TRAINING_EVIDENCE_INTEGRITY_MISMATCH', f'/{section}')
    assert body['file'] == rel and len(body['expectedSha256']) == 64 and len(body['actualSha256']) == 64 and body['expectedSha256'] != body['actualSha256']


def test_missing_file(client, tree):
    rel = f'{PACK}/REPRODUCIBILITY_AUDIT.csv'
    (tree.root / rel).unlink()
    body = failed(client, 'RL_TRAINING_EVIDENCE_FILE_MISSING')
    assert body['file'] == rel and body['actualSha256'] is None


def test_oversized_file(client, tree, monkeypatch):
    monkeypatch.setattr(evidence_api, 'MAX_FILE_BYTES', 1000)
    failed(client, 'RL_TRAINING_EVIDENCE_SIZE_LIMIT_EXCEEDED')


def test_gzip_is_expanded_under_a_limit(client, tree, monkeypatch):
    monkeypatch.setattr(evidence_api, 'MAX_GUNZIP_BYTES', 1000)
    assert failed(client, 'RL_TRAINING_EVIDENCE_GZIP_LIMIT_EXCEEDED')['file'].endswith('final_runs.jsonl.gz')


def test_link_is_refused(client, tree):
    rel = f'{PACK}/REPRODUCIBILITY_AUDIT.csv'
    target = tree.root / rel
    outside = tree.root.parent / 'outside.csv'
    shutil.copyfile(target, outside)
    target.unlink()
    try:
        os.symlink(outside, target)
    except OSError:
        pytest.skip('This account cannot create symbolic links.')
    assert failed(client, 'RL_TRAINING_EVIDENCE_UNSAFE_PATH')['file'] == rel


def test_junction_leaving_the_root_is_refused(client, tree):
    """A directory junction needs no privilege on Windows, so this path always runs there."""
    if os.name != 'nt':
        pytest.skip('Directory junctions exist on Windows only.')
    folder = tree.root / G / 'telemetry_v1'
    outside = tree.root.parent / 'outside_telemetry'
    shutil.move(str(folder), str(outside))
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(folder), str(outside)], check=True, capture_output=True)
    try:
        assert failed(client, 'RL_TRAINING_EVIDENCE_UNSAFE_PATH')['file'].startswith(f'{G}/telemetry_v1/')
    finally:
        os.rmdir(folder)


@pytest.mark.parametrize('path', ['../outside.csv', 'outputs/review3/final_training_evidence_v1/../../../outside.csv', 'C:/outside.csv', '/etc/passwd', 'src/rladpath/paths.py', 'outputs/reward_reference_v2_grounded/A3/x.csv'])
def test_unsafe_manifest_path_is_refused(client, tree, path):
    manifest = json.loads(tree.manifest_path.read_text(encoding='utf-8'))
    manifest['files'][0]['path'] = path
    tree.write_manifest(json.dumps(manifest).encode())
    body = failed(client, 'RL_TRAINING_EVIDENCE_UNSAFE_PATH')
    assert body['file'] is None or ':' not in body['file']


def test_manifest_with_a_repeated_key(client, tree):
    text = tree.manifest_path.read_text(encoding='utf-8')
    tree.write_manifest(text.replace('"createdAt"', '"createdAt": "x", "createdAt"', 1).encode())
    failed(client, 'RL_TRAINING_EVIDENCE_DUPLICATE_KEY')


def test_manifest_listing_a_file_twice(client, tree):
    manifest = json.loads(tree.manifest_path.read_text(encoding='utf-8'))
    manifest['files'].append(manifest['files'][0])
    tree.write_manifest(json.dumps(manifest).encode())
    failed(client, 'RL_TRAINING_EVIDENCE_DUPLICATE_KEY')


def test_manifest_without_a_required_file(client, tree):
    manifest = json.loads(tree.manifest_path.read_text(encoding='utf-8'))
    manifest['files'] = [e for e in manifest['files'] if not e['path'].endswith('FINAL_HOLDOUT_METRICS.csv')]
    tree.write_manifest(json.dumps(manifest).encode())
    failed(client, 'RL_TRAINING_EVIDENCE_SCHEMA_INVALID')


@pytest.mark.parametrize('value', [b'nan', b'inf', b'-Infinity'])
def test_non_finite_numbers_are_refused_even_when_signed(client, tree, value):
    tree.resign(f'{PACK}/DEVELOPMENT_VARIANTS.csv', replace(b'13.0093380525', value))
    assert failed(client, 'RL_TRAINING_EVIDENCE_NON_FINITE_VALUE')['file'].endswith('DEVELOPMENT_VARIANTS.csv')


def test_text_in_a_numeric_column_is_refused(client, tree):
    tree.resign(f'{PACK}/DEVELOPMENT_VARIANTS.csv', replace(b'13.0093380525', b'about thirteen'))
    failed(client, 'RL_TRAINING_EVIDENCE_SCHEMA_INVALID')


def test_changed_csv_header_is_refused(client, tree):
    tree.resign(f'{PACK}/FINAL_HYPERPARAMETERS.csv', replace(b'final_value', b'value'))
    failed(client, 'RL_TRAINING_EVIDENCE_SCHEMA_INVALID')


def test_repeated_csv_key_is_refused(client, tree):
    def repeat(data):
        lines = data.split(b'\r\n') if b'\r\n' in data else data.split(b'\n')
        lines.insert(2, lines[1])
        return (b'\r\n' if b'\r\n' in data else b'\n').join(lines)
    tree.resign(f'{PACK}/FINAL_HYPERPARAMETERS.csv', repeat)
    failed(client, 'RL_TRAINING_EVIDENCE_DUPLICATE_KEY')


def test_unknown_classification_is_refused(client, tree):
    tree.resign(f'{PACK}/FINAL_HYPERPARAMETERS.csv', replace(b'LOCKED_FINAL_CONFIGURATION', b'MADE_UP'))
    failed(client, 'RL_TRAINING_EVIDENCE_SCHEMA_INVALID')


def test_json_nan_is_refused(client, tree):
    def mutate(data):
        return data.replace(b'"overall_return_difference": ', b'"overall_return_difference": NaN, "x": ', 1)
    tree.resign(f'{G}/pilot_v1/aggregate.json', mutate)
    failed(client, 'RL_TRAINING_EVIDENCE_NON_FINITE_VALUE')


def test_signed_run_table_that_disagrees_with_the_final_runs_is_refused(client, tree):
    tree.resign(f'{PACK}/MANIFEST_GROUP_SEED_SUMMARY.csv', replace(b'49.53588432988975,49.53588432988975', b'49.53588432988975,99.0'))
    assert failed(client, 'RL_TRAINING_EVIDENCE_CROSSCHECK_FAILED')['file'].endswith('MANIFEST_GROUP_SEED_SUMMARY.csv')


def test_signed_final_runs_that_lose_a_run_are_refused(client, tree):
    def drop(data):
        lines = gzip.decompress(data).split(b'\n')
        kept = [line for line in lines if b'"kind": "hold"' not in line] + [line for line in lines if b'"kind": "hold"' in line][1:]
        return gzip.compress(b'\n'.join(kept))
    tree.resign(f'{G}/final_evaluation_v1/final_runs.jsonl.gz', drop)
    failed(client, 'RL_TRAINING_EVIDENCE_CROSSCHECK_FAILED')


def test_signed_metric_that_disagrees_with_main_benchmark_is_refused(client, tree):
    tree.resign(f'{PACK}/FINAL_HOLDOUT_METRICS.csv', replace(b'50.5648', b'60.5648'))
    failed(client, 'RL_TRAINING_EVIDENCE_CROSSCHECK_FAILED')


def test_signed_pack_file_that_disagrees_with_its_integrity_report_is_refused(client, tree):
    tree.resign(f'{PACK}/REPRODUCIBILITY_AUDIT.csv', replace(b'PASS', b'FAIL'))
    assert failed(client, 'RL_TRAINING_EVIDENCE_INTEGRITY_MISMATCH')['file'].endswith('REPRODUCIBILITY_AUDIT.csv')


def test_internal_error_has_no_stack_trace(client, monkeypatch):
    def boom(_evidence):
        raise RuntimeError('C:\\secret\\path')
    monkeypatch.setattr(evidence_api, '_summary', boom)
    response = client.get(f'{BASE}/summary')
    assert response.status_code == 500 and response.json()['code'] == 'RL_TRAINING_EVIDENCE_INTERNAL_ERROR'
    assert 'secret' not in response.text and 'Traceback' not in response.text


def test_only_get_routes_exist(client):
    routes = [r for r in evidence_api.router.routes]
    assert routes and all(r.methods == {'GET'} for r in routes)
    assert client.request('POST', f'{BASE}/summary').status_code == 405


def test_module_cannot_train_or_unpickle():
    tree_ = ast.parse(inspect.getsource(evidence_api))
    imported = {a.name for n in ast.walk(tree_) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree_) if isinstance(n, ast.ImportFrom)}
    assert not {'pickle', 'marshal', 'shelve', 'subprocess'} & imported
    assert not any(name and ('training' in name or 'trainer' in name or '.env' in name) for name in imported)
    assert 'eval' not in {n.func.id for n in ast.walk(tree_) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


def test_requests_write_nothing(client):
    root = Path(CODE_ROOT) / 'outputs/review3'
    before = {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in [MANIFEST, *(root / 'final_training_evidence_v1').glob('*.csv')]}
    for section in SECTIONS:
        client.get(f'{BASE}/{section}')
    assert before == {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in before}


def test_manifest_builder_never_overwrites():
    source = (CODE_ROOT / 'scripts/build_training_dashboard_manifest.py').read_text(encoding='utf-8')
    assert "'xb'" in source and 'already exists' in source


def test_manifest_records_the_required_fields_and_no_retired_dataset():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert manifest['createdAt'] and manifest['schemaVersion'] == evidence_api.SCHEMA_VERSION
    for entry in manifest['files']:
        assert set(entry) == {'path', 'sha256', 'bytes', 'kind', 'schemaVersion', 'origin'}
        assert 'A3' not in Path(entry['path']).parts and not Path(entry['path']).name.startswith('~$')

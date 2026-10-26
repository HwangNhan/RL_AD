"""When no analysable task exists, the workflow must still finish with a valid unified result.

inconclusive / unreachable are legitimate scientific outcomes, not failures: the UI must not say
"Phân tích không thành công" for them.
"""
import json
import sys
import zipfile
from pathlib import Path

import jsonschema
import pytest

from rladpath.api.intake import admit
from rladpath.experiment_v2 import auto_analysis
from rladpath.experiment_v2.online import AnalysisError
from snapshot_test_support import payloads

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schemas/v22_unified_result.schema.json').read_text(encoding='utf-8'))
DOMAIN = 'S-1-5-21-5-6-7'
DA, LOW, MID = f'{DOMAIN}-512', f'{DOMAIN}-1104', f'{DOMAIN}-1105'


def make_zip(path, *, connected):
    files = payloads()
    aces = [{'PrincipalSID': MID, 'PrincipalType': 'User', 'RightName': 'GenericAll', 'IsInherited': False}] if connected else []
    users = [{'ObjectIdentifier': LOW, 'Properties': {'name': 'LOW@LAB', 'enabled': True, 'domainsid': DOMAIN}, 'Aces': []},
             {'ObjectIdentifier': MID, 'Properties': {'name': 'MID@LAB', 'enabled': True, 'domainsid': DOMAIN},
              # LOW can always act on MID, so an entry exists; only `connected` decides whether MID reaches Domain Admins
              'Aces': [{'PrincipalSID': LOW, 'PrincipalType': 'User', 'RightName': 'GenericAll', 'IsInherited': False}]}]
    groups = [{'ObjectIdentifier': DA, 'Properties': {'name': 'DOMAIN ADMINS@LAB', 'highvalue': True, 'domainsid': DOMAIN},
               'Members': [], 'Aces': aces}]
    for kind, data in (('users', users), ('groups', groups)):
        files[f'synthetic_{kind}.json'] = json.dumps({'data': data, 'meta': {'type': kind, 'count': len(data), 'version': 6}}).encode()
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_STORED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return Path(path)


def run(tmp_path, *, connected):
    zip_path = make_zip(tmp_path / 'a.zip', connected=connected)
    uploads, registry = tmp_path / 'uploads', tmp_path / 'registry'
    uploads.mkdir(); registry.mkdir()
    dataset_id = admit(zip_path, root=ROOT, uploads=uploads, registry=registry, started=0.0)
    out = tmp_path / 'run'
    request = {'datasetId': dataset_id, 'configPath': str(next(registry.glob('*.yaml'))), 'root': str(ROOT),
               'sourceFilename': 'a.zip', 'sourceZipSha256': 'f' * 64, 'datasetReused': False, 'parentRunId': None}
    return auto_analysis.run_workflow(request, out), out


def test_a_completed_search_with_no_path_is_an_unreachable_result_not_a_failure(tmp_path):
    result, out = run(tmp_path, connected=False)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'unreachable'
    assert result['ground_truth_status'] == 'complete'
    assert result['routes'] == [] and result['methods'] == {}
    assert result['task_selection']['outcome'] == 'unreachable'
    assert (out / 'result.json').is_file() and not (out / 'error.json').exists()


def test_an_exhausted_budget_is_an_inconclusive_result_never_unreachable_or_a_failure(tmp_path, monkeypatch):
    from rladpath.evaluation import choke_point_ground_truth as gt
    monkeypatch.setattr(gt, 'DEFAULT_LIMITS', {**gt.DEFAULT_LIMITS, 'max_states': 0})  # 0 trips on the first expansion even for a one-hop route
    result, out = run(tmp_path, connected=True)
    jsonschema.validate(result, SCHEMA)
    assert result['analysis_level'] == 'inconclusive'
    assert result['ground_truth_status'] == 'inconclusive'
    assert result['analysis_level'] != 'unreachable'
    assert result['choke_points'] == [], 'an incomplete search must not claim "no choke point"'
    assert (out / 'result.json').is_file() and not (out / 'error.json').exists()
    assert result['task_selection']['outcome'] == 'inconclusive'


def test_a_graph_with_no_eligible_target_is_still_an_explicit_refusal(tmp_path, monkeypatch):
    from rladpath.experiment_v2 import auto_task_selection as sel
    monkeypatch.setattr(sel, 'select_task', lambda *a, **k: (None, {
        'outcome': 'no_eligible_target', 'considered_pairs': [], 'uses_q_table_or_outcomes': False,
        'selector_version': sel.SELECTOR_VERSION}))
    with pytest.raises(AnalysisError) as error:
        run(tmp_path, connected=True)
    assert error.value.code == 'no_analysable_task'

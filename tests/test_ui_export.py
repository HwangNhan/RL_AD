from synthetic_inputs import make_inputs
from scripts.export_ui_results import export_results
from scripts.export_ui_results import CONFIGS
from scripts.export_ui_results import configured_exports
from pathlib import Path
import subprocess
import sys
import yaml
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_new_reviewed_dataset_can_opt_into_export_without_code_changes(tmp_path):
    configs=tmp_path/'configs/datasets';configs.mkdir(parents=True)
    (configs/'final.yaml').write_text(yaml.safe_dump({'dataset_id':'NEW_FINAL','ui_export':True,'ui_label':'Reviewed final lab'}))
    (configs/'unregistered.yaml').write_text(yaml.safe_dump({'dataset_id':'INTERNAL_NEGATIVE'}))
    exports=configured_exports(tmp_path)
    assert ('final.yaml','Reviewed final lab') in exports
    assert not any(name=='unregistered.yaml' for name,_ in exports)


@pytest.fixture(scope='module')
def export_workspace(tmp_path_factory):
    """Create real runs in a fresh temporary registry; no existing outputs required."""
    root = tmp_path_factory.mktemp('ui_export')
    configs = root / 'configs/datasets'
    configs.mkdir(parents=True)
    scenarios = {'a1_asrep.yaml': 'asrep', 'a1_kerberoast.yaml': 'kerberoast',
                 'a1_local_admin.yaml': 'local_admin', 'toy.yaml': 'toy',
                 'a1_kap.yaml': 'kap_combined_win02','synthetic_stealth.yaml':'synthetic_stealth'}
    for name, _ in CONFIGS:
        generated=make_inputs(root/'generated'/name.removesuffix('.yaml'),name.removesuffix('.yaml')) if name in ('toy.yaml','synthetic_stealth.yaml') else None
        config = yaml.safe_load((generated[0] if generated else ROOT / 'configs/datasets' / name).read_text(encoding='utf-8'))
        config['ui_export'] = True  # Explicit opt-in for this private temporary test workspace.
        for key in ('dataset_dir', 'manifest', 'baseline_dir'):
            if key in config:
                config[key] = str(ROOT / config[key])
        config['output_dir'] = str(root / 'outputs' / name.removesuffix('.yaml'))
        path = configs / name
        path.write_text(yaml.safe_dump(config), encoding='utf-8')
        command = [sys.executable, str(ROOT / 'run_pipeline.py'), 'build' if name == 'a1_b0.yaml' else 'all',
                   '--dataset-config', str(path)]
        if name in scenarios:
            command += ['--scenario-file', str(generated[1] if generated else ROOT / 'configs/scenarios' / (scenarios[name] + '.yaml'))]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
    return root


def test_b0_is_exported_as_valid_graph_only_and_edge_ids_are_stable(export_workspace):
    result = export_results(export_workspace)
    assert result['schema_version'] == 2 and not result['missing']
    baseline = next(run for run in result['runs'] if run['id'] == 'A1_B0_BASELINE')
    assert baseline['validation']['passed']
    assert baseline['graph_summary']['nodes'] == 316
    assert 'path' not in baseline and 'history' not in baseline
    assert baseline['metadata']['command'] == 'build'
    assert sum(node['high_value'] for node in baseline['graph']['nodes']) == 2
    second = export_results(export_workspace)
    assert [r['graph'] for r in second['runs']] == [r['graph'] for r in result['runs']]
    for run in result['runs']:
        ids = [edge['id'] for edge in run['graph']['edges']]
        assert len(set(ids)) == len(ids)
    assert len([run for run in result['runs'] if run['id'] == 'TOYGRAPH']) == 1
    v3 = next(run for run in result['runs'] if run['id'] == 'A1_V3_LOCAL_ADMIN')
    assert v3['metadata']['quality']['comparison_validity'] == 'limited'
    assert v3['metadata']['warnings']


def test_export_does_not_modify_data(export_workspace):
    from pathlib import Path
    from rladpath.data.manifest import compute_sha256
    root = Path(__file__).resolve().parents[1]
    before = {str(p): compute_sha256(p) for p in (root / 'datasets').rglob('*') if p.is_file()}
    export_results(export_workspace)
    assert before == {str(p): compute_sha256(p) for p in (root / 'datasets').rglob('*') if p.is_file()}


def test_kap_export_selects_only_the_completed_combined_win02_scenario(export_workspace):
    import json
    import shutil
    config = yaml.safe_load((export_workspace/'configs/datasets/a1_kap.yaml').read_text())
    first = next(r for r in export_results(export_workspace)['runs'] if r['id']=='A1_KAP_DEMO_01')
    valid = export_workspace/first['artifact_dir']
    wrong = Path(config['output_dir'])/'newer_unrelated_scenario'
    shutil.copytree(valid,wrong)
    metadata=json.loads((wrong/'run_metadata.json').read_text())
    metadata.update(scenario_id='OTHER_SCENARIO',timestamp='9999-01-01T00:00:00Z')
    (wrong/'run_metadata.json').write_text(json.dumps(metadata))
    selected=next(r for r in export_results(export_workspace)['runs'] if r['id']=='A1_KAP_DEMO_01')
    assert selected['artifact_dir']==first['artifact_dir']
    assert selected['metadata']['scenario_id']=='KAP-COMBINED-WIN02'
    assert selected['eligible_for_a3'] is False
    assert selected['provenance']['role']=='combined_demo_candidate'
    assert [a['type'] for a in selected['path']['actions']]==['KERBEROAST','ADMIN_ACCESS']
    assert selected['metadata']['quality']['comparison_validity']=='limited'

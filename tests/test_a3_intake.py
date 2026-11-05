"""Admission uses test-generated synthetic bytes; no AD collection is fabricated."""
from synthetic_inputs import make_inputs
from pathlib import Path
from types import SimpleNamespace
import json
import yaml
import pytest
from rladpath.data.dataset_config import config_for
from rladpath.readiness import load_snapshot, preflight
from rladpath.api import service as api
from scripts.export_ui_results import configured_exports

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def intake(tmp_path):
    configs = tmp_path/'configs/datasets'; configs.mkdir(parents=True)
    toy_config,_,toy_dir=make_inputs(tmp_path/'generated')
    manifest = yaml.safe_load(toy_config.read_text())
    hashes = json.loads((ROOT/manifest['manifest']).read_text())
    (tmp_path/'snapshot').mkdir()
    (tmp_path/'snapshot/manifest.yaml').write_text(yaml.safe_dump({'dataset_id':'A3_TEST_ONLY','stage':'A3','integrity':{'json_sha256':hashes}}))
    config = {'dataset_id':'A3_TEST_ONLY','stage':'A3','dataset_dir':str(toy_dir),
              'manifest':'snapshot/manifest.yaml','output_dir':'outputs/test','collection_status':'pending_review'}
    path = configs/'a3.yaml'; path.write_text(yaml.safe_dump(config))
    return tmp_path, path, config


@pytest.mark.parametrize('fault', [None,'manifest','missing','stage'])
def test_cli_readiness_api_share_admission(intake, monkeypatch, fault):
    root, path, config = intake
    if fault=='manifest':
        manifest = yaml.safe_load((root/'snapshot/manifest.yaml').read_text()); manifest['dataset_id']='OTHER'
        (root/'snapshot/manifest.yaml').write_text(yaml.safe_dump(manifest))
    if fault=='missing': config.pop('output_dir')
    if fault=='stage': config['stage']='UNSUPPORTED'
    path.write_text(yaml.safe_dump(config))
    monkeypatch.setattr(api,'ROOT',root); monkeypatch.setattr(api,'CONFIG_DATASETS_DIR',path.parent)
    args = SimpleNamespace(dataset_config=str(path),output_dir=None)
    calls = [lambda: config_for(args,root),lambda:load_snapshot(path,root),lambda:api.model('A3_TEST_ONLY')]
    for call in calls:
        if fault is None: assert call() is not None
        else:
            with pytest.raises((ValueError,api.HTTPException)): call()


def test_r1_readiness_does_not_require_risk(tmp_path):
    make_inputs(tmp_path)
    report=preflight(tmp_path/'configs/datasets/toy.yaml',[tmp_path/'configs/scenarios/toy.yaml'],ROOT)
    assert report['gates']['data_valid']
    assert report['gates']['scenario_valid']
    assert report['gates']['r1_ready']
    assert not report['gates']['risk_experiment_ready']


@pytest.mark.parametrize('expected,states,outcome', [(True,1,'inconclusive'),(False,2000,'expectation_mismatch'),(True,2000,'expectation_met')])
def test_readiness_reports_planner_expectation(tmp_path,expected,states,outcome):
    make_inputs(tmp_path)
    scenario=yaml.safe_load((tmp_path/'configs/scenarios/toy.yaml').read_text())
    scenario['expected_reachable']=expected
    path=tmp_path/'scenario.yaml';path.write_text(yaml.safe_dump(scenario))
    report=preflight(tmp_path/'configs/datasets/toy.yaml',[path],ROOT,max_states=states)
    assert report['scenarios'][0]['status']==outcome
    assert report['gates']['r1_ready']==(outcome=='expectation_met')


def test_known_and_new_exports_respect_explicit_opt_out(tmp_path):
    folder=tmp_path/'configs/datasets';folder.mkdir(parents=True)
    for name in ('a1_kap.yaml','new.yaml'):
        (folder/name).write_text(yaml.safe_dump({'dataset_id':name,'ui_export':False}))
    assert configured_exports(tmp_path)==[]


@pytest.mark.parametrize('expected,status',[(False,'expectation_met'),(True,'expectation_mismatch')])
def test_no_path_is_scoped_to_horizon(tmp_path,expected,status):
    make_inputs(tmp_path)
    scenario=yaml.safe_load((tmp_path/'configs/scenarios/toy.yaml').read_text())
    scenario['expected_reachable']=expected
    path=tmp_path/'scenario.yaml';path.write_text(yaml.safe_dump(scenario))
    report=preflight(tmp_path/'configs/datasets/toy.yaml',[path],ROOT,max_steps=1)
    row=report['scenarios'][0]
    assert row['dijkstra']['reachable'] is False and row['horizon']==1
    assert row['status']==status


def test_a3_cli_build_records_version_with_existing_synthetic_bytes(intake):
    import subprocess,sys
    root,path,_=intake
    config=yaml.safe_load(path.read_text())
    config['manifest']=str(root/'snapshot/manifest.yaml')
    config['output_dir']=str(root/'outputs/test')
    path.write_text(yaml.safe_dump(config))
    run=subprocess.run([sys.executable,str(ROOT/'run_pipeline.py'),'build','--dataset-config',str(path)],
                       capture_output=True,text=True,cwd=ROOT)
    assert run.returncode==0,run.stderr
    metadata=list((root/'outputs/test').rglob('run_metadata.json'))
    assert len(metadata)==1
    document=json.loads(metadata[0].read_text())
    assert document['stage']=='A3' and document['action_catalog_version'] == 'a3-capabilities-v2'


def test_public_package_still_excludes_lab_payload(tmp_path):
    from scripts.package_a1 import public_export
    from synthetic_inputs import make_export
    registry=make_export(tmp_path/'run')
    document=public_export(registry)
    assert [r['id'] for r in document['runs']]==['TOYGRAPH']
    assert 'S-1-' not in json.dumps(document)


def test_pending_a3_template_is_not_a_collected_dataset():
    with pytest.raises(ValueError):
        load_snapshot(ROOT/'configs/templates/lab_final.dataset.pending.yaml',ROOT)


def test_a3_cannot_silently_use_legacy_action_version(intake):
    root,path,config=intake
    config['action_model_version']='a1-capabilities-v2'
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError,match='Action model version'):
        load_snapshot(path,root)

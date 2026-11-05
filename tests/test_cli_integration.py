"""Real subprocess acceptance tests; all artifacts go to pytest temporary paths."""
from synthetic_inputs import make_inputs
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
import yaml
from rladpath.data.manifest import generate_manifest

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_ARTIFACTS = {
    'run_metadata.json', 'validation_report.json', 'graph_summary.json', 'action_catalog.json',
    'scenario_validation.json', 'shortest_path_result.json', 'training_history.json',
    'training_history.csv', 'learned_path.json', 'semantic_diff.json',
}


def cli(tmp_path, command, config='a1_b0', scenario=None, extra=()):
    generated=make_inputs(tmp_path/'_inputs',config) if config in ('toy','mock_negative','synthetic_stealth') else None
    argv = [sys.executable, str(ROOT / 'run_pipeline.py'), command,
            '--dataset-config', str(generated[0] if generated else ROOT / 'configs/datasets' / (config + '.yaml')),
            '--output-dir', str(tmp_path), '--seed', '42']
    if scenario:
        argv += ['--scenario-file', str(generated[1] if generated else ROOT / 'configs/scenarios' / (scenario + '.yaml'))]
    argv += list(extra)
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                            encoding='utf-8', env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1',
                                                   'PYTHONIOENCODING': 'utf-8'}, timeout=60)
    return result


def artifacts(tmp_path):
    return sorted(p.parent for p in tmp_path.rglob('run_metadata.json'))


def read(path, name):
    document = json.loads((path / name).read_text(encoding='utf-8'))
    return document['items'] if isinstance(document, dict) and 'items' in document else document


def checksums():
    paths = list((ROOT / 'datasets/A1/source/lab_original').rglob('*.json'))
    for snapshot in ('B0_BASELINE','V1_ASREP','V2_KERBEROAST','V3_LOCAL_ADMIN'):
        paths += list((ROOT / 'datasets/A1' / snapshot / 'json').glob('*.json'))
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def test_validate_cli(tmp_path):
    result = cli(tmp_path, 'validate')
    assert result.returncode == 0, result.stderr
    assert 'Validation passed.' in result.stdout
    assert read(artifacts(tmp_path)[0], 'validation_report.json')['passed']


def test_validate_invalid_schema_cli(tmp_path):
    dataset = tmp_path / 'bad' / 'json'
    shutil.copytree(make_inputs(tmp_path/'_generated')[2], dataset)
    (dataset / '1_users.json').write_text('{"data":[{"ObjectIdentifier":"U","Properties":[]}]}', encoding='utf-8')
    (dataset / 'manifest.json').unlink()
    generate_manifest(dataset)
    config = tmp_path / 'bad.yaml'
    config.write_text(yaml.safe_dump({'dataset_id':'BAD','stage':'ToyGraph','dataset_dir':str(dataset),
                                     'manifest':str(dataset / 'manifest.json'),
                                     'output_dir':str(tmp_path / 'results')}), encoding='utf-8')
    result = cli(tmp_path / 'results', 'validate', extra=['--dataset-config', str(config)])
    assert result.returncode == 1 and 'Properties' in result.stderr
    assert 'Validation passed.' not in result.stdout
    assert not artifacts(tmp_path / 'results')


@pytest.mark.parametrize('config,scenario,length,counts,action', [
    ('a1_asrep','asrep',1,(316,908,633),'ASREP_ROAST'),
    ('a1_kerberoast','kerberoast',1,(316,909,633),'KERBEROAST'),
    ('a1_local_admin','local_admin',1,(320,932,640),'ADMIN_ACCESS'),
    ('toy','toy',2,(7,5,3),'DIRECTORY_REPLICATION_ACCESS'),
])
def test_all_cli_artifacts_and_integrity(tmp_path, config, scenario, length, counts, action):
    before = checksums()
    result = cli(tmp_path, 'all', config, scenario)
    assert result.returncode == 0, result.stderr
    out = artifacts(tmp_path)[0]
    assert REQUIRED_ARTIFACTS <= {p.name for p in out.iterdir()}
    learned = read(out, 'learned_path.json')
    assert learned['success'] and learned['path_length'] == length
    assert learned['shortest_path_length'] == length and learned['optimal_against_shortest_path'] is True
    assert learned['expected_action_seen']
    assert action in [a['type'] for a in learned['actions']]
    assert all(a['source_sid'] and a['target_sid'] and a['source_name'] and a['target_name']
               for a in learned['actions'])
    summary = read(out, 'graph_summary.json')
    assert tuple(summary[k] for k in ('nodes','edges','actions')) == counts
    metadata = read(out, 'run_metadata.json')
    assert metadata['status'] == 'completed' and metadata['seed'] == 42
    assert metadata['reward_profile'] == 'R1' and metadata['episodes'] == 500
    assert len(read(out, 'training_history.json')) == 500
    assert checksums() == before
    if config == 'a1_local_admin':
        assert 'biased_collection' in result.stdout
        assert metadata['quality']['quality_status'] == 'biased_collection'
        assert any('biased_collection' in x for x in metadata['warnings'])
        diff = read(out, 'semantic_diff.json')
        assert diff['comparison_validity'] == 'limited'
        assert len(diff['edges_added']) == 24
        assert diff['unexpected_changes']
        assert diff['machine_comparison']['excluded_observed_deltas']


def test_dataset_scenario_mismatch_blocks_training(tmp_path):
    result = cli(tmp_path, 'all', 'a1_kerberoast', 'asrep')
    assert result.returncode == 1 and 'mismatch' in result.stderr
    assert 'Training Q-learning' not in result.stdout and not artifacts(tmp_path)


@pytest.mark.parametrize('expected,exit_code', [(True,1),(False,0)])
def test_unreachable_scenario_expectation(tmp_path, expected, exit_code):
    scenario = yaml.safe_load(make_inputs(tmp_path/'_scenario')[1].read_text(encoding='utf-8'))
    scenario.update(name='UNREACHABLE',target_node='USER2',expected_reachable=expected)
    path = tmp_path / 'scenario.yaml'
    path.write_text(yaml.safe_dump(scenario),encoding='utf-8')
    result = cli(tmp_path / 'out', 'check-scenarios', 'toy', extra=['--scenario-file',str(path)])
    assert result.returncode == exit_code
    assert read(artifacts(tmp_path / 'out')[0], 'scenario_validation.json')['passed'] == (not expected)
    assert 'Training Q-learning' not in result.stdout


@pytest.mark.parametrize('extra', [['--reward-profile','R2'], ['--reward-profile','R3'],
                                    ['--dataset-dir','datasets/A1/B0_BASELINE/json']])
def test_unsupported_reward_and_conflicting_inputs(tmp_path, extra):
    result = cli(tmp_path,'all','a1_asrep','asrep',extra)
    assert result.returncode == 2
    assert 'Training' not in result.stdout and not artifacts(tmp_path)


@pytest.mark.parametrize('command', ['choke-points','remediate','bogus'])
def test_unsupported_command(tmp_path, command):
    result = cli(tmp_path,command,'a1_asrep','asrep')
    assert result.returncode == 2
    assert 'Training' not in result.stdout and not artifacts(tmp_path)


@pytest.mark.parametrize('command', ['build','check-scenarios','baseline'])
def test_intermediate_commands_do_not_train(tmp_path, command):
    result = cli(tmp_path,command,'toy','toy')
    assert result.returncode == 0, result.stderr
    assert 'Training' not in result.stdout
    assert not (artifacts(tmp_path)[0] / 'q_table.json').exists()


def test_train_then_collect_saved_model(tmp_path):
    trained = cli(tmp_path,'train','toy','toy')
    assert trained.returncode == 0, trained.stderr
    first = artifacts(tmp_path)[0]
    assert (first / 'q_table.json').is_file()
    assert not (first / 'learned_path.json').exists()
    collected = cli(tmp_path,'collect-paths','toy','toy',extra=['--model-file',str(first / 'q_table.json')])
    assert collected.returncode == 0, collected.stderr
    assert 'Training Q-learning' not in collected.stdout
    outs = artifacts(tmp_path)
    assert len(outs) == 2
    second = next(p for p in outs if p != first)
    assert read(second,'learned_path.json')['success']
    assert not (second / 'training_history.json').exists()


def test_collect_requires_model(tmp_path):
    result = cli(tmp_path,'collect-paths','toy','toy')
    assert result.returncode == 1 and 'requires --model-file' in result.stderr
    assert not artifacts(tmp_path)


def test_repeated_runs_and_seeds_never_overwrite(tmp_path):
    for seed in (42,42,7):
        result = cli(tmp_path,'all','toy','toy',extra=['--seed',str(seed)])
        assert result.returncode == 0, result.stderr
    outs = artifacts(tmp_path)
    assert len(outs) == 3
    assert sorted(read(p,'run_metadata.json')['seed'] for p in outs) == [7,42,42]
    repeated = [p for p in outs if read(p,'run_metadata.json')['seed'] == 42]
    assert read(repeated[0],'training_history.json') == read(repeated[1],'training_history.json')
    assert read(repeated[0],'learned_path.json') == read(repeated[1],'learned_path.json')


def test_output_cannot_write_to_dataset(tmp_path):
    result = cli(tmp_path,'all','toy','toy',extra=['--output-dir',str(make_inputs(tmp_path/'_inputs')[2])])
    assert result.returncode == 1 and 'protected input' in result.stderr
    assert 'Training' not in result.stdout


def test_explicit_negative_mock_fixture(tmp_path):
    result = cli(tmp_path,'check-scenarios','mock_negative','A2')
    assert result.returncode == 0, result.stderr
    assert read(artifacts(tmp_path)[0],'scenario_validation.json')['expected_reachable'] is False


def test_positive_unreachable_all_stops_before_training(tmp_path):
    scenario = yaml.safe_load(make_inputs(tmp_path/'_scenario')[1].read_text(encoding='utf-8'))
    scenario.update(name='UNREACHABLE_ALL',target_node='USER2',expected_reachable=True)
    path = tmp_path / 'scenario.yaml'
    path.write_text(yaml.safe_dump(scenario),encoding='utf-8')
    result = cli(tmp_path / 'out','all','toy',extra=['--scenario-file',str(path)])
    assert result.returncode == 1 and 'reachability mismatch' in result.stderr
    assert 'Training Q-learning' not in result.stdout
    assert not list((tmp_path / 'out').rglob('q_table.json'))
    assert read(artifacts(tmp_path / 'out')[0],'run_metadata.json')['status']=='failed'


def test_missing_manifest_cli_cannot_create_it(tmp_path):
    directory = tmp_path / 'input' / 'json'
    shutil.copytree(make_inputs(tmp_path/'_generated')[2],directory)
    (directory / 'manifest.json').unlink()
    config = tmp_path / 'missing_manifest.yaml'
    config.write_text(yaml.safe_dump({'dataset_id':'MISSING','stage':'ToyGraph',
                      'dataset_dir':str(directory),'manifest':str(directory / 'manifest.json'),
                      'output_dir':str(tmp_path / 'results')}),encoding='utf-8')
    before = {p.name:p.read_bytes() for p in directory.iterdir()}
    result = cli(tmp_path / 'results','validate',extra=['--dataset-config',str(config)])
    assert result.returncode == 1
    assert {p.name:p.read_bytes() for p in directory.iterdir()} == before
    assert not artifacts(tmp_path / 'results')

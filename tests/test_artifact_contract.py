import json
import csv
import pytest
from test_cli_integration import cli, artifacts, read
from rladpath.data.validator import validate_dataset_schema


def test_missing_model_marks_created_run_failed(tmp_path):
    result = cli(tmp_path, 'collect-paths', 'toy', 'toy', ['--model-file', str(tmp_path / 'missing.json')])
    assert result.returncode == 1
    metadata = read(artifacts(tmp_path)[0], 'run_metadata.json')
    assert metadata['status'] == 'failed'
    assert metadata['error']['type'] == 'FileNotFoundError'


@pytest.mark.parametrize('field', ['dataset_id', 'scenario_id', 'seed', 'reward_profile', 'goal_mode',
                                  'action_catalog_version', 'dataset_checksums', 'reward_configuration_version'])
def test_saved_model_compatibility(tmp_path, field):
    assert cli(tmp_path / 'train', 'train', 'toy', 'toy').returncode == 0
    model = read(artifacts(tmp_path / 'train')[0], 'q_table.json')
    assert model['metadata_kind'] == 'immutable_training_metadata'
    assert 'status' not in model['training_metadata']
    model['training_metadata'][field] = 'corrupt'
    path = tmp_path / 'model.json'
    path.write_text(json.dumps(model), encoding='utf-8')
    result = cli(tmp_path / 'collect', 'collect-paths', 'toy', 'toy', ['--model-file', str(path)])
    assert result.returncode == 1 and field in result.stderr
    assert read(artifacts(tmp_path / 'collect')[0], 'run_metadata.json')['status'] == 'failed'


def test_corrupted_q_entry_and_versioned_artifacts(tmp_path):
    assert cli(tmp_path / 'train', 'all', 'toy', 'toy').returncode == 0
    directory = artifacts(tmp_path / 'train')[0]
    for path in directory.glob('*.json'):
        assert json.loads(path.read_text(encoding='utf-8'))['schema_version'] == 2
    with (directory / 'training_history.csv').open(encoding='utf-8', newline='') as stream:
        assert all(row['schema_version'] == '2' for row in csv.DictReader(stream))
    model = read(directory, 'q_table.json')
    model['entries'][0]['state'] = ['DOES_NOT_EXIST']
    path = tmp_path / 'model.json'
    path.write_text(json.dumps(model), encoding='utf-8')
    result = cli(tmp_path / 'collect', 'collect-paths', 'toy', 'toy', ['--model-file', str(path)])
    assert result.returncode == 1
    assert read(artifacts(tmp_path / 'collect')[0], 'run_metadata.json')['status'] == 'failed'
    assert (tmp_path / 'train/latest_semantic_diff.json').is_file()
    assert not (tmp_path / 'train/semantic_diff.json').exists()


@pytest.mark.parametrize('field', ['Aces', 'Members', 'LocalGroups', 'HasSIDHistory'])
def test_null_relationship_collections_rejected_before_graph(field):
    with pytest.raises(ValueError, match=field):
        validate_dataset_schema({'users': [{'ObjectIdentifier': 'U', 'Properties': {}, field: None}]})

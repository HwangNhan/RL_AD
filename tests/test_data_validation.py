import json
from pathlib import Path
import pytest
import yaml
from rladpath.data.dataset_loader import load_dataset, REQUIRED_TYPES
from rladpath.data.manifest import generate_manifest, verify_manifest, compute_sha256
from rladpath.data.validator import validate_dataset_schema


@pytest.fixture
def dataset(tmp_path):
    directory = tmp_path / 'snapshot' / 'json'
    directory.mkdir(parents=True)
    for typ in REQUIRED_TYPES:
        (directory / f'test_{typ}.json').write_text(json.dumps({'data': []}), encoding='utf-8')
    return directory


def inventory(directory):
    return {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob('*') if p.is_file()}


def test_missing_manifest_is_read_only(dataset):
    before = inventory(dataset)
    with pytest.raises(ValueError, match='Manifest file not found'):
        load_dataset(dataset)
    assert inventory(dataset) == before


def test_loading_is_read_only(dataset):
    generate_manifest(dataset)
    before = inventory(dataset)
    assert sum(map(len, load_dataset(dataset).values())) == 0
    assert inventory(dataset) == before
    with pytest.raises(FileExistsError):
        generate_manifest(dataset)


@pytest.mark.parametrize('document', [{}, {'data': {}}, {'data': None}, [],
                                      {'data': [1]}, {'data': [{'Properties': {}}]},
                                      {'data': [{'ObjectIdentifier': 'U'}]},
                                      {'data': [{'ObjectIdentifier': 'U', 'Properties': []}]}])
def test_schema_error_names_snapshot_and_file(dataset, document):
    path = dataset / 'test_users.json'
    path.write_text(json.dumps(document), encoding='utf-8')
    generate_manifest(dataset)
    before = inventory(dataset)
    with pytest.raises(ValueError, match='test_users.json'):
        load_dataset(dataset)
    assert inventory(dataset) == before


@pytest.mark.parametrize('objects', [None, {}, [None], [{'ObjectIdentifier': '', 'Properties': {}}],
                                     [{'ObjectIdentifier': 42, 'Properties': {}}],
                                     [{'ObjectIdentifier': 'U', 'Properties': {}},
                                      {'ObjectIdentifier': 'U', 'Properties': {}}]])
def test_validator_contract(objects):
    with pytest.raises(ValueError):
        validate_dataset_schema({'users': objects})


def test_builtin_duplicates_only():
    props = {'name': 'ADMINISTRATORS@LAB', 'domain': 'LAB', 'domainsid': 'D'}
    full = {'ObjectIdentifier': 'LAB-S-1-5-32-544', 'Properties': {**props, 'admincount': True}}
    stub = {'ObjectIdentifier': full['ObjectIdentifier'], 'Properties': {**props, 'reconcile': False},
            'Members': [], 'Aces': []}
    assert validate_dataset_schema({'groups': [full, stub]}) is True
    assert validate_dataset_schema({'groups': [stub, full]}) is True
    stub['Properties']['name'] = 'OTHER'
    with pytest.raises(ValueError, match='abnormal duplicate'):
        validate_dataset_schema({'groups': [full, stub]})


@pytest.mark.parametrize('change,pattern', [('missing', 'Missing files'), ('extra', 'Unlisted JSON'),
                                           ('hash', 'Hash mismatch')])
def test_manifest_completeness(dataset, change, pattern):
    generate_manifest(dataset)
    if change == 'missing':
        (dataset / 'test_users.json').unlink()
    elif change == 'extra':
        (dataset / 'extra_users.json').write_text('{"data":[]}', encoding='utf-8')
    else:
        (dataset / 'test_users.json').write_text('{"data":[{}]}', encoding='utf-8')
    valid, message = verify_manifest(dataset)
    assert not valid and pattern in message


def test_yaml_manifest_and_ignore_manifest_json(dataset):
    hashes = {p.name: compute_sha256(p) for p in dataset.glob('*.json')}
    yaml_path = dataset.parent / 'manifest.yaml'
    yaml_path.write_text(yaml.safe_dump({'integrity': {'json_sha256': hashes}}), encoding='utf-8')
    (dataset / 'manifest.json').write_text('not a dataset document', encoding='utf-8')
    assert verify_manifest(dataset)[0]
    assert load_dataset(dataset) is not None


def test_duplicate_file_and_missing_type(dataset):
    (dataset / 'other_users.json').write_text('{"data":[]}', encoding='utf-8')
    generate_manifest(dataset)
    with pytest.raises(ValueError, match='expected one file for users'):
        load_dataset(dataset)


def test_optional_sites_are_validated(dataset):
    (dataset / 'test_sites.json').write_text('{"data":[{}]}', encoding='utf-8')
    generate_manifest(dataset)
    with pytest.raises(ValueError, match='test_sites.json'):
        load_dataset(dataset)


def test_manifest_path_traversal(dataset):
    (dataset / 'manifest.json').write_text(json.dumps({'../escape.json': 'fake'}), encoding='utf-8')
    valid, message = verify_manifest(dataset)
    assert not valid and 'Invalid manifest filename' in message

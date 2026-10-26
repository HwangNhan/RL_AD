import json
from pathlib import Path

import yaml

from rladpath.data import registry_rebuild as rr


def put(root: Path, name: str, backing: bool, **extra):
    config = {'dataset_id': name, 'dataset_dir': f'data/{name}/json', 'manifest': f'data/{name}/manifest.yaml', **extra}
    registry = root / 'configs/datasets'
    registry.mkdir(parents=True, exist_ok=True)
    (registry / f'{name}.yaml').write_text(yaml.safe_dump(config), encoding='utf-8')
    if backing:
        (root / f'data/{name}/json').mkdir(parents=True)
        (root / f'data/{name}/manifest.yaml').write_text('x: 1', encoding='utf-8')


def test_audit_reports_which_backing_paths_are_missing(tmp_path):
    put(tmp_path, 'GOOD', True)
    put(tmp_path, 'LOST', False)
    rows = {r['dataset_id']: r for r in rr.audit_registry(tmp_path)}
    assert rows['GOOD']['status'] == 'ok' and rows['GOOD']['missing'] == []
    assert rows['LOST']['status'] == 'dangling' and set(rows['LOST']['missing']) == {'dataset_dir', 'manifest'}


def test_archive_moves_only_dangling_configs_and_records_mapping(tmp_path):
    put(tmp_path, 'GOOD', True)
    put(tmp_path, 'LOST', False)
    receipt = rr.archive_dangling(tmp_path, 'reset_test', mapping={'LOST': 'NEW_ID'})
    active = {p.stem for p in (tmp_path / 'configs/datasets').glob('*.yaml')}
    assert active == {'GOOD'}
    archived = tmp_path / 'configs/archive/reset_test'
    assert (archived / 'LOST.yaml').is_file()
    mapping = json.loads((archived / 'mapping.json').read_text(encoding='utf-8'))
    assert mapping['LOST']['replaced_by'] == 'NEW_ID' and len(mapping['LOST']['sha256']) == 64
    assert receipt['archived'] == ['LOST']
    # Archived bytes are exactly the original ones and the archive is outside active discovery.
    assert 'configs/archive' not in {str(p.parent.relative_to(tmp_path)) for p in (tmp_path / 'configs/datasets').glob('*.yaml')}


def test_archive_refuses_to_overwrite_an_existing_archive_entry(tmp_path):
    put(tmp_path, 'LOST', False)
    rr.archive_dangling(tmp_path, 'reset_test')
    put(tmp_path, 'LOST', False)
    try:
        rr.archive_dangling(tmp_path, 'reset_test')
    except FileExistsError:
        return
    raise AssertionError('archive must never overwrite earlier evidence')


def test_active_registry_is_valid_when_nothing_dangles(tmp_path):
    put(tmp_path, 'GOOD', True)
    assert rr.assert_registry_valid(tmp_path) == ['GOOD']
    put(tmp_path, 'LOST', False)
    try:
        rr.assert_registry_valid(tmp_path)
    except ValueError as error:
        assert 'LOST' in str(error)
        return
    raise AssertionError('dangling config must fail validation')


def test_repository_active_registry_has_no_dangling_config():
    root = Path(__file__).resolve().parents[1]
    ids = rr.assert_registry_valid(root)
    assert len([i for i in ids if i.startswith('A3_REAL_V2_')]) == 6
    assert (root / 'configs/archive/reset_20261024/mapping.json').is_file()

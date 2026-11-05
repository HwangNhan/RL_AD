"""GD6: an amendment is only honoured while its source, legacy copy, patch baseline and manifest are all intact.

The verifier runs on a COPY of the real amendment tree, so tampering never touches the repository.
"""
import shutil
from pathlib import Path

import pytest
import yaml

from rladpath import amendments

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = 'A1_parser_version_v1'
REL = 'src/rladpath/api/intake.py'


@pytest.fixture
def tree(tmp_path):
    shutil.copytree(ROOT / 'configs/amendments' / AMENDMENT, tmp_path / 'configs/amendments' / AMENDMENT)
    target = tmp_path / REL
    target.parent.mkdir(parents=True)
    shutil.copy(ROOT / REL, target)
    manifest = yaml.safe_load((tmp_path / 'configs/amendments' / AMENDMENT / 'amendment.yaml').read_text(encoding='utf-8'))
    entry = next(e for e in manifest['files'] if e['path'] == REL)
    return tmp_path, entry


def verdict(tmp_path, entry):
    return amendments.check(REL, entry['old_sha256'], tmp_path)


def test_the_real_amendment_verifies_on_an_untouched_copy(tree):
    root, entry = tree
    assert verdict(root, entry) == (f'amendment_verified:{AMENDMENT}', None)


def test_the_real_repository_file_matches_the_amendment():
    manifest = yaml.safe_load((ROOT / 'configs/amendments' / AMENDMENT / 'amendment.yaml').read_text(encoding='utf-8'))
    entry = next(e for e in manifest['files'] if e['path'] == REL)
    assert amendments.check(REL, entry['old_sha256'], ROOT)[0] == f'amendment_verified:{AMENDMENT}'


def test_a_tampered_source_fails_closed(tree):
    root, entry = tree
    with open(root / REL, 'ab') as handle:
        handle.write(b'\n# changed outside the amendment\n')
    status, reason = verdict(root, entry)
    assert status is None and 'no matching amendment' in reason


def test_a_tampered_legacy_copy_fails_closed(tree):
    root, entry = tree
    legacy = root / 'configs/amendments' / AMENDMENT / entry['legacy_copy']
    legacy.write_bytes(legacy.read_bytes() + b'\n# x\n')
    status, reason = verdict(root, entry)
    assert status is None and 'legacy copy' in reason


def test_a_missing_legacy_copy_fails_closed(tree):
    root, entry = tree
    (root / 'configs/amendments' / AMENDMENT / entry['legacy_copy']).unlink()
    assert verdict(root, entry)[0] is None


def test_a_tampered_patch_baseline_fails_closed(tree):
    root, entry = tree
    baseline = root / 'configs/amendments' / AMENDMENT / entry['patch_baseline']
    baseline.write_bytes(baseline.read_bytes() + b'\n# x\n')
    status, reason = verdict(root, entry)
    assert status is None and 'patch baseline' in reason


def test_a_missing_patch_baseline_fails_closed(tree):
    root, entry = tree
    (root / 'configs/amendments' / AMENDMENT / entry['patch_baseline']).unlink()
    status, reason = verdict(root, entry)
    assert status is None and 'patch baseline' in reason


@pytest.mark.parametrize('field,value', [('statement', 'a different statement'), ('new_sha256', '0' * 64), ('old_sha256', '1' * 64),
                                          ('scientific_change', True)])
def test_a_tampered_manifest_fails_closed(tree, field, value):
    root, entry = tree
    path = root / 'configs/amendments' / AMENDMENT / 'amendment.yaml'
    manifest = yaml.safe_load(path.read_text(encoding='utf-8'))
    if field in ('new_sha256', 'old_sha256'):
        manifest['files'][0][field] = value
    else:
        manifest[field] = value
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding='utf-8')
    recorded = entry['old_sha256']
    status, reason = amendments.check(REL, recorded, root)
    assert status is None


def test_an_edited_manifest_hash_field_alone_is_detected(tree):
    root, entry = tree
    path = root / 'configs/amendments' / AMENDMENT / 'amendment.yaml'
    manifest = yaml.safe_load(path.read_text(encoding='utf-8'))
    manifest['manifest_sha256'] = '2' * 64
    path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding='utf-8')
    status, reason = verdict(root, entry)
    assert status is None and 'manifest hash' in reason


def test_an_amendment_does_not_excuse_a_file_it_does_not_list(tree):
    root, entry = tree
    other = root / 'src/rladpath/data/snapshot_importer.py'
    other.parent.mkdir(parents=True, exist_ok=True)
    other.write_text('# edited\n', encoding='utf-8')
    status, reason = amendments.check('src/rladpath/data/snapshot_importer.py', 'f' * 64, root)
    assert status is None


def test_every_real_amendment_is_intact_including_patch_baselines():
    for row in amendments.load_amendments(ROOT):
        assert row['intact'], row['id']
        for entry in row['manifest']['files']:
            assert entry['_legacy_ok'] and entry.get('_patch_ok', True), (row['id'], entry['path'])

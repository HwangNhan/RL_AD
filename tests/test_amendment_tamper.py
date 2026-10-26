"""Tamper tests for amendment A1_reliability_v1 (canonical-content manifest hash, excluding manifest_sha256).

Each test works on a private copy; the repository is never touched.
"""
import shutil
from pathlib import Path

import pytest
import yaml

from rladpath import amendments

ROOT = Path(__file__).resolve().parents[1]
AMENDMENT = ROOT / 'configs/amendments/A1_reliability_v1'
GT = 'src/rladpath/evaluation/choke_point_ground_truth.py'


@pytest.fixture
def tree(tmp_path):
    shutil.copytree(AMENDMENT, tmp_path / 'configs/amendments/A1_reliability_v1')
    (tmp_path / GT).parent.mkdir(parents=True)
    shutil.copy2(ROOT / GT, tmp_path / GT)
    return tmp_path


def manifest_path(tree):
    return tree / 'configs/amendments/A1_reliability_v1/amendment.yaml'


def read(tree):
    return yaml.safe_load(manifest_path(tree).read_text(encoding='utf-8'))


def write(tree, manifest):
    manifest_path(tree).write_text(yaml.safe_dump(manifest, sort_keys=False), encoding='utf-8')


def gt_row(manifest):
    return next(r for r in manifest['files'] if r['path'] == GT)


def locked(tree):
    return gt_row(read(tree))['old_sha256']


def test_the_untouched_copy_verifies(tree):
    assert amendments.check(GT, locked(tree), tree)[0] == 'amendment_verified:A1_reliability_v1'


def test_the_hash_is_canonical_content_excluding_its_own_field(tree):
    manifest = read(tree)
    stored = manifest['manifest_sha256']
    assert amendments.manifest_hash(manifest) == stored
    assert amendments.manifest_hash({**manifest, 'manifest_sha256': 'anything'}) == stored  # own field excluded


@pytest.mark.parametrize('mutate', [
    lambda m: m.update(statement=m['statement'] + ' x'),                 # manifest content
    lambda m: gt_row(m).update(old_sha256='0' * 64),                    # old hash
    lambda m: gt_row(m).update(new_sha256='0' * 64),                    # new hash
    lambda m: m.update(id='A1_reliability_v2'),                         # amendment id
], ids=['manifest', 'old_hash', 'new_hash', 'amendment_id'])
def test_editing_the_manifest_fails_closed(tree, mutate):
    original_old = locked(tree)
    manifest = read(tree)
    mutate(manifest)
    write(tree, manifest)  # manifest_sha256 left as it was
    assert amendments.check(GT, original_old, tree)[0] is None


def test_editing_the_legacy_source_fails_closed(tree):
    legacy = tree / 'configs/amendments/A1_reliability_v1' / gt_row(read(tree))['legacy_copy']
    legacy.write_text(legacy.read_text(encoding='utf-8') + '#', encoding='utf-8')
    status, reason = amendments.check(GT, locked(tree), tree)
    assert status is None and 'legacy copy' in reason


def test_editing_the_new_source_fails_closed(tree):
    (tree / GT).write_text((tree / GT).read_text(encoding='utf-8') + '#', encoding='utf-8')
    assert amendments.check(GT, locked(tree), tree)[0] is None

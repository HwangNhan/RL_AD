"""V2.3 is preserved, not promoted: the archive manifest lists every artifact with its real hash, and V2.2 stays primary."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'outputs/v2_3/ARCHIVE_MANIFEST.json'


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_manifest_exists_and_declares_v2_2_as_primary():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert manifest['status'] == 'preserved_experimental'
    assert manifest['promotion_status'] == 'not_promoted'
    assert manifest['review2_primary'] == 'v2_2_unified'
    assert manifest['reason'] == 'v2_3_confirmation_failed'
    assert manifest['do_not_delete'] is True and manifest['do_not_overwrite'] is True
    assert manifest['artifacts']


def test_every_listed_artifact_hash_still_matches_the_file_on_disk():
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    for row in manifest['artifacts']:
        assert {'path', 'sha256', 'size', 'role', 'exists'} <= set(row)
        target = ROOT / row['path']
        assert target.is_file(), row['path']
        assert sha(row['path']) == row['sha256'], row['path']
        assert target.stat().st_size == row['size']


def test_v2_3_confirmation_status_is_still_failed_not_promoted():
    confirmation = next(r for r in json.loads(MANIFEST.read_text(encoding='utf-8'))['artifacts'] if r['role'] == 'confirmation_result')
    data = json.loads((ROOT / confirmation['path']).read_text(encoding='utf-8'))
    assert data['status'] == 'v2_3_confirmation_failed'
    assert data['choke_used_for_verdict'] is False

"""Parser provenance and the narrow intake amendment; no training."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from rladpath import amendments
from rladpath.api import service as api
from rladpath.graph_cache import PARSER_VERSION, cache_identity
from test_upload_workflow import client, synthetic_zip, upload  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'src/rladpath/api/intake.py'
AMENDMENT = 'configs/amendments/A1_parser_version_v1'


def test_new_upload_current_parser_old_record_unchanged(client, tmp_path):
    response = upload(client, synthetic_zip(tmp_path / 'new.zip'))
    assert response.status_code == 201, response.text
    assert response.json()['parserVersion'] == PARSER_VERSION
    record = api.UPLOADS_DIR / response.json()['id'] / 'upload.json'
    legacy = json.loads(record.read_text(encoding='utf-8'))
    legacy['parserVersion'] = 'sharphound-loader-v1'
    record.write_text(json.dumps(legacy), encoding='utf-8')  # isolated historical fixture
    before = record.read_bytes()
    client.get('/api/datasets')
    client.get('/api/datasets/' + response.json()['id'])
    assert record.read_bytes() == before


def test_cache_versions_are_distinct():
    assert cache_identity(source_hash='a' * 64, action_model_version='a3-capabilities-v2',
                          parser_version='sharphound-loader-v1')[0] != cache_identity(
                              source_hash='a' * 64, action_model_version='a3-capabilities-v2')[0]


@pytest.mark.parametrize('tamper', [None, 'source', 'legacy', 'manifest'])
def test_parser_amendment_is_fail_closed(tmp_path, tamper):
    shutil.copytree(ROOT / AMENDMENT, tmp_path / AMENDMENT)
    (tmp_path / SOURCE).parent.mkdir(parents=True)
    shutil.copy2(ROOT / SOURCE, tmp_path / SOURCE)
    path = tmp_path / AMENDMENT / 'amendment.yaml'
    manifest = yaml.safe_load(path.read_text(encoding='utf-8'))
    entry = manifest['files'][0]
    assert amendments.sha256_file(ROOT / AMENDMENT / entry['patch_baseline']) == entry['patch_baseline_sha256']
    if tamper:
        target = {'source': tmp_path / SOURCE, 'legacy': tmp_path / AMENDMENT / entry['legacy_copy'],
                  'manifest': path}[tamper]
        target.write_bytes(target.read_bytes() + (b'\nscientific_change: true\n' if tamper == 'manifest' else b'\n# drift\n'))
    status, _ = amendments.check(SOURCE, entry['old_sha256'], tmp_path)
    assert (status == 'amendment_verified:A1_parser_version_v1') if tamper is None else status is None

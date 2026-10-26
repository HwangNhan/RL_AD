import hashlib
import json
from pathlib import Path

import pytest
import yaml

from scripts import discover_adsynth_tasks as cli
from tests.test_adsynth_protocol_acceptance import publish_fixture

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / 'configs/evaluation/adsynth_task_protocol.yaml'
COMPATIBILITY = ROOT / 'configs/adsynth_task_protocol.yaml'
BASE = ROOT / 'outputs/adsynth_task_discovery'


def test_live_registry_agrees_with_actual_protocol_hash():
    result = cli.registry_consistency(BASE, CANONICAL)
    assert result['consistent'], result['checks']
    pointer = json.loads((BASE / 'current.json').read_text(encoding='utf-8'))
    actual = hashlib.sha256((BASE / pointer['relative_path'] / 'protocol.json').read_bytes()).hexdigest()
    assert result['actual_protocol_sha256'] == actual
    assert set(result['declared'].values()) == {actual}


def test_legacy_config_is_a_pointer_not_a_second_registry():
    legacy = yaml.safe_load(COMPATIBILITY.read_text(encoding='utf-8'))
    assert legacy['canonical_config'] == 'configs/evaluation/adsynth_task_protocol.yaml'
    assert 'artifact' not in legacy and 'artifact_sha256' not in legacy


def test_consistency_check_detects_a_wrong_config_hash(tmp_path):
    base, run, protocol, manifest, config = publish_fixture(tmp_path)
    cli.publish_official(run, base, config, protocol, manifest)
    assert cli.registry_consistency(base, config)['consistent']
    wrong = yaml.safe_load(config.read_text(encoding='utf-8'))
    wrong['artifact_sha256'] = '0' * 64
    config.write_text(yaml.safe_dump(wrong), encoding='utf-8')
    result = cli.registry_consistency(base, config)
    assert not result['consistent'] and result['checks']['protocol_config.artifact_sha256'] is False


def test_publish_marks_manifest_published_and_pointer_hash_follows(tmp_path):
    base, run, protocol, manifest, config = publish_fixture(tmp_path)
    cli.publish_official(run, base, config, protocol, manifest)
    published = json.loads((run / 'discovery_manifest.json').read_text(encoding='utf-8'))
    pointer = json.loads((base / 'current.json').read_text(encoding='utf-8'))
    assert published['published'] is True
    assert pointer['manifest_sha256'] == hashlib.sha256((run / 'discovery_manifest.json').read_bytes()).hexdigest()


def test_failed_commit_restores_manifest_config_and_pointer(tmp_path, monkeypatch):
    base, run, protocol, manifest, config = publish_fixture(tmp_path)
    before = ((base / 'current.json').read_bytes(), config.read_bytes(),
              (run / 'discovery_manifest.json').read_bytes())
    original = cli.atomic_json

    def fail_pointer(path, data):
        if path.name == 'current.json':
            raise OSError('injected commit failure')
        return original(path, data)

    monkeypatch.setattr(cli, 'atomic_json', fail_pointer)
    with pytest.raises(OSError):
        cli.publish_official(run, base, config, protocol, manifest)
    assert before == ((base / 'current.json').read_bytes(), config.read_bytes(),
                      (run / 'discovery_manifest.json').read_bytes())

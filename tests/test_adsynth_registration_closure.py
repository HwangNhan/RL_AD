import hashlib
import json
from pathlib import Path

import pytest
import yaml

from rladpath.data.snapshot_importer import verify_snapshot

ROOT = Path(__file__).resolve().parents[1]
DATASETS = {
    'UP_efa823a54f6f4e44': 'outputs/uploads/UP_efa823a54f6f4e44/conversion/source/2026-10-23_14-13-33-683.json',
    'UP_8124cd85d630496b': 'outputs/uploads/UP_8124cd85d630496b/conversion/source/2026-10-23_14-14-25-886.json',
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize('dataset_id,raw', DATASETS.items())
def test_adsynth_registration_is_reproducible_from_project_files(dataset_id, raw):
    upload = ROOT / 'outputs/uploads' / dataset_id
    manifest = verify_snapshot(upload / 'snapshot')
    assert manifest['provenance']['source_type'] == 'synthetic_adsynth'
    assert manifest['provenance']['empirical'] is False
    assert manifest['provenance']['source_sha256'] == sha256(ROOT / raw)

    (source_zip,) = (upload / 'snapshot/source').glob('*.zip')
    receipt = json.loads((upload / 'conversion/registration_closure.json').read_text(encoding='utf-8'))
    assert receipt['raw_jsonl_sha256'] == sha256(ROOT / raw)
    assert receipt['registered_source_zip_sha256'] == sha256(source_zip)
    assert receipt['reload_equivalent'] is True

    report = json.loads((upload / 'conversion/adsynth_conversion_report.json').read_text(encoding='utf-8'))
    assert sha256(upload / 'conversion/adsynth_conversion_report.json') == receipt['converter_report_sha256']
    assert report['unsupported_relations'] and receipt['supported_relations']

    config = yaml.safe_load((ROOT / f'configs/datasets/{dataset_id}.yaml').read_text(encoding='utf-8'))
    assert (ROOT / config['dataset_dir']).is_dir() and (ROOT / config['manifest']).is_file()
    assert 'Temp' not in json.dumps(config) and 'scratchpad' not in json.dumps(receipt)


def test_the_two_adsynth_datasets_are_independent():
    first, second = (verify_snapshot(ROOT / 'outputs/uploads' / d / 'snapshot') for d in DATASETS)
    assert first['dataset_id'] != second['dataset_id']
    assert first['integrity']['source_zip_sha256'] != second['integrity']['source_zip_sha256']
    assert first['provenance']['source_sha256'] != second['provenance']['source_sha256']


def test_superseded_nondeterministic_registrations_are_inactive_but_preserved():
    for old, new in (('UP_2d35eaed58674c27', 'UP_efa823a54f6f4e44'), ('UP_cd554e5a15fd466c', 'UP_8124cd85d630496b')):
        assert old not in DATASETS
        assert not (ROOT / f'configs/datasets/{old}.yaml').exists()
        assert (ROOT / f'configs/archive/superseded_adsynth_20261023/{old}.yaml').is_file()
        marker = json.loads((ROOT / f'outputs/uploads/{old}/SUPERSEDED.json').read_text(encoding='utf-8'))
        assert marker['status'] == 'superseded_non_deterministic_conversion' and marker['superseded_by'] == new
        assert (ROOT / f'configs/datasets/{new}.yaml').is_file()


@pytest.mark.parametrize('dataset_id,raw', DATASETS.items())
def test_registered_zip_is_byte_identical_to_a_fresh_conversion(tmp_path, dataset_id, raw):
    import subprocess, sys
    (source_zip,) = (ROOT / 'outputs/uploads' / dataset_id / 'snapshot/source').glob('*.zip')
    fresh = tmp_path / source_zip.name
    subprocess.run([sys.executable, str(ROOT / 'scripts/convert_adsynth_to_sharphound.py'), '-i', str(ROOT / raw),
                    '-o', str(fresh)], check=True, capture_output=True, cwd=ROOT)
    assert sha256(fresh) == sha256(source_zip)
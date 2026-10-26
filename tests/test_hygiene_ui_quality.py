"""Check requested UI labels, quality provenance and cache-free packaging."""
from pathlib import Path
import subprocess
import sys
import zipfile
import json
import pytest
from scripts.package_a1 import package
from rladpath.data.quality import dataset_quality
from rladpath.data.manifest import read_manifest

ROOT = Path(__file__).resolve().parents[1]


def test_react_is_the_only_runtime_ui():
    assert not (ROOT / 'ui').exists()
    assert not (ROOT / 'legacy').exists()
    package_config = json.loads((ROOT / 'frontend/package.json').read_text(encoding='utf-8'))
    assert package_config['scripts']['typecheck'] == 'tsc -b'
    assert package_config['scripts']['test'] == 'vitest run'
    exporter = (ROOT / 'scripts/export_ui_results.py').read_text(encoding='utf-8')
    assert 'frontend/public/data/a1_results.json' in exporter
    assert "default=ROOT / 'ui/data" not in exporter


def test_package_retains_data_and_legacy_excludes_cache(tmp_path):
    root = tmp_path / 'workspace'
    paths = ['datasets/A1/source/lab_original/raw.json','datasets/A1/B0_BASELINE/json/data.json',
             'datasets/A1/B0_BASELINE/manifest.yaml','datasets/A1/B0_BASELINE/evidence/test.bin',
             'datasets/A1/B0_BASELINE/metadata/Collection.json','legacy/src/historical.py',
             'src/main.py','src/__pycache__/main.pyc','.pytest_cache/cachefile',
             'scratch/temp.py','outputs/old.json']
    for name in paths:
        path = root / name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'preserve')
    destination = tmp_path / 'archive.zip'
    package(root,destination)
    with zipfile.ZipFile(destination) as archive:
        assert set(archive.namelist()) == set(paths[:7])
    assert all((root / name).read_bytes() == b'preserve' for name in paths)
    with pytest.raises(FileExistsError):
        package(root,destination)


def test_quality_report_and_read_only_organizer():
    for script, arguments in [('organize_a1_dataset.py',['--verify-only']),
                              ('generate_quality_report.py',[])]:
        result = subprocess.run([sys.executable,str(ROOT / 'scripts' / script),*arguments],
                                cwd=ROOT,capture_output=True,text=True,timeout=30)
        assert result.returncode == 0, result.stderr
    report = json.loads((ROOT / 'outputs/A1/latest_dataset_quality.json').read_text(encoding='utf-8'))
    v3 = next(s for s in report['snapshots'] if s['dataset_id']=='A1_V3_LOCAL_ADMIN')
    assert v3['quality_status']=='biased_collection' and v3['comparison_validity']=='limited'
    assert len(v3['allowed_claims'])==2 and len(v3['disallowed_claims'])==3
    manifest = read_manifest(ROOT / 'datasets/A1/V3_LOCAL_ADMIN/manifest.yaml')
    manifest['quality_status']='valid'
    assert dataset_quality(manifest)['quality_status']=='biased_collection'

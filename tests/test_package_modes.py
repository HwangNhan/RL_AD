import json
from pathlib import Path
import zipfile
from scripts.package_a1 import package

ROOT = Path(__file__).resolve().parents[1]


def test_internal_package_excludes_all_build_and_cache_artifacts(tmp_path):
    workspace = tmp_path / 'repo'
    keep = ['src/main.py', 'frontend/package.json', 'frontend/package-lock.json', 'datasets/lab.json', 'raw/source.zip']
    excluded = ['frontend/node_modules/lib/index.js', 'frontend/dist/app.js', '.pytest_tmp/file',
                '.pytest_temp/locked/cache.json', '.pytest_other/file',
                '.refactor_green/temp.json', '.snapshot-staging-unfinished/json/data.json',
                '.pytest_cache/file', 'src/__pycache__/main.pyc', 'frontend/tsconfig.app.tsbuildinfo',
                'scratch/file', 'outputs/release.zip', '.git/config', '.venv/file', 'venv/file', 'old.zip']
    for name in keep + excluded:
        path = workspace / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('preserve', encoding='utf-8')
    target = package(workspace, tmp_path / 'internal.zip')
    with zipfile.ZipFile(target) as archive:
        assert set(archive.namelist()) == set(keep)
    assert all((workspace / name).is_file() for name in keep + excluded)


def test_public_demo_contains_no_lab_payload_or_original_sid(tmp_path):
    from synthetic_inputs import make_export
    target = package(make_export(tmp_path/'generated'), tmp_path / 'public.zip', 'public-demo')
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        assert not any(name.startswith(('datasets/', 'raw/', 'json/', 'ui/', 'legacy/', 'docs/', 'configs/')) for name in names)
        payload = archive.read('frontend/public/data/a1_results.json').decode('utf-8')
        data = json.loads(payload)
        assert len(data['runs']) == 1 and data['runs'][0]['id'] == 'TOYGRAPH'
        assert 'AD.RLADPATH.COM' not in payload and 'S-1-' not in payload
        for name in names:
            if name.endswith(('.json', '.ts', '.tsx', '.md')):
                text = archive.read(name).decode('utf-8')
                assert 'AD.RLADPATH.COM' not in text and 'dung.admin' not in text

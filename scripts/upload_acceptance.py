"""Windows upload acceptance: N sequential FRESH imports through the production intake, fully isolated.

    python scripts/upload_acceptance.py ZIP OUT_DIR N

Every attempt gets its own registry and uploads folder under OUT_DIR/isolated/attempt_<i>/, so the duplicate
shortcut can never skip the staging -> snapshot rename, and the demo registry (configs/datasets) is never touched.
Each successful import is verified with the production snapshot verifier and read with the production graph loader.
Nothing is deleted afterwards; every created path is listed in the report.
"""
from __future__ import annotations

import hashlib
import json
import sys
import traceback
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from rladpath.api.intake import DuplicateUpload, admit  # noqa: E402
from rladpath.data.snapshot_importer import verify_snapshot  # noqa: E402
from rladpath.experiment_v2 import unified_v22  # noqa: E402


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def error_record(error):
    return {'type': type(error).__name__, 'errno': getattr(error, 'errno', None),
            'winerror': getattr(error, 'winerror', None), 'message': str(error)[:600],
            'chained': [f'{type(c).__name__}: {str(c)[:300]}' for c in _chain(error)]}


def _chain(error):
    seen, current = [], error.__context__ or error.__cause__
    while current is not None and len(seen) < 5:
        seen.append(current)
        current = current.__context__ or current.__cause__
    return seen


def attempt(source, base, index):
    root = base / f'attempt_{index}'
    uploads, registry = root / 'outputs' / 'uploads', root / 'configs' / 'datasets'
    row = {'attempt': index, 'root': root.relative_to(ROOT).as_posix()}
    started = perf_counter()
    try:
        identity = admit(source, root=root, uploads=uploads, registry=registry, started=started)
    except DuplicateUpload as error:
        row.update(status='FAIL', stage='admit', error={'type': 'DuplicateUpload', 'dataset_id': error.dataset_id},
                   note='isolation broken: a fresh registry must never see a duplicate')
        return row
    except Exception as error:  # noqa: BLE001 - recorded with its chain, never swallowed
        row.update(status='FAIL', stage='admit', admit_seconds=round(perf_counter() - started, 3),
                   error=error_record(error), traceback=traceback.format_exc()[-2000:])
        row['leftover_staging'] = sorted(p.name for p in uploads.glob('.staging-*')) if uploads.exists() else []
        row['registry_files'] = sorted(p.name for p in registry.glob('*')) if registry.exists() else []
        return row
    row['admit_seconds'] = round(perf_counter() - started, 3)
    row['dataset_id'] = identity
    config_path = registry / f'{identity}.yaml'
    snapshot = uploads / identity / 'snapshot'
    try:
        t = perf_counter()
        manifest = verify_snapshot(snapshot)
        row['verify_seconds'] = round(perf_counter() - t, 3)
        row['manifest_source_sha256'] = (manifest.get('integrity') or {}).get('source_zip_sha256')
        t = perf_counter()
        _, graph, actions = unified_v22.load_graph(config_path, root)
        row['load_graph_seconds'] = round(perf_counter() - t, 3)
        row.update(nodes=graph.number_of_nodes(), edges=graph.number_of_edges(), actions=len(actions))
        row['leftover_staging'] = sorted(p.name for p in uploads.glob('.staging-*'))
        row['registry_files'] = sorted(p.name for p in registry.glob('*'))
        row['status'] = 'PASS' if (row['manifest_source_sha256'] == sha256(source) and not row['leftover_staging']
                                   and row['registry_files'] == [f'{identity}.yaml']) else 'FAIL'
    except Exception as error:  # noqa: BLE001
        row.update(status='FAIL', stage='verify_or_load', error=error_record(error),
                   traceback=traceback.format_exc()[-2000:])
    return row


def main(zip_path, out_dir, count):
    source = Path(zip_path).resolve()
    out = Path(out_dir).resolve()
    base = out / 'isolated'
    base.mkdir(parents=True, exist_ok=True)
    report = {'zip': str(source), 'zip_sha256': sha256(source), 'zip_bytes': source.stat().st_size,
              'isolation': 'per-attempt registry + uploads under ' + base.relative_to(ROOT).as_posix(),
              'demo_registry_touched': False, 'attempts': []}
    before = sorted(p.name for p in (ROOT / 'configs/datasets').glob('*'))
    for index in range(1, int(count) + 1):
        row = attempt(source, base, index)
        report['attempts'].append(row)
        print(json.dumps({k: row.get(k) for k in ('attempt', 'status', 'admit_seconds', 'nodes', 'edges', 'error')},
                         ensure_ascii=False), flush=True)
    after = sorted(p.name for p in (ROOT / 'configs/datasets').glob('*'))
    report['demo_registry_touched'] = before != after
    report['passed'] = sum(r['status'] == 'PASS' for r in report['attempts'])
    report['failed'] = sum(r['status'] != 'PASS' for r in report['attempts'])
    report['created_paths'] = [r['root'] for r in report['attempts']]
    target = out / 'upload_acceptance_intake.json'
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"PASSED={report['passed']} FAILED={report['failed']} demo_registry_touched={report['demo_registry_touched']}")
    return 0 if report['failed'] == 0 and not report['demo_registry_touched'] else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:4]))

"""Read-only inventories; writes only into a new stabilization audit directory."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'outputs/manual_parser_stabilization/20261027_implementation'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory():
    paths = set()
    for directory in ('configs', 'src', 'frontend/src', 'tests', 'outputs/v2_2', 'outputs/v2_3', 'outputs/uploads'):
        paths.update(p for p in (ROOT / directory).rglob('*') if p.is_file()
                     and '__pycache__' not in p.parts and 'api_jobs' not in p.parts)
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)}


def main(mode):
    AUDIT.mkdir(parents=True, exist_ok=True)
    destination = AUDIT / f'integrity_{mode}.json'
    if mode == 'before' and destination.exists():
        raise RuntimeError('Baseline already exists; refusing overwrite')
    hashes = inventory()
    destination.write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    if mode == 'before':
        source = ROOT / 'src/rladpath/api/intake.py'
        (AUDIT / 'intake_before.py').write_bytes(source.read_bytes())
    else:
        before = json.loads((AUDIT / 'integrity_before.json').read_text())
        changed = [p for p, h in before.items() if hashes.get(p) != h]
        added = sorted(set(hashes) - set(before))
        (AUDIT / 'changed_files.json').write_text(json.dumps({'changed': changed, 'added': added}, indent=2))
        print(json.dumps({'changed': changed, 'added': added}, indent=2))
    runs = []
    for base in ('outputs/analysis_runs', 'outputs/v2_2/api_jobs'):
        for p in (ROOT / base).glob('*/request.json'):
            runs.append({'directory': p.parent.relative_to(ROOT).as_posix(),
                         'result': (p.parent / 'result.json').exists(),
                         'error': (p.parent / 'error.json').exists()})
    (AUDIT / f'run_inventory_{mode}.json').write_text(json.dumps(runs, indent=2))
    print(f'{mode}: {len(hashes)} hashes; {len(runs)} stored runs; '
          f'{sum(not r["result"] and not r["error"] for r in runs)} without terminal artifact')


if __name__ == '__main__':
    main(sys.argv[1])

"""Read-only integrity snapshot for the fix90 finish audit.

    python scripts/fix90_finish_integrity.py before OUT_DIR
    python scripts/fix90_finish_integrity.py after  OUT_DIR   (compares with OUT_DIR/integrity_before.json)

Hashes every file under the protected trees, runs the freeze/plan verifiers, and audits the dataset registry and
each registered dataset's backing paths. It never writes anywhere except OUT_DIR. Exit 2 on any protected change.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

PROTECTED_TREES = ['configs', 'outputs/v2_1', 'outputs/v2_2', 'outputs/v2_3', 'outputs/a3_real_v2',
                   'outputs/review2_release']
A3_REGISTRY = 'outputs/a3_real_v2/evidence_registry.json'
A3_REGISTRY_SHA = '1dc1e9fb22a445feeb8fae7a0a45a3eaa47823bc51450c1985f100bfe2c24ee0'
PLANS = ('configs/v2_1_generation_plan.yaml', 'configs/v2_2_generation_plan.yaml',
         'configs/v2_2_structural_extension_plan_v1.yaml')


def sha256(path: Path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def tree_hashes():
    hashes, unreadable = {}, []
    for tree in PROTECTED_TREES:
        base = ROOT / tree
        if not base.exists():
            unreadable.append({'path': tree, 'problem': 'missing'})
            continue
        stack = [base]
        while stack:
            current = stack.pop()
            try:
                children = sorted(current.iterdir())
            except OSError as error:
                unreadable.append({'path': current.relative_to(ROOT).as_posix(), 'problem': type(error).__name__})
                continue
            for child in children:
                if child.is_dir():
                    stack.append(child)
                    continue
                rel = child.relative_to(ROOT).as_posix()
                try:
                    hashes[rel] = sha256(child)
                except OSError as error:
                    unreadable.append({'path': rel, 'problem': type(error).__name__})
    return dict(sorted(hashes.items())), unreadable


def verifications():
    out = {}
    try:
        from rladpath.experiment_v2 import freeze_v22
        out['risk_freeze'] = {'ok': True, 'freeze_sha256': freeze_v22.verify_freeze().get('freeze_sha256')}
    except Exception as error:  # noqa: BLE001 - recorded, never swallowed silently
        out['risk_freeze'] = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
    try:
        from rladpath.experiment_v2 import qfreeze_v22
        qf = qfreeze_v22.verify_q_freeze()
        out['q_freeze'] = {'ok': True, 'sha256': qf.get('sha256'), 'candidate': qf.get('candidate')}
    except Exception as error:  # noqa: BLE001
        out['q_freeze'] = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
    plans = {}
    try:
        from rladpath.experiment_v2 import v21_plan
        for plan in PLANS:
            try:
                v21_plan.verify_plan(plan)
                plans[plan] = 'ok'
            except Exception as error:  # noqa: BLE001
                plans[plan] = f'{type(error).__name__}: {error}'
    except Exception as error:  # noqa: BLE001
        plans['import'] = f'{type(error).__name__}: {error}'
    out['plans'] = plans
    try:
        from rladpath.api import service
        current = service.get_review2_current()
        out['review2_current'] = {'ok': True, 'run_id': current.get('run_id'),
                                  'manifest_sha256': current.get('manifest_sha256')}
    except Exception as error:  # noqa: BLE001
        out['review2_current'] = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
    return out


def source_fingerprints():
    """Every source file a protected config records with a SHA-256 must still match it (restore, never re-record)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('fingerprint_guard', ROOT / 'tests/test_label_task_deadline.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    from rladpath import amendments
    rows = []
    for config, path, recorded in guard.pairs():
        actual = sha256(ROOT / path)
        status, reason = amendments.check(path, recorded, ROOT)
        rows.append({'config': config, 'path': path, 'recorded': recorded, 'actual': actual,
                     'status': status, 'reason': reason, 'match': status is not None})
    return rows


def registry():
    from rladpath.data import registry_rebuild
    rows = []
    for row in registry_rebuild.audit_registry(ROOT):
        config = yaml.safe_load((ROOT / 'configs/datasets' / row['file']).read_text(encoding='utf-8-sig')) or {}
        backing = {}
        for key in registry_rebuild.PATH_KEYS:
            if not config.get(key):
                continue
            path = ROOT / config[key]
            entry = {'path': config[key], 'exists': path.exists()}
            if path.is_file():
                entry['sha256'] = sha256(path)
            elif path.is_dir():
                try:
                    entry['files'] = sum(1 for p in path.rglob('*') if p.is_file())
                except OSError as error:
                    entry['readable'] = f'{type(error).__name__}'
            backing[key] = entry
        upload = ROOT / 'outputs/uploads' / row['dataset_id']
        zips = sorted(upload.glob('*.zip')) if upload.is_dir() else []
        rows.append({**row, 'role': config.get('role'), 'training_role': config.get('training_role'),
                     'backing': backing,
                     'zip': [{'path': z.relative_to(ROOT).as_posix(), 'sha256': sha256(z)} for z in zips]})
    return rows


def snapshot():
    hashes, unreadable = tree_hashes()
    a3 = sha256(ROOT / A3_REGISTRY) if (ROOT / A3_REGISTRY).is_file() else None
    return {'taken_at': datetime.now(timezone.utc).isoformat(), 'protected_trees': PROTECTED_TREES,
            'file_count': len(hashes), 'hashes': hashes, 'unreadable': unreadable,
            'a3_registry': {'sha256': a3, 'expected': A3_REGISTRY_SHA, 'ok': a3 == A3_REGISTRY_SHA},
            'verifications': verifications(), 'registry': registry(), 'source_fingerprints': source_fingerprints()}


def main(phase, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = snapshot()
    problems = []
    if not data['a3_registry']['ok']:
        problems.append('a3_registry_hash')
    for name in ('risk_freeze', 'q_freeze', 'review2_current'):
        if not data['verifications'][name]['ok']:
            problems.append(name)
    problems += [f'plan:{p}' for p, v in data['verifications']['plans'].items() if v != 'ok']
    problems += [f"registry:{r['dataset_id']}" for r in data['registry'] if r['status'] != 'ok']
    problems += [f"source_fingerprint:{r['path']}<-{r['config']}" for r in data['source_fingerprints'] if not r['match']]
    if phase == 'after':
        before = json.loads((out / 'integrity_before.json').read_text(encoding='utf-8'))
        old, new = before['hashes'], data['hashes']
        data['diff'] = {'changed': sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
                        'removed': sorted(old.keys() - new.keys()), 'added': sorted(new.keys() - old.keys())}
        amendment_files = [k for k in data['diff']['added'] if k.startswith('configs/amendments/')]
        data['diff']['added_amendment_files'] = amendment_files
        unexpected = data['diff']['changed'] + data['diff']['removed'] + \
            [k for k in data['diff']['added'] if k not in amendment_files]
        if unexpected:
            problems.append('protected_tree_changed')
    data['problems'] = problems
    (out / f'integrity_{phase}.json').write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"{phase}: files={data['file_count']} unreadable={len(data['unreadable'])} "
          f"a3_ok={data['a3_registry']['ok']} problems={problems}")
    if phase == 'after':
        print('diff:', json.dumps({k: len(v) for k, v in data['diff'].items()}))
    return 2 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))

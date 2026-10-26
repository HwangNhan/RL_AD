"""Read-only integrity gate for the fix90 round. Writes outputs/fix90_preflight/<UTC_RUN_ID>/ and never mutates
any artifact, config or dataset. Exits non-zero when a frozen artifact fails its expected hash."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

TRACKED = [
    'configs/v2_2_risk_freeze.yaml',
    'configs/v2_2_q_config_frozen_v1.yaml',
    'outputs/v2_2/V2_2_VERDICT.json',
    'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json',
    'outputs/v2_2/extension/20261024T100057Z/extension_result.json',
    'outputs/v2_3/confirmation/20261024T104201Z/confirmation_result.json',
    'outputs/a3_real_v2/evidence_registry.json',
    'outputs/review2_release/current.json',
    'outputs/review2_release/r2_d2c38f663033/manifest.json',
    'outputs/review2_release/r2_d2c38f663033/SHA256.csv',
]
# Prefixes the operator supplied; a full hash is only known for the A3 registry.
EXPECTED_PREFIX = {
    'configs/v2_2_q_config_frozen_v1.yaml': 'bfb69c8e',
    'configs/v2_2_risk_freeze.yaml': '126db783',
    'outputs/v2_2/V2_2_VERDICT.json': 'e807672e',
    'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json': 'f3043703',
    'outputs/v2_2/extension/20261024T100057Z/extension_result.json': '2fbb251f',
    'outputs/v2_3/confirmation/20261024T104201Z/confirmation_result.json': '4190152f',
    'outputs/a3_real_v2/evidence_registry.json': '1dc1e9fb22a445feeb8fae7a0a45a3eaa47823bc51450c1985f100bfe2c24ee0',
}
EXPECTED_INTERNAL = {'q_freeze_self': '56b4205c', 'risk_freeze_internal': '2b274b39'}


def sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = ROOT / 'outputs/fix90_preflight' / run_id
    out.mkdir(parents=True, exist_ok=True)

    hashes, mismatches = {}, []
    for rel in TRACKED:
        digest = sha256(ROOT / rel)
        hashes[rel] = digest
        expected = EXPECTED_PREFIX.get(rel)
        if expected is None:
            continue
        if digest is None:
            mismatches.append({'file': rel, 'expected': expected, 'actual': None, 'problem': 'missing'})
        elif not digest.startswith(expected):
            mismatches.append({'file': rel, 'expected': expected, 'actual': digest, 'problem': 'hash_mismatch'})

    verify: dict[str, object] = {}
    try:
        from rladpath.experiment_v2 import freeze_v22, qfreeze_v22
        freeze = freeze_v22.verify_freeze()
        verify['verify_freeze'] = {'ok': True, 'freeze_sha256': freeze.get('freeze_sha256')}
        if not str(freeze.get('freeze_sha256', '')).startswith(EXPECTED_INTERNAL['risk_freeze_internal']):
            mismatches.append({'file': 'risk freeze internal hash',
                               'expected': EXPECTED_INTERNAL['risk_freeze_internal'],
                               'actual': freeze.get('freeze_sha256'), 'problem': 'internal_hash_mismatch'})
    except Exception as error:  # noqa: BLE001
        verify['verify_freeze'] = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
        mismatches.append({'file': 'verify_freeze()', 'expected': 'pass', 'actual': str(error), 'problem': 'raised'})
    try:
        from rladpath.experiment_v2 import qfreeze_v22
        qf = qfreeze_v22.verify_q_freeze()
        verify['verify_q_freeze'] = {'ok': True, 'sha256': qf.get('sha256'), 'candidate': qf.get('candidate')}
        if not str(qf.get('sha256', '')).startswith(EXPECTED_INTERNAL['q_freeze_self']):
            mismatches.append({'file': 'q freeze internal hash', 'expected': EXPECTED_INTERNAL['q_freeze_self'],
                               'actual': qf.get('sha256'), 'problem': 'internal_hash_mismatch'})
    except Exception as error:  # noqa: BLE001
        verify['verify_q_freeze'] = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
        mismatches.append({'file': 'verify_q_freeze()', 'expected': 'pass', 'actual': str(error), 'problem': 'raised'})

    plans = {}
    try:
        from rladpath.experiment_v2 import v21_plan
        for plan in ('configs/v2_1_generation_plan.yaml', 'configs/v2_2_generation_plan.yaml',
                     'configs/v2_2_structural_extension_plan_v1.yaml'):
            if not (ROOT / plan).is_file():
                plans[plan] = 'missing'
                continue
            try:
                v21_plan.verify_plan(plan)
                plans[plan] = 'ok'
            except Exception as error:  # noqa: BLE001
                plans[plan] = f'{type(error).__name__}: {error}'
                mismatches.append({'file': plan, 'expected': 'verify_plan pass', 'actual': str(error),
                                   'problem': 'plan_violated'})
    except Exception as error:  # noqa: BLE001
        plans['import'] = f'{type(error).__name__}: {error}'
    verify['locked_plans'] = plans

    # Review 2 release validation through the official path, if one exists.
    review2: dict[str, object] = {}
    try:
        from rladpath.api import service as api
        try:
            review2['api_review2_current'] = {'ok': True, 'value': str(api.get_review2_current())[:400]}
        except Exception as error:  # noqa: BLE001
            review2['api_review2_current'] = {'ok': False, 'error': f'{type(error).__name__}: {error}'}
    except Exception as error:  # noqa: BLE001
        review2['import'] = f'{type(error).__name__}: {error}'
    verify['review2'] = review2

    (out / 'hashes_before.json').write_text(json.dumps(
        {'run_id': run_id, 'hashes': hashes, 'verifications': verify, 'mismatches': mismatches},
        indent=2, ensure_ascii=False), encoding='utf-8')

    # Registry audit
    audit: dict[str, object]
    try:
        from rladpath.data import registry_rebuild
        audit = registry_rebuild.audit_registry(ROOT)
    except Exception as error:  # noqa: BLE001
        audit = {'error': f'{type(error).__name__}: {error}'}
    (out / 'registry_audit_before.json').write_text(json.dumps(audit, indent=2, ensure_ascii=False, default=str),
                                                    encoding='utf-8')

    # Route table
    routes: dict[str, object]
    try:
        from rladpath.api.main import app
        rows = [{'path': getattr(r, 'path', None), 'methods': sorted(getattr(r, 'methods', []) or []),
                 'name': getattr(r, 'name', None), 'deprecated': bool(getattr(r, 'deprecated', False))}
                for r in app.routes]
        seen: dict[tuple, int] = {}
        for row in rows:
            for method in row['methods']:
                seen[(method, row['path'])] = seen.get((method, row['path']), 0) + 1
        routes = {'count': len(rows), 'routes': rows,
                  'duplicates': [{'method': m, 'path': p, 'n': n} for (m, p), n in seen.items() if n > 1]}
    except Exception as error:  # noqa: BLE001
        routes = {'error': f'{type(error).__name__}: {error}'}
    (out / 'routes_before.json').write_text(json.dumps(routes, indent=2, ensure_ascii=False), encoding='utf-8')

    print(f'PREFLIGHT_RUN_ID={run_id}')
    print(f'route_count={routes.get("count")} duplicates={routes.get("duplicates")}')
    for rel, digest in hashes.items():
        print(f'  {rel}: {digest}')
    print('verifications:', json.dumps(verify, ensure_ascii=False, default=str)[:900])
    if isinstance(audit, dict):
        print('registry audit keys:', list(audit)[:12])
    else:
        problems = [row for row in audit if isinstance(row, dict) and row.get('status') not in (None, 'ok')]
        print(f'registry audit: {len(audit)} entries, {len(problems)} not ok')
        for row in problems[:10]:
            print('  ', json.dumps(row, ensure_ascii=False, default=str)[:300])
    if mismatches:
        print('MISMATCHES:')
        for row in mismatches:
            print('  ', json.dumps(row, ensure_ascii=False))
        return 2
    print('INTEGRITY_GATE=pass')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

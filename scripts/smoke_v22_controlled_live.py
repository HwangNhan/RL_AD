"""Live HTTP smoke test of the V2.2 Controlled flow against a running API (default http://127.0.0.1:8765). Local only.

upload the two controlled ZIPs -> GET tasks -> run t1 (policy) -> run t5 (policy + choke) -> run t6 (choke rank) ->
refuse a non-controlled dataset -> verify locked artifacts did not change. Writes outputs/v2_2/api_jobs/_smoke/<run>/smoke.json.
"""
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8765'
POLICY_ZIP = ROOT / 'outputs/v2_2/graphs/seed2026102601/v22_dev_2026102601/converted/v22_dev_2026102601.zip'
CHOKE_ZIP = ROOT / 'outputs/v2_2/graphs/ext_seed2026102701/v22_ext_2026102701/converted/v22_ext_2026102701.zip'
LOCKED = ['configs/v2_2_risk_freeze.yaml', 'configs/v2_2_q_config_frozen_v1.yaml', 'configs/v2_2_action_risk.yaml', 'configs/v2_2.yaml',
          'outputs/v2_2/V2_2_VERDICT.json', 'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json',
          'outputs/v2_2/extension/20261024T100057Z/extension_result.json']


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def call(method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(BASE + path, data=data, method=method,
                                     headers={**({'Content-Type': 'application/json'} if body is not None else {}), **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, json.loads(response.read() or b'null')
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b'null')


def upload(path):
    status, body = call('POST', '/api/datasets/upload', raw=path.read_bytes(),
                        headers={'Content-Type': 'application/zip', 'X-Upload-Filename': path.name})
    detail = body.get('detail') if isinstance(body, dict) and isinstance(body.get('detail'), dict) else {}
    return status, (body.get('id') if isinstance(body, dict) else None) or detail.get('datasetId')


def run(dataset, task):
    status, job = call('POST', '/api/v2-2/analyze', {'datasetId': dataset, 'taskId': task})
    if status != 202:
        return status, job
    started = time.time()
    while time.time() - started < 400:
        status, job = call('GET', f"/api/v2-2/analyze/{job['jobId']}")
        if job['status'] != 'running':
            return status, job
        time.sleep(2)
    return 0, {'status': 'timeout'}


def main():
    before = {p: sha(p) for p in LOCKED}
    steps = []

    def step(name, ok, detail=None):
        steps.append({'step': name, 'ok': bool(ok), 'detail': detail})
        print(('OK  ' if ok else 'FAIL'), name, detail if detail is not None else '', flush=True)

    s, body = call('GET', '/api/health')
    step('GET /api/health', s == 200)
    ids = {}
    for name, path in (('policy', POLICY_ZIP), ('choke', CHOKE_ZIP)):
        s, ids[name] = upload(path)
        step(f'upload {path.name}', s in (201, 409) and ids[name], {'http': s, 'dataset': ids[name], 'duplicate': s == 409})
    for name in ('policy', 'choke'):
        s, tasks = call('GET', f'/api/v2-2/datasets/{ids[name]}/tasks')
        step(f'GET tasks ({name})', s == 200 and tasks['eligible'] and len(tasks['tasks']) == 3,
             [t['taskId'] for t in tasks.get('tasks', [])])
    s, datasets = call('GET', '/api/datasets')
    other = next((d['id'] for d in datasets if d['id'].startswith('A3_REAL_V2_ACL_BASELINE')), None)
    if other:
        s, refusal = call('GET', f'/api/v2-2/datasets/{other}/tasks')
        step('non-controlled dataset is refused', s == 200 and refusal['eligible'] is False, refusal.get('reason', '')[:80])
        s, refusal = call('POST', '/api/v2-2/analyze', {'datasetId': other, 'taskId': 't5_late_branch'})
        step('POST analyze on a non-controlled dataset -> 422', s == 422, s)
    s, forbidden = call('POST', '/api/v2-2/analyze', {'datasetId': ids['policy'], 'taskId': 't1_admin_vs_acl', 'episodes': 5})
    step('POST with an override -> 422', s == 422, s)

    summary = {}
    for dataset, task in ((ids['policy'], 't1_admin_vs_acl'), (ids['choke'], 't5_late_branch'), (ids['choke'], 't6_nested_switch')):
        s, job = run(dataset, task)
        ok = s == 200 and job['status'] == 'completed' and job['result']['evaluationContract'] == 'V2.2_CONTROLLED'
        if ok:
            r = job['result']
            c = r['chokePointComparison']
            summary[task] = {'seconds': r['totalSeconds'], 'qOverDp': r['policyComparison']['qOverDpMean'], 'gate': r['qualityGate']['policyGate']['pass'],
                             'policyClaim': r['claimScope']['policyClaim'], 'chokeClaim': r['claimScope']['chokePointClaim'],
                             'integrity': r['integrity']['passed'], 'environment': r['integrity']['frozenEnvironment'],
                             'wtl': {k: [v['win'], v['tie'], v['loss']] for k, v in r['policyComparison']['winTieLoss'].items()},
                             'choke': None if not c else {k: m['metrics']['first_positive_rank'] for k, m in c['methods'].items()}}
        step(f'run {task}', ok, summary.get(task) if ok else job)
    after = {p: sha(p) for p in LOCKED}
    step('locked artifacts unchanged', before == after, None if before == after else [p for p in before if before[p] != after[p]])
    out = ROOT / 'outputs/v2_2/api_jobs/_smoke' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    (out / 'smoke.json').write_text(json.dumps({'base': BASE, 'steps': steps, 'summary': summary, 'pass': all(x['ok'] for x in steps)},
                                               indent=1, default=str), encoding='utf-8')
    print('pass', all(x['ok'] for x in steps), out)
    return 0 if all(x['ok'] for x in steps) else 1


if __name__ == '__main__':
    sys.exit(main())

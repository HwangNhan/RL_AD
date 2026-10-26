"""Live HTTP smoke test of the Review 2 flow against a running API (default http://127.0.0.1:8765). Local only.

health -> datasets -> A3 ACL graphs -> upload a synthetic SharpHound ZIP -> create a task -> bounded analysis -> poll ->
result -> /api/review2/current -> /api/benchmark/latest. Writes outputs/review2_release/smoke/<run>/smoke.json.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8765'
UPLOAD_SEED = 2026102602
ZIP = ROOT / f'outputs/v2_2/graphs/seed{UPLOAD_SEED}/v22_dev_{UPLOAD_SEED}/converted/v22_dev_{UPLOAD_SEED}.zip'
RECEIPT = ROOT / f'outputs/v2_2/graphs/seed{UPLOAD_SEED}/overlay/overlay_receipt_seed{UPLOAD_SEED}.json'


def call(method, path, body=None, headers=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(BASE + path, data=data, method=method,
                                     headers={**({'Content-Type': 'application/json'} if body is not None else {}), **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, json.loads(response.read() or b'null')
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b'null')


def main():
    steps = []

    def step(name, status, ok, detail=None):
        steps.append({'step': name, 'http': status, 'ok': bool(ok), 'detail': detail})
        print(('OK  ' if ok else 'FAIL'), name, status, detail if detail is not None else '', flush=True)

    s, body = call('GET', '/api/health')
    step('GET /api/health', s, s == 200)
    s, datasets = call('GET', '/api/datasets')
    ids = [d['id'] for d in datasets] if s == 200 else []
    step('GET /api/datasets', s, s == 200 and len(ids) >= 8, len(ids))
    for role in ('BASELINE', 'ABUSE', 'RESTORED'):
        s, graph = call('GET', f'/api/datasets/A3_REAL_V2_ACL_{role}/graph')
        step(f'GET A3_REAL_V2_ACL_{role}/graph', s, s == 200 and len(graph['nodes']) == 342,
             {'nodes': len(graph.get('nodes', [])), 'actions': len(graph.get('actions', []))} if s == 200 else graph)
    s, uploaded = call('POST', '/api/datasets/upload', raw=ZIP.read_bytes(),
                       headers={'Content-Type': 'application/zip', 'X-Upload-Filename': ZIP.name})
    detail = uploaded.get('detail') if isinstance(uploaded, dict) and isinstance(uploaded.get('detail'), dict) else {}
    dataset_id = (uploaded.get('id') or uploaded.get('datasetId') or detail.get('datasetId')) if isinstance(uploaded, dict) else None
    if isinstance(uploaded, dict) and dataset_id is None:
        dataset_id = next((v for v in uploaded.values() if isinstance(v, str) and v.startswith('UP_')), None)
    step('POST /api/datasets/upload', s, s in (201, 409) and dataset_id, {'dataset_id': dataset_id, 'duplicate': s == 409})
    module = json.loads(RECEIPT.read_text(encoding='utf-8'))['tasks'][0]
    s, task = call('POST', f'/api/datasets/{dataset_id}/tasks', {'name': 'smoke t1', 'sourceId': module['entry'],
                                                                 'targetId': module['target'], 'goalMode': 'OBJECT_CONTROL', 'maxSteps': 10})
    task_id = task.get('id') or task.get('taskId') if isinstance(task, dict) else None
    step('POST tasks', s, s == 201 and task_id, task_id)
    s, job = call('POST', '/api/training', {'datasetId': dataset_id, 'taskId': task_id, 'algorithm': 'analysis', 'episodes': 300,
                                            'maxSteps': 10, 'trainingSeconds': 30, 'plannerSeconds': 10})
    run_id = (job or {}).get('run_id') or (job or {}).get('runId') or (job or {}).get('id')
    step('POST /api/training (bounded)', s, s == 202 and run_id, run_id)
    status, started = None, time.time()
    while run_id and time.time() - started < 240:
        s, record = call('GET', f'/api/jobs/{run_id}')
        status = record.get('status') if isinstance(record, dict) else None
        if status in ('completed', 'failed', 'cancelled', 'timeout'):
            break
        time.sleep(2)
    step('poll /api/jobs', s, status == 'completed', {'status': status, 'seconds': round(time.time() - started, 1)})
    s, result = call('GET', f'/api/jobs/{run_id}/result')
    step('GET /api/jobs/{id}/result', s, s == 200, sorted(result.get('artifacts', {}))[:6] if s == 200 else result)
    s, release = call('GET', '/api/review2/current')
    ok = s == 200 and release['summary']['primary_choke_point_claim']['q_hit_at_1']['value'] == 1.0
    step('GET /api/review2/current', s, ok, release.get('run_id') if s == 200 else release)
    s, latest = call('GET', '/api/benchmark/latest')
    step('GET /api/benchmark/latest', s, s == 200 and (latest.get('review2_release') or {}).get('run_id') == release.get('run_id'),
         (latest.get('review2_release') or {}).get('run_id') if s == 200 else latest)
    out = ROOT / 'outputs/review2_release/smoke' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    record = {'base': BASE, 'steps': steps, 'pass': all(x['ok'] for x in steps), 'uploaded_dataset': dataset_id,
              'upload_source': ZIP.relative_to(ROOT).as_posix()}
    (out / 'smoke.json').write_text(json.dumps(record, indent=1, default=str), encoding='utf-8')
    print('pass', record['pass'], out)
    return 0 if record['pass'] else 1


if __name__ == '__main__':
    sys.exit(main())

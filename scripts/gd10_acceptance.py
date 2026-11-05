"""GD10 acceptance driver: talks to an ISOLATED backend over HTTP exactly as the UI does. It contains no dataset knowledge -- every input (ZIP path, ids,
base URL) is an argument, and nothing is chosen by name, hash or id. Full responses go to `outputs/selector_v3/gd10/logs/`; stdout carries a short summary.

    python scripts/gd10_acceptance.py --base http://127.0.0.1:8765 upload PATH.zip
    python scripts/gd10_acceptance.py inspect DATASET_ID
    python scripts/gd10_acceptance.py auto DATASET_ID [--deep]
    python scripts/gd10_acceptance.py status RUN_ID
    python scripts/gd10_acceptance.py wait RUN_ID --seconds 120 [--until complete|committed|terminal]
    python scripts/gd10_acceptance.py cancel RUN_ID | resume RUN_ID
    python scripts/gd10_acceptance.py delete DATASET_ID | restore TRANSACTION_ID | trash
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / 'outputs/selector_v3/gd10/logs'


def call(base, method, path, *, body=None, headers=None, timeout=900):
    data = body if isinstance(body, (bytes, bytearray)) else (json.dumps(body).encode('utf-8') if body is not None else None)
    request = urllib.request.Request(base + path, data=data, method=method, headers={**({'Content-Type': 'application/json'} if isinstance(body, (dict, list)) else {}), **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw)
        except ValueError:
            return error.code, raw.decode('utf-8', 'replace')[:400]


def save(name, payload):
    LOGS.mkdir(parents=True, exist_ok=True)
    path = LOGS / name
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    return path.name


def brief(job):
    cov = job.get('surveyCoverage') or (job.get('surveyProgress') or {}).get('coverage') or {}
    progress = job.get('surveyProgress') or {}
    return {'status': job.get('status'), 'stage': (job.get('progress') or {}).get('stage'), 'fraction': round(job.get('fraction') or 0, 4),
            'elapsed': job.get('elapsedSeconds'), 'strategy': job.get('selectionStrategy'),
            'coverage': {k: cov.get(k) for k in ('universe_pairs', 'prescreened', 'exact_checked', 'complete_reachable', 'complete_unreachable', 'inconclusive',
                                                 'not_evaluated', 'pending', 'path_proven', 'analysis_in_progress', 'analysis_complete', 'shared_proofs',
                                                 'slices_committed', 'cumulative_states', 'subtasks', 'survey_state', 'fully_surveyed')},
            'search': progress.get('search'), 'pair': progress.get('pair'), 'best_so_far': progress.get('best_so_far'),
            'recovery': {k: (job.get('recovery') or {}).get(k) for k in ('classification', 'attempts_committed', 'checkpoint_at', 'no_absolute_deadline')},
            'pause': job.get('pauseReason'), 'error': job.get('error'), 'taskStatus': job.get('taskStatus'), 'analysisLevel': job.get('analysisLevel')}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://127.0.0.1:8765')
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('upload').add_argument('zip')
    for name in ('inspect', 'auto', 'status', 'wait', 'cancel', 'resume', 'delete', 'restore'):
        p = sub.add_parser(name)
        p.add_argument('id')
        if name == 'auto':
            p.add_argument('--deep', action='store_true')
        if name == 'wait':
            p.add_argument('--seconds', type=float, default=60)
            p.add_argument('--until', default='terminal')
    sub.add_parser('trash')
    a = parser.parse_args(argv)
    base = a.base
    if a.cmd == 'upload':
        path = Path(a.zip)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        started = time.perf_counter()
        code, body = call(base, 'POST', '/api/datasets/upload', body=path.read_bytes(),
                          headers={'Content-Type': 'application/zip', 'X-Upload-Filename': path.name})
        log = save(f'upload_{sha[:8]}.json', {'http': code, 'seconds': round(time.perf_counter() - started, 2), 'sha256': sha, 'response': body})
        print(json.dumps({'http': code, 'seconds': round(time.perf_counter() - started, 2), 'log': log, 'id': (body or {}).get('id') if isinstance(body, dict) else None,
                          'keys': sorted(body)[:20] if isinstance(body, dict) else str(body)[:300]}, ensure_ascii=False))
    elif a.cmd == 'inspect':
        out = {}
        for key, path in (('dataset', f'/api/datasets/{a.id}'), ('quality', f'/api/datasets/{a.id}/data-quality'), ('entries', f'/api/datasets/{a.id}/task-candidates?kind=entries&limit=5'),
                          ('targets', f'/api/datasets/{a.id}/task-candidates?kind=targets&limit=5&selectable=true'),
                          ('recommendations', f'/api/datasets/{a.id}/task-recommendations?limit=20')):
            started = time.perf_counter()
            code, body = call(base, 'GET', path)
            out[key] = {'http': code, 'seconds': round(time.perf_counter() - started, 3), 'body': body}
        rec = out['recommendations']['body'] or {}
        page2 = call(base, 'GET', f'/api/datasets/{a.id}/task-recommendations?limit=20&offset={rec.get("next_offset") or 0}')[1] if isinstance(rec, dict) else {}
        out['recommendations_page2'] = page2
        log = save(f'inspect_{a.id}.json', out)
        q = (out['quality']['body'] or {}).get('report') or {}
        ds = out['dataset']['body'] or {}
        print(json.dumps({'log': log, 'http': {k: v['http'] for k, v in out.items() if isinstance(v, dict) and 'http' in v},
                          'dataset': {k: ds.get(k) for k in ('nodeCount', 'edgeCount', 'actionCount', 'validationStatus', 'parserVersion', 'actionModelVersion')},
                          'quality': {'status': q.get('status'), 'warnings': [w['code'] for w in q.get('warnings', [])], 'readiness': q.get('readiness')},
                          'entries_total': (out['entries']['body'] or {}).get('total'), 'targets_total': (out['targets']['body'] or {}).get('total'),
                          'recommendations': {'universe': rec.get('universe'), 'level_counts': rec.get('level_counts'), 'page_items': len(rec.get('items', [])),
                                              'build_seconds': out['recommendations']['seconds'], 'next_offset': rec.get('next_offset')},
                          'page2_items': len((page2 or {}).get('items', [])) if isinstance(page2, dict) else None}, ensure_ascii=False, default=str))
    elif a.cmd == 'auto':
        code, body = call(base, 'POST', '/api/analysis/auto', body={'datasetId': a.id, **({'analysisDepth': 'deep'} if a.deep else {})})
        save(f'auto_start_{a.id}.json', {'http': code, 'response': body})
        print(json.dumps({'http': code, 'runId': (body or {}).get('runId') if isinstance(body, dict) else None, 'status': (body or {}).get('status') if isinstance(body, dict) else body}, default=str))
    elif a.cmd in ('status', 'wait'):
        deadline = time.time() + (a.seconds if a.cmd == 'wait' else 0)
        while True:
            code, job = call(base, 'GET', f'/api/analysis/{a.id}')
            summary = brief(job) if isinstance(job, dict) else {'raw': job}
            stop = a.cmd == 'status' or time.time() >= deadline
            if a.cmd == 'wait' and isinstance(job, dict):
                cov = summary['coverage']
                if a.until == 'terminal' and job.get('status') in ('completed', 'failed', 'interrupted', 'resumable'):
                    stop = True
                if a.until == 'complete' and (cov.get('analysis_complete') or 0) >= 1 and (cov.get('subtasks') or {}).get('adaptive_gate', 0) >= 1 and (cov.get('subtasks') or {}).get('choke_points', 0) >= 1:
                    stop = True
                if a.until == 'committed' and (cov.get('slices_committed') or 0) >= 3:
                    stop = True
            if stop:
                save(f'status_{a.id}_{int(time.time())}.json', job)
                print(json.dumps({'http': code, **summary}, ensure_ascii=False, default=str))
                return 0
            time.sleep(3)
    elif a.cmd in ('cancel', 'resume'):
        code, body = call(base, 'POST', f'/api/analysis/{a.id}/{a.cmd}')
        print(json.dumps({'http': code, 'status': (body or {}).get('status') if isinstance(body, dict) else body}, default=str))
    elif a.cmd == 'delete':
        code, body = call(base, 'DELETE', f'/api/datasets/{a.id}', headers={'x-request-id': 'gd10-acceptance'})
        save(f'delete_{a.id}.json', {'http': code, 'response': body})
        print(json.dumps({'http': code, **(body if isinstance(body, dict) else {'body': body})}, ensure_ascii=False, default=str))
    elif a.cmd == 'restore':
        code, body = call(base, 'POST', f'/api/datasets/deletions/{a.id}/restore')
        save(f'restore_{a.id}.json', {'http': code, 'response': body})
        print(json.dumps({'http': code, **(body if isinstance(body, dict) else {'body': body})}, ensure_ascii=False, default=str))
    elif a.cmd == 'trash':
        code, body = call(base, 'GET', '/api/datasets/deletions')
        print(json.dumps({'http': code, **(body if isinstance(body, dict) else {'body': body})}, ensure_ascii=False, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main())

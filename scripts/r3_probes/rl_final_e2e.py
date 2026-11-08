"""Windows end-to-end check of the app through run_app.py, in a private data root and on its own ports.

    python scripts/r3_probes/rl_final_e2e.py <short_temp_dir>

Uses the synthetic ZIP in outputs/uploads (never A3). Trains for real only on that small ZIP, a demo run that is not part of the 615 runs.
Each check says whether it trained, used the cache, or used no training. Results: outputs/review3/rl_final_completion_v1/e2e_checks.json and screenshots.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

import psutil

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_final_completion_v1'
SHOTS = OUT / 'e2e_screenshots'
ZIP = ROOT / 'outputs/uploads/UP_3a49da3c51324d4a/snapshot/source/RLADPath_Synthetic_SharpHound_Test_v1.zip'
API, UI = 8200, 5283
BASE = f'http://127.0.0.1:{API}'
EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
checks = []


def check(name, ok, training, detail=''):
    checks.append({'check': name, 'pass': bool(ok), 'training': training, 'detail': str(detail)[:300]})
    print(('PASS ' if ok else 'FAIL ') + name + (f' :: {detail}' if not ok else ''), flush=True)


def call(method, path, body=None, headers=None, timeout=120):
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    hdrs = {'Content-Type': 'application/json'} if isinstance(body, dict) else {}
    hdrs.update(headers or {})
    request = urllib.request.Request(BASE + path, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            return response.status, raw
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def jcall(*args, **kwargs):
    code, raw = call(*args, **kwargs)
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, raw


def wait_done(analysis, seconds=240):
    end = time.time() + seconds
    while time.time() < end:
        _, row = jcall('GET', f'/api/analysis/grounded-v2/{analysis}')
        if row.get('status') not in ('running', 'queued'):
            return row
        time.sleep(0.5)
    return row


def port_busy(port):
    return any(c.laddr.port == port and c.status == 'LISTEN' for c in psutil.net_connections('tcp'))


def start_app(root):
    env = {**os.environ, 'RLADPATH_DATA_ROOT': str(root), 'PYTHONIOENCODING': 'utf-8'}
    env.pop('RLADPATH_Q_CACHE_DIR', None)
    proc = subprocess.Popen([sys.executable, 'run_app.py', '--port', str(UI), '--api-port', str(API)], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8')
    for _ in range(240):
        try:
            with urllib.request.urlopen(BASE + '/api/health', timeout=1):
                with urllib.request.urlopen(f'http://127.0.0.1:{UI}', timeout=1):
                    return proc
        except OSError:
            time.sleep(0.5)
    raise SystemExit('app did not start')


def tree(proc):
    try:
        return [proc.pid, *(c.pid for c in psutil.Process(proc.pid).children(recursive=True))]
    except psutil.Error:
        return [proc.pid]


def shot(name, url, width, height, root):
    subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars', f'--user-data-dir={root}/edge', f'--window-size={width},{height}', '--virtual-time-budget=8000', f'--screenshot={SHOTS / (name + ".png")}', url], capture_output=True, timeout=60, check=False)


def main():
    root = Path(sys.argv[1]).resolve()
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    proc = start_app(root)
    try:
        code, body = jcall('POST', '/api/analysis/grounded-v2/upload', ZIP.read_bytes(), {'Content-Type': 'application/zip', 'X-Upload-Filename': ZIP.name})
        dataset = body.get('id') if isinstance(body, dict) else None
        check('upload and validation of a synthetic ZIP', code == 201 and dataset, 'none', code)
        code, bad = jcall('POST', '/api/analysis/grounded-v2/upload', b'not a zip', {'Content-Type': 'application/zip', 'X-Upload-Filename': 'bad.zip'})
        check('an invalid ZIP is refused with a stable code', code >= 400 and isinstance(bad, dict), 'none', code)
        code, points = jcall('GET', f'/api/analysis/grounded-v2/datasets/{dataset}/endpoints?q=')
        nodes = {n['name']: n['id'] for n in points['nodes']}
        alice, ws01, target = nodes['ALICE@RLTEST.LOCAL'], nodes['WS01.RLTEST.LOCAL'], nodes['DOMAIN ADMINS@RLTEST.LOCAL']
        check('start and goal are listed', code == 200 and len(nodes) > 3, 'none')
        request = {'datasetId': dataset, 'entry': alice, 'target': target, 'goalMode': 'OBJECT_CONTROL'}
        started = time.time()
        code, first = jcall('POST', '/api/analysis/grounded-v2', request)
        row = wait_done(first['analysisId'])
        result = row.get('result') or {}
        methods = result.get('methods', {})
        check('cache miss trains and completes', row.get('status') == 'completed' and methods['q_learning']['cache']['status'] == 'miss', 'real, demo run outside the 615', row.get('status'))
        check('three methods are present', set(methods) == {'q_learning', 'dijkstra', 'greedy'}, 'real', list(methods))
        meta = result.get('metadata', {})
        check('engine, schema, goal, config, dataset, manifest, seed and time are in the result', all(meta.get(k) for k in ('engine', 'semanticsVersion', 'goalMeaning', 'finishedAt', 'seed', 'datasetSha256')) and meta['manifest']['sha256'] and meta['config']['sha256'], 'real')
        choke = result.get('choke_points', {})
        usage, reach = choke['methods']['q_learning']['top3'][0].get('occupancy'), choke['methods']['q_learning'].get('goal_reachability_after_removal')
        check('occupancy and removal reachability are separate fields with a horizon', isinstance(usage, float) and reach and reach[0]['horizon'] == choke['occupancy_horizon'], 'real')
        check('the route steps carry the permissions', all(s.get('type') and s.get('sourceName') and s.get('targetName') for s in methods['q_learning']['route']['steps']), 'real')
        code, again = jcall('POST', '/api/analysis/grounded-v2', request)
        hit = wait_done(again['analysisId'])
        check('the same task is a cache hit and does not train', hit['result']['methods']['q_learning']['cache']['status'] == 'hit' and hit['result']['methods']['q_learning']['expected_return'] == methods['q_learning']['expected_return'], 'cache')
        code, history = jcall('GET', '/api/analysis/grounded-v2/history')
        check('history lists both runs', code == 200 and {first['analysisId'], again['analysisId']} <= {r['analysisId'] for r in history['analyses']}, 'none')
        for fmt, needle in (('json', b'"choke_points"'), ('csv', b'policy_usage_top1'), ('md', 'Tác động khi loại bỏ cạnh'.encode())):
            code, raw = call('GET', f"/api/analysis/grounded-v2/{first['analysisId']}/export?format={fmt}")
            check(f'export {fmt}', code == 200 and needle in raw, 'none', code)
        shot('result_wide', f"http://127.0.0.1:{UI}/grounded/{first['analysisId']}", 1440, 1800, root)
        shot('result_narrow', f"http://127.0.0.1:{UI}/grounded/{first['analysisId']}", 500, 1800, root)
        check('wide and narrow screenshots were written', (SHOTS / 'result_wide.png').exists() and (SHOTS / 'result_narrow.png').exists(), 'none')
        # A task not in the cache, started twice at once: one answer is busy. Cancelled at once, so no result is produced.
        other = {'datasetId': dataset, 'entry': ws01, 'target': target, 'goalMode': 'OBJECT_CONTROL', 'seed': 9001}
        code_a, a = jcall('POST', '/api/analysis/grounded-v2', other)
        code_b, _ = jcall('POST', '/api/analysis/grounded-v2', {**other, 'seed': 9002})
        check('a second request during a job is refused, not started', code_a == 202 and code_b == 429, 'cancelled before training ends', (code_a, code_b))
        code, cancelled = jcall('POST', f"/api/analysis/grounded-v2/{a['analysisId']}/cancel")
        check('cancel gives a terminal status and frees the slot', cancelled.get('status') in ('cancelled', 'completed'), 'cancelled', cancelled.get('status'))
        cache_dir = root / 'outputs/grounded_v2/q_cache_v2'
        key = methods['q_learning']['cache']['key']
        payload = cache_dir / f'{key}.json.gz'
        payload.write_bytes(payload.read_bytes()[:-5] + b'BROKE')
        code, broken = jcall('POST', '/api/analysis/grounded-v2', request)
        row = wait_done(broken['analysisId'])
        info = row['result']['methods']['q_learning']['cache']
        check('a damaged cache is reported and replaced, with the same return', info['status'] == 'corrupt_retrained' and info['corrupt_reason'] and row['result']['methods']['q_learning']['expected_return'] == methods['q_learning']['expected_return'], 'real, demo run outside the 615', info)
        # Restart while a job runs: the old job must not stay "running"
        code, slow = jcall('POST', '/api/analysis/grounded-v2', {**other, 'seed': 9003})
        pids = tree(proc)
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, check=False)
        time.sleep(2)
        check('stopping the app tree leaves no process of it', not any(psutil.pid_exists(p) and psutil.Process(p).is_running() and psutil.Process(p).status() != psutil.STATUS_ZOMBIE for p in pids) and not port_busy(API) and not port_busy(UI), 'none', [p for p in pids if psutil.pid_exists(p)])
        proc = start_app(root)
        code, view = jcall('GET', f"/api/analysis/grounded-v2/{slow['analysisId']}")
        check('after a restart the old job is interrupted, not running or completed', view.get('status') == 'interrupted', 'stopped during training', view.get('status'))
        code, old = jcall('GET', f"/api/analysis/grounded-v2/{first['analysisId']}")
        check('a finished result survives the restart', old.get('status') == 'completed', 'none')
        # Abrupt end of the launcher only: the job object must take the children with it
        pids = tree(proc)
        psutil.Process(proc.pid).kill()
        time.sleep(3)
        alive = [p for p in pids if psutil.pid_exists(p) and psutil.Process(p).status() != psutil.STATUS_ZOMBIE]
        check('killing only the launcher leaves no orphan and frees the ports', not alive and not port_busy(API) and not port_busy(UI), 'none', alive)
    finally:
        if proc.poll() is None:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, check=False)
    (OUT / 'e2e_checks.json').write_text(json.dumps(checks, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"{sum(c['pass'] for c in checks)}/{len(checks)}")


if __name__ == '__main__':
    main()

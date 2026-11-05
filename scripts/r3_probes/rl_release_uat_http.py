"""rl_release_uat_v1 sections 5-7: end-to-end UAT over real HTTP. Never calls a service function.

    python scripts/r3_probes/rl_release_uat_http.py <label> <scratch_dir>

Starts the backend with the launcher's uvicorn command (run_app.py, minus --reload) in a clean data root under <scratch_dir>, runs every
check, stops what it started and writes release_uat_v1/uat_http_<label>.json. UAT results never feed the holdout or the thesis.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_final_integration_v1/release_uat_v1'
PORT, TAMPER_PORT = 8000, 8001
# ADSynth graphs only (TESTLAB.LOCALE). The 2026-10-27 lab ZIP is excluded: it is the A3 lab (329/340 objects shared with the A3 baseline).
PRIMARY = 'outputs/v2_2/graphs/seed2026102602/v22_dev_2026102602/converted/v22_dev_2026102602.zip'
SECONDARY = 'outputs/v2_1/graphs/seed2026102501/v21_dev_2026102501/converted/v21_dev_2026102501.zip'
ADMIN_Q, GOAL_Q, LOW_Q = 'WS-00000', 'ENTERPRISE ADMINS', 'DVILLAMAYOR00001'
SYN_START, SYN_GOAL = 'S-00060', 'ENTERPRISE ADMINS'
METHODS = ['q_learning', 'dijkstra', 'greedy']
VOLATILE = re.compile(r'(latency|_ram_|ram_bytes|seconds|wallSeconds|timings|created|createdAt|analysisId|stageHistory)', re.I)
LEAK = re.compile(r'Traceback|File "|[A-Za-z]:[\\/](Users|Program|Windows)|site-packages')
checks, runtime = [], []


def check(section, name, ok, detail=None):
    checks.append({'section': section, 'name': name, 'pass': bool(ok), 'detail': detail})
    print(('PASS ' if ok else 'FAIL ') + section + ' ' + name + ('' if ok else f'  -> {str(detail)[:220]}'), flush=True)
    return bool(ok)


def http(method, path, body=None, headers=None, port=PORT, timeout=120):
    conn = HTTPConnection('127.0.0.1', port, timeout=timeout)
    conn.request(method, path, body=body, headers=headers or {})
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, data


def jget(path, port=PORT):
    s, d = http('GET', path, port=port)
    return s, json.loads(d)


def jpost(path, obj, port=PORT):
    s, d = http('POST', path, json.dumps(obj).encode(), {'Content-Type': 'application/json'}, port=port)
    return s, json.loads(d)


def upload(data, name='upload.zip', port=PORT, path='/api/analysis/grounded-v2/upload'):
    s, d = http('POST', path, data, {'Content-Type': 'application/zip', 'X-Upload-Filename': quote(name)}, port=port)
    try:
        return s, json.loads(d)
    except ValueError:
        return s, d.decode('utf-8', 'replace')


def error_code(body):
    if isinstance(body, dict):
        for src in (body.get('error'), body.get('detail'), body):
            if isinstance(src, dict) and src.get('code'):
                return src['code']
    return None


def start(cmd, name, env, port, log):
    t = time.perf_counter()
    handle = open(log, 'wb')
    p = subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=handle, stderr=subprocess.STDOUT)
    health = None
    while time.perf_counter() - t < 60:
        try:
            health = http('GET', '/api/health', port=port, timeout=3)[0]
            if health == 200:
                break
        except OSError:
            time.sleep(0.1)
    runtime.append({'name': name, 'command': ' '.join(map(str, cmd)), 'pid': p.pid, 'port': port, 'cwd': str(ROOT),
                    'startup_seconds': round(time.perf_counter() - t, 2), 'health': health, 'data_root': env.get('RLADPATH_DATA_ROOT')})
    return p, handle


def stop(p, handle):
    p.terminate()
    try:
        p.wait(15)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(5)
    handle.close()
    runtime.append({'stopped_pid': p.pid, 'exit': p.returncode})


def workers(root):
    """Python processes of this UAT still alive (a worker's command line holds its run directory under the data root)."""
    ps = ('Get-CimInstance Win32_Process -Filter "Name=\'python.exe\'" | Where-Object { $_.CommandLine -like \'*grounded_analysis_v1*\' } '
          '| ForEach-Object { "$($_.ProcessId) $($_.CommandLine)" }')
    out = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout
    return [line for line in out.splitlines() if str(Path(root).name) in line or 'grounded_analysis_v1' in line]


def wait(aid, port=PORT, limit=900):
    began, seen = time.perf_counter(), []
    while time.perf_counter() - began < limit:
        s, row = jget(f'/api/analysis/grounded-v2/{aid}', port)
        p = row.get('progress') or {}
        mark = (row.get('status'), p.get('stage'), p.get('phase'))
        if not seen or seen[-1] != mark:
            seen.append(mark)
        if row.get('status') != 'running':
            return row, seen
        time.sleep(0.05)
    return row, seen


def flatten(obj, prefix=''):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f'{prefix}.{k}' if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(flatten(v, f'{prefix}[{i}]'))
    else:
        out[prefix] = obj
    return out


def stable(result):
    return {k: v for k, v in flatten(result).items() if not VOLATILE.search(k) and '.cache.status' not in k and 'corrupt_reason' not in k
            and not k.startswith('comparison.rows') and not k.startswith('comparison.strengths') and not k.startswith('comparison.limitations')}


def mkzip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for n, b in files.items():
            z.writestr(n, b)
    return buf.getvalue()


def find_node(dataset, q):
    s, e = jget(f'/api/analysis/grounded-v2/datasets/{dataset}/endpoints?q={quote(q)}')
    return next((n for n in e['nodes'] if n['name'].upper().startswith(q.upper())), None) if s == 200 else None


# ------------------------------------------------------------------------------------------------------------------------ sections
def research(tamper_port):
    sec = '6A'
    s, body = jget('/api/research/rl-final-results')
    check(sec, 'GET rl-final-results returns 200', s == 200, s)
    before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))['evidence']
    verified = body['metadata']['verifiedFiles']
    check(sec, f'{len(verified)} verified SHA match the locked evidence', all(before[p] == h for p, h in verified.items()) and len(verified) >= 4, verified)
    check(sec, 'methods hold exactly q_learning, dijkstra, greedy', list(body['methods']) == METHODS, list(body['methods']))
    check(sec, 'every comparison row has only the three methods', all(sorted(c['values']) == sorted(METHODS) for c in body['comparison'] + body['choke_points']['rows']))
    text = json.dumps({'m': body['methods'], 'c': body['comparison'], 'k': body['choke_points']['rows']})
    check(sec, 'default tables carry no BFS / DP / random key', not re.search(r'"[^"]*(bfs|exact_dp|oracle|random|weighted)[^"]*"\s*:', text, re.I))
    v = {m: body['methods'][m]['values']['expected_return'] for m in METHODS}
    check(sec, 'frozen return values', (round(v['q_learning'], 4), round(v['dijkstra'], 4), round(v['greedy'], 4)) == (50.5648, 37.7915, 42.8133), v)
    figures = body['metadata']['figures']
    ok = len(figures) == 9
    for f in figures:
        fs, fd = http('GET', f'/api/research/rl-final-results/figures/{f}')
        ok = ok and fs == 200 and fd[1:4] == b'PNG'
    check(sec, '9 figures reachable as PNG', ok, figures)
    check(sec, 'strengths and limitations are served', len(body['metadata']['strengths']) > 0 and len(body['metadata']['limitations']) > 0)
    s, body = jget('/api/research/rl-final-results', tamper_port)
    check(sec, 'wrong evidence SHA returns 409', s == 409, s)
    check(sec, 'wrong evidence SHA has code evidence_changed', error_code(body) == 'evidence_changed', body)


def analysis(zip_rel, start_q, goal_q, goal_mode, label, root, record):
    sec = '6B'
    data = (ROOT / zip_rel).read_bytes()
    s, up = upload(data, Path(zip_rel).name)
    check(sec, f'{label}: upload ZIP returns 201', s == 201, up if s != 201 else None)
    dataset = up.get('id') if isinstance(up, dict) else None
    s2, dup = upload(data, Path(zip_rel).name)
    check(sec, f'{label}: same ZIP again returns 409 with the existing datasetId', s2 == 409 and error_code(dup) == 'duplicate' and dup['detail']['datasetId'] == dataset, dup)
    s, ep = jget(f'/api/analysis/grounded-v2/datasets/{dataset}/endpoints')
    check(sec, f'{label}: endpoints lists nodes', s == 200 and ep['total'] > 0, ep.get('total'))
    a, b = find_node(dataset, start_q), find_node(dataset, goal_q)
    check(sec, f'{label}: start and goal exist', a and b, (a, b))
    req = {'datasetId': dataset, 'entry': a['id'], 'target': b['id'], 'goalMode': goal_mode}
    s, started = jpost('/api/analysis/grounded-v2', req)
    check(sec, f'{label}: POST analysis returns 202', s == 202, started)
    t = time.perf_counter()
    row, seen = wait(started['analysisId'])
    wall = time.perf_counter() - t
    record.update(dataset=dataset, req=req, states_polled=seen, stage_history=(row.get('progress') or {}).get('history'), first_row=row, wall_seconds=round(wall, 2))
    check(sec, f'{label}: job reaches completed', row['status'] == 'completed', row.get('error'))
    if row['status'] != 'completed':
        return None
    r = row['result']
    m = r['methods']
    check(sec, f'{label}: methods exactly three', list(m) == METHODS, list(m))
    check(sec, f'{label}: dijkstra variant static_fewest_hop_abort', m['dijkstra'].get('variant') == 'static_fewest_hop_abort', m['dijkstra'].get('variant'))
    check(sec, f'{label}: greedy variant topology_only_hop_greedy', m['greedy'].get('variant') == 'topology_only_hop_greedy', m['greedy'].get('variant'))
    md = r['metadata']
    check(sec, f'{label}: Q is C5 with 50,000 episodes', m['q_learning']['episodes'] == 50000 and md['config']['episodes'] == 50000
          and md['config']['hyperParameters']['epsilon_min'] == 0.4 and md['config']['hyperParameters']['exploration'] == 'count_based')
    check(sec, f'{label}: metadata has reward, config hash, seed, manifest', md['reward']['profile'] == 'reward_profile_rigaki_goel_v1' and len(md['config']['sha256']) == 64
          and isinstance(md['seed'], int) and len(md['manifest']['sha256']) == 64)
    for k in METHODS:
        x = m[k]
        expect = 100 * x['p_goal'] - 50 * x['p_detected'] - x['expected_actions']
        check(sec, f'{label}: {k} return identity (100·P(goal) − 50·P(det) − E[actions])', abs(expect - x['expected_return']) < 1e-6, (expect, x['expected_return']))
    ch = r['choke_points']
    good = all(len(c['top3']) == 3 and all({'actionId', 'type', 'sourceName', 'targetName', 'edgeKey', 'padding'} <= set(e) for e in c['top3'])
               and sum(e['padding'] for e in c['top3']) == c['padded'] for c in ch['methods'].values())
    check(sec, f'{label}: choke top-3 schema and padding flags', good and sorted(ch['methods']) == sorted(METHODS), ch.get('status'))
    check(sec, f'{label}: choke status complete', ch['status'] == 'complete', ch.get('reason'))
    hist = [h['stage'] for h in md.get('stageHistory') or []]
    check(sec, f'{label}: stage history is recorded', hist[:1] == ['loading_dataset'] and hist[-1] == 'completed' and {'building_env', 'evaluating', 'ranking_choke'} <= set(hist), hist)
    check(sec, f'{label}: not thesis evidence, not holdout', md['thesisEvidence'] is False and md['holdoutIncluded'] is False)
    return row


def cache(row, req, root):
    sec = '6C'
    first = row['result']
    check(sec, 'clean data root: first run is a cache miss', first['methods']['q_learning']['cache']['status'] == 'miss', first['methods']['q_learning']['cache'])
    s, st = jpost('/api/analysis/grounded-v2', req)
    second, _ = wait(st['analysisId'])
    check(sec, 'second run is a cache hit', second['result']['methods']['q_learning']['cache']['status'] == 'hit')
    a, b = stable(first), stable(second['result'])
    diff = {k: (a.get(k), b.get(k)) for k in set(a) | set(b) if a.get(k) != b.get(k)}
    check(sec, f'hit equals miss on {len(a)} non-timing fields', not diff, diff)
    key = first['methods']['q_learning']['cache']['key']
    cdir = Path(root) / 'outputs/grounded_v2/q_cache'
    data, meta = cdir / f'{key}.json.gz', cdir / f'{key}.meta.json'
    raw = bytearray(data.read_bytes())
    raw[-5] ^= 0xFF
    data.write_bytes(bytes(raw))
    s, st = jpost('/api/analysis/grounded-v2', req)
    third, _ = wait(st['analysisId'])
    c = third['result']['methods']['q_learning']['cache'] if third['status'] == 'completed' else {}
    check(sec, 'wrong cache SHA: refused and retrained', c.get('status') == 'corrupt_retrained' and c.get('corrupt_reason') == 'sha256_mismatch', third.get('error') or c)
    check(sec, 'retrained result equals the original', stable(third['result']) == a if third['status'] == 'completed' else False)
    bad = b'not gzip at all'
    data.write_bytes(bad)
    record = json.loads(meta.read_text(encoding='utf-8'))
    meta.write_text(json.dumps({**record, 'bytes': len(bad), 'sha256': hashlib.sha256(bad).hexdigest()}), encoding='utf-8')
    s, st = jpost('/api/analysis/grounded-v2', req)
    fourth, _ = wait(st['analysisId'])
    c = fourth['result']['methods']['q_learning']['cache'] if fourth['status'] == 'completed' else {}
    check(sec, 'wrong cache schema with a valid hash: refused and retrained', c.get('status') == 'corrupt_retrained' and c.get('corrupt_reason') == 'payload_unreadable', fourth.get('error') or c)
    logs = list((Path(root) / 'outputs/grounded_v2/analyses').rglob('worker.log'))
    check(sec, 'no traceback in any worker log', not any(b'Traceback' in p.read_bytes() for p in logs), len(logs))
    return second


def history_export(row, phase):
    sec = '6D'
    aid = row['analysisId']
    s, h = jget('/api/analysis/grounded-v2/history')
    item = next((x for x in h['analyses'] if x['analysisId'] == aid), None)
    check(sec, f'{phase}: history contains the run with three returns', s == 200 and item and sorted(item['returns']) == sorted(METHODS) and item['status'] == 'completed', item)
    s, again = jget(f'/api/analysis/grounded-v2/{aid}')
    check(sec, f'{phase}: reopening returns the same result', s == 200 and again['result'] == row['result'])
    out = {}
    for fmt in ('json', 'csv', 'md'):
        s, d = http('GET', f'/api/analysis/grounded-v2/{aid}/export?format={fmt}')
        out[fmt] = d
        check(sec, f'{phase}: export {fmt} returns 200', s == 200 and len(d) > 0, s)
    check(sec, f'{phase}: JSON export equals the response', json.loads(out['json']) == row['result'])
    rows = list(csv.reader(io.StringIO(out['csv'].decode('utf-8'))))
    ret = next((r for r in rows if r and r[0] == 'expected_return'), None)
    v = row['result']['methods']
    ok = ret is not None and all(math.isclose(float(ret[2 + i].replace(',', '.')), v[m]['expected_return'], rel_tol=1e-3) for i, m in enumerate(METHODS))
    check(sec, f'{phase}: CSV return values match the response', ok, ret)
    md = out['md'].decode('utf-8')
    check(sec, f'{phase}: Markdown names all methods and the not-thesis notice', all(v[m]['label'] in md for m in METHODS) and 'không phải bằng chứng luận văn' in md)
    return out


def failures(dataset, row, low, tamper_port):
    sec = '7'

    def err(name, status, body, want_status, want_code):
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        check(sec, f'{name}: HTTP {want_status}', status == want_status, (status, text[:200]))
        check(sec, f'{name}: stable code {want_code}', error_code(body) == want_code, (error_code(body), text[:200]))
        check(sec, f'{name}: no traceback or path', not LEAK.search(text), text[:300])

    s, b = upload(b'PK\x03\x04 truncated', 'broken.zip')
    err('1 corrupt ZIP', s, b, 422, 'invalid_zip')
    s, b = upload(mkzip({'../evil_users.json': b'{"data":[],"meta":{"type":"users","count":0,"version":6}}'}), 'traversal.zip')
    err('2 traversal ZIP', s, b, 422, 'invalid_zip')
    s, b = upload(mkzip({'readme.txt': b'no json'}), 'nojson.zip')
    err('3 ZIP without SharpHound JSON', s, b, 422, 'invalid_zip')
    s, b = upload(b'x' * 4096, 'big.zip', port=tamper_port)
    err('4 file over the size limit', s, b, 413, 'zip_too_large')
    g = row['result']['metadata']['task']
    s, b = jpost('/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': 'NOPE', 'target': g['target']})
    err('5 start does not exist', s, b, 422, 'bad_endpoints')
    s, b = jpost('/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': g['entry'], 'target': 'NOPE'})
    err('6 goal does not exist', s, b, 422, 'bad_endpoints')
    s, st = jpost('/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': low['id'], 'target': g['target'], 'goalMode': 'OBJECT_CONTROL'})
    if 'analysisId' not in st:
        print('START REFUSED', s, st, low, flush=True)
    r, _ = wait(st['analysisId'])
    check(sec, '7 no path: job ends failed, not completed', r['status'] == 'failed', r['status'])
    err('7 no path', 200, r, 200, 'no_path')
    s, st = jpost('/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': g['entry'], 'target': g['target'], 'goalMode': 'REPLICATION_REACHED'})
    r, _ = wait(st['analysisId'])
    check(sec, '7b goal mode invalid for target: job ends failed', r['status'] == 'failed', r['status'])
    err('7b goal mode invalid for target', 200, r, 200, 'invalid_goal')
    s, b = jget('/api/analysis/grounded-v2/' + 'a' * 32)
    err('12 unknown analysisId', s, b, 404, 'analysis_not_found')
    s, b = jget('/api/analysis/grounded-v2/not-an-id')
    err('12b malformed analysisId', s, b, 404, 'analysis_not_found')
    s, b = http('GET', f"/api/analysis/grounded-v2/{row['analysisId']}/export?format=pickle")
    err('13 bad export format', s, json.loads(b), 422, 'bad_export_format')
    s, b = jget('/api/analysis/grounded-v2/datasets/NOPE/endpoints')
    err('14 unknown dataset', s, b, 404, 'dataset_not_found')
    s, b = jpost('/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': g['entry'], 'target': g['target'], 'seed': 103})
    err('15 holdout seed', s, b, 422, 'holdout_seed')


def main(label, scratch):
    scratch = Path(scratch)
    root, troot = scratch / f'{label}_root', scratch / f'{label}_tamper_root'
    for p in (root, troot):
        shutil.rmtree(p, ignore_errors=True)
        p.mkdir(parents=True)
    base = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONIOENCODING': 'utf-8'}
    uv = [sys.executable, '-m', 'uvicorn', 'rladpath.api.main:app', '--app-dir', 'src', '--host', '127.0.0.1']
    env = {**base, 'RLADPATH_DATA_ROOT': str(root)}
    tenv = {**base, 'RLADPATH_DATA_ROOT': str(troot)}
    backend = start([*uv, '--port', str(PORT)], 'backend', env, PORT, scratch / f'{label}_backend.log')
    tamper = start([sys.executable, 'scripts/r3_probes/rl_release_uat_tamper_server.py', str(TAMPER_PORT), str(scratch)], 'tamper_backend', tenv, TAMPER_PORT, scratch / f'{label}_tamper.log')
    record, record2 = {}, {}
    try:
        research(TAMPER_PORT)
        row = analysis(PRIMARY, ADMIN_Q, GOAL_Q, 'OBJECT_CONTROL', 'primary ZIP', root, record)
        row2 = analysis(SECONDARY, SYN_START, SYN_GOAL, 'OBJECT_CONTROL', 'second ZIP', root, record2)
        if row:
            cache(row, record['req'], root)
            before = history_export(row, 'before restart')
            low = find_node(record['dataset'], LOW_Q)
            failures(record['dataset'], row, low, TAMPER_PORT)
            stop(*backend)
            backend = start([*uv, '--port', str(PORT)], 'backend_restarted', env, PORT, scratch / f'{label}_backend2.log')
            after = history_export(row, 'after restart')
            check('6D', 'exports are byte-identical after the restart', all(before[k] == after[k] for k in before))
        # 11: job timeout, on the backend whose limit is 0.3 s
        stop(*tamper)
        shutil.rmtree(troot, ignore_errors=True)
        shutil.copytree(root, troot)
        tamper = start([sys.executable, 'scripts/r3_probes/rl_release_uat_tamper_server.py', str(TAMPER_PORT), str(scratch)], 'tamper_backend_2', tenv, TAMPER_PORT, scratch / f'{label}_tamper2.log')
        if row2:
            shutil.rmtree(troot / 'outputs/grounded_v2/q_cache', ignore_errors=True)
            s, st = jpost('/api/analysis/grounded-v2', record2['req'], TAMPER_PORT)
            r, _ = wait(st['analysisId'], TAMPER_PORT, limit=25)
            check('7', '11 job timeout: status is not left running or completed', r['status'] in ('failed', 'interrupted'), r['status'])
            check('7', '11 job timeout: stable code timeout', error_code(r) == 'timeout', r.get('error'))
            check('7', '11 job timeout: no traceback or path', not LEAK.search(json.dumps(r.get('error') or {}, ensure_ascii=False)))
            time.sleep(1.0)
            check('7', '11 job timeout: worker process is gone', not workers(troot), workers(troot))
        # 16 / 17: a worker that dies, with the API alive and across an API restart
        if row2:
            shutil.rmtree(root / 'outputs/grounded_v2/q_cache', ignore_errors=True)
            s, st = jpost('/api/analysis/grounded-v2', record2['req'])
            pid = json.loads((root / 'outputs/grounded_v2/analyses' / st['analysisId'] / 'worker.json').read_text(encoding='utf-8'))['pid']
            subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)
            r, _ = wait(st['analysisId'], limit=20)
            check('7', '16 worker dies: job ends failed, not completed', r['status'] == 'failed', r['status'])
            check('7', '16 worker dies: stable code worker_crashed', error_code(r) == 'worker_crashed', r.get('error'))
            s, st = jpost('/api/analysis/grounded-v2', record2['req'])
            stop(*backend)
            pid = json.loads((root / 'outputs/grounded_v2/analyses' / st['analysisId'] / 'worker.json').read_text(encoding='utf-8'))['pid']
            subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)
            backend = start([*uv, '--port', str(PORT)], 'backend_restarted_2', env, PORT, scratch / f'{label}_backend3.log')
            r, _ = wait(st['analysisId'], limit=20)
            check('7', '17 worker dies during an API restart: not left running', r['status'] == 'interrupted', r['status'])
            check('7', '17 worker dies during an API restart: stable code interrupted', error_code(r) == 'interrupted', r.get('error'))
        if row2:
            (scratch / f'{label}_second_result.json').write_text(json.dumps({**row2['result']}, ensure_ascii=False, indent=1), encoding='utf-8')
            (scratch / f'{label}_primary_result.json').write_text(json.dumps(record['first_row']['result'] if row else {}, ensure_ascii=False, indent=1), encoding='utf-8')
    finally:
        stop(*backend)
        stop(*tamper)
        left = workers(root)
        for line in left:
            subprocess.run(['taskkill', '/F', '/PID', line.split()[0]], capture_output=True)
        checks.append({'section': '13', 'name': 'no orphan worker after the UAT', 'pass': not left, 'detail': left})
    fails = [c for c in checks if not c['pass']]
    summary = {'label': label, 'taken': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'total': len(checks), 'passed': len(checks) - len(fails), 'failed': len(fails),
               'runtime': runtime, 'checks': checks,
               'primary': {k: v for k, v in record.items() if k != 'first_row'}, 'secondary': {k: v for k, v in record2.items() if k != 'first_row'},
               'metrics': {n: {m: {k: x['first_row']['result']['methods'][m].get(k) for k in ('expected_return', 'p_goal', 'p_detected', 'expected_actions', 'training_seconds', 'cold_latency_s', 'warm_latency_s', 'serving_ram_bytes')}
                               for m in METHODS} for n, x in (('primary', record), ('second', record2)) if x.get('first_row', {}).get('result')}}
    (OUT / f'uat_http_{label}.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(f"{label}: {summary['passed']}/{summary['total']} passed, {summary['failed']} failed")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))

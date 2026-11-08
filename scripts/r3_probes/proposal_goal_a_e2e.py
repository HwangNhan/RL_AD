"""Goal A in the real app on Windows, with no training (the user asked for no further training in this round).

    python scripts/r3_probes/proposal_goal_a_e2e.py

Temporary data root; the synthetic upload (not A3). Checks the goal selector contract, the refusal paths of goal A on this upload
(goal A is unreachable there within 8 steps, goal_audit.json), that nothing trained, the checked goal-A results on the final pages,
a forced 390 px width, and that stopping the app leaves no process. Results: outputs/review3/proposal_alignment_final_v1/e2e_goal_a_checks.json
"""
import csv
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/r3_probes'))
import rl_final_e2e as e2e  # noqa: E402
import rl_final_ui_check as ui  # noqa: E402

OUT = ROOT / 'outputs/review3/proposal_alignment_final_v1'
SHOTS = OUT / 'e2e_screenshots'
checks = []


def check(name, ok, training='none', detail=''):
    checks.append({'check': name, 'pass': bool(ok), 'training': training, 'detail': str(detail)[:300]})
    print(('PASS ' if ok else 'FAIL ') + name + (f' :: {detail}' if not ok else ''), flush=True)


def dom(url, profile, ready):
    done = subprocess.run(['node', str(ROOT / 'scripts/r3_probes/cdp_dom.mjs'), url, str(profile), ready], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120, check=False)
    return done.stdout


def files_under(path):
    return sorted(p.relative_to(path).as_posix() for p in Path(path).rglob('*') if p.is_file()) if Path(path).exists() else []


def main():
    with open(OUT / 'RL_STRENGTHS_GOAL_A.csv', encoding='utf-8') as handle:
        wins = sum(1 for _ in csv.DictReader(handle))
    with open(OUT / 'FULL_COMPARISON_GOAL_A.csv', encoding='utf-8') as handle:
        rows = sum(1 for _ in csv.DictReader(handle))
    SHOTS.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix='rlga'))
    proc = e2e.start_app(temp)
    pids = e2e.tree(proc)
    try:
        code, body = e2e.jcall('GET', '/api/research/proposal-alignment')
        check('goal-A endpoint serves the checked results', code == 200 and body['goalMode'] == 'DOMAIN_ADMIN_PRIVILEGE' and len(body['wins']) == wins and len(body['comparison']) == rows, detail=(code, str(body)[:120]))
        code, b_body = e2e.jcall('GET', '/api/research/rl-final-completion')
        check('goal-B results stay available apart', code == 200 and len(b_body['wins']) == 21, detail=code)

        code, up = e2e.jcall('POST', '/api/analysis/grounded-v2/upload', e2e.ZIP.read_bytes(), {'Content-Type': 'application/zip', 'X-Upload-Filename': e2e.ZIP.name})
        dataset = up.get('id') if isinstance(up, dict) else None
        check('synthetic upload accepted', code == 201 and dataset, detail=code)
        _, points = e2e.jcall('GET', f'/api/analysis/grounded-v2/datasets/{dataset}/endpoints?q=')
        nodes = {n['name']: n['id'] for n in points['nodes']}
        alice, ws01, da = nodes['ALICE@RLTEST.LOCAL'], nodes['WS01.RLTEST.LOCAL'], nodes['DOMAIN ADMINS@RLTEST.LOCAL']
        other_group = next(i for n, i in nodes.items() if n.startswith('PRIVILEGE MANAGEMENT'))
        for label, entry in (('ALICE', alice), ('WS01', ws01)):
            code, started = e2e.jcall('POST', '/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': entry, 'target': da, 'goalMode': 'DOMAIN_ADMIN_PRIVILEGE'})
            row = e2e.wait_done(started['analysisId'], 120) if code == 202 else {'status': 'refused_at_request', 'error': started}
            error = json.dumps(row.get('error') or row.get('detail') or row, ensure_ascii=False)
            check(f'{label} -> Domain Admins, goal A: ends with no_path (no account path within 8 steps), never completed', row.get('status') != 'completed' and 'no_path' in error, detail=error[:250])
        code, started = e2e.jcall('POST', '/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': alice, 'target': other_group, 'goalMode': 'DOMAIN_ADMIN_PRIVILEGE'})
        row = e2e.wait_done(started['analysisId'], 120) if code == 202 else {'status': 'refused_at_request', 'error': started}
        error = json.dumps(row.get('error') or row, ensure_ascii=False)
        check('goal A on a group that is not RID 512 is refused as invalid_goal', row.get('status') != 'completed' and 'invalid_goal' in error, detail=error[:250])
        code, bad = e2e.jcall('POST', '/api/analysis/grounded-v2', {'datasetId': dataset, 'entry': alice, 'target': da, 'goalMode': 'DOMAIN_ADMIN'})
        check('an unknown goal mode is refused at the request (422)', code == 422, detail=code)
        trained = [f for f in files_under(temp) if 'q_cache' in f]
        check('no Q-table was trained or cached in this check', not trained, detail=trained[:5])
        _, history = e2e.jcall('GET', '/api/analysis/grounded-v2/history')
        modes = {r.get('goalMode') for r in history.get('analyses', [])}
        check('history records the goal mode of each request', 'DOMAIN_ADMIN_PRIVILEGE' in modes, detail=modes)

        base = f'http://127.0.0.1:{e2e.UI}'
        page = dom(f'{base}/rl-final-results', temp / 'edge1', '[data-testid="completion-full-B"] table')
        table = ui.wins_table(page)
        check('final page: one row per confirmed goal-A advantage', table.count('data-outcome="q_wins"') == wins, detail=table.count('data-outcome="q_wins"'))
        check('final page: the advantages are labelled goal A', 'Goal A: đạt quyền Domain Admin trong mô hình' in page)
        check('final page: no loss or unconfirmed text in the advantages table', not re.search('Chưa đạt|Baseline có lợi thế|Q thua|Chưa xác nhận', table))
        check('final page: goal-A cards come first; goal-B cards are labelled and sit in the details', 0 <= page.find('goal-a-summary') < page.find('goal-b-registered') and 'Return 63,75' in page, detail=(page.find('goal-a-summary'), page.find('goal-b-registered')))
        check('final page: full goal-A table and goal-B table stay in the details', 'Toàn bộ so sánh goal A' in page and 'Toàn bộ so sánh goal B' in page and 'Chưa đạt luật' in page)
        # The goal selector appears only after an upload in the page; its options and labels are covered by frontend/src/test/goal-a.test.tsx.
        # `msedge --screenshot` and `--dump-dom` returned nothing after the Edge update of 2026-11-06, so the 390 px probe (CDP) also writes the screenshots.
        probe = subprocess.run(['node', str(ROOT / 'scripts/r3_probes/rl_final_narrow_probe.mjs'), base, str(temp / 'edge4'), str(SHOTS)], capture_output=True, text=True, encoding='utf-8', timeout=180, check=False)
        pages = json.loads(probe.stdout.strip().splitlines()[-1]) if probe.stdout.strip() else []
        check('390 px: pages load, no sideways page scroll, every table in its scroller', len(pages) == 2 and all(p['loaded'] and not p['overflow'] and p['tables'] == p['tablesInScroller'] and not p['outsideViewport'] for p in pages), detail=pages)
    finally:
        pids = list(dict.fromkeys(pids + e2e.tree(proc)))
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, check=False)
        time.sleep(2)
    alive = [p for p in pids if psutil.pid_exists(p)]
    check('stopping the app leaves no process of it', not alive, detail=alive)
    shutil.rmtree(temp, ignore_errors=True)
    (OUT / 'e2e_goal_a_checks.json').write_text(json.dumps(checks, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"{sum(c['pass'] for c in checks)}/{len(checks)}")


if __name__ == '__main__':
    main()

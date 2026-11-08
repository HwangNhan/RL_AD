"""The official-results pages in the real app and a real browser. Nothing is trained; the data root is temporary.

    python scripts/r3_probes/rl_final_ui_check.py

Results: outputs/review3/rl_final_completion_v1/ui_official_checks.json and e2e_screenshots/official_*.png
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
import urllib.request

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/r3_probes'))
import rl_final_e2e as e2e  # noqa: E402

OUT = e2e.OUT
TITLE = 'Các chỉ số RL có lợi thế đã được xác nhận'
checks = []


def check(name, ok, detail=''):
    checks.append({'check': name, 'pass': bool(ok), 'training': 'none', 'detail': str(detail)[:300]})
    print(('PASS ' if ok else 'FAIL ') + name + (f' :: {detail}' if not ok else ''), flush=True)


def dom(url, profile):
    done = subprocess.run([e2e.EDGE, '--headless=new', '--disable-gpu', '--no-first-run', f'--user-data-dir={profile}', '--window-size=1500,1100', '--virtual-time-budget=12000', '--dump-dom', url],
                          capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120, check=False)
    return done.stdout


def wins_table(html):
    match = re.search(rf'<table[^>]*aria-label="{TITLE}".*?</table>', html, re.S)
    return match.group(0) if match else ''


def main():
    with open(OUT / 'RL_STRENGTHS.csv', encoding='utf-8') as handle:
        expected = sum(1 for _ in csv.DictReader(handle))
    with open(OUT / 'FULL_COMPARISON.csv', encoding='utf-8') as handle:
        full_rows = sum(1 for _ in csv.DictReader(handle))
    temp = Path(tempfile.mkdtemp(prefix='rlui'))
    proc = e2e.start_app(temp)
    pids = e2e.tree(proc)
    try:
        with urllib.request.urlopen(e2e.BASE + '/api/research/rl-final-completion', timeout=30) as response:
            body = json.load(response)
        check('the endpoint serves the checked results', response.status == 200 and len(body['wins']) == expected and len(body['comparison']) == full_rows, (len(body['wins']), len(body['comparison'])))
        base = f'http://127.0.0.1:{e2e.UI}'
        final_page = dom(f'{base}/rl-final-results', temp / 'edge1')
        table = wins_table(final_page)
        check('final results page: the title and one row per confirmed advantage', table.count('data-outcome="q_wins"') == expected, table.count('data-outcome="q_wins"'))
        check('final results page: the old cold-latency advantage is not in the table', 'khởi động lạnh' not in table)
        check('final results page: no loss or unconfirmed text in the table', not re.search('Chưa đạt|Baseline có lợi thế|Q thua|Chưa xác nhận', table))
        check('final results page: the table does not claim to be everything', 'không phải toàn bộ kết quả' in final_page)
        check('final results page: the full comparison stays in the details', 'Toàn bộ so sánh của đợt tái lập' in final_page and 'Chưa đạt luật' in final_page)
        strengths = dom(f'{base}/rl-training-evidence?tab=strengths', temp / 'edge2')
        check('strengths tab: the same rows', wins_table(strengths).count('data-outcome="q_wins"') == expected, wins_table(strengths).count('data-outcome="q_wins"'))
        holdout = dom(f'{base}/rl-training-evidence?tab=holdout', temp / 'edge3')
        check('holdout tab: the registered table stays, with the measurement note', 'holdout-measure-note' in holdout)
        e2e.shot('official_wide', f'{base}/rl-final-results', 1500, 1400, temp / 'shot1')
        e2e.shot('official_narrow', f'{base}/rl-final-results', 400, 1400, temp / 'shot2')
        check('wide and narrow screenshots were written', (e2e.SHOTS / 'official_wide.png').exists() and (e2e.SHOTS / 'official_narrow.png').exists())
        probe = subprocess.run(['node', str(ROOT / 'scripts/r3_probes/rl_final_narrow_probe.mjs'), base, str(temp / 'edge4'), str(e2e.SHOTS)], capture_output=True, text=True, encoding='utf-8', timeout=120, check=False)
        pages = json.loads(probe.stdout.strip().splitlines()[-1]) if probe.stdout.strip() else []
        check('390 px: both pages loaded at the forced width', len(pages) == 2 and all(p['loaded'] and p['innerWidth'] == 390 for p in pages), probe.stdout[:200] + probe.stderr[:200])
        check('390 px: the page itself does not scroll sideways', len(pages) == 2 and not any(p['overflow'] for p in pages), pages)
        check('390 px: every table sits in its scrolling container', len(pages) == 2 and all(p['tables'] > 0 and p['tables'] == p['tablesInScroller'] for p in pages), pages)
        check('390 px: nothing outside the tables crosses the screen edge', len(pages) == 2 and not any(p['outsideViewport'] for p in pages), pages)
        check('390 px: only table containers and the tab strip scroll sideways', len(pages) == 2 and not [x for p in pages for x in p['sidewaysScrollers'] if '[tablist]' not in x], pages)
    finally:
        pids = list(dict.fromkeys(pids + e2e.tree(proc)))
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, check=False)
        time.sleep(2)
    alive = [p for p in pids if psutil.pid_exists(p)]
    check('stopping the app leaves no process of it', not alive, alive)
    shutil.rmtree(temp, ignore_errors=True)
    (OUT / 'ui_official_checks.json').write_text(json.dumps(checks, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"{sum(c['pass'] for c in checks)}/{len(checks)}")


if __name__ == '__main__':
    main()

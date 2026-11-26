"""Headless Edge (CDP) check: Research page (descriptive table + supplementary curves) at 1440/390 px, presentation slides,
and one saved demo result (read-only). usage: python browser_check.py <ui_base> <demo_id> <out_dir>"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'outputs/review3/rl_goal_a_v4_correction_v1/scripts'))
from uat_browser import VERDICT, Session  # noqa: E402

ERRORS = ("window.__uatErrors=[];addEventListener('error',e=>window.__uatErrors.push('error: '+(e.message||e.type)));"
          "addEventListener('unhandledrejection',e=>window.__uatErrors.push('unhandledrejection: '+String(e.reason&&e.reason.message||e.reason)));")
SPECULATIVE = r'hội tụ|tối ưu|ổn định tuyệt đối|ước tính|có lẽ|chắc chắn|615/615 tái lập'
STATE = """JSON.stringify({desc:!!document.querySelector('[data-testid=descriptive-table]'),
  descProfiles:[...document.querySelectorAll('[data-testid=descriptive-table] tbody tr')].map(r=>r.dataset.profile),
  learning:!!document.querySelector('[data-testid=learning-section]'),
  label:(document.querySelector('[data-testid=learning-label]')||{}).textContent||null,
  summary:(document.querySelector('[data-testid=repro-summary]')||{}).textContent||null,
  reproRows:document.querySelectorAll('[data-testid=repro-table] tbody tr').length,
  charts:['chart-train-reward','chart-expected-return','chart-p-goal','chart-dp-gap'].map(id=>{const f=document.querySelector('[data-testid='+id+']');
    return {id,svg:!!(f&&f.querySelector('svg')),series:f?f.querySelectorAll('g[data-series]').length:0,points:f?f.querySelectorAll('circle').length:0,
            w:f?Math.round(f.querySelector('svg').getBoundingClientRect().width):0}}),
  sw:document.documentElement.scrollWidth,iw:window.innerWidth,errors:window.__uatErrors||[]})"""


def main(base, demo_id, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    s = Session(out)
    report = {}
    try:
        s.cdp.send('Page.addScriptToEvaluateOnNewDocument', {'source': ERRORS}, session=s.s)
        for w, h in ((1440, 1000), (390, 844)):
            s.size(w, h)
            s.go(base + '/rl-final-results', 1.0)
            s.wait("!!document.querySelector('[data-testid=learning-section]')||!!document.querySelector('[data-testid=learning-unavailable]')", 40)
            st = json.loads(s.js(STATE))
            text = s.js("document.querySelector('main').innerText")
            st['verdict_hits'] = re.findall(VERDICT[1:-2], text, re.I)
            st['speculative_hits'] = re.findall(SPECULATIVE, text, re.I)
            st['no_overflow'] = st['sw'] <= st['iw'] + 1
            report[f'research_{w}'] = st
            s.js("document.querySelector('[data-testid=descriptive-section]').scrollIntoView()")
            time.sleep(.4)
            s.shot(f'research_descriptive_{w}.png')
            s.js("document.querySelector('[data-testid=learning-section]').scrollIntoView()")
            time.sleep(.4)
            s.shot(f'research_learning_{w}.png')
            s.js("document.querySelector('[data-testid=chart-expected-return]').scrollIntoView()")
            time.sleep(.4)
            s.shot(f'research_charts_{w}.png')
        s.size(1440, 900)
        s.go(base + '/rl-final-results/presentation', 1.5)
        s.wait("!!document.querySelector('[data-testid=presentation]')", 30)
        titles = []
        for _ in range(12):
            titles.append(s.js("(document.querySelector('[data-testid=presentation] h2')||document.querySelector('[data-testid=presentation]')).textContent.slice(0,80)"))
            body = s.js("(document.querySelector('[data-testid=slide-body]')||{}).textContent||''")
            if 'Bằng chứng bổ sung' in titles[-1] or 'Thống kê mô tả' in titles[-1]:
                s.shot(f'slide_{len(titles)}.png')
            if re.search(VERDICT[1:-2], body, re.I):
                report.setdefault('slide_verdict_hits', []).append(len(titles))
            s.key('ArrowRight')
        report['presentation'] = {'slides_seen': titles, 'counter': s.js("(document.querySelector('[data-testid=slide-counter]')||{}).textContent")}
        s.go(base + f'/grounded/{demo_id}', 2.0)
        s.wait("!!document.querySelector('[data-testid=demo-graph] canvas')", 40)
        report['demo'] = json.loads(s.js("""JSON.stringify({canvas:!!document.querySelector('[data-testid=demo-graph] canvas'),
          status:(document.querySelector('[data-testid=demo-result] [role=status]')||{}).textContent||null,errors:window.__uatErrors||[]})"""))
        s.shot('demo_saved_result_1440.png')
    finally:
        s.close()
    (out / 'browser_check.json').write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=1, ensure_ascii=False)[:5000])


if __name__ == '__main__':
    main(*sys.argv[1:4])

"""Browser-driven demo UAT of /grounded via Edge/CDP: upload -> endpoints -> run -> complete -> export -> cache hit -> 390px.

Real browser, real server, synthetic SharpHound-shaped ZIP (not a real AD capture). usage:
  python scripts/r3_probes/v4_browser_demo_uat.py <base_url> <zip_path> <entry> <target> <out_dir>
"""
import base64
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'


def browser_path():
    for p in (EDGE, CHROME):
        if Path(p).is_file():
            return p
    raise SystemExit('no browser')


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, max_size=None, timeout=180)
        self._id = 0

    def screenshot(self, path, session):
        try:
            data = self.send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False}, session=session).get('data')
            if data:
                Path(path).write_bytes(base64.b64decode(data))
                return True
        except Exception:
            pass
        return False

    def send(self, method, params=None, session=None):
        self._id += 1
        msg = {'id': self._id, 'method': method, 'params': params or {}}
        if session:
            msg['sessionId'] = session
        self.ws.send(json.dumps(msg))
        while True:
            d = json.loads(self.ws.recv())
            if d.get('id') == self._id:
                if 'error' in d:
                    raise RuntimeError(f'{method}: {d["error"]}')
                return d.get('result', {})

    def evaluate(self, expr, session, by_value=True):
        r = self.send('Runtime.evaluate', {'expression': expr, 'returnByValue': by_value,
                                            'awaitPromise': True}, session=session)
        if 'exceptionDetails' in r:
            raise RuntimeError(f'JS: {r["exceptionDetails"].get("text")}')
        return r['result'].get('value') if by_value else r['result']


def main(base_url, zip_path, entry, target, out_dir):
    out = Path(out_dir)
    (out / 'demo_browser').mkdir(parents=True, exist_ok=True)
    pdir = tempfile.mkdtemp(prefix='edge_demo_')
    proc = subprocess.Popen([browser_path(), '--headless=new', '--disable-gpu', '--no-first-run',
                             '--no-default-browser-check', f'--user-data-dir={pdir}', '--remote-debugging-port=9223',
                             'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = {'base_url': base_url, 'zip': zip_path, 'entry': entry, 'target': target}
    try:
        ver = None
        for _ in range(40):
            try:
                ver = json.loads(urllib.request.urlopen('http://127.0.0.1:9223/json/version', timeout=1).read()); break
            except OSError:
                time.sleep(0.25)
        cdp = CDP(ver['webSocketDebuggerUrl'])
        t = cdp.send('Target.createTarget', {'url': 'about:blank'})['targetId']
        s = cdp.send('Target.attachToTarget', {'targetId': t, 'flatten': True})['sessionId']
        cdp.send('Page.enable', session=s); cdp.send('Runtime.enable', session=s); cdp.send('DOM.enable', session=s)
        cdp.send('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False}, session=s)
        cdp.send('Page.navigate', {'url': base_url.rstrip('/') + '/grounded'}, session=s)
        time.sleep(2.5)

        # upload via real file input (resolve a fresh objectId each attempt; nodeIds can go stale)
        last = None
        for _ in range(8):
            try:
                obj = cdp.send('Runtime.evaluate', {'expression': "document.querySelector('input[aria-label=\"ZIP SharpHound\"]')"},
                               session=s)['result'].get('objectId')
                if obj:
                    cdp.send('DOM.setFileInputFiles', {'files': [str(Path(zip_path).resolve())], 'objectId': obj}, session=s)
                    last = None
                    break
            except RuntimeError as e:
                last = e
            time.sleep(0.5)
        if last:
            raise last
        # wait for dataset SHA + selects
        dataset_sha = None
        for _ in range(40):
            dataset_sha = cdp.evaluate("(document.body.innerText.match(/Dataset SHA-256:\\s*([0-9a-f]{64})/)||[])[1]||''", s)
            if dataset_sha:
                break
            time.sleep(0.5)
        report['upload_dataset_sha'] = dataset_sha
        # set entry/target on the controlled <select> and fire change
        setter = """(function(sel,val){const el=document.querySelector(sel);
          const d=Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype,'value').set;d.call(el,val);
          el.dispatchEvent(new Event('change',{bubbles:true}));return el.value;})"""
        cdp.evaluate(f"{setter}('select[aria-label=\"Start\"]',{json.dumps(entry)})", s)
        cdp.evaluate(f"{setter}('select[aria-label=\"Domain Admins target\"]',{json.dumps(target)})", s)
        cdp.screenshot(out / 'demo_browser' / '01_ready_1440.png', s)
        # click run
        cdp.evaluate("""(function(){const b=[...document.querySelectorAll('button')].find(x=>x.textContent.includes('Chạy phân tích'));b.click();return true;})()""", s)
        # poll DOM for completion, record stages
        stages = set(); started = time.time(); status_text = ''
        analysis_id = ''
        running_shot = False
        while time.time() - started < 180:
            status_text = cdp.evaluate("(document.querySelector('[role=status]')||{}).innerText||''", s)
            for st in ('queued', 'parsing', 'topology', 'exact_dp', 'training', 'evaluation', 'remediation', 'running', 'completed'):
                if st in status_text:
                    stages.add(st)
            if not running_shot and ('running' in status_text or 'training' in status_text) and 'completed' not in status_text:
                cdp.screenshot(out / 'demo_browser' / '015_running_1440.png', s)
                running_shot = True
            body = cdp.evaluate("document.body.innerText", s)
            m = cdp.evaluate("(document.body.innerText.match(/Task\\s+([0-9a-f]{32})/)||[])[1]||''", s)
            if m:
                analysis_id = m
            if 'completed' in status_text and 'Q SHA-256' in body:
                break
            time.sleep(1.5)
        first_elapsed = time.time() - started
        body = cdp.evaluate("document.body.innerText", s)
        cdp.screenshot(out / 'demo_browser' / '02_completed_1440.png', s)
        import re
        dstar = (re.search(r'd\*:\s*(\d+)', body) or [None, None])[1]
        qsha = (re.search(r'Q SHA-256:\s*([0-9a-f]{64})', body) or [None, None])[1]
        report['first_run'] = {'analysis_id': analysis_id, 'stages': sorted(stages), 'status_text': status_text,
                               'completed': 'completed' in status_text, 'elapsed_s': round(first_elapsed, 1),
                               'd_star': dstar, 'q_sha256': qsha,
                               'has_methods': all(x in body for x in ('q', 'dijkstra', 'greedy', 'dp')),
                               'uploaded_label': 'Uploaded dataset result' in body}
        # export: fetch the three formats in-page
        exports = {}
        for fmt in ('json', 'csv', 'md'):
            res = cdp.evaluate(f"""(async()=>{{const r=await fetch('/api/analysis/grounded-v4/{analysis_id}/export?format={fmt}');
              const t=await r.text();return JSON.stringify({{status:r.status,len:t.length,head:t.slice(0,60)}});}})()""", s)
            exports[fmt] = json.loads(res)
        report['exports'] = exports
        # cache hit: set same entry/target and run again
        cdp.evaluate(f"{setter}('select[aria-label=\"Start\"]',{json.dumps(entry)})", s)
        cdp.evaluate(f"{setter}('select[aria-label=\"Domain Admins target\"]',{json.dumps(target)})", s)
        cdp.evaluate("""(function(){const b=[...document.querySelectorAll('button')].find(x=>x.textContent.includes('Chạy phân tích'));b.click();return true;})()""", s)
        cache_started = time.time(); cache_text = ''; second_id = ''
        while time.time() - cache_started < 60:
            cache_text = cdp.evaluate("(document.querySelector('[role=status]')||{}).innerText||''", s)
            second_id = cdp.evaluate("(document.body.innerText.match(/Task\\s+([0-9a-f]{32})/)||[])[1]||''", s)
            if 'cache hit' in cache_text or ('completed' in cache_text and 'cache' in cache_text):
                break
            time.sleep(1.0)
        report['cache_run'] = {'status_text': cache_text, 'cache_hit': 'hit' in cache_text,
                               'elapsed_s': round(time.time() - cache_started, 1), 'analysis_id': second_id}
        # history
        hist = cdp.evaluate("""(function(){return [...document.querySelectorAll('li button')].map(b=>b.textContent).filter(t=>/[0-9a-f]{32}/.test(t));})()""", s)
        report['history_entries'] = hist
        # 390px
        cdp.send('Emulation.setDeviceMetricsOverride', {'width': 390, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True}, session=s)
        time.sleep(1.0)
        m = json.loads(cdp.evaluate("JSON.stringify({sw:document.body.scrollWidth,iw:window.innerWidth})", s))
        cdp.screenshot(out / 'demo_browser' / '03_result_390.png', s)
        report['viewport_390'] = {'scrollWidth': m['sw'], 'innerWidth': m['iw'], 'no_overflow': m['sw'] <= m['iw'] + 1}
        try:
            cdp.ws.close()
        except Exception:
            pass
    finally:
        (out / 'demo_browser').mkdir(parents=True, exist_ok=True)
        (out / 'demo_browser' / 'demo_uat_raw.json').write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(pdir, ignore_errors=True)
    print(json.dumps(report, indent=1))
    (out / 'demo_browser' / 'demo_uat_raw.json').write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main(*sys.argv[1:6])

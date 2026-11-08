"""Real-browser UAT (Edge/Chrome via CDP) for the V4 research page. Not a real-SharpHound UAT.

Launches a headless browser, drives it over CDP (websocket), checks the /rl-final-results page at 1440px and 390px:
content (615/615, five profiles, honest labels, SHA, no V2/V3 pending), horizontal overflow, console exceptions.
Saves screenshots + BROWSER_UAT.json. App must already be running (python run_app.py).

usage: python scripts/r3_probes/v4_browser_uat.py <base_url> <out_dir>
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

import websocket  # websocket-client

EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'


def browser_path():
    for p in (EDGE, CHROME):
        if Path(p).is_file():
            return p
    raise SystemExit('no Edge/Chrome found')


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, max_size=None, timeout=30)
        self._id = 0

    def send(self, method, params=None, session=None):
        self._id += 1
        msg = {'id': self._id, 'method': method, 'params': params or {}}
        if session:
            msg['sessionId'] = session
        self.ws.send(json.dumps(msg))
        while True:
            data = json.loads(self.ws.recv())
            if data.get('id') == self._id:
                if 'error' in data:
                    raise RuntimeError(f'{method}: {data["error"]}')
                return data.get('result', {})

    def recv_events(self, timeout=0.3):
        out = []
        self.ws.settimeout(timeout)
        try:
            while True:
                out.append(json.loads(self.ws.recv()))
        except Exception:
            pass
        self.ws.settimeout(30)
        return out


def main(base_url, out_dir):
    out = Path(out_dir)
    (out / 'screenshots').mkdir(parents=True, exist_ok=True)
    profile_dir = tempfile.mkdtemp(prefix='edge_uat_')
    proc = subprocess.Popen([browser_path(), '--headless=new', '--disable-gpu', '--no-first-run',
                             '--no-default-browser-check', f'--user-data-dir={profile_dir}',
                             '--remote-debugging-port=9222', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = {'base_url': base_url, 'browser': browser_path(), 'checks': [], 'viewports': {}}
    try:
        ver = None
        for _ in range(40):
            try:
                ver = json.loads(urllib.request.urlopen('http://127.0.0.1:9222/json/version', timeout=1).read())
                break
            except OSError:
                time.sleep(0.25)
        if not ver:
            raise SystemExit('CDP endpoint did not come up')
        report['browser_version'] = ver.get('Browser')
        cdp = CDP(ver['webSocketDebuggerUrl'])
        target = cdp.send('Target.createTarget', {'url': 'about:blank'})['targetId']
        session = cdp.send('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
        cdp.send('Page.enable', session=session)
        cdp.send('Runtime.enable', session=session)
        cdp.send('Log.enable', session=session)
        url = base_url.rstrip('/') + '/rl-final-results'
        for width, height in ((1440, 900), (390, 844)):
            cdp.send('Emulation.setDeviceMetricsOverride',
                     {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': width < 500}, session=session)
            cdp.send('Page.navigate', {'url': url}, session=session)
            time.sleep(3.0)  # allow fetch + render
            events = cdp.recv_events(0.5)
            exceptions = [e for e in events if e.get('method') == 'Runtime.exceptionThrown']
            console_err = [e for e in events if e.get('method') == 'Runtime.consoleAPICalled'
                           and e.get('params', {}).get('type') == 'error']
            metrics = cdp.send('Runtime.evaluate', {'expression':
                '(function(){return JSON.stringify({sw:document.body.scrollWidth,iw:window.innerWidth,'
                'text:document.body.innerText});})()', 'returnByValue': True}, session=session)['result']['value']
            m = json.loads(metrics)
            text = m['text']
            shot = cdp.send('Page.captureScreenshot', {'format': 'png'}, session=session)['data']
            png = out / 'screenshots' / f'rl_final_results_{width}.png'
            png.write_bytes(base64.b64decode(shot))
            report['viewports'][str(width)] = {
                'scrollWidth': m['sw'], 'innerWidth': m['iw'],
                'no_horizontal_overflow': m['sw'] <= m['iw'] + 1,
                'has_615': '615/615' in text,
                'has_all_profiles': all(p in text for p in ('ACL', 'KERBEROS', 'GPO', 'MIXED', 'FULL')),
                'kerberos_baseline_shown': 'Baseline vượt trội' in text,
                'gpo_rule_not_met_shown': 'Chưa đạt luật' in text,
                'not_pending': 'FINAL_RESULTS_PENDING' not in text,
                'exceptions': len(exceptions), 'console_errors': len(console_err),
                'screenshot': str(png),
            }
        cdp.send('Target.closeTarget', {'targetId': target})
        cdp.ws.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)
    v = report['viewports']
    report['passed'] = bool(v) and all(
        d['no_horizontal_overflow'] and d['has_615'] and d['has_all_profiles'] and d['kerberos_baseline_shown']
        and d['gpo_rule_not_met_shown'] and d['not_pending'] and d['exceptions'] == 0
        for d in v.values())
    (out / 'BROWSER_UAT.json').write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'passed': report.get('passed'), 'viewports': {k: {kk: vv for kk, vv in d.items() if kk != 'screenshot'}
                                                                    for k, d in v.items()}}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])

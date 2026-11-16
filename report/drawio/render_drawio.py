"""Render a .drawio file to PNG with the official diagrams.net viewer in headless Chromium.
Usage: python render_drawio.py <file.drawio> <out.png> <playwright_lib_dir>"""
import json
from html import escape as html_escape
import os
import sys

src, out, lib = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, lib)
from playwright.sync_api import sync_playwright  # noqa: E402

xml = open(src, encoding='utf8').read()
cfg = json.dumps({'xml': xml, 'toolbar': '', 'nav': False, 'resize': True, 'lightbox': False, 'highlight': '#0000ff'})
html = ('<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#fff">'
        f'<div class="mxgraph" data-mxgraph="{html_escape(cfg, quote=True)}"></div>'
        '<script src="https://viewer.diagrams.net/js/viewer-static.min.js"></script></body></html>')
chrome = os.path.join(os.environ['LOCALAPPDATA'], r'ms-playwright\chromium-1254\chrome-win64\chrome.exe')
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=chrome, headless=True)
    p = b.new_page(viewport={'width': 1600, 'height': 1100}, device_scale_factor=1.5)
    p.set_content(html, wait_until='networkidle')
    p.wait_for_selector('svg', timeout=60000)
    p.wait_for_timeout(1500)
    p.locator('svg').first.screenshot(path=out)
    b.close()
print('ok', out)

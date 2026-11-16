"""Export every figures/*.drawio to SVG (vector, real <text>) and PNG (300 DPI) with the diagrams.net viewer in Chromium.
Usage: python export_figures.py <playwright_lib_dir> [name ...]"""
import json
import os
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from playwright.sync_api import sync_playwright  # noqa: E402

DIR = Path(os.environ.get('FIG_DIR', str(Path(__file__).with_name('figures'))))
only = set(sys.argv[2:])
chrome = os.path.join(os.environ['LOCALAPPDATA'], r'ms-playwright\chromium-1254\chrome-win64\chrome.exe')
results = {}
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=chrome, headless=True)
    for src in sorted(DIR.glob('*.drawio')):
        if only and src.stem not in only:
            continue
        cfg = json.dumps({'xml': src.read_text(encoding='utf8'), 'toolbar': '', 'nav': False, 'resize': True, 'lightbox': False})
        html = ('<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#fff">'
                f'<div class="mxgraph" data-mxgraph="{escape(cfg, quote=True)}"></div>'
                '<script src="https://viewer.diagrams.net/js/viewer-static.min.js"></script></body></html>')
        page = browser.new_page(device_scale_factor=300 / 96)
        page.set_content(html, wait_until='networkidle')
        page.wait_for_selector('svg', timeout=60000)
        page.wait_for_timeout(800)
        svg = page.locator('svg').first
        markup = svg.evaluate('e => new XMLSerializer().serializeToString(e)')
        if 'xmlns="http://www.w3.org/2000/svg"' not in markup:
            markup = markup.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"', 1)
        # Word needs explicit width / height / viewBox; drop the viewer's CSS (min-width, light-dark()) and add a white page
        import re
        bw = int(re.search(r'min-width:\s*(\d+)px', markup).group(1))
        bh = int(re.search(r'min-height:\s*(\d+)px', markup).group(1))
        head = re.match(r'<svg[^>]*>', markup).group(0)
        markup = markup.replace(head, f'<svg xmlns="http://www.w3.org/2000/svg" width="{bw}" height="{bh}" viewBox="0 0 {bw} {bh}">'
                                f'<rect x="0" y="0" width="{bw}" height="{bh}" fill="#ffffff"/>', 1)
        (DIR / f'{src.stem}.svg').write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + markup, encoding='utf8')
        svg.screenshot(path=str(DIR / f'{src.stem}.png'))
        box = svg.bounding_box()
        results[src.stem] = {'foreignObject': markup.count('<foreignObject'), 'textElements': markup.count('<text'),
                             'imageElements': markup.count('<image'), 'cssWidthPx': round(box['width']), 'cssHeightPx': round(box['height'])}
        page.close()
    browser.close()
print(json.dumps(results, indent=1))

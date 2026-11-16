"""PNG previews (300 DPI) of report/charts/output/*.svg with headless Chromium. Usage: python export_png.py <playwright_lib>"""
import os
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(__file__).with_name('output')
chrome = os.path.join(os.environ['LOCALAPPDATA'], r'ms-playwright\chromium-1254\chrome-win64\chrome.exe')
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=chrome, headless=True)
    for svg in sorted(OUT.glob('*.svg')):
        page = b.new_page(device_scale_factor=300 / 96)
        page.goto(svg.resolve().as_uri())
        page.locator('svg').screenshot(path=str(svg.with_suffix('.png')))
        page.close()
    b.close()
print('ok')

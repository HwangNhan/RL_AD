"""Render the v3.2 Candidate PDF: one PNG per page (96 DPI = Word at 100 % zoom), contact sheets of 20 pages each, and a
page map (orientation, ink coverage of the text area, first text line) for the visual check. Run from A1."""
import json
import sys
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont

PDF = Path(sys.argv[1] if len(sys.argv) > 1 else 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.pdf')
OUT = Path('report/v3_3/pages')
SHEETS = Path('report/v3_3/contact_sheets')
for d in (OUT, SHEETS):
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob('*.png'):
        old.unlink()
doc = fitz.open(PDF)
pmap, thumbs = [], []
for i, page in enumerate(doc, 1):
    pix = page.get_pixmap(dpi=96)
    path = OUT / f'page_{i:03d}.png'
    pix.save(path)
    im = Image.open(path).convert('L')
    w, h = im.size
    m = int(96 * 2.54 / 2.54)                 # 2.54 cm margins = 96 px at 96 DPI
    area = im.crop((m, m, w - m, h - m))
    ink = sum(1 for v in area.getdata() if v < 200) / (area.width * area.height)
    rows = [y for y in range(area.height) if min(area.crop((0, y, area.width, y + 1)).getdata()) < 200]
    used = (rows[-1] - rows[0] + 1) / area.height if rows else 0.0
    text = page.get_text().strip().split('\n')
    pmap.append({'page': i, 'landscape': page.rect.width > page.rect.height, 'ink': round(ink, 4), 'usedHeight': round(used, 3),
                 'first': text[0][:80] if text else '', 'images': len(page.get_images())})
    thumbs.append(Image.open(path).convert('RGB'))


def sheet(images, start, path, cols=5, cell=360):
    rows = (len(images) + cols - 1) // cols
    out = Image.new('RGB', (cols * (cell + 10) + 10, rows * (cell + 34) + 10), 'white')
    dr = ImageDraw.Draw(out)
    for k, im in enumerate(images):
        sc = cell / max(im.width, im.height)
        t = im.resize((int(im.width * sc), int(im.height * sc)))
        x, y = 10 + (k % cols) * (cell + 10), 10 + (k // cols) * (cell + 34)
        out.paste(t, (x + (cell - t.width) // 2, y))
        dr.rectangle([x + (cell - t.width) // 2 - 1, y - 1, x + (cell + t.width) // 2, y + t.height], outline=(160, 160, 160))
        dr.text((x + cell // 2 - 20, y + cell + 6), f'p. {start + k}', fill=(0, 0, 0))
    out.save(path)


for s in range(0, len(thumbs), 20):
    sheet(thumbs[s:s + 20], s + 1, SHEETS / f'contact_sheet_{s + 1:03d}-{min(s + 20, len(thumbs)):03d}.png')
Path('report/v3_3/page_map.json').write_text(json.dumps(pmap, indent=1, ensure_ascii=False), encoding='utf8')
print('pages', len(doc), 'landscape', sum(p['landscape'] for p in pmap))
for p in pmap:
    if p['usedHeight'] < 0.35 or p['ink'] < 0.01:
        print('sparse', p)

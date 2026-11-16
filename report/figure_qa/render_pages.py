"""Render report/FIGURE_QA.pdf: one PNG per page at 96 DPI (= Word at 100 % zoom) and 150 DPI, grayscale copies,
and two contact sheets (colour and grayscale). Run from A1."""
import sys
from pathlib import Path

import fitz
from PIL import Image, ImageOps

PDF = Path(sys.argv[1] if len(sys.argv) > 1 else 'report/FIGURE_QA.pdf')
OUT = Path('report/figure_qa/pages')
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob('*.png'):
    old.unlink()
doc = fitz.open(PDF)
thumbs, grays = [], []
for i, page in enumerate(doc, 1):
    for dpi in (96, 150):
        pix = page.get_pixmap(dpi=dpi)
        path = OUT / f'page_{i:02d}_{dpi}dpi.png'
        pix.save(path)
        if dpi == 150:
            im = Image.open(path).convert('RGB')
            g = ImageOps.grayscale(im)
            g.save(OUT / f'page_{i:02d}_150dpi_gray.png')
            thumbs.append(im)
            grays.append(g.convert('RGB'))


def sheet(images, path, cols=4, w=520):
    rs = [im.resize((w, int(im.height * w / im.width))) for im in images]
    rows = (len(rs) + cols - 1) // cols
    rh = [max(r.height for r in rs[k * cols:(k + 1) * cols]) for k in range(rows)]
    out = Image.new('RGB', (cols * (w + 12), sum(rh) + 12 * rows), 'white')
    y = 0
    for k in range(rows):
        for c, r in enumerate(rs[k * cols:(k + 1) * cols]):
            out.paste(r, (c * (w + 12), y))
        y += rh[k] + 12
    out.save(path)


sheet(thumbs, Path('report/figure_qa/FIGURE_QA_contact_sheet.png'))
sheet(grays, Path('report/figure_qa/FIGURE_QA_contact_sheet_gray.png'))
print('pages', len(doc))

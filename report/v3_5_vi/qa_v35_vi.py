"""QA of the Vietnamese v3.5 report: MediaBox of every page, renders (96/150 DPI) and contact sheets, searches, TOC/LOF/LOT page check,
references, numeric tokens against the English v3.5 PDF, media SHA of the source architecture PNG. Run from A1."""
import hashlib
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

import docx
import fitz
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding='utf-8')
PDF = 'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate_VI.pdf'
DOCX = 'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate_VI.docx'
EN = 'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.pdf'
OUT = Path('report/v3_5_vi')
for sub in ('pages96', 'pages150', 'contact_sheets'):
    (OUT / sub).mkdir(exist_ok=True)
    for f in (OUT / sub).glob('*.png'):
        f.unlink()
pdf = fitz.open(PDF)
res = {'pages': len(pdf)}
boxes = [(round(p.mediabox.width, 1), round(p.mediabox.height, 1), p.rotation) for p in pdf]
res['allPortraitA4'] = all(h > w and abs(w - 595.3) < 1.5 and abs(h - 841.9) < 1.5 and rot == 0 for w, h, rot in boxes)
thumbs = []
for i, p in enumerate(pdf, 1):
    p.get_pixmap(dpi=96).save(OUT / 'pages96' / f'page_{i:03d}.png')
    p.get_pixmap(dpi=150).save(OUT / 'pages150' / f'page_{i:03d}.png')
    thumbs.append(Image.open(OUT / 'pages96' / f'page_{i:03d}.png').convert('RGB'))
for s in range(0, len(thumbs), 20):
    part = thumbs[s:s + 20]
    cell, cols = 360, 5
    sheet = Image.new('RGB', (cols * (cell + 10) + 10, ((len(part) + cols - 1) // cols) * (cell + 34) + 10), 'white')
    dr = ImageDraw.Draw(sheet)
    for k, im in enumerate(part):
        sc = cell / max(im.width, im.height)
        t = im.resize((int(im.width * sc), int(im.height * sc)))
        x, y = 10 + (k % cols) * (cell + 10), 10 + (k // cols) * (cell + 34)
        sheet.paste(t, (x + (cell - t.width) // 2, y))
        dr.text((x + cell // 2 - 20, y + cell + 6), f'p. {s + k + 1}', fill=(0, 0, 0))
    sheet.save(OUT / 'contact_sheets' / f'contact_{s + 1:03d}-{s + len(part):03d}.png')
pages = [p.get_text() for p in pdf]
full = re.sub(r'\s+', ' ', ' '.join(pages))
res['search'] = {t: len(re.findall(re.escape(t), full)) for t in
                 ['TODO', 'TBD', 'TO BE INSERTED', 'Error!', 'Reference source not found', 'Bookmark not defined', 'Lỗi!',
                  'Không tìm thấy nguồn tham chiếu', 'Unavailable', '�']}
res['unresolvedLabels'] = sorted(set(re.findall(r'\d+\.\?[a-z]+', full)))
res['englishLabelsLeft'] = sorted(set(re.findall(r'\b(?:Section|Figure|Table|Chapter|Appendix) \d[\d.]*', full)))[:20]
cmap = {}
for i, t in enumerate(pages, 1):
    if i < 12:
        continue
    for m in re.finditer(r'^(CHƯƠNG \d|TÀI LIỆU THAM KHẢO|PHỤ LỤC [A-E])\b', t, re.M):
        cmap.setdefault(m.group(1), i)
res['chapterStart'] = cmap
res['fig19Page'] = [i for i, t in enumerate(pages, 1) if i > 11 and re.search(r'Hình 19\. Kiến trúc logic đầy đủ', re.sub(r'\s+', ' ', t))]
res['fig20Pages'] = [i for i, t in enumerate(pages, 1) if i > 11 and re.search(r'Hình 20\([abc]\)\.', re.sub(r'\s+', ' ', t))]
res['physicalPage'] = [i for i, t in enumerate(pages, 1) if i > 11 and 'Hình 2. Triển khai vật lý' in re.sub(r'\s+', ' ', t)]
refs = '\n'.join(pages[cmap['TÀI LIỆU THAM KHẢO'] - 1:cmap['PHỤ LỤC A'] - 1])
listed = set(int(x) for x in re.findall(r'^\[(\d+)\]', refs, re.M))
body = '\n'.join(pages[:cmap['TÀI LIỆU THAM KHẢO'] - 1] + pages[cmap['PHỤ LỤC A'] - 1:])
cited = set()
for grp in re.findall(r'\[(\d+(?:\]?\s*[,–-]\s*\[?\d+)*)\]', body):
    nums = [int(x) for x in re.findall(r'\d+', grp)]
    cited.update(range(nums[0], nums[1] + 1) if '–' in grp and len(nums) == 2 else nums)
res['references'] = {'listed': len(listed), 'citedNotListed': sorted(cited - listed), 'listedNotCited': sorted(listed - cited)}
d = docx.Document(DOCX)
toc = [p.text for p in d.paragraphs if p.style.name.lower().startswith('toc')]
tof = [p.text for p in d.paragraphs if p.style.name.lower() == 'table of figures']
res['toc'], res['lof'], res['lot'] = len(toc), sum(t.startswith('Hình') for t in tof), sum(t.startswith('Bảng') for t in tof)
bad = []
for t in toc + tof:
    m = re.match(r'^(.*?)(\d+)$', t.strip())
    if m:
        head, pg = m.group(1).strip().split('\t')[0][:30], int(m.group(2))
        if head and head.upper() not in re.sub(r'\s+', ' ', pages[pg - 1]).upper():
            bad.append((head, pg))
res['tocLofLotPageMismatches'] = bad
en = re.sub(r'\s+', ' ', ' '.join(p.get_text() for p in fitz.open(EN)))
pat = r'(?<![\w.])[−-]?\d+\.\d+(?![\w.])|(?<![\w.])\d+/\d+(?![\w/])'
a, b = Counter(re.findall(pat, en)), Counter(re.findall(pat, full))
res['decimalTokens'] = {'en': sum(a.values()), 'vi': sum(b.values()),
                        'inViNotEn': sorted(set(b) - set(a)), 'inEnNotVi': sorted(set(a) - set(b))}
z = zipfile.ZipFile(DOCX)
res['sourcePngInMedia'] = [n for n in z.namelist() if n.startswith('word/media/') and
                           hashlib.sha256(z.read(n)).hexdigest() == 'ac2096236aa69e6b341b09e3e63631b076bc6de18f1a848a435eec0a3f9bbfbc']
(OUT / 'qa_v35_vi.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf8')
print(json.dumps(res, indent=1, ensure_ascii=False))

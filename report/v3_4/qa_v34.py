"""QA of the v3.4 Final_Candidate PDF/DOCX: MediaBox of every page, renders at 96 and 150 DPI, contact sheets, full-text
searches, DOCX section properties, figure/table/TOC counts and the key-number comparison with v3.3. Run from A1."""
import json
import re
import sys
from pathlib import Path

import docx
import fitz
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding='utf-8')
PDF = 'report/RL_ADPath_Capstone_Report_v3_4_Final_Candidate.pdf'
DOCX = 'report/RL_ADPath_Capstone_Report_v3_4_Final_Candidate.docx'
OUT = Path('report/v3_4')
for sub in ('pages96', 'pages150', 'contact_sheets'):
    (OUT / sub).mkdir(exist_ok=True)
    for f in (OUT / sub).glob('*.png'):
        f.unlink()
pdf = fitz.open(PDF)
res = {'pages': len(pdf)}
boxes = [(round(p.mediabox.width, 1), round(p.mediabox.height, 1), p.rotation) for p in pdf]
res['mediaBoxes'] = sorted(set(boxes))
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
                 ['TODO', 'TBD', 'TO BE INSERTED', 'placeholder', 'Error!', 'Reference source not found', 'Bookmark not defined',
                  'branch tago', 'planner-v1', 'planner-v2', '615', 'Unavailable', 'Available in the accompanying']}
res['unresolvedLabels'] = sorted(set(re.findall(r'\d+\.\?[a-z]+', full)))
cmap = {}
for i, t in enumerate(pages, 1):
    if i < 12:
        continue
    for m in re.finditer(r'^(CHAPTER \d|REFERENCES|APPENDIX [A-E])\b', t, re.M):
        cmap.setdefault(m.group(1), i)
res['chapterStart'] = cmap
for name, pat in [('physicalArchitecture', r'Figure \d+\. Physical deployment'), ('figure18panels', r'Figure \d+\([abc]\)\. Detailed logical architecture')]:
    res[name + 'Pages'] = [i for i, t in enumerate(pages, 1) if re.search(pat, re.sub(r'\s+', ' ', t)) and i > 11]
# references
refs = '\n'.join(pages[cmap['REFERENCES'] - 1:cmap['APPENDIX A'] - 1])
listed = set(int(x) for x in re.findall(r'^\[(\d+)\]', refs, re.M))
body = '\n'.join(pages[:cmap['REFERENCES'] - 1] + pages[cmap['APPENDIX A'] - 1:])
cited = set()
for grp in re.findall(r'\[(\d+(?:\]?\s*[,–-]\s*\[?\d+)*)\]', body):
    nums = [int(x) for x in re.findall(r'\d+', grp)]
    cited.update(range(nums[0], nums[1] + 1) if '–' in grp and len(nums) == 2 else nums)
res['references'] = {'listed': len(listed), 'citedNotListed': sorted(cited - listed), 'listedNotCited': sorted(listed - cited)}
# DOCX: sections, captions, TOC/LOF/LOT
d = docx.Document(DOCX)
res['docxSections'] = [(round(s.page_width.cm, 2), round(s.page_height.cm, 2), str(s.orientation)) for s in d.sections]
toc = [p.text for p in d.paragraphs if p.style.name.lower().startswith('toc')]
tof = [p.text for p in d.paragraphs if p.style.name.lower() == 'table of figures']
caps = [p.text for p in d.paragraphs if p.style.name == 'Caption']
res['toc'] = len(toc)
res['lof'] = sum(t.startswith('Figure') for t in tof)
res['lot'] = sum(t.startswith('Table') for t in tof)
res['figureCaptions'] = sum(c.startswith('Figure') for c in caps)
res['tableCaptions'] = sum(c.startswith('Table') for c in caps)
res['lofPanels'] = [t[:60] for t in tof if re.match(r'Figure \d+\([abc]\)', t)]
bad = []
for t in toc + tof:
    m = re.match(r'^(.*?)(\d+)$', t.strip())
    if m:
        head, pg = m.group(1).strip().split('\t')[0][:35], int(m.group(2))
        if head and head.upper() not in pages[pg - 1].upper().replace('\n', ' '):
            bad.append((head, pg))
res['tocLofLotPageMismatches'] = bad
# key numbers present in v3.4 and v3.3
old = re.sub(r'\s+', ' ', ' '.join(p.get_text() for p in fitz.open('report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.pdf')))
KEY = ['41 tasks', '3 manifests', '5 Q seeds', '615 runs', 'H = 8', '50,000 episodes', '200,000 episodes', '1.149', '0.189', '11 of 41', '19 of 41',
       '1.040109', '0.186833', '30 wins, 11 draws, 0 losses', '37 of 37', '30 distinct', '60 choke–pair proof incidences', 'RLN3.SVCB', 'DUNG.USER',
       '5 had the goal already satisfied', '32 escalation pairs']
res['keyNumbers'] = {k: (k in full, k in old) for k in KEY}
pat = r'(?<![\w.])[−-]?\d+\.\d+(?![\w.])|(?<![\w.])\d+/\d+(?![\w/])'
res['numericTokensNotInV33'] = sorted(set(re.findall(pat, full)) - set(re.findall(pat, old)))
(OUT / 'qa_v34.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf8')
print(json.dumps(res, indent=1, ensure_ascii=False))

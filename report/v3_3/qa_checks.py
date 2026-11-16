"""Automated checks of the v3.2 Candidate (PDF rendered by Word + the .docx). Writes report/v3_3/qa_checks.json. Run from A1."""
import json
import re
import sys
from pathlib import Path

import docx
import fitz

sys.stdout.reconfigure(encoding='utf-8')
PDF = 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.pdf'
DOCX = 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx'
MARKER = '[PHYSICAL ARCHITECTURE FIGURE TO BE INSERTED AFTER FINAL LAB DEPLOYMENT CONFIRMATION]'
pdf = fitz.open(PDF)
pages = [p.get_text() for p in pdf]
full = '\n'.join(pages)
res = {'pages': len(pdf), 'landscapePages': [i + 1 for i, p in enumerate(pdf) if p.rect.width > p.rect.height]}

# chapter map
cmap = {}
for i, t in enumerate(pages, 1):
    if i < 12:
        continue
    for m in re.finditer(r'^(CHAPTER \d|REFERENCES|APPENDIX [A-E])\b', t, re.M):
        cmap.setdefault(m.group(1), i)
res['chapterStart'] = cmap
# unresolved labels, field errors, placeholders
res['unresolvedLabels'] = sorted(set(re.findall(r'\d+\.\?[a-z]+', full)))
res['fieldErrors'] = len(re.findall(r'Error! (?:Reference|Bookmark)', full))
res['replacementChars'] = full.count('\ufffd')
res['markerOccurrences'] = re.sub(r'\s+', ' ', full).count(MARKER)
res['placeholders'] = sorted(set(m for m in re.findall(r'\b(?:TODO|TBD|XXX|placeholder|to be confirmed|lorem)\b', full, re.I)))
# internal paths in the main text (Chapters 1-6)
main = '\n'.join(pages[cmap['CHAPTER 1'] - 1:cmap['REFERENCES'] - 1])
res['internalPathsInMain'] = sorted(set(re.findall(r'(?:outputs/|report/|src/rladpath|C:\\\\|\.py\b|\.json\b)', main)))
# old terms that must be gone
for k, pat in {'RQ4/RQ5': r'\bRQ[45]\b', 'four research questions': r'four research questions', 'suggested task (positive)': r'Automatic (?:mode )?selects one',
               'selector v2 automatic': r'selector v2 is the Automatic', 'bootstrap in C5/T2': r'bootstrap.{0,60}(?:C5 study|T2 evaluation)',
               'not rerun': r'615 runs were not re-?run', 'no checkpoints exist': r'no checkpoints exist',
               'MITRE probabilities': r'MITRE (?:gives|provides) (?:numeric )?probabilit', 'retrained': r'planner v2 (?:re)?trained'}.items():
    res.setdefault('forbidden', {})[k] = [m.group(0) for m in re.finditer(pat, full, re.I)]
# orphan headings: a numbered heading line among the last 3 text lines of a portrait page
orph = []
for i, p in enumerate(pdf, 1):
    if p.rect.width > p.rect.height:
        continue
    blocks = [b for b in p.get_text('blocks') if b[4].strip() and not re.fullmatch(r'\s*\d+\s*', b[4])]
    if not blocks:
        continue
    last = sorted(blocks, key=lambda b: b[1])[-1]
    if re.match(r'^\d+\.\d+(?:\.\d+)?\. \S', last[4].strip()) and last[3] > p.rect.height * 0.75:
        orph.append((i, last[4].strip()[:60]))
res['orphanHeadings'] = orph
# TOC / LOF / LOT entries vs captions
d = docx.Document(DOCX)
toc = [p.text for p in d.paragraphs if p.style.name.lower().startswith('toc')]
tof = [p.text for p in d.paragraphs if p.style.name.lower() == 'table of figures']
caps = [p.text for p in d.paragraphs if p.style.name == 'Caption']
res['tocEntries'] = len(toc)
res['tocFront'] = [t for t in toc if re.match(r'^(ABSTRACT|ACKNOWLEDGEMENTS|TABLE OF CONTENTS|LIST OF|ABBREVIATIONS)', t)]
res['lofEntries'] = sum(t.startswith('Figure') for t in tof)
res['lotEntries'] = sum(t.startswith('Table') for t in tof)
res['figureCaptions'] = sum(c.startswith('Figure') for c in caps)
res['tableCaptions'] = sum(c.startswith('Table') for c in caps)
res['algorithmCaptions'] = sum(c.startswith('Algorithm') for c in caps)
res['markerInLOF'] = any('PHYSICAL ARCHITECTURE' in t for t in tof)
# TOC page numbers equal the real pages
bad = []
for t in toc:
    m = re.match(r'^(.*?)(\d+)$', t.strip())
    if not m:
        continue
    title, pg = m.group(1).strip(), int(m.group(2))
    head = title.split('\t')[0][:40]
    if head and head not in pages[pg - 1].replace('\n', ' ').replace('  ', ' ') and head.upper() not in pages[pg - 1].upper():
        bad.append((title[:50], pg))
res['tocPageMismatches'] = bad
# citations: every [n] cited in the body exists in the reference list and vice versa
refs_start = cmap['REFERENCES'] - 1
ref_text = '\n'.join(pages[refs_start:cmap['APPENDIX A'] - 1])
listed = set(int(x) for x in re.findall(r'^\[(\d+)\]', ref_text, re.M))
body_text = '\n'.join(pages[:refs_start] + pages[cmap['APPENDIX A'] - 1:])
cited = set()
for grp in re.findall(r'\[(\d+(?:\]?\s*[,–-]\s*\[?\d+)*)\]', body_text):
    nums = [int(x) for x in re.findall(r'\d+', grp)]
    if '–' in grp and len(nums) == 2:
        nums = list(range(nums[0], nums[1] + 1))
    cited.update(nums)
res['referencesListed'] = len(listed)
res['citedNotListed'] = sorted(cited - listed)
res['listedNotCited'] = sorted(listed - cited)
# images
res['imagesInPdf'] = sum(len(p.get_images()) for p in pdf)
Path('report/v3_3/qa_checks.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf8')
print(json.dumps(res, indent=1, ensure_ascii=False)[:4000])

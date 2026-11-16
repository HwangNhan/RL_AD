"""Build report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx FROM report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx.

The v3.1 file is only read. A copy keeps its cover, front matter, styles, page setup, header/footer, TOC/LOF/LOT fields and
abbreviation table; its body from 'CHAPTER 1 - INTRODUCTION' to the end is replaced by Chapters 1-6, the references and the
appendices emitted from report/v3_2/md with the same Emitter that produced v3.1 (report/output_v3/build/build_docx.py), so
headings, captions, tables, equations and list formatting are identical in kind. The academic references [1]-[26] are taken
verbatim from v3.1 and must come out identical. Run from A1: python report/v3_2/build_v32.py"""
import copy
import json
import os
import re
import shutil
import sys
from pathlib import Path

A1 = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
os.environ['RLAD_MD'] = str(HERE / 'md')
os.environ['RLAD_OUT'] = str(HERE / 'tmp')
sys.path.insert(0, str(A1 / 'report/output_v3/build'))
import docx  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt  # noqa: E402
import build_docx as BD  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')
SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx'
OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx'
FIGDIR = HERE / 'figures'
QA = {r['file'][:-4]: r for r in json.loads((A1 / 'report/figure_qa/qa_layout.json').read_text(encoding='utf8'))}
MARKER = '[PHYSICAL ARCHITECTURE FIGURE TO BE INSERTED AFTER FINAL LAB DEPLOYMENT CONFIRMATION]'
LOG = []

# ---------------------------------------------------------------- figures: old kept figures + QA-passed PNGs
FIGDIR.mkdir(exist_ok=True)
for key in ('fig5_6_counterfactual', 'fig5_2_task_q_minus_dijkstra', 'fig5_8_technique_risk', 'fig5_5_demo_methods', 'figB_schedules_full'):
    shutil.copyfile(A1 / f'report/output_v3/build/figures/{key}.png', FIGDIR / f'{key}.png')
BD.FIGDIR = str(FIGDIR)


def qa_png(name):
    p = A1 / f'report/drawio/figures/{name}.png'
    return p if p.exists() else A1 / f'report/charts/output/{name}.png'


_orig_figure = BD.Emitter.figure


def figure(self, cap, key):
    """QA figures: the 300-DPI PNG that passed Figure QA, at the QA orientation; landscape figures get their own landscape
    section (the next section is portrait again). Width = largest that keeps the aspect ratio inside the text area minus
    room for a two-line caption."""
    if key == 'arch_overall':
        return arch_figure(self, cap)
    if not key.startswith('qa_'):
        return _orig_figure(self, cap, key)
    name = key[3:]
    meta = QA[name]
    landscape = meta['orientation'] == 'landscape'
    text_w, text_h = meta['textAreaCm']
    w_px, h_px = meta['svgPx']
    max_h = text_h - (2.4 if landscape else 3.0)
    width = min(text_w, max_h * w_px / h_px)
    if landscape:
        self._section(True)
    p = self.para()
    BD.fmt_par(p, after=2, before=0 if landscape else 6, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
    p.add_run().add_picture(str(qa_png(name)), width=Cm(width))
    self.caption(cap)
    if landscape:
        self._section(False)
    LOG.append({'figure': name, 'orientation': meta['orientation'], 'widthCm': round(width, 2),
                'heightCm': round(width * h_px / w_px, 2), 'qaWidthCm': meta['insertedCm'][0]})


ARCH = A1 / 'report/drawio/RL_ADPath_Overall_Architecture_v4.drawio.png'


def arch_figure(self, cap):
    """Detailed 86-node architecture (user-exported PNG), landscape, largest size inside the text area minus caption room."""
    from PIL import Image
    w_px, h_px = Image.open(ARCH).size
    text_w, text_h = 24.62, 15.92
    width = min(text_w, (text_h - 2.4) * w_px / h_px)
    self._section(True)
    p = self.para()
    BD.fmt_par(p, after=2, before=0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
    p.add_run().add_picture(str(ARCH), width=Cm(width))
    self.caption(cap)
    self._section(False)
    # 10-11 px labels on a canvas of w_px px printed at `width` cm
    LOG.append({'figure': 'RL_ADPath_Overall_Architecture_v4.drawio.png', 'orientation': 'landscape', 'widthCm': round(width, 2),
                'heightCm': round(width * h_px / w_px, 2), 'px': [w_px, h_px],
                'labelPt': [round(px * width / (w_px * 2.54 / 96) * 0.75, 1) for px in (10, 11, 14)],
                'dpiAtSize': round(w_px / (width / 2.54))})


BD.Emitter.figure = figure

# ---------------------------------------------------------------- references from v3.1 (verbatim)
src = docx.Document(str(SRC))
refs_v31 = {}
started = False
for p in src.paragraphs:
    t = p.text.strip()
    if t == 'REFERENCES':
        started = True
        continue
    if started and t.startswith('APPENDIX'):
        break
    m = re.match(r'^\[(\d+)\]\s*(.*)$', t)
    if started and m:
        refs_v31[int(m.group(1))] = m.group(2)
assert sorted(refs_v31) == list(range(1, 27)), sorted(refs_v31)
BD.REFS_CH12 = {n: refs_v31[n] for n in range(1, 11)}
# The Markdown cites the frozen source numbering; the build renumbers [11]+ by first citation in Chapters 3-6 (as for
# v3.1). The v3.2 order must equal the v3.1 order, so that every reference keeps its printed number.
RMAP_V31 = {11: 11, 12: 12, 13: 13, 15: 14, 14: 15, 16: 16, 17: 17, 18: 18, 19: 19, 20: 20, 21: 21, 22: 22, 25: 23, 26: 24,
            23: 25, 24: 26}   # = ref_order of report/output_v3 (the v3.1 sources)
BD.NEW_REFS = {old: refs_v31[new] for old, new in RMAP_V31.items()}

all_blocks = [BD.read_blocks(p) for p in BD.CHAPTERS]
ch1 = BD.read_blocks(BD.CHAPTER1)
ch2 = BD.read_blocks(BD.CHAPTER2)
tmap, fmap, amap = BD.build_maps([ch1, ch2] + all_blocks)
rmap = BD.ref_order(all_blocks)
assert rmap == RMAP_V31, f'reference order changed against v3.1: {rmap}'

# ---------------------------------------------------------------- copy of v3.1, front matter edits
shutil.copyfile(SRC, OUT)
d = docx.Document(str(OUT))
body = d.element.body
paras = d.paragraphs


def set_text(p, new):
    runs = p.runs
    runs[0].text = new
    for r in runs[1:]:
        r.text = ''


def para_eq(text):
    hits = [p for p in d.paragraphs if p.text.strip() == text]
    assert len(hits) == 1, (text, len(hits))
    return hits[0]


# front matter (cover, abstract, acknowledgements, TOC entries, abbreviations) is taken as edited in v3.2
abbr_tbl = d.tables[1]
assert abbr_tbl.rows[0].cells[0].text.strip() == 'Abbreviation'
for r in list(abbr_tbl.rows[1:]):
    if r.cells[0].text.strip() in ('DACL', 'NSP'):          # no longer used after the v3.3 condensation
        r._tr.getparent().remove(r._tr)
LOG.append({'front': 'abbreviations', 'note': 'DACL and NSP removed (no longer used in the text)'})

# ---------------------------------------------------------------- body: remove v3.1 Chapter 1 .. end, emit v3.2
ch1_head = para_eq('CHAPTER 1 - INTRODUCTION')._p
started = False
removed = 0
for el in list(body):
    if el is ch1_head:
        started = True
    if started and el.tag != qn('w:sectPr'):
        body.remove(el)
        removed += 1
print('removed v3.1 body elements:', removed)

stats = {'eq_ok': 0, 'eq_fail': [], 'tables': 0}
em = BD.Emitter(d, tmap, fmap, rmap, stats, amap)
em.emit(ch1)
em.emit(ch2)
nch = 4
for blocks in all_blocks[:nch]:
    em.emit(blocks)
final = BD.references_section(d, rmap, em)
for blocks in all_blocks[nch:]:
    em.emit(blocks)
assert final == refs_v31, 'reference list differs from v3.1'

# controlled marker: centred, bold, no indent (it is not a caption, so it is not in the List of Figures)
marker = [p for p in d.paragraphs if p.text.strip() == MARKER]
assert len(marker) == 1
mp = marker[0]
mp.alignment = WD_ALIGN_PARAGRAPH.CENTER
mp.paragraph_format.first_line_indent = Cm(0)
mp.paragraph_format.space_before = Pt(12)
mp.paragraph_format.space_after = Pt(12)
for r in mp.runs:
    r.bold = True

# consecutive landscape figures: Emitter closes each landscape section with a portrait one, which leaves an empty portrait
# section (a blank page) between two landscape figures. Remove a section-break paragraph without content when the element
# before it is itself a section break.
dropped = 0
for p_el in list(body.iter(qn('w:p'))):
    ppr = p_el.find(qn('w:pPr'))
    if ppr is None or ppr.find(qn('w:sectPr')) is None:
        continue
    has_content = any((t.text or '').strip() for t in p_el.iter(qn('w:t'))) or p_el.find('.//' + qn('w:drawing')) is not None
    prev = p_el.getprevious()
    prev_is_break = prev is not None and prev.tag == qn('w:p') and prev.find(qn('w:pPr')) is not None \
        and prev.find(qn('w:pPr')).find(qn('w:sectPr')) is not None
    if not has_content and prev_is_break:
        body.remove(p_el)
        dropped += 1
print('empty sections removed:', dropped)

# references: 2 pt after each entry (was 4 pt) so that the last entry does not stand alone on a page; font and size unchanged
in_refs = False
for p in d.paragraphs:
    t = p.text.strip()
    if t == 'REFERENCES':
        in_refs = True
        continue
    if in_refs and t.startswith('APPENDIX A'):
        break
    if in_refs and t.startswith('['):
        p.paragraph_format.space_after = Pt(2)
# small tables (up to 12 rows) are kept on one page: every row keeps with the next
kept = 0
for t in d.tables:
    if 2 <= len(t.rows) <= 12 and sum(len(c.text) for r in t.rows for c in r.cells) <= 1500:
        for row in t.rows[:-1]:
            for cell in row.cells:
                for cp in cell.paragraphs:
                    cp.paragraph_format.keep_with_next = True
        kept += 1
print('small tables kept together:', kept)

import re as _re
from docx.enum.text import WD_ALIGN_PARAGRAPH as _AL
TECH = _re.compile(r'[0-9a-f]{16,}|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/|\.(?:py|json|csv|md|zip|drawio|png)\b|`')
tech_paras = 0
for p in d.paragraphs:
    has_mono = any(r.font.name == 'Consolas' for r in p.runs)
    if (has_mono or TECH.search(p.text)) and p.alignment in (_AL.JUSTIFY, _AL.DISTRIBUTE, None) and p.style.name not in ('Caption',)             and not p.style.name.lower().startswith(('heading', 'toc', 'table of')):
        if p.alignment in (_AL.JUSTIFY, _AL.DISTRIBUTE):
            p.alignment = _AL.LEFT
            tech_paras += 1
    for r in p.runs:
        if r.font.name == 'Consolas':
            r.font.size = Pt(10)
            if '/' in r.text:
                r.text = r.text.replace('/', '/​')
print('technical paragraphs left-aligned:', tech_paras)

BD._auto_hyphenation(d)
BD._modern_compat(d)
d.save(str(OUT))
print('stats', {k: (v if k != 'eq_fail' else len(v)) for k, v in stats.items()})
print('tables', len(d.tables), 'sections', len(d.sections))
(HERE / 'build_log.json').write_text(json.dumps({'figures': LOG, 'tmap': tmap, 'fmap': fmap, 'amap': amap, 'stats': stats},
                                                indent=1, ensure_ascii=False), encoding='utf8')
print('written', OUT)

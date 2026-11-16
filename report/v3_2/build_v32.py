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
SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx'
OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx'
FIGDIR = HERE / 'figures'
QA = {r['file'][:-4]: r for r in json.loads((A1 / 'report/figure_qa/qa_layout.json').read_text(encoding='utf8'))}
MARKER = '[PHYSICAL ARCHITECTURE FIGURE TO BE INSERTED AFTER FINAL LAB DEPLOYMENT CONFIRMATION]'
LOG = []

# ---------------------------------------------------------------- figures: old kept figures + QA-passed PNGs
FIGDIR.mkdir(exist_ok=True)
for key in ('fig5_2_task_q_minus_dijkstra', 'fig5_8_technique_risk', 'fig5_6_counterfactual', 'fig5_5_demo_methods',
            'fig4_2_lifecycle', 'figB_schedules_full'):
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


# cover: FPT logo only (the v3.1 picture combined the QS Stars badge with the FPT logo; the FPT part is cropped from it)
logo_p = d.paragraphs[1]
assert len(list(logo_p._p.iter(qn('w:drawing')))) == 1
for r in list(logo_p.runs):
    if r._r.find('.//' + qn('w:drawing')) is not None:
        r._r.getparent().remove(r._r)
logo_p.add_run().add_picture(str(HERE / 'tmp/fpt_logo.png'), width=Cm(7.5))
LOG.append({'front': 'cover logo', 'note': 'QS Stars badge removed; FPT logo (cropped from the v3.1 cover image) at 7.5 cm'})
date_p = para_eq('November 2026')
set_text(date_p, 'Ho Chi Minh City, 11/2026')
LOG.append({'front': 'cover date', 'note': 'November 2026 -> Ho Chi Minh City, 11/2026'})
cover_tbl = d.tables[0]
cells = [[c.text.strip() for c in r.cells] for r in cover_tbl.rows]
assert cells[1][1:] == ['Trần Đức Dũng', 'SE183897'] and cells[2][1:] == ['Nguyễn Hoàng Nhân', 'SE183098'], cells
assert cells[3][1:] == ['Trương Trường Quí', 'SE183409'] and cells[4][1:] == ['Phùng Gia Đức', 'SE183187'], cells
assert 'Lê Tiến Dũng' in cells[5] and 'GFA26IA08-KLTN-Fall26' in cells[6], cells

# abstract
abs_p = [p for p in d.paragraphs if p.text.startswith('RL-ADPath turns SharpHound-format AD data')][0]
t = abs_p.text
old1 = 'The failure and detection probabilities are simulated, not measured.'
new1 = 'The failure and detection probabilities are literature-informed simulation parameters, not measured rates.'
old2 = 'The verification proved 67 per-task choke points on 14 distinct edges and 18 minimal two-edge cut sets.'
new2 = (old2 + ' A coverage-aware automatic mode verifies every in-scope entry–Domain Admins pair of an uploaded snapshot before any '
        'training and derives representative pairs for deep analysis from structural evidence only; on a lab collection it '
        'concluded 37 of 37 pairs.')
assert t.count(old1) == 1 and t.count(old2) == 1
set_text(abs_p, t.replace(old1, new1).replace(old2, new2))
LOG.append({'front': 'abstract', 'note': 'probability wording; one sentence on the coverage-aware automatic analysis (RQ3)'})

ack = para_eq('ACKNOWLEDGEMENT')
set_text(ack, 'ACKNOWLEDGEMENTS')
LOG.append({'front': 'acknowledgements', 'note': 'heading ACKNOWLEDGEMENT -> ACKNOWLEDGEMENTS'})

# front-matter headings in the TOC (outline level 1 = TOC1), appearance unchanged
for title in ('ABSTRACT', 'ACKNOWLEDGEMENTS', 'TABLE OF CONTENTS', 'LIST OF FIGURES', 'LIST OF TABLES', 'ABBREVIATIONS'):
    p = para_eq(title)
    ppr = p._p.get_or_add_pPr()
    for old in ppr.findall(qn('w:outlineLvl')):
        ppr.remove(old)
    ol = OxmlElement('w:outlineLvl')
    ol.set(qn('w:val'), '0')
    # schema position: outlineLvl comes after jc / textAlignment etc.; appending before rPr/sectPr/pPrChange is valid
    rpr = ppr.find(qn('w:rPr'))
    if rpr is not None:
        rpr.addprevious(ol)
    else:
        ppr.append(ol)
# an empty paragraph before a page-breaking front-matter heading can spill onto its own page (blank page after the
# List of Tables); the heading already starts a new page, so the empty spacer is removed
for title in ('LIST OF FIGURES', 'LIST OF TABLES', 'ABBREVIATIONS'):
    h = para_eq(title)
    prev = h._p.getprevious()
    pb = h.paragraph_format.page_break_before or any(br.get(qn('w:type')) == 'page' for br in h._p.iter(qn('w:br')))
    if prev is not None and prev.tag == qn('w:p') and not ''.join(t.text or '' for t in prev.iter(qn('w:t'))).strip() \
            and prev.find('.//' + qn('w:fldChar')) is None and prev.find('.//' + qn('w:drawing')) is None and pb:
        prev.getparent().remove(prev)
        LOG.append({'front': 'spacer', 'note': f'empty paragraph before {title} removed'})
# abbreviation list checked against the v3.2 text: drop entries that no longer occur, add entries the text uses
abbr_tbl = d.tables[1]
assert abbr_tbl.rows[0].cells[0].text.strip() == 'Abbreviation'
UNUSED = {'POMDP', 'RNG', 'SOC'}
ADD = {'EDR': 'Endpoint Detection and Response', 'GCN': 'Graph Convolutional Network', 'HTTP': 'Hypertext Transfer Protocol',
       'IDS': 'Intrusion Detection System', 'ILP': 'Integer Linear Programming', 'LSASS': 'Local Security Authority Subsystem Service',
       'MIP': 'Mixed-Integer Programming', 'NN': 'Neural Network'}
for r in list(abbr_tbl.rows[1:]):
    if r.cells[0].text.strip() in UNUSED:
        r._tr.getparent().remove(r._tr)
template = abbr_tbl.rows[1]._tr
for key, meaning in ADD.items():
    rows = list(abbr_tbl.rows[1:])
    after = None
    for r in rows:
        if r.cells[0].text.strip().split(' /')[0].upper() < key:
            after = r
    new_tr = copy.deepcopy(template)
    (after._tr if after is not None else abbr_tbl.rows[0]._tr).addnext(new_tr)
    from docx.table import _Row
    nr = _Row(new_tr, abbr_tbl)
    set_text(nr.cells[0].paragraphs[0], key)
    set_text(nr.cells[1].paragraphs[0], meaning)
LOG.append({'front': 'abbreviations', 'note': f'removed unused {sorted(UNUSED)}; added {sorted(ADD)}'})
LOG.append({'front': 'TOC', 'note': 'Abstract, Acknowledgements, Table of Contents, List of Figures, List of Tables and Abbreviations given outline level 1 so the TOC field lists them'})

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

BD._auto_hyphenation(d)
BD._modern_compat(d)
d.save(str(OUT))
print('stats', {k: (v if k != 'eq_fail' else len(v)) for k, v in stats.items()})
print('tables', len(d.tables), 'sections', len(d.sections))
(HERE / 'build_log.json').write_text(json.dumps({'figures': LOG, 'tmap': tmap, 'fmap': fmap, 'amap': amap, 'stats': stats},
                                                indent=1, ensure_ascii=False), encoding='utf8')
print('written', OUT)

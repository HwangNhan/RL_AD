"""Build the Vietnamese defense study guide (.docx) from parts/*.md. Subset of Markdown: #, ##, ### headings; paragraphs; '- ' bullets
(two-space indent = level 2); '1. ' numbered items; tables with '|'; ``` code blocks; '> ' callouts; **bold** and *italic* inline.
Usage (from A1): python report/defense_guide/build_guide.py <out.docx>"""
import re
import sys
from pathlib import Path

import docx
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).parent
FONT = 'Times New Roman'
d = docx.Document()
sec = d.sections[0]
sec.orientation = WD_ORIENT.PORTRAIT
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.5)
sec.top_margin = sec.bottom_margin = Cm(2.3)

st = d.styles['Normal']
st.font.name = FONT
st.font.size = Pt(13)
st.element.rPr.rFonts.set(qn('w:eastAsia'), FONT)
st.paragraph_format.space_after = Pt(6)
st.paragraph_format.line_spacing = 1.3
for name, size, color in (('Heading 1', 18, '1F3864'), ('Heading 2', 15, '2E5597'), ('Heading 3', 13.5, '2E5597')):
    h = d.styles[name]
    h.font.name = FONT
    h.font.size = Pt(size)
    h.font.bold = True
    h.font.color.rgb = RGBColor.from_string(color)
    h.element.rPr.rFonts.set(qn('w:eastAsia'), FONT)
    h.element.rPr.rFonts.set(qn('w:ascii'), FONT)
    h.element.rPr.rFonts.set(qn('w:hAnsi'), FONT)
    h.paragraph_format.space_before = Pt(14 if name != 'Heading 1' else 0)
    h.paragraph_format.space_after = Pt(8)
    h.paragraph_format.keep_with_next = True

# footer page number
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER


def field(par, code):
    r = par.add_run()
    for kind, text in (('begin', None), (None, code), ('separate', None), ('end', None)):
        if kind:
            e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), kind)
        else:
            e = OxmlElement('w:instrText'); e.set(qn('xml:space'), 'preserve'); e.text = text
        r._r.append(e)
    return r


field(fp, ' PAGE ')

# cover
for text, size, bold, before in (('RL-ADPath', 30, True, 120), ('TÀI LIỆU ÔN TẬP BẢO VỆ ĐỒ ÁN', 20, True, 24),
                                 ('Giải thích chi tiết mô hình, thuật toán, số liệu, demo và giới hạn', 14, False, 12),
                                 ('Bám theo báo cáo RL_ADPath_Capstone_Report_v3_5_Final_Candidate', 12, False, 160),
                                 ('Tài liệu học tập nội bộ – không thay thế báo cáo', 12, False, 6)):
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(before)
    r = p.add_run(text)
    r.font.size, r.bold = Pt(size), bold
p.add_run().add_break(WD_BREAK.PAGE)
h = d.add_paragraph(); _r = h.add_run('MỤC LỤC'); _r.bold = True; _r.font.size = Pt(18); _r.font.color.rgb = RGBColor.from_string('1F3864')
p = d.add_paragraph()
field(p, ' TOC \\o "1-2" \\h \\z \\u ')
p.add_run().add_break(WD_BREAK.PAGE)

INLINE = re.compile(r'(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)')


def add_inline(par, text, size=None, bold=False):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            r = par.add_run(part[2:-2]); r.bold = True
        elif part.startswith('`') and part.endswith('`'):
            r = par.add_run(part[1:-1]); r.font.name = 'Consolas'; r.font.size = Pt(11)
        elif part.startswith('*') and part.endswith('*') and len(part) > 2:
            r = par.add_run(part[1:-1]); r.italic = True
        else:
            r = par.add_run(part)
        if bold:
            r.bold = True
        if size and r.font.name != 'Consolas':
            r.font.size = Pt(size)


def shade(cell_or_par, fill):
    el = cell_or_par._tc.get_or_add_tcPr() if hasattr(cell_or_par, '_tc') else cell_or_par._p.get_or_add_pPr()
    s = OxmlElement('w:shd'); s.set(qn('w:val'), 'clear'); s.set(qn('w:color'), 'auto'); s.set(qn('w:fill'), fill)
    el.append(s)


def table(rows):
    rows = [r for r in rows if not re.match(r'^\|\s*:?-{2,}', r)]
    cells = [[c.strip() for c in r.strip().strip('|').split('|')] for r in rows]
    n = max(len(c) for c in cells)
    t = d.add_table(rows=len(cells), cols=n)
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(cells):
        for j in range(n):
            cell = t.cell(i, j)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            cell.paragraphs[0].paragraph_format.line_spacing = 1.1
            add_inline(cell.paragraphs[0], row[j] if j < len(row) else '', size=11, bold=(i == 0))
            if i == 0:
                shade(cell, 'D9E2F3')
    d.add_paragraph().paragraph_format.space_after = Pt(2)


first_h1 = True
for f in sorted((HERE / 'parts').glob('p*.md')):
    lines = f.read_text(encoding='utf8').splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith('```'):
            j = i + 1
            while not lines[j].startswith('```'):
                j += 1
            for code in lines[i + 1:j]:
                p = d.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.left_indent = Cm(0.5)
                r = p.add_run(code); r.font.name = 'Consolas'; r.font.size = Pt(10)
                shade(p, 'F2F2F2')
            d.add_paragraph().paragraph_format.space_after = Pt(2)
            i = j + 1
            continue
        if ln.startswith('|'):
            j = i
            while j < len(lines) and lines[j].startswith('|'):
                j += 1
            table(lines[i:j])
            i = j
            continue
        if ln.startswith('# '):
            p = d.add_paragraph(style='Heading 1')
            if not first_h1:
                p.paragraph_format.page_break_before = True
            first_h1 = False
            add_inline(p, ln[2:])
        elif ln.startswith('## '):
            add_inline(d.add_paragraph(style='Heading 2'), ln[3:])
        elif ln.startswith('### '):
            add_inline(d.add_paragraph(style='Heading 3'), ln[4:])
        elif ln.startswith('> '):
            p = d.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.4)
            p.paragraph_format.right_indent = Cm(0.4)
            shade(p, 'FFF2CC')
            add_inline(p, ln[2:])
        elif re.match(r'^\s*- ', ln):
            lvl = 2 if ln.startswith('  ') else 1
            p = d.add_paragraph(style='List Bullet' if lvl == 1 else 'List Bullet 2')
            p.paragraph_format.space_after = Pt(3)
            add_inline(p, ln.strip()[2:])
        elif re.match(r'^\s*\d+\. ', ln):
            m = re.match(r'^(\s*)(\d+)\. (.*)$', ln)
            p = d.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.9 + (0.6 if m.group(1) else 0))
            p.paragraph_format.first_line_indent = Cm(-0.6)
            p.paragraph_format.space_after = Pt(3)
            add_inline(p, f'{m.group(2)}. {m.group(3)}')
        elif ln.strip():
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_inline(p, ln)
        i += 1

for s in ('List Bullet', 'List Bullet 2'):
    d.styles[s].font.name = FONT
    d.styles[s].font.size = Pt(13)
out = sys.argv[1]
d.save(out)
print('saved', out)

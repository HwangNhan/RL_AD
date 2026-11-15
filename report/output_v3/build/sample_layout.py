"""Document-level layout following the FPT sample report (9609_HCM_SU26IA01_GSU01_HCM_AVIPS_Report.pdf), used only as a
formatting reference: A4, 1-inch margins, Times New Roman 13 pt, 1.15 line spacing, first-line indent, 18-pt centred
chapter/front-matter headings, centred page number in the footer (none on the cover), LIST OF FIGURES / LIST OF TABLES,
abbreviation table with a header row, keywords under the abstract, and a cover laid out like the sample.
Content of Chapters 1-2 is never changed here (formatting only, plus the heading separator "CHAPTER n - TITLE")."""
import copy
import re

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor
from docx.text.paragraph import Paragraph

FONT = 'Times New Roman'
BODY = 12
LINE = 1.15
FRONT_HEADINGS = ('ABSTRACT', 'ACKNOWLEDGEMENT', 'ACKNOWLEDGEMENTS', 'TABLE OF CONTENTS', 'LIST OF FIGURES',
                  'LIST OF TABLES', 'ABBREVIATIONS')


def _field_run(p, instr, placeholder=''):
    r = p.add_run()
    fb = OxmlElement('w:fldChar'); fb.set(qn('w:fldCharType'), 'begin')
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = instr
    fs = OxmlElement('w:fldChar'); fs.set(qn('w:fldCharType'), 'separate')
    t = OxmlElement('w:t'); t.text = placeholder
    fe = OxmlElement('w:fldChar'); fe.set(qn('w:fldCharType'), 'end')
    for el in (fb, it, fs, t, fe):
        r._r.append(el)
    return r


def page_setup(doc):
    for s in doc.sections:
        s.page_width, s.page_height = Mm(210), Mm(297)
        s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(1)
        s.different_first_page_header_footer = True     # no page number on the cover / title page
        ft = s.footer
        for p in list(ft.paragraphs):
            p._p.getparent().remove(p._p)
        p = ft.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = _field_run(p, ' PAGE ', '1')
        r.font.size = Pt(11)
        r.font.name = FONT
        for fp in s.first_page_footer.paragraphs:
            for r in fp.runs:
                r.text = ''


def _heading_para(doc, text, before_el=None, after_el=None, page_break=True):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(18)
    r.font.name = FONT
    r.font.color.rgb = RGBColor(0, 0, 0)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.page_break_before = page_break
    if after_el is not None:
        after_el.addnext(p._p)
    return p


def add_lists(doc, after_el):
    """Insert LIST OF FIGURES and LIST OF TABLES (Word TOC fields over the SEQ captions) after `after_el`."""
    last = after_el
    for title, seq in (('LIST OF FIGURES', 'Figure'), ('LIST OF TABLES', 'Table')):
        h = _heading_para(doc, title, after_el=last)
        p = doc.add_paragraph()
        _field_run(p, f' TOC \\h \\z \\c "{seq}" ', 'Right-click to update the list.')
        h._p.addnext(p._p)
        last = p._p
    return last


def format_front_and_ch12(doc, stop_text_prefix='CHAPTER 3'):
    """Front matter + Chapters 1-2 of the kept report: sample formatting, no content change."""
    started = False
    for p in doc.paragraphs:
        t = p.text.strip()
        if t.startswith(stop_text_prefix):
            break
        if t == 'ABSTRACT':
            started = True
        if not started or not t:
            continue
        runs = p.runs
        if t in FRONT_HEADINGS:
            for r in runs:
                r.font.size = Pt(18); r.bold = True
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(12)
            p.paragraph_format.keep_with_next = True
            if t != 'ABSTRACT':
                p.paragraph_format.page_break_before = True
            continue
        m = re.match(r'^CHAPTER (\d)\. (.*)$', t)
        if m:
            runs[0].text = f'CHAPTER {m.group(1)} - {m.group(2)}'
            for r in runs[1:]:
                r.text = ''
            for r in p.runs:
                r.font.size = Pt(18); r.bold = True
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(12)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.page_break_before = True
            continue
        if re.match(r'^\d\.\d\. ', t) and runs and runs[0].bold:
            for r in runs:
                r.font.size = Pt(13)
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.keep_with_next = True
            continue
        if p._p.find('.//' + qn('w:fldChar')) is not None:
            continue                        # TOC / list fields
        pf = p.paragraph_format
        pf.line_spacing = LINE
        pf.space_after = Pt(6)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if t.startswith('•') or re.match(r'^\d+\. ', t):
            pf.left_indent = Inches(0.35)
            pf.first_line_indent = Inches(-0.25) if t.startswith('•') else Inches(0)
        else:
            pf.first_line_indent = Inches(0.5)
        for r in runs:
            if not r.bold or (r.font.size is not None and r.font.size.pt < 14):
                r.font.size = Pt(BODY)


def add_keywords(doc, keywords):
    paras = doc.paragraphs
    i = next(k for k, p in enumerate(paras) if p.text.strip() == 'ABSTRACT')
    j = i + 1
    while j < len(paras) and paras[j].text.strip() and paras[j].text.strip() not in FRONT_HEADINGS:
        j += 1
    last = paras[j - 1]
    p = doc.add_paragraph()
    r = p.add_run('Keywords: '); r.bold = True; r.font.size = Pt(BODY); r.font.name = FONT
    r = p.add_run(keywords); r.italic = True; r.font.size = Pt(BODY); r.font.name = FONT
    p.paragraph_format.first_line_indent = Inches(0.5)
    p.paragraph_format.space_before = Pt(6)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    last._p.addnext(p._p)


def _set_borders(tbl, color='808080'):
    tblPr = tbl._tbl.tblPr
    b = OxmlElement('w:tblBorders')
    for e in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{e}'); el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), '4'); el.set(qn('w:color'), color)
        b.append(el)
    tblPr.append(b)


def _cell(c, text, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, size=12):
    p = c.paragraphs[0]
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    r = p.add_run(text); r.bold = bold; r.font.size = Pt(size); r.font.name = FONT
    p.alignment = align
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.first_line_indent = Inches(0)


def cover(doc, members, supervisor, code, date_line):
    """Cover laid out like the sample: ministry line, FPT UNIVERSITY, document type, title, member table, date."""
    body = doc.element.body
    paras = doc.paragraphs
    logo = paras[0]
    top = doc.add_paragraph()
    r = top.add_run('MINISTRY OF EDUCATION AND TRAINING'); r.bold = True; r.font.size = Pt(13); r.font.name = FONT
    top.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    logo._p.addprevious(top._p)
    uni = doc.add_paragraph()
    r = uni.add_run('FPT UNIVERSITY'); r.bold = True; r.font.size = Pt(28); r.font.name = FONT
    uni.alignment = WD_ALIGN_PARAGRAPH.CENTER
    uni.paragraph_format.space_before = Pt(18)
    logo._p.addnext(uni._p)
    # member table: replace the first table of the document
    old = doc.tables[0]
    n = len(members)
    t = doc.add_table(rows=n + 3, cols=3)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_borders(t)
    _cell(t.cell(0, 1), 'Student Name', bold=True)
    _cell(t.cell(0, 2), 'Student ID', bold=True)
    for i, (name, sid) in enumerate(members, start=1):
        _cell(t.cell(i, 1), name)
        _cell(t.cell(i, 2), sid)
    g = t.cell(0, 0).merge(t.cell(n, 0))
    _cell(g, 'Group Members', bold=True)
    g.vertical_alignment = 1
    sup = t.cell(n + 1, 1).merge(t.cell(n + 1, 2)); _cell(sup, supervisor)
    _cell(t.cell(n + 1, 0), 'Supervisor', bold=True)
    cd = t.cell(n + 2, 1).merge(t.cell(n + 2, 2)); _cell(cd, code)
    _cell(t.cell(n + 2, 0), 'Capstone Project Code', bold=True)
    for row, w in ((0, 2.3), (1, 2.6), (2, 1.6)):
        for rr in t.rows:
            rr.cells[row].width = Inches(w)
    old._tbl.addprevious(t._tbl)
    old._tbl.getparent().remove(old._tbl)
    # date line after the table, then the page break that already precedes ABSTRACT
    dl = doc.add_paragraph()
    r = dl.add_run(date_line); r.italic = True; r.font.size = Pt(13); r.font.name = FONT
    dl.alignment = WD_ALIGN_PARAGRAPH.CENTER
    dl.paragraph_format.space_before = Pt(48)
    t._tbl.addnext(dl._p)
    # keep the cover on one page: drop empty paragraphs between the table and ABSTRACT
    nxt = dl._p.getnext()
    while nxt is not None and nxt.tag == qn('w:p'):
        par = Paragraph(nxt, logo._parent)
        if par.text.strip() == 'ABSTRACT':
            par.paragraph_format.page_break_before = True
            break
        follow = nxt.getnext()
        if not par.text.strip() and par._p.find('.//' + qn('w:drawing')) is None:
            nxt.getparent().remove(nxt)
        nxt = follow


def abbreviations(doc, extra):
    """Abbreviation table: add a header row (Abbreviation | Meaning) and the abbreviations used in Chapters 3-6."""
    i = next(k for k, p in enumerate(doc.paragraphs) if p.text.strip() == 'ABBREVIATIONS')
    head = doc.paragraphs[i]
    el = head._p.getnext()
    while el is not None and el.tag != qn('w:tbl'):
        el = el.getnext()
    from docx.table import Table
    old = Table(el, head._parent)
    entries = {}
    for r in old.rows:
        a, b = r.cells[0].text.strip(), r.cells[1].text.strip()
        if a:
            entries[a] = b
    for a, b in extra.items():
        entries.setdefault(a, b)
    keys = sorted(entries, key=lambda x: x.lower())
    t = doc.add_table(rows=len(keys) + 1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_borders(t)
    _cell(t.cell(0, 0), 'Abbreviation', bold=True, size=BODY)
    _cell(t.cell(0, 1), 'Meaning', bold=True, size=BODY)
    for k, a in enumerate(keys, start=1):
        _cell(t.cell(k, 0), a, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, size=BODY)
        _cell(t.cell(k, 1), entries[a], align=WD_ALIGN_PARAGRAPH.LEFT, size=BODY)
    for rr in t.rows:
        rr.cells[0].width = Inches(1.6)
        rr.cells[1].width = Inches(4.6)
    trPr = t.rows[0]._tr.get_or_add_trPr(); th = OxmlElement('w:tblHeader'); trPr.append(th)
    el.addprevious(t._tbl)
    el.getparent().remove(el)
    return len(keys)

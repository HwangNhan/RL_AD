"""Build RL_ADPath_Chapter_3_6_Draft.docx and RL_ADPath_Capstone_Report_Full_Draft.docx from the chapter Markdown files.

The original report (Downloads/Active_Directory_RL_Report.docx) is only read and copied; it is never written.
"""
import copy
import os
import re
import shutil
import sys

import docx
import latex2mathml.converter as l2m
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typography as TY  # noqa: E402
import sample_layout as SL  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
MDDIR = os.environ.get('RLAD_MD', os.path.dirname(HERE))  # RLAD_MD selects another chapter set (e.g. the Vietnamese one)
OUTDIR = os.environ.get('RLAD_OUT', MDDIR)  # where the .docx files are written
ORIG = r'C:\Users\NguyenNhan\Downloads\Active_Directory_RL_Report.docx'
CHAPTERS = [os.path.join(MDDIR, f'CHAPTER_{n}_DRAFT.md') for n in (3, 4, 5, 6)]
APPENDIX = os.path.join(MDDIR, 'APPENDIX_DRAFT.md')   # emitted after the References
CHAPTER1 = os.path.join(MDDIR, 'CHAPTER_1_DRAFT.md')  # v2: Chapter 1 is emitted from Markdown
CHAPTER2 = os.path.join(MDDIR, 'CHAPTER_2_DRAFT.md')  # rewritten literature review; replaces the original Chapter 2 body
if os.path.exists(APPENDIX):
    CHAPTERS.append(APPENDIX)
INCLUDE_ARTIFACTS = False   # final review: internal evidence is not listed next to the IEEE references
FULL_NAME = os.environ.get('RLAD_FULLNAME', 'RL_ADPath_Capstone_Report_Full_Draft.docx')
FIGDIR = os.path.join(HERE, 'figures')
XSL = etree.XSLT(etree.parse(r'C:\Program Files\Microsoft Office\Office16\MML2OMML.XSL'))
FONT = 'Times New Roman'
TEXT_WIDTH_DXA = 9026  # A4 (210 mm) minus 2 x 25.4 mm margins
BODY = 12            # body font size (pt): Times New Roman 12 (final concise version)
LINE = 1.15          # body line spacing

# ---------------- references ----------------
REFS_CH12 = {}  # filled from the original document (verbatim)
NEW_REFS = {
    11: 'N. L. Nguyen, N. Falkner, and H. Nguyen, "ADSynth: Synthesizing realistic Active Directory attack graphs," in Proc. 54th Annu. IEEE/IFIP Int. Conf. Dependable Syst. Netw. (DSN), 2024, pp. 66–74, doi: 10.1109/DSN58291.2024.00021.',
    12: 'C. J. C. H. Watkins and P. Dayan, "Q-learning," Machine Learning, vol. 8, no. 3–4, pp. 279–292, 1992, doi: 10.1007/BF00992698.',
    13: 'M. Rigaki, O. Lukáš, C. Catania, and S. Garcia, "Out of the cage: How stochastic parrots win in cyber security environments," in Proc. 16th Int. Conf. Agents Artif. Intell. (ICAART), vol. 3, 2024, pp. 774–781, doi: 10.5220/0012391800003636.',
    14: 'SpecterOps, "About BloodHound edges," BloodHound documentation. [Online]. Available: URL to be confirmed by the authors (accessed: date to be recorded).',
    15: 'SpecterOps, "SharpHound data collection and permissions," SpecterOps support documentation. [Online]. Available: URL to be confirmed by the authors (accessed: date to be recorded).',
    16: 'The MITRE Corporation, "Steal or forge Kerberos tickets: Kerberoasting, Sub-technique T1558.003," MITRE ATT&CK Enterprise. [Online]. Available: https://attack.mitre.org/techniques/T1558/003/ (accessed: date to be recorded).',
    17: 'J. Zeng, S. Wu, Y. Chen, R. Zeng, and C. Wu, "Survey of attack graph analysis methods from the perspective of data and knowledge processing," Security and Communication Networks, vol. 2019, Art. no. 2031063, 2019, doi: 10.1155/2019/2031063.',
    18: 'D. Goel, M. Ward, A. Neumann, F. Neumann, H. Nguyen, and M. Guo, "Defending Active Directory by combining neural network based dynamic program and evolutionary diversity optimisation," arXiv preprint arXiv:2204.03397v3, 2022.',
    19: 'E. W. Dijkstra, "A note on two problems in connexion with graphs," Numerische Mathematik, vol. 1, pp. 269–271, 1959, doi: 10.1007/BF01386390.',
    20: 'F. Wilcoxon, "Individual comparisons by ranking methods," Biometrics Bulletin, vol. 1, no. 6, pp. 80–83, 1945.',
    21: 'S. Holm, "A simple sequentially rejective multiple test procedure," Scandinavian Journal of Statistics, vol. 6, no. 2, pp. 65–70, 1979.',
    22: 'B. Efron, "Bootstrap methods: Another look at the jackknife," The Annals of Statistics, vol. 7, no. 1, pp. 1–26, 1979, doi: 10.1214/aos/1176344552.',
    23: 'L. Kotlaba, S. Buchovecká, and R. Lórencz, "Active Directory Kerberoasting attack: Monitoring and detection techniques," in Proc. 6th Int. Conf. Inf. Syst. Secur. Privacy (ICISSP), 2020, pp. 432–439, doi: 10.5220/0008955004320439.',
    24: 'L. Kotlaba, S. Buchovecká, and R. Lórencz, "Active Directory Kerberoasting attack: Detection using machine learning techniques," in Proc. 7th Int. Conf. Inf. Syst. Secur. Privacy (ICISSP), 2021, pp. 376–383, doi: 10.5220/0010202803760383.',
}
try:
    from internal_refs import INTERNAL
except ImportError:
    sys.path.insert(0, HERE)
    from internal_refs import INTERNAL
for _k, (_txt, _pats) in INTERNAL.items():
    NEW_REFS.setdefault(_k, _txt)
SOURCE_ID = {3: 'S09', 5: 'S08', 6: 'S06', 9: 'S14', 10: 'S01', 11: 'S20', 12: 'S02', 13: 'S04', 14: 'S15', 15: 'S16', 16: 'S18', 17: 'S19', 18: 'S05', 19: 'S03', 20: 'tracker: Wilcoxon', 21: 'tracker: Holm', 22: 'tracker: Efron', 23: 'S11 (replaced: real paper at the DOI)', 24: 'S12 (title corrected)'}
for _k in INTERNAL:
    SOURCE_ID.setdefault(_k, 'internal evidence (project)')
FINAL_ARTIFACTS = {}
if os.path.exists(os.path.join(HERE, 'refs_final.py')):  # numbering frozen by finalize_md.py
    sys.path.insert(0, HERE)
    from refs_final import FINAL_REFS, FINAL_SOURCE_ID
    try:
        from refs_final import FINAL_ARTIFACTS
    except ImportError:
        FINAL_ARTIFACTS = {}
    NEW_REFS = dict(FINAL_REFS)
    SOURCE_ID = dict(FINAL_SOURCE_ID)


# ---------------- markdown parsing ----------------
def read_blocks(path):
    lines = open(path, encoding='utf8').read().split('\n')
    blocks, i = [], 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue
        if s.startswith('```'):
            j = i + 1
            code = []
            while not lines[j].strip().startswith('```'):
                code.append(lines[j])
                j += 1
            blocks.append(('code', code))
            i = j + 1
            continue
        if s.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in re.split(r'(?<!\\)\|', r.strip('|'))] for r in rows]
            cells = [r for r in cells if not all(re.fullmatch(r':?-{3,}:?', c) for c in r)]
            blocks.append(('table', cells))
            continue
        m = re.match(r'^(#{1,3}) (.*)$', s)
        if m:
            blocks.append(('h%d' % len(m.group(1)), m.group(2)))
            i += 1
            continue
        m = re.match(r'^\$\$(.*)\$\$\s*\((\d+\.\d+)\)\s*$', s)
        if m:
            blocks.append(('eq', m.group(1).strip(), m.group(2)))
            i += 1
            continue
        m = re.match(r'^!\[(.*)\]\(fig:(.*)\)$', s)
        if m:
            blocks.append(('fig', m.group(1), m.group(2)))
            i += 1
            continue
        if re.match(r'^Table [0-9?a-z.]+: ', s) or re.match(r'^Algorithm [0-9.]+: ', s):
            blocks.append(('caption', s))
            i += 1
            continue
        m = re.match(r'^(\s*)(- |\d+\. )(.*)$', ln)
        if m:
            items = []
            while i < len(lines):
                m2 = re.match(r'^(\s*)(- |\d+\. )(.*)$', lines[i])
                if not m2:
                    if lines[i].strip() and lines[i].startswith('   ') and items:
                        items[-1][2] += ' ' + lines[i].strip()
                        i += 1
                        continue
                    break
                level = len(m2.group(1)) // 2
                kind = 'num' if m2.group(2)[0].isdigit() else 'bul'
                items.append([level, kind, m2.group(3), m2.group(2).strip()])
                i += 1
            blocks.append(('list', items))
            continue
        para = [s]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r'^(#|\||!\[|\$\$|```|\s*- |\s*\d+\. )', lines[i].strip()):
            para.append(lines[i].strip())
            i += 1
        blocks.append(('p', ' '.join(para)))
    return blocks


# ---------------- numbering maps ----------------
def build_maps(all_blocks):
    """Global (report-wide) numbering of tables, figures and algorithms, as in the FPT sample report."""
    tmap, fmap, amap = {}, {}, {}
    nt = nf = na = 0
    for blocks in all_blocks:
        for b in blocks:
            if b[0] == 'caption' and b[1].startswith('Table'):
                nt += 1
                tmap[re.match(r'^Table ([0-9?a-z.]+):', b[1]).group(1)] = str(nt)
            elif b[0] == 'caption' and b[1].startswith('Algorithm'):
                na += 1
                amap[re.match(r'^Algorithm ([0-9.]+):', b[1]).group(1)] = str(na)
            elif b[0] == 'fig':
                nf += 1
                fmap[re.match(r'^Figure ([0-9?a-z.]+):', b[1]).group(1)] = str(nf)
    return tmap, fmap, amap


def ref_order(all_blocks):
    order = []
    for blocks in all_blocks:
        for b in blocks:
            texts = []
            if b[0] in ('p', 'caption', 'h1', 'h2', 'h3'):
                texts = [b[1]]
            elif b[0] == 'table':
                texts = [c for r in b[1] for c in r]
            elif b[0] == 'list':
                texts = [it[2] for it in b[1]]
            elif b[0] == 'fig':
                texts = [b[1]]
            for t in texts:
                for grp in re.findall(r'\[(\d+(?:\]?\s*[,–-]\s*\[?\d+)*)\]', t):
                    for n in re.findall(r'\d+', grp):
                        n = int(n)
                        if n >= 11 and n not in order:
                            order.append(n)
    remap = {old: 11 + i for i, old in enumerate(order)}
    return remap


LAB = r'(\d+(?:\.(?:\d+|\?[a-z]+))?)'


def apply_maps(t, tmap, fmap, rmap, amap=None):
    amap = amap or {}
    t = re.sub(r'Tables ' + LAB + r'–' + LAB, lambda m: f'Tables {tmap.get(m.group(1), m.group(1))}–{tmap.get(m.group(2), m.group(2))}', t)
    t = re.sub(r'Table ' + LAB, lambda m: 'Table ' + tmap.get(m.group(1), m.group(1)), t)
    t = re.sub(r'Figure ' + LAB, lambda m: 'Figure ' + fmap.get(m.group(1), m.group(1)), t)
    t = re.sub(r'Figs?\. ' + LAB, lambda m: 'Fig. ' + fmap.get(m.group(1), m.group(1)), t)
    t = re.sub(r'Algorithm ' + LAB, lambda m: 'Algorithm ' + amap.get(m.group(1), m.group(1)), t)

    def rr(m):
        inner = m.group(1)
        return '[' + re.sub(r'\d+', lambda k: str(rmap.get(int(k.group()), int(k.group()))), inner) + ']'
    t = re.sub(r'\[(\d+(?:\]?\s*[,–-]\s*\[?\d+)*)\]', rr, t)
    # IEEE: list adjacent citations in ascending order, e.g. "[34], [21]" -> "[21], [34]"
    # (academic numbers first, then project artifacts A1, A2, ...)
    def srt(m):
        labs = list(dict.fromkeys(re.findall(r'\[(A?\d+)\]', m.group())))
        labs.sort(key=lambda x: (x.startswith('A'), int(x.lstrip('A'))))
        return ', '.join(f'[{x}]' for x in labs)
    t = re.sub(r'\[A?\d+\](?:, \[A?\d+\])+', srt, t)
    return t


# ---------------- docx helpers ----------------
def set_cell_shading(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill)
    tcPr.append(shd)


_SUB = dict(zip('ₐₑₒₓₔₕₖₗₘₙₚₛₜᵢᵣᵤᵥⱼ', 'aeoxəhklmnpstiruvj'))
ALGO_SIZE = 11          # pt
ALGO_NUM_TAB = 0.55     # cm, right-aligned line numbers
ALGO_TEXT0 = 0.85       # cm, start of level-0 statement text
ALGO_STEP = 0.6         # cm per indentation level
ALGO_IO_HANG = 1.75     # cm, text start after "Input:" / "Output:"
_KW_START = re.compile(r'(for each|for|while|else if|else|if|return|procedure|function|otherwise:|with probability)(?=\W|$)')
_KW_ANY = re.compile(r'(?<![\w′])(then|do|return|if|else)(?![\w′])')


def _cm_twips(cm):
    return int(round(cm * 567))


def _algo_borders(tbl):
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement('w:tblBorders')
    for e in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{e}')
        if e in ('top', 'bottom'):
            el.set(qn('w:val'), 'single')
            el.set(qn('w:sz'), '8')
            el.set(qn('w:color'), '000000')
        else:
            el.set(qn('w:val'), 'nil')
        borders.append(el)
    tblPr.append(borders)


def _algo_run(p, text, bold=False, italic=False):
    for part, sub in _split_subscripts(text):
        r = p.add_run(part)
        r.font.name = FONT
        r.font.size = Pt(ALGO_SIZE)
        r.bold = bold or None
        r.italic = italic or None
        if sub:
            r.font.subscript = True
        rpr = r._element.get_or_add_rPr()
        rpr.append(OxmlElement('w:noProof'))   # no spell-check marks; prose typography skips these runs


def _algo_statement(p, text, for_line):
    """Write statement text with bold keywords; the part after ▷ is an italic comment."""
    text = re.sub(r' = (\S+)', ' = \\1', text)   # never split "x = value" across lines
    body, _, comment = text.partition('▷')
    m = _KW_START.match(body)
    pos = 0
    if m:
        _algo_run(p, m.group(1), bold=True)
        pos = m.end()
    rest = body[pos:]
    kw = _KW_ANY if not for_line else re.compile(_KW_ANY.pattern.replace('then|', 'then|to|'))
    last = 0
    for k in kw.finditer(rest):
        if k.start() > last:
            _algo_run(p, rest[last:k.start()])
        _algo_run(p, k.group(1), bold=True)
        last = k.end()
    if last < len(rest):
        _algo_run(p, rest[last:].rstrip() + (' ' if comment else ''))
    if comment:
        _algo_run(p, '▷ ' + comment.strip(), italic=True)


def _algo_line(p, ln):
    pf = p.paragraph_format
    fmt_par(p, after=1, line=1.0, keep_next=True, align=WD_ALIGN_PARAGRAPH.LEFT)
    if not ln.strip():
        pf.space_after = Pt(2)
        return
    m_io = re.match(r'(Input|Output):\s*(.*)', ln)
    m_num = re.match(r'\s*(\d+):(\s*)(.*)', ln)
    if m_io:
        pf.left_indent = Pt(_cm_twips(ALGO_IO_HANG) / 20)
        pf.first_line_indent = Pt(-_cm_twips(ALGO_IO_HANG) / 20)
        pf.tab_stops.add_tab_stop(Pt(_cm_twips(ALGO_IO_HANG) / 20))
        _algo_run(p, m_io.group(1) + ':', bold=True)
        _algo_run(p, '\t')
        _algo_statement(p, m_io.group(2), False)
        return
    if m_num:
        num, spaces, text = m_num.groups()
        level = max(0, (len(spaces) - 1) // 4)
    else:
        num, text = None, ln.strip()
        level = max(0, (len(ln) - len(ln.lstrip(' '))) // 4)
    start = ALGO_TEXT0 + level * ALGO_STEP
    pf.left_indent = Pt(_cm_twips(start) / 20)
    pf.first_line_indent = Pt(-_cm_twips(start) / 20)
    if num:
        pf.tab_stops.add_tab_stop(Pt(_cm_twips(ALGO_NUM_TAB) / 20), WD_TAB_ALIGNMENT.RIGHT)
    pf.tab_stops.add_tab_stop(Pt(_cm_twips(start) / 20))
    if num:
        _algo_run(p, '\t')
        r = p.add_run(num + ':')
        r.font.name = FONT
        r.font.size = Pt(ALGO_SIZE - 1)
    _algo_run(p, '\t')
    _algo_statement(p, text, text.startswith('for ') and not text.startswith('for each'))


def _split_subscripts(text):
    """Split text into (part, is_subscript) runs, mapping Unicode subscript letters to plain letters."""
    parts, buf, sub = [], '', False
    for ch in text:
        s = ch in _SUB
        if s != sub and buf:
            parts.append((buf, sub))
            buf = ''
        sub = s
        buf += _SUB.get(ch, ch)
    if buf:
        parts.append((buf, sub))
    return parts


def set_table_borders(tbl, size=4, color='808080', none=False):
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement('w:tblBorders')
    for e in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{e}')
        el.set(qn('w:val'), 'nil' if none else 'single')
        if not none:
            el.set(qn('w:sz'), str(size))
            el.set(qn('w:color'), color)
        borders.append(el)
    tblPr.append(borders)


def set_col_widths(tbl, widths):
    tbl.autofit = False
    tblPr = tbl._tbl.tblPr
    w = OxmlElement('w:tblW')
    w.set(qn('w:w'), str(sum(widths)))
    w.set(qn('w:type'), 'dxa')
    for old in tblPr.findall(qn('w:tblW')):
        tblPr.remove(old)
    tblPr.append(w)
    layout = OxmlElement('w:tblLayout')
    layout.set(qn('w:type'), 'fixed')
    tblPr.append(layout)
    grid = tbl._tbl.tblGrid
    for gc, wd in zip(grid.findall(qn('w:gridCol')), widths):
        gc.set(qn('w:w'), str(wd))
    for row in tbl.rows:
        for c, wd in zip(row.cells, widths):
            tcPr = c._tc.get_or_add_tcPr()
            tcW = tcPr.find(qn('w:tcW'))
            if tcW is None:
                tcW = OxmlElement('w:tcW')
                tcPr.append(tcW)
            tcW.set(qn('w:w'), str(wd))
            tcW.set(qn('w:type'), 'dxa')


def row_props(row, header=False):
    trPr = row._tr.get_or_add_trPr()
    cs = OxmlElement('w:cantSplit')
    trPr.append(cs)
    if header:
        th = OxmlElement('w:tblHeader')
        trPr.append(th)


def fmt_par(p, size=12, after=6, before=0, align=None, keep_next=False, line=None):
    pf = p.paragraph_format
    pf.space_after = Pt(after)
    pf.space_before = Pt(before)
    if line:
        pf.line_spacing = line
    if align is not None:
        p.alignment = align
    if keep_next:
        pf.keep_with_next = True


def add_runs(p, text, size=12, bold=False, italic=False, color=None, spelling=True):
    """Inline markdown: **bold**, *italic*, `code`; prose typography (US spelling, curly quotes, math subscripts)."""
    tokens = re.split(r'(\*\*[^*]+\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*\*(?![\w*]))', text)
    for tok in tokens:
        if not tok:
            continue
        b, it, code = bold, italic, False
        if tok.startswith('**') and tok.endswith('**') and len(tok) > 4:
            inner = tok[2:-2]
            if '`' in inner or re.search(r'(?<![\w*])\*[^*\s]', inner):
                add_runs(p, inner, size=size, bold=True, italic=italic, color=color, spelling=spelling)
                continue
            tok, b = inner, True
        elif tok.startswith('`') and tok.endswith('`'):
            tok, code = tok[1:-1], True
        elif tok.startswith('*') and tok.endswith('*') and len(tok) > 2:
            tok, it = tok[1:-1], True
        if code:
            pieces = [(tok, 'text')]   # no zero-width break characters (final-review rule)
        else:
            pieces = list(TY.split_math(TY.prose(tok, spelling)))
        for txt, kind in pieces:
            r = p.add_run(txt)
            r.bold = b
            r.italic = it or kind in ('base', 'var', 'sub', 'sup')
            r.font.size = Pt(size - 1 if code else size)
            r.font.name = 'Consolas' if code else FONT
            if kind in ('sub', 'subup'):
                r.font.subscript = True
            elif kind in ('sup', 'supup'):
                r.font.superscript = True
            if code:
                r._element.rPr.rFonts.set(qn('w:hAnsi'), 'Consolas')
            if color:
                r.font.color.rgb = RGBColor.from_string(color)
    return p


_SRC_MARK = re.compile(r'`|\[A\d+\]|outputs/|exports/|\.csv|\.json|\.md\b|\.py\b|corrected_results|lines \d')


def split_caption_source(text):
    """Move a trailing parenthesised source note (file paths / [A#] artifacts) out of the caption, so that the
    LIST OF FIGURES / LIST OF TABLES show short titles as in the sample report."""
    t = text.rstrip()
    if not t.endswith(')'):
        return text, None
    depth = 0
    for i in range(len(t) - 1, -1, -1):
        if t[i] == ')':
            depth += 1
        elif t[i] == '(':
            depth -= 1
            if depth == 0:
                inner = t[i + 1:-1].strip()
                if inner.startswith('Source:'):
                    return t[:i].rstrip(), inner[len('Source:'):].strip()
                if _SRC_MARK.search(inner):
                    return t[:i].rstrip(), inner
                return text, None
    return text, None


def add_seq_field(p, kind, num):
    """Word SEQ field (cached result = num) so that LIST OF FIGURES / TABLES can be generated by Word."""
    def run_with(child):
        r = p.add_run()
        r._r.append(child)
        return r
    fb = OxmlElement('w:fldChar'); fb.set(qn('w:fldCharType'), 'begin')
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = f' SEQ {kind} \\* ARABIC '
    fs = OxmlElement('w:fldChar'); fs.set(qn('w:fldCharType'), 'separate')
    fe = OxmlElement('w:fldChar'); fe.set(qn('w:fldCharType'), 'end')
    run_with(fb); run_with(it); run_with(fs)
    p.add_run(str(num))
    run_with(fe)


def latex_to_omml(latex):
    mml = l2m.convert(latex)
    omml = XSL(etree.fromstring(mml.encode('utf8')))
    root = omml.getroot()
    _stretch_braces(root)
    return root


def _stretch_braces(root):
    """MML2OMML writes a cases/array brace as a plain '{' run before the matrix, which Word does not stretch.
    Wrap '{' + matrix into an OMML delimiter (begChr '{', no endChr) so the brace spans all rows."""
    M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
    q = lambda t: '{%s}%s' % (M, t)  # noqa: E731
    for mat in list(root.iter(q('m'))):
        prev = mat.getprevious()
        if prev is None or prev.tag != q('r'):
            continue
        t = prev.find(q('t'))
        if t is None or not (t.text or '').endswith('{'):
            continue
        t.text = t.text[:-1]
        if not t.text:
            prev.getparent().remove(prev)
        d = etree.Element(q('d'))
        dpr = etree.SubElement(d, q('dPr'))
        etree.SubElement(dpr, q('begChr')).set(q('val'), '{')
        etree.SubElement(dpr, q('endChr')).set(q('val'), '')
        mat.addprevious(d)
        e = etree.SubElement(d, q('e'))
        e.append(mat)
        nxt = d.getnext()   # the empty closing fence run
        if nxt is not None and nxt.tag == q('r') and not ''.join(nxt.itertext()).strip():
            nxt.getparent().remove(nxt)


def move_before_sectpr(doc, el):
    body = doc.element.body
    sect = body.find(qn('w:sectPr'))
    if sect is not None:
        sect.addprevious(el)
    else:
        body.append(el)


def _break_tokens(cell):
    """Unbreakable pieces of a cell as Word lays them out: plain text breaks at spaces and after '/' or '-';
    code spans additionally break after '/', '_' and '.' (zero-width spaces are inserted by add_runs)."""
    out = []
    for part in re.split(r'(`[^`]+`)', cell):
        if not part:
            continue
        if part.startswith('`'):
            out += [t for t in re.split(r'(?<=[/_.])|\s+', part[1:-1]) if t]
        else:
            out += [t for t in re.split(r'\s+|(?<=[/\-–])', re.sub(r'\*', '', part)) if t]
    return out


def _tok_dxa(tok, fs, bold=False):
    """Approximate rendered width in dxa of one token in Times New Roman (em-fraction per character class)."""
    em = 0.0
    for ch in tok:
        if ch in 'mwMW':
            em += 0.9
        elif ch.isupper() or ch.isdigit() or ch in '_%&':
            em += 0.68
        elif ch in 'ijlft.,:;\'|!()[]':
            em += 0.3
        else:
            em += 0.5
    return int(em * fs * 20 * (1.08 if bold else 1.0))


class Emitter:
    def __init__(self, doc, tmap, fmap, rmap, stats, amap=None):
        self.doc, self.tmap, self.fmap, self.rmap, self.stats = doc, tmap, fmap, rmap, stats
        self.amap = amap or {}
        self.pending_caption = None

    def T(self, t):
        return apply_maps(t, self.tmap, self.fmap, self.rmap, self.amap)

    def para(self, style=None):
        p = self.doc.add_paragraph(style=style)
        return p

    def heading(self, level, text, page_break=False):
        text = self.T(text)
        style = {1: 'Heading 1', 2: 'Heading 2', 3: 'Heading 3'}[level]
        p = self.doc.add_paragraph(style=style)
        size = {1: 18, 2: 13, 3: 13}[level]
        add_runs(p, text, size=size, bold=True, color='000000')
        fmt_par(p, after=12 if level == 1 else 6, before=0 if level == 1 else 12, keep_next=True,
                align=WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT)
        if page_break:
            p.paragraph_format.page_break_before = True
        return p

    def body(self, text):
        p = self.para()
        add_runs(p, self.T(text), size=BODY)
        fmt_par(p, after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY, line=LINE)
        p.paragraph_format.first_line_indent = Inches(0.5)
        return p

    def caption(self, text, above=False):
        """Caption: italic, 11 pt, centred, numbered with a SEQ field; above tables/algorithms (returns the source note,
        which is then written below the object), below figures."""
        text = self.T(text)
        m = re.match(r'^(Table|Figure|Algorithm) ([0-9.]+):\s*(.*)$', text)
        kind, num, rest = m.group(1), m.group(2), m.group(3)
        rest, source = split_caption_source(rest)
        p = self.para('Caption') if 'Caption' in [st.name for st in self.doc.styles] else self.para()
        p.add_run(kind + ' ')
        add_seq_field(p, kind, num)
        p.add_run('. ')
        add_runs(p, rest, size=11, color='000000')
        for rr in p.runs:
            rr.italic = True
            rr.font.size = Pt(11)
            rr.font.name = FONT
            rr.font.color.rgb = RGBColor(0, 0, 0)
        if above:
            fmt_par(p, after=4, before=10, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
            return source
        fmt_par(p, after=2 if source else 10, before=4, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=bool(source))
        if source:
            self.source_line(source)
        return None

    def source_line(self, source, after=10):
        q = self.para()
        add_runs(q, 'Source: ' + source, size=10, color='000000')
        fmt_par(q, after=after, before=2, align=WD_ALIGN_PARAGRAPH.CENTER, line=1.0)
        return q

    def listblock(self, items):
        for level, kind, text, marker in items:
            text = self.T(text)
            if kind == 'bul':
                p = self.para('List Bullet' if level == 0 else 'List Bullet 2')
                add_runs(p, text, size=BODY)
            else:
                p = self.para()
                pf = p.paragraph_format
                pf.left_indent = Inches(0.35 + 0.3 * level)
                pf.first_line_indent = Inches(-0.3)
                add_runs(p, marker + ' ' + text, size=BODY)
            fmt_par(p, after=3, align=WD_ALIGN_PARAGRAPH.JUSTIFY, line=LINE)

    def equation(self, latex, num):
        p = self.para()
        pf = p.paragraph_format
        pf.tab_stops.add_tab_stop(Inches(3.13), WD_TAB_ALIGNMENT.CENTER)
        pf.tab_stops.add_tab_stop(Inches(6.26), WD_TAB_ALIGNMENT.RIGHT)
        fmt_par(p, after=6, before=6)
        p.add_run('\t')
        try:
            om = latex_to_omml(latex)
            p._p.append(om)
            self.stats['eq_ok'] += 1
        except Exception as e:  # fall back to text, recorded
            r = p.add_run(latex)
            r.italic = True
            self.stats['eq_fail'].append((num, str(e)[:80]))
        r = p.add_run('\t(' + num + ')')
        r.font.name = FONT
        r.font.size = Pt(BODY)

    def _section(self, landscape):
        from docx.enum.section import WD_ORIENT, WD_SECTION
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        sec.different_first_page_header_footer = False
        short, long_ = min(sec.page_width, sec.page_height), max(sec.page_width, sec.page_height)
        sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        sec.page_width, sec.page_height = (long_, short) if landscape else (short, long_)
        return sec

    def figure(self, cap, key):
        fixed, landscape, rotate = None, False, False
        if '|' in key:
            key, opt = key.split('|')
            if opt == 'landscape':
                landscape = True
            elif opt == 'rotate':
                rotate = True
            else:
                fixed = float(opt)
        path = os.path.join(FIGDIR, key + '.png')
        from PIL import Image
        if rotate:   # all pages stay portrait: a wide figure is turned 90° on its own portrait page
            rpath = os.path.join(FIGDIR, key + '_rotated.png')
            Image.open(path).transpose(Image.Transpose.ROTATE_90).save(rpath)
            path = rpath
        if landscape:
            self._section(True)
        p = self.para()
        fmt_par(p, after=2, before=6, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        if rotate:
            p.paragraph_format.page_break_before = True
        w, h = Image.open(path).size
        width, maxh = (fixed or 5.9), 4.6
        if landscape:
            width, maxh = 9.6, 5.7
        if rotate:
            width, maxh = 6.27, 8.55
        if h / w * width > maxh:
            width = maxh * w / h
        p.add_run().add_picture(path, width=Inches(width))
        self.caption(cap)
        if landscape:
            self._section(False)

    def table(self, rows):  # noqa: C901
        ncol = max(len(r) for r in rows)
        rows = [r + [''] * (ncol - len(r)) for r in rows]
        tbl = self.doc.add_table(rows=len(rows), cols=ncol)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(tbl)
        # column widths proportional to content length (bounded)
        fs = 11 if ncol <= 4 else (10 if ncol <= 6 else 9)
        lens, mins = [], []
        for j in range(ncol):
            L = [len(re.sub(r'[*`]', '', rows[i][j])) for i in range(len(rows))]
            lens.append(max(6, min(60, (sum(L) / len(L)) * 0.6 + max(L) * 0.4)))
            # body tokens (numbers, names) must not wrap; header words of up to 9 chars neither
            body = [w for i in range(1, len(rows)) for w in _break_tokens(rows[i][j])]
            hdr = [w for w in _break_tokens(rows[0][j])]
            need = max([_tok_dxa(w, fs) for w in body] + [_tok_dxa(w, fs, bold=True) for w in hdr if len(w) <= 9]
                       + [0])
            mins.append(min(int(TEXT_WIDTH_DXA * 0.35), need + 260))  # + cell padding (2 x 108) and slack
        if sum(mins) > TEXT_WIDTH_DXA * 0.9:
            k = TEXT_WIDTH_DXA * 0.9 / sum(mins)
            mins = [int(m * k) for m in mins]
        rest = TEXT_WIDTH_DXA - sum(mins)
        want = [max(0.0, TEXT_WIDTH_DXA * l / sum(lens) - m) for l, m in zip(lens, mins)]
        tw = sum(want) or 1.0
        widths = [int(m + rest * w / tw) for m, w in zip(mins, want)]
        scale = TEXT_WIDTH_DXA / sum(widths)
        widths = [int(w * scale) for w in widths]
        widths[-1] += TEXT_WIDTH_DXA - sum(widths)
        for i, r in enumerate(rows):
            row_props(tbl.rows[i], header=(i == 0))
            for j, c in enumerate(r):
                cell = tbl.rows[i].cells[j]
                cell.paragraphs[0].text = ''
                p = cell.paragraphs[0]
                add_runs(p, self.T(c), size=fs, bold=(i == 0))
                fmt_par(p, after=0, line=1.0, keep_next=(i < 2 and len(rows) > 2) or i == len(rows) - 1)
                if i == 0:
                    set_cell_shading(cell, 'D9E2F3')
        set_col_widths(tbl, widths)
        self.stats['tables'] += 1

    def code(self, lines):
        """Typeset an algorithm as academic pseudocode: proportional font, bold keywords, right-aligned
        line numbers, indentation by paragraph indents (wrapped lines hang under the statement),
        italic comments, and only a top and bottom rule."""
        tbl = self.doc.add_table(rows=1, cols=1)
        _algo_borders(tbl)
        cell = tbl.rows[0].cells[0]
        row_props(tbl.rows[0])
        first = True
        for ln in lines:
            p = cell.paragraphs[0] if first else cell.add_paragraph()
            first = False
            _algo_line(p, ln)
        set_col_widths(tbl, [TEXT_WIDTH_DXA])

    def emit(self, blocks):
        """Captions of tables and algorithms are written BELOW the object, as in the sample report."""
        pending = None
        for b in blocks:
            k = b[0]
            if k == 'caption':
                pending = b[1]
                continue
            src = None
            if pending and k in ('table', 'code'):
                src = self.caption(pending, above=True)
                pending = None
            if k == 'h1':
                self.heading(1, b[1], page_break=True)
            elif k == 'h2':
                self.heading(2, b[1])
            elif k == 'h3':
                self.heading(3, b[1])
            elif k == 'p':
                self.body(b[1])
            elif k == 'table':
                self.table(b[1])
            elif k == 'list':
                self.listblock(b[1])
            elif k == 'eq':
                self.equation(b[1], b[2])
            elif k == 'fig':
                self.figure(b[1], b[2])
            elif k == 'code':
                self.code(b[1])
            if src:
                self.source_line(src)
            elif k in ('table', 'code'):
                gap = self.para()
                fmt_par(gap, after=0, before=0, line=0.6)
        assert pending is None, pending


def style_headings(doc):
    for name, size in (('Heading 1', 18), ('Heading 2', 13), ('Heading 3', 13)):
        st = doc.styles[name]
        st.font.name = FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.italic = False
        st.font.color.rgb = RGBColor(0, 0, 0)
        rpr = st.element.get_or_add_rPr()
        rfonts = rpr.find(qn('w:rFonts'))
        if rfonts is None:
            rfonts = OxmlElement('w:rFonts')
            rpr.append(rfonts)
        for a in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
            rfonts.set(qn(a), FONT)
        for a in ('w:asciiTheme', 'w:hAnsiTheme', 'w:cstheme', 'w:eastAsiaTheme'):
            if rfonts.get(qn(a)) is not None:
                del rfonts.attrib[qn(a)]
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.space_before = Pt(12)
        st.paragraph_format.space_after = Pt(6)
    doc.styles['Heading 1'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.styles['Heading 1'].paragraph_format.space_before = Pt(0)
    doc.styles['Heading 1'].paragraph_format.space_after = Pt(12)
    for name in ('List Bullet', 'List Bullet 2', 'Caption'):
        st = doc.styles[name]
        st.font.name = FONT
        st.font.size = Pt(BODY if 'List' in name else 11)
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.font.italic = 'Caption' in name
    nst = doc.styles['Normal']
    nst.font.name = FONT
    nst.font.size = Pt(BODY)
    nst.paragraph_format.line_spacing = LINE
    nst.paragraph_format.space_after = Pt(6)


def references_section(doc, rmap, em):
    p = doc.add_paragraph(style='Heading 1')
    add_runs(p, 'REFERENCES', size=18, bold=True, color='000000')
    p.paragraph_format.page_break_before = True
    final = {}
    for n in range(1, 11):
        final[n] = REFS_CH12[n]
    for old, new in rmap.items():
        final[new] = NEW_REFS[old]
    def entry(label, text):
        q = doc.add_paragraph()
        q.paragraph_format.left_indent = Inches(0.5)
        q.paragraph_format.first_line_indent = Inches(-0.5)
        fmt_par(q, after=4, align=WD_ALIGN_PARAGRAPH.LEFT)
        add_runs(q, f'[{label}]\t{text}', size=BODY, spelling=False)
        q.paragraph_format.tab_stops.add_tab_stop(Inches(0.5))
    for n in sorted(final):
        entry(n, final[n])
    if FINAL_ARTIFACTS and INCLUDE_ARTIFACTS:
        h = doc.add_paragraph(style='Heading 1')
        add_runs(h, 'PROJECT EVIDENCE ARTIFACTS', size=18, bold=True, color='000000')
        h.paragraph_format.page_break_before = True
        intro = doc.add_paragraph()
        add_runs(intro, 'Internal records of the RL-ADPath project (source code, locked result files, pre-registered plans and '
                        'reports). They are cited as [A1], [A2], … to keep them separate from the academic references above; '
                        'paths are relative to the project repository.', size=BODY)
        fmt_par(intro, after=6, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        for k in sorted(FINAL_ARTIFACTS):
            entry(f'A{k}', FINAL_ARTIFACTS[k])
    return final


def clear_body(doc, keep_from=None):
    body = doc.element.body
    for el in list(body):
        if el.tag == qn('w:sectPr'):
            continue
        body.remove(el)


KEYWORDS = ('Active Directory, reinforcement learning, tabular Q-learning, Markov decision process, attack-path '
            'analysis, security choke points, counterfactual verification, BloodHound')
# names and IDs as given on the cover and in the Acknowledgement of the original report
MEMBERS = [('Trần Đức Dũng', 'SE183897'), ('Nguyễn Hoàng Nhân', 'SE183098'), ('Trương Trường Quí', 'SE183409'),
           ('Phùng Gia Đức', 'SE183187')]
EXTRA_ABBREVIATIONS = {
    'ACE': 'Access Control Entry', 'API': 'Application Programming Interface', 'BFS': 'Breadth-First Search',
    'C5': 'Frozen Q-learning configuration of the 615-run study (0.5/√n, 50,000 episodes)',
    'DACL': 'Discretionary Access Control List', 'DP': 'Dynamic Programming', 'JSON': 'JavaScript Object Notation',
    'LAPS': 'Local Administrator Password Solution', 'OOS': 'Out-of-Sample', 'OU': 'Organizational Unit',
    'RID': 'Relative Identifier', 'RNG': 'Random Number Generator', 'RQ': 'Research Question',
    'SHA-256': 'Secure Hash Algorithm (256-bit)', 'SID': 'Security Identifier', 'SPN': 'Service Principal Name',
    'T2': 'T2 Staged Q-policy (two-phase learning-rate schedule, 200,000 episodes)', 'UAT': 'User Acceptance Testing',
    'UI': 'User Interface', 'CSV': 'Comma-Separated Values',
}


def main():
    global REFS_CH12
    orig = docx.Document(ORIG)
    for p in orig.paragraphs:
        m = re.match(r'^\[(\d+)\]\s*(.*)$', p.text.strip())
        if m:
            REFS_CH12[int(m.group(1))] = m.group(2)
    assert sorted(REFS_CH12) == list(range(1, 11)), REFS_CH12.keys()
    from refs_ch12_verified import REFS_CH12_VERIFIED   # metadata verified in the citation audit
    REFS_CH12.update(REFS_CH12_VERIFIED)

    all_blocks = [read_blocks(p) for p in CHAPTERS]
    ch1_blocks = read_blocks(CHAPTER1)                              # v2: Chapters 1-2 emitted from Markdown, headings included
    ch2_blocks = read_blocks(CHAPTER2)
    tmap, fmap, amap = build_maps([ch1_blocks, ch2_blocks] + all_blocks)   # global numbering starts in Chapter 1
    rmap = ref_order(all_blocks)
    print('table map changes:', {k: v for k, v in tmap.items() if k != v})
    print('figure map changes:', {k: v for k, v in fmap.items() if k != v})
    print('reference remap:', rmap)
    assert set(rmap) == set(NEW_REFS), (set(NEW_REFS) - set(rmap), set(rmap) - set(NEW_REFS))

    outputs = {}
    # ---- (1) Chapter 3-6 draft (from a copy of the original, body replaced) ----
    tmp = os.path.join(HERE, '_tmp_ch36.docx')
    shutil.copyfile(ORIG, tmp)
    d = docx.Document(tmp)
    clear_body(d)
    style_headings(d)
    SL.page_setup(d)
    t = d.add_paragraph()
    add_runs(t, 'RL-ADPath Capstone Report — Chapters 3 to 6 (draft)', size=18, bold=True)
    fmt_par(t, after=6, align=WD_ALIGN_PARAGRAPH.CENTER)
    t2 = d.add_paragraph()
    add_runs(t2, 'Applying Reinforcement Learning to Predict Attack Paths and Identify Security Choke Points in Active Directory Environments', size=13)
    fmt_par(t2, after=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    toc_h = SL._heading_para(d, 'TABLE OF CONTENTS', after_el=t2._p, page_break=True)
    toc_d = toc_paragraph(d, insert_after=toc_h._p)
    SL.add_lists(d, toc_d._p)
    stats = {'eq_ok': 0, 'eq_fail': [], 'tables': 0}
    em = Emitter(d, tmap, fmap, rmap, stats, amap)
    nch = 4
    for blocks in all_blocks[:nch]:
        em.emit(blocks)
    final = references_section(d, rmap, em)
    for blocks in all_blocks[nch:]:
        em.emit(blocks)
    out1 = os.path.join(OUTDIR, 'RL_ADPath_Chapter_3_6_Draft.docx')
    try:
        d.save(out1)
    except PermissionError:  # the file is open in Word: never force it, write a side copy instead
        out1 = os.path.join(OUTDIR, 'RL_ADPath_Chapter_3_6_Draft_updated.docx')
        d.save(out1)
        print('LOCKED: wrote', out1)
    os.remove(tmp)
    outputs['ch36'] = out1
    print('stats', stats)

    # ---- (2) Full draft: original front matter + Ch1-2 kept, Ch3-6 + references appended ----
    tmp = os.path.join(HERE, '_tmp_full.docx')
    shutil.copyfile(ORIG, tmp)
    f = docx.Document(tmp)
    style_headings(f)
    SL.page_setup(f)
    body = f.element.body
    paras = f.paragraphs
    ref_idx = [i for i, p in enumerate(paras) if p.text.strip() == 'REFERENCES'][0]
    ref_el = paras[ref_idx]._p
    # remove the old references heading and everything after it (the full list is re-emitted with [1]-[10] verbatim)
    started = False
    for el in list(body):
        if el is ref_el:
            started = True
        if started and el.tag != qn('w:sectPr'):
            body.remove(el)
    # outline levels for Chapter 1-2 headings (appearance unchanged) so that the TOC field lists them
    for p in f.paragraphs:
        tx = p.text.strip()
        lvl = 0 if re.match(r'^CHAPTER \d\.', tx) else (1 if re.match(r'^\d\.\d\. ', tx) else None)
        if lvl is not None:
            pPr = p._p.get_or_add_pPr()
            ol = OxmlElement('w:outlineLvl')
            ol.set(qn('w:val'), str(lvl))
            pPr.append(ol)
    # Abstract / Chapter 1-2 corrections requested by the authors (Full Draft only; original untouched): ch12_fixes.py
    sys.path.insert(0, HERE)
    import ch12_fixes as CF
    done = set()
    for p in list(f.paragraphs):
        txt = p.text
        for start, new_txt in CF.PARA_REPLACE.items():
            if txt.startswith(start) and start not in done:
                txt = new_txt
                done.add(start)
        for old, new_txt in CF.SUBS:
            if old in txt:
                txt = txt.replace(old, new_txt)
                done.add(old)
        if txt != p.text:
            p.runs[0].text = txt
            for r in p.runs[1:]:
                r.text = ''
        for anchor, items in CF.INSERT_AFTER.items():
            if p.text.startswith(anchor) and anchor not in done:
                prev = p._p
                for item in items:
                    el = copy.deepcopy(p._p)
                    prev.addnext(el)
                    prev = el
                    from docx.text.paragraph import Paragraph as _P
                    np_ = _P(el, p._parent)
                    np_.runs[0].text = item
                    for r in np_.runs[1:]:
                        r.text = ''
                done.add(anchor)
    expected = set(CF.PARA_REPLACE) | {o for o, _ in CF.SUBS} | set(CF.INSERT_AFTER)
    assert done == expected, expected - done
    # Chapter 2: drop the original body after its heading (the references were removed above); the rewritten
    # chapter is emitted from CHAPTER_2_DRAFT.md right after the heading, before Chapters 3-6
    ch1_head = [p for p in f.paragraphs if p.text.strip().startswith('CHAPTER 1')][-1]._p   # v2: drop original Ch1-2
    started = False
    for el in list(body):
        if el is ch1_head:
            started = True
        if started and el.tag != qn('w:sectPr'):
            body.remove(el)
    # replace the manual TOC table (the table right after "TABLE OF CONTENTS") by a TOC field
    toc_head = [p for p in f.paragraphs if p.text.strip() == 'TABLE OF CONTENTS'][0]
    nxt = toc_head._p.getnext()
    while nxt is not None and nxt.tag != qn('w:tbl'):
        nxt = nxt.getnext()
    tocp = toc_paragraph(f, insert_after=toc_head._p)
    if nxt is not None:
        body.remove(nxt)
    SL.add_lists(f, tocp._p)
    # prose typography of the kept front matter and Chapters 1-2 (US spelling, curly quotes); runs keep their format
    for p in list(f.paragraphs) + [pp for t in f.tables for row in t.rows for c in row.cells for pp in c.paragraphs]:
        for r in p.runs:
            if not r.text or r.font.name == 'Consolas':
                continue
            if r._r.rPr is not None and r._r.rPr.find(qn('w:noProof')) is not None:
                continue  # algorithm pseudocode keeps its exact symbols
            if r._r.find(qn('w:fldChar')) is not None or r._r.find(qn('w:instrText')) is not None:
                continue  # never rewrite field runs (TOC, page numbers)
            new_txt = TY.split_citations(TY.prose(r.text))
            if new_txt != r.text:
                r.text = new_txt
    # layout of the sample report (formatting only for the kept Chapters 1-2)
    SL.format_front_and_ch12(f)
    SL.add_keywords(f, KEYWORDS)
    SL.cover(f, MEMBERS, 'Lê Tiến Dũng', 'GFA26IA08-KLTN-Fall26', 'November 2026')
    n_abbr = SL.abbreviations(f, EXTRA_ABBREVIATIONS)
    print('abbreviations', n_abbr)
    em2 = Emitter(f, tmap, fmap, rmap, {'eq_ok': 0, 'eq_fail': [], 'tables': 0}, amap)
    em2.emit(ch1_blocks)
    em2.emit(ch2_blocks)
    for blocks in all_blocks[:nch]:
        em2.emit(blocks)
    references_section(f, rmap, em2)
    for blocks in all_blocks[nch:]:
        em2.emit(blocks)
    _auto_hyphenation(f)
    _modern_compat(f)
    out2 = FULL_NAME if os.path.isabs(FULL_NAME) else os.path.join(OUTDIR, FULL_NAME)
    f.save(out2)
    os.remove(tmp)
    outputs['full'] = out2

    # ---- REFERENCES_USED.md ----
    inv = {v: k for k, v in rmap.items()}
    L = ['# REFERENCES_USED — IEEE list of Chapters 3–6 and Source ID mapping', '',
         'Numbers [1]–[10] are the Chapter 1–2 references, kept verbatim and with the same numbers. New references are numbered in order of first citation in Chapters 3–6. Audit status of each source: `report/audit/SOURCE_AUDIT.md`.', '',
         '| IEEE no. | Notebook Source ID | Reference |', '|---|---|---|']
    for n in sorted(final):
        old = inv.get(n, n)
        sid = SOURCE_ID.get(old if n >= 11 else n, '– (Chapter 1–2 only)')
        L.append(f'| [{n}] | {sid} | {final[n]} |')
    L += ['', '## Sources of the notebook that are not cited', '',
          '| Source ID | Reason |', '|---|---|',
          '| S07 Zhang et al., IJCAI 2024 | full text not available; metadata unverified |',
          '| S10 Ngo, PhD dissertation 2026 | full text not available; quotes unverifiable |',
          '| S11 (as given by the notebook) | misattributed: the DOI belongs to Kotlaba et al. 2020, Kerberoasting monitoring; cited as that paper instead |',
          '| S13 "N. Le et al." | incomplete author list; no full text |',
          '| S17 Microsoft MS-DTYP | not needed by the implemented model; no URL |', '',
          '## Citation counts in Chapters 3–6', '']
    text_all = ''
    for path in CHAPTERS:
        text_all += apply_maps(open(path, encoding='utf8').read(), tmap, fmap, rmap, amap)
    counts = {}
    for grp in re.findall(r'\[(\d+(?:\],\s*\[\d+)*)\]', text_all):
        for k in re.findall(r'\d+', grp):
            counts[int(k)] = counts.get(int(k), 0) + 1
    for n in sorted(final):
        L.append(f'- [{n}]: cited {counts.get(n, 0)} time(s)')
    if FINAL_ARTIFACTS:
        L += ['', '## Project evidence artifacts (separate list, cited as [A1]…)', '', '| Label | Artifact | Cited |', '|---|---|---|']
        for k in sorted(FINAL_ARTIFACTS):
            c = len(re.findall(rf'\[A{k}\]', text_all))
            L.append(f'| [A{k}] | {FINAL_ARTIFACTS[k]} | {c} |')
    open(os.path.join(OUTDIR, 'REFERENCES_USED.md'), 'w', encoding='utf8').write('\n'.join(L) + '\n')
    print(outputs)


_PPR_BEFORE_SUPPRESS = ('w:pStyle', 'w:keepNext', 'w:keepLines', 'w:pageBreakBefore', 'w:framePr', 'w:widowControl',
                        'w:numPr', 'w:suppressLineNumbers', 'w:pBdr', 'w:shd', 'w:tabs')


def _suppress_hyphens(ppr):
    """Insert <w:suppressAutoHyphens/> at its schema position inside a pPr element."""
    if ppr.find(qn('w:suppressAutoHyphens')) is not None:
        return
    el = OxmlElement('w:suppressAutoHyphens')
    anchor = None
    for tag in _PPR_BEFORE_SUPPRESS:
        if ppr.find(qn(tag)) is not None:
            anchor = ppr.find(qn(tag))
    if anchor is not None:
        anchor.addnext(el)
    else:
        ppr.insert(0, el)


def _modern_compat(doc):
    """Save in the current Word layout mode (compatibilityMode 15) so the file does not open in Compatibility Mode."""
    for cs in doc.settings.element.iter(qn('w:compatSetting')):
        if cs.get(qn('w:name')) == 'compatibilityMode':
            cs.set(qn('w:val'), '15')


def _auto_hyphenation(doc):
    """Enable Word's automatic hyphenation for justified prose only; headings, captions, TOC entries, table cells and
    code are excluded (suppressAutoHyphens), so no title is ever split."""
    for p in doc.element.body.iter(qn('w:p')):
        ppr = p.find(qn('w:pPr'))
        jc = ppr.find(qn('w:jc')) if ppr is not None else None
        sty = ppr.find(qn('w:pStyle')) if ppr is not None else None
        style = sty.get(qn('w:val')) if sty is not None else ''
        justified = jc is not None and jc.get(qn('w:val')) in ('both', 'distribute')
        if justified and not style.lower().startswith(('heading', 'toc', 'caption')):
            continue
        if ppr is None:
            ppr = OxmlElement('w:pPr')
            p.insert(0, ppr)
        _suppress_hyphens(ppr)
    for name in ('Heading 1', 'Heading 2', 'Heading 3', 'Caption', 'Title', 'TOC 1', 'TOC 2', 'TOC 3', 'Table of Figures'):
        if name in [s_.name for s_ in doc.styles]:
            _suppress_hyphens(doc.styles[name].element.get_or_add_pPr())
    st = doc.settings.element
    if st.find(qn('w:autoHyphenation')) is not None:
        return
    el = OxmlElement('w:autoHyphenation')
    el.set(qn('w:val'), 'true')
    tab = st.find(qn('w:defaultTabStop'))
    if tab is not None:
        tab.addnext(el)
    else:
        st.insert(0, el)


def toc_paragraph(doc, insert_after=None):
    p = doc.add_paragraph()
    r = p.add_run()
    fb = OxmlElement('w:fldChar'); fb.set(qn('w:fldCharType'), 'begin')
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = 'TOC \\o "1-2" \\h \\z \\u'
    fs = OxmlElement('w:fldChar'); fs.set(qn('w:fldCharType'), 'separate')
    t = OxmlElement('w:t'); t.text = 'Right-click to update the table of contents.'
    fe = OxmlElement('w:fldChar'); fe.set(qn('w:fldCharType'), 'end')
    r._r.append(fb); r._r.append(it); r._r.append(fs); r._r.append(t); r._r.append(fe)
    if insert_after is not None:
        insert_after.addnext(p._p)
    return p


if __name__ == '__main__':
    main()

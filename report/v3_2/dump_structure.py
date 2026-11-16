"""Dump the body structure of a .docx (paragraph index, style, pictures, section breaks, text). Run from A1."""
import sys
import docx
from docx.oxml.ns import qn
sys.stdout.reconfigure(encoding='utf-8')
d = docx.Document(sys.argv[1])
full = len(sys.argv) > 2
for i, el in enumerate(d.element.body):
    tag = el.tag.split('}')[1]
    if tag != 'p':
        rows = len(el.findall(qn('w:tr')))
        print(i, tag, rows)
        continue
    t = ''.join(x.text or '' for x in el.iter(qn('w:t')))
    ppr = el.find(qn('w:pPr'))
    s = ''
    if ppr is not None and ppr.find(qn('w:pStyle')) is not None:
        s = ppr.find(qn('w:pStyle')).get(qn('w:val'))
    pics = len(list(el.iter(qn('w:drawing'))))
    sect = ppr is not None and ppr.find(qn('w:sectPr')) is not None
    ol = ppr.find(qn('w:outlineLvl')).get(qn('w:val')) if ppr is not None and ppr.find(qn('w:outlineLvl')) is not None else ''
    instr = ''.join(x.text or '' for x in el.iter(qn('w:instrText'))).strip()
    if full or s.startswith('Heading') or pics or sect or ol or instr or s == 'Caption':
        print(i, s, f'OL{ol}' if ol else '', f'PIC{pics}' if pics else '', 'SECT' if sect else '', repr(t[:100]), instr[:50])
print('sections', len(d.sections))

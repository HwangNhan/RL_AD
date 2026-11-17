"""Turn the build of the Vietnamese chapters into the Vietnamese v3.5 report (adapted from report/output_vi/vi_postprocess.py).
Usage: python vi_postprocess_v35.py <in.docx> <out.docx>
- front matter (cover, abstract, acknowledgements, list headings, cover/abbreviation tables) from front_vi_v35.py;
- English labels left by the build become Vietnamese: CHAPTER, APPENDIX, Table, Figure, Algorithm, Section, Chapter, Appendix, Eq.;
- untouched: algorithm pseudocode and code (noProof / Consolas runs), equations, references, field codes;
- English hyphenation off, document language Vietnamese."""
import json
import os
import re
import sys

import docx
from docx.oxml.ns import qn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import front_vi_v35 as F  # noqa: E402

LABEL_RUNS = {'Table ': 'Bảng ', 'Figure ': 'Hình ', 'Algorithm ': 'Thuật toán '}
TOKENS = [
    (re.compile(r'\bTables (?=\d)'), 'Bảng '), (re.compile(r'\bTable (?=\d)'), 'Bảng '),
    (re.compile(r'\bFigures (?=\d)'), 'Hình '), (re.compile(r'\bFigure (?=\d)'), 'Hình '), (re.compile(r'\bFig\. (?=\d)'), 'Hình '),
    (re.compile(r'\bAlgorithms (?=\d)'), 'Thuật toán '), (re.compile(r'\bAlgorithm (?=\d)'), 'Thuật toán '),
    (re.compile(r'\bSections (?=\d)'), 'Mục '), (re.compile(r'\bSection (?=\d|[A-E]\.\d)'), 'Mục '),
    (re.compile(r'\bChapters (?=\d)'), 'Chương '), (re.compile(r'\bChapter (?=\d)'), 'Chương '),
    (re.compile(r'\bAppendices (?=[A-E]\b)'), 'Phụ lục '), (re.compile(r'\bAppendix (?=[A-E]\b)'), 'Phụ lục '),
    (re.compile(r'\bEq\. (?=[(\d])'), 'Pt. '),
]


def code_run(run):
    rpr = run._r.rPr
    return (rpr is not None and rpr.find(qn('w:noProof')) is not None) or run.font.name == 'Consolas'


def is_field_run(run):
    return run._r.find(qn('w:fldChar')) is not None or run._r.find(qn('w:instrText')) is not None


def set_text(p, text):
    runs = [r for r in p.runs if r.text]
    runs[0].text = text
    for r in runs[1:]:
        r.text = ''


def all_paragraphs(doc):
    yield from doc.paragraphs
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                yield from c.paragraphs


def main(src, dst):
    doc = docx.Document(src)
    in_refs = False
    counts = {'para': 0, 'label': 0, 'token': 0, 'cell': 0, 'heading': 0, 'keywords': 0}
    seen = set()
    for p in all_paragraphs(doc):
        key = p.text.strip()
        if key in F.PARAS and id(p._p) not in seen:
            seen.add(id(p._p))
            set_text(p, F.PARAS[key])
            counts['para'] += 1
            in_refs = key == 'REFERENCES'
            continue
        if key.startswith('APPENDIX A'):
            in_refs = False
        if key.startswith('Keywords:'):
            runs = [r for r in p.runs if r.text]               # bold label run + keyword run
            runs[0].text, runs[1].text = F.KEYWORDS
            for r in runs[2:]:
                r.text = ''
            counts['keywords'] += 1
            continue
        if key in F.CELLS:
            set_text(p, F.CELLS[key])
            counts['cell'] += 1
            continue
        for r in p.runs:
            if not r.text or code_run(r) or is_field_run(r):
                continue
            t = r.text
            if t in LABEL_RUNS:                                  # caption label before its SEQ field
                r.text = LABEL_RUNS[t]
                counts['label'] += 1
                continue
            if re.match(r'^(CHAPTER|APPENDIX) ', t):              # chapter / appendix headings from Markdown
                t = t.replace('CHAPTER ', 'CHƯƠNG ', 1).replace('APPENDIX ', 'PHỤ LỤC ', 1)
                counts['heading'] += 1
            if not in_refs:
                for pat, rep in TOKENS:
                    t, n = pat.subn(rep, t)
                    counts['token'] += n
            r.text = t
    settings = doc.settings.element
    for el in settings.findall(qn('w:autoHyphenation')):
        settings.remove(el)
    defaults = doc.styles.element.find(qn('w:docDefaults'))
    rpr = defaults.find(qn('w:rPrDefault')).find(qn('w:rPr'))
    lang = rpr.find(qn('w:lang'))
    if lang is None:
        lang = rpr.makeelement(qn('w:lang'), {})
        rpr.append(lang)
    lang.set(qn('w:val'), 'vi-VN')
    doc.save(dst)
    print(json.dumps(counts))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])

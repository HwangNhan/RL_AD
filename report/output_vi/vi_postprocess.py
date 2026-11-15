"""Turn the build of the Vietnamese chapters into the Vietnamese report.
Usage: python vi_postprocess.py <in.docx> <out.docx>
- replaces the cover, abstract, acknowledgement and Chapter 1 (taken from the original Word file) by front_vi.py;
- turns the remaining English labels into Vietnamese: CHAPTER, APPENDIX, Table, Figure, Algorithm, Section, Chapter,
  Appendix, Eq., Ch.;
- leaves untouched: algorithm pseudocode (noProof runs), equations, references and fields;
- switches off English hyphenation and sets the document language to Vietnamese."""
import os
import re
import sys

import docx
from docx.oxml.ns import qn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import front_vi as F  # noqa: E402

LABEL_RUNS = {'Table ': 'Bảng ', 'Figure ': 'Hình ', 'Algorithm ': 'Thuật toán '}
TOKENS = [
    (re.compile(r'\bTables (?=\d)'), 'Bảng '), (re.compile(r'\bTable (?=\d)'), 'Bảng '),
    (re.compile(r'\bFigures (?=\d)'), 'Hình '), (re.compile(r'\bFigure (?=\d)'), 'Hình '), (re.compile(r'\bFig\. (?=\d)'), 'Hình '),
    (re.compile(r'\bAlgorithms (?=\d)'), 'Thuật toán '), (re.compile(r'\bAlgorithm (?=\d)'), 'Thuật toán '),
    (re.compile(r'\bSections (?=\d)'), 'Mục '), (re.compile(r'\bSection (?=\d|[AB]\.\d)'), 'Mục '),
    (re.compile(r'\bChapters (?=\d)'), 'Chương '), (re.compile(r'\bChapter (?=\d)'), 'Chương '),
    (re.compile(r'\bAppendix (?=[AB]\b)'), 'Phụ lục '),
    (re.compile(r'\bEq\. (?=[(\d])'), 'Pt. '),
    (re.compile(r'\bCh\. (?=\d+[;)])'), 'Chương '), (re.compile(r'\bCh\. (?=\d)'), 'Mục '),
]


def no_proof(run):
    rpr = run._r.rPr
    return rpr is not None and rpr.find(qn('w:noProof')) is not None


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
    counts = {'para': 0, 'label': 0, 'token': 0, 'cell': 0, 'heading': 0}
    seen = set()
    for p in all_paragraphs(doc):
        txt = p.text
        key = txt.strip()
        # whole-paragraph replacements (front matter, Chapter 1, headings)
        if key in F.PARAS and id(p._p) not in seen:
            seen.add(id(p._p))
            set_text(p, F.PARAS[key])
            counts['para'] += 1
            in_refs = key == 'REFERENCES'
            continue
        if key.startswith('APPENDIX A') or key.startswith('CHAPTER 6'):
            in_refs = False
        if key.startswith('Keywords:'):
            runs = [r for r in p.runs if r.text]
            runs[0].text, runs[1].text = F.KEYWORDS
            for r in runs[2:]:
                r.text = ''
            continue
        if key in F.CELLS:
            set_text(p, F.CELLS[key])
            counts['cell'] += 1
            continue
        for r in p.runs:
            if not r.text or no_proof(r) or is_field_run(r):
                continue
            t = r.text
            if t in LABEL_RUNS:                                   # caption label before its SEQ field
                r.text = LABEL_RUNS[t]
                counts['label'] += 1
                continue
            if re.match(r'^(CHAPTER|APPENDIX) ', t):               # chapter / appendix headings from Markdown
                t = t.replace('CHAPTER ', 'CHƯƠNG ', 1).replace('APPENDIX ', 'PHỤ LỤC ', 1)
                counts['heading'] += 1
            if not in_refs:
                for pat, rep in TOKENS:
                    t, n = pat.subn(rep, t)
                    counts['token'] += n
            r.text = t
    # hyphenation off (English dictionary), document language Vietnamese
    settings = doc.settings.element
    for el in settings.findall(qn('w:autoHyphenation')):
        settings.remove(el)
    for st in doc.styles.element.iter(qn('w:rPr')):
        pass
    defaults = doc.styles.element.find(qn('w:docDefaults'))
    rpr = defaults.find(qn('w:rPrDefault')).find(qn('w:rPr'))
    lang = rpr.find(qn('w:lang'))
    if lang is None:
        lang = rpr.makeelement(qn('w:lang'), {})
        rpr.append(lang)
    lang.set(qn('w:val'), 'vi-VN')
    doc.save(dst)
    print(counts)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])

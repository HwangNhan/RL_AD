"""Helpers for composing the restructured (v2) report chapters from the current Markdown sources (report/output)."""
import os
import re

SRC = r'C:\Users\NguyenNhan\Desktop\A1\report\output'
OUT = r'C:\Users\NguyenNhan\Desktop\A1\report\output_v2'


def read(name):
    return open(os.path.join(SRC, name), encoding='utf8').read()


def body(name, heading, include_sub=True):
    """Text under a heading (exact heading line prefix, e.g. '### 3.4.5. Transition model'), without the heading line,
    up to the next heading of the same or a higher level (or of any level if include_sub is False)."""
    text = read(name)
    lines = text.split('\n')
    start = [i for i, l in enumerate(lines) if l.startswith(heading)]
    if len(start) != 1:
        raise SystemExit(f'{name}: heading {heading!r} found {len(start)} times')
    i = start[0]
    level = len(heading.split(' ')[0])
    j = i + 1
    while j < len(lines):
        m = re.match(r'^(#{1,6}) ', lines[j])
        if m and (len(m.group(1)) <= level or not include_sub):
            break
        j += 1
    return '\n'.join(lines[i + 1:j]).strip('\n')


# old section number -> new section number (applied only to carried text)
SECTION_MAP = {
    '2.1.2': '2.2.1', '2.1.3': '2.2.2', '2.1.4': '2.1.2', '2.2.1': '2.4.1', '2.2.2': '2.2.3', '2.2.3': '2.4.2',
    '2.4': '2.3.3', '2.7': '2.5', '2.8': '2.7',
    '3.2': '1.4', '3.3': '3.4', '3.3.1': '3.4.1', '3.3.2': '3.4.2', '3.3.3': '3.4.3', '3.3.4': '3.4.4',
    '3.4': '3.5', '3.4.1': '3.5.1', '3.4.2': '3.5.2', '3.4.3': '3.5.3', '3.4.4': '3.5.4', '3.4.5': '3.5.5',
    '3.5': '3.6', '3.5.1': '3.6.1', '3.5.2': '3.6.2',
    '3.6': '3.7', '3.6.1': '3.7.1', '3.6.2': '3.7.2', '3.6.3': '3.7.3', '3.6.4': '3.7.4', '3.6.5': '3.7.5', '3.6.6': '3.7.6',
    '3.7': '3.7.7', '3.7.1': '3.7.7', '3.7.2': '3.7.7', '3.7.3': '3.7.7',
    '4.2': '3.2', '4.3': '3.3', '4.3.1': '3.3.3', '4.3.2': '3.4.5', '4.3.3': '3.4.6', '4.4': '3.5.6',
    '4.5': '3.7.8', '4.5.1': '3.7.8', '4.5.2': '3.7.8', '4.5.3': '3.7.8', '4.6': '3.8.6', '4.7': '3.9.4',
    '4.8': '3.12.2', '4.9': '3.10.6', '4.10': '3.12.3', '4.11': '3.12.4',
    '5.1': '4.1', '5.2': '4.1', '5.3': '4.2', '5.4': '4.3', '5.4.1': '3.3.2', '5.4.2': '4.3', '5.4.3': '3.3.1', '5.5': '3.11.1',
    '5.6': '4.5', '5.6.1': '4.5.1', '5.6.2': '4.5.2', '5.6.3': '4.5.3', '5.6.4': '4.5.4', '5.6.5': '4.4.2', '5.6.6': '4.6',
    '5.7': '4.7.2', '5.8': '4.12.1', '5.8.1': '4.12.1', '5.8.2': '4.12.1', '5.8.3': '4.12.1', '5.8.4': '4.12.1',
    '5.9': '4.12.2', '5.9.1': '4.12.2', '5.9.2': '4.12.2', '5.9.3': '4.12.2',
    '5.10': '4.8', '5.10.1': '4.8.1', '5.10.2': '4.8.4', '5.10.3': '4.11',
    '5.11': '4.9', '5.11.1': '4.9.1', '5.11.2': '4.10', '5.11.3': '4.9.2', '5.11.4': '4.9.3',
    '5.12': '4.12.3', '5.13': '5.3', '5.14': '5.8', '5.15': '4.13',
}
NUM = re.compile(r'(?<![\d.])([2-6]\.\d{1,2}(?:\.\d)?)(?![\d])')
_TOK = r'(?:[2-6]\.\d{1,2}(?:\.\d)?|Appendix [AB](?:\.\d)?)'
CTX = re.compile(r'(Sections?|Ch\.)\s+(' + _TOK + r'(?:\s*(?:,|–|-|and)\s*' + _TOK + r')*)')


def remap(text):
    """Remap the section numbers of a 'Section(s) X[, Y][–Z][ and W]' or 'Ch. X, Y' list in carried text; only the
    tokens of the list itself are touched, never numbers later in the sentence."""
    def fix_list(m):
        new = NUM.sub(lambda n: SECTION_MAP.get(n.group(1), n.group(1)), m.group(2))
        return f'{m.group(1)} {new}'
    return CTX.sub(fix_list, text)


def apply(text, pairs, name='?'):
    for a, b in pairs:
        n = text.count(a)
        if n != 1:
            raise SystemExit(f'{name}: {n} matches for {a[:90]!r}')
        text = text.replace(a, b)
    return text


def write(name, text):
    text = re.sub(r'\n{3,}', '\n\n', text).strip('\n') + '\n'
    open(os.path.join(OUT, name), 'w', encoding='utf8', newline='\n').write(text)
    print('wrote', name, text.count('\n'), 'lines')

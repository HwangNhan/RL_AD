"""Helpers for the v3.2 Markdown patches. Every change is exact (the old text must occur exactly once) and is logged with a
reason, so report/REPORT_V3_2_CHANGELOG.md can be generated from the log."""
import json
from pathlib import Path

MD = Path(__file__).resolve().parent / 'md'
LOG = []


def _read(name):
    return (MD / name).read_text(encoding='utf8')


def _write(name, text):
    (MD / name).write_text(text, encoding='utf8', newline='\n')


def rep(name, old, new, note, section=''):
    s = _read(name)
    n = s.count(old)
    assert n == 1, f'{name}: expected 1 occurrence, found {n}: {old[:90]!r}'
    _write(name, s.replace(old, new))
    LOG.append({'file': name, 'section': section, 'kind': 'replace', 'note': note})


def sec(name, start, end, new, note, section=''):
    """Replace the block that starts at the line `start` (inclusive) and ends before the line `end` (None = end of file)."""
    s = _read(name)
    lines = s.split('\n')
    i = [k for k, ln in enumerate(lines) if ln == start]
    assert len(i) == 1, f'{name}: start line {start!r} found {len(i)} times'
    i = i[0]
    if end is None:
        j = len(lines)
    else:
        js = [k for k, ln in enumerate(lines) if ln == end and k > i]
        assert js, f'{name}: end line {end!r} not found after {start!r}'
        j = js[0]
    new_lines = new.strip('\n').split('\n')
    out = lines[:i] + new_lines + [''] + lines[j:]
    _write(name, '\n'.join(out))
    LOG.append({'file': name, 'section': section or start.lstrip('# '), 'kind': 'section', 'note': note})


def rep_between(name, start, end, new, note, section=''):
    """Replace the text from `start` through `end` (both inclusive, each unique) by `new`."""
    s = _read(name)
    assert s.count(start) == 1, f'{name}: start {start[:70]!r} found {s.count(start)} times'
    i = s.index(start)
    j = s.index(end, i) + len(end)
    _write(name, s[:i] + new + s[j:])
    LOG.append({'file': name, 'section': section, 'kind': 'replace', 'note': note})


def note(name, section, text):
    LOG.append({'file': name, 'section': section, 'kind': 'note', 'note': text})


def save_log(path):
    Path(path).write_text(json.dumps(LOG, indent=1, ensure_ascii=False), encoding='utf8')

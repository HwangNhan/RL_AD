"""Prose typography for the report: US spelling, typographic quotes and inline math subscripts.
Never applied to code spans; spelling is never applied to reference entries (titles stay verbatim)."""
import re

_STEMS = ('optim', 'minim', 'maxim', 'priorit', 'summar', 'general', 'penal', 'recogn', 'organ', 'character', 'normal',
          'final', 'special', 'visual', 'serial', 'canonical', 'popular', 'random', 'stabil', 'util', 'parametr',
          'categor', 'kernel', 'emphas', 'formal', 'initial', 'central', 'real', 'standard', 'memor', 'author',
          'synchron')
_SUFFIX = r'(isation|isations|isational|ise|ised|ises|ising|iser|isers)'
_RX_ISE = re.compile(r'\b(' + '|'.join(sorted(_STEMS, key=len, reverse=True)) + r')' + _SUFFIX + r'\b', re.I)
_MAP_SUFFIX = {'isation': 'ization', 'isations': 'izations', 'isational': 'izational', 'ise': 'ize', 'ised': 'ized',
               'ises': 'izes', 'ising': 'izing', 'iser': 'izer', 'isers': 'izers'}
_WORDS = [
    (r'\banalys(e|ed|ing)\b', lambda m: 'analyz' + m.group(1)),
    (r'\bbehaviour', lambda m: 'behavior'),
    (r'\bfavour', lambda m: 'favor'),
    (r'\bcolour', lambda m: 'color'),
    (r'\bmodell(ed|ing)\b', lambda m: 'model' + m.group(1)),
    (r'\blabell(ed|ing)\b', lambda m: 'label' + m.group(1)),
    (r'\btravell(ed|ing)\b', lambda m: 'travel' + m.group(1)),
    (r'\bcentre(s?)\b', lambda m: 'center' + m.group(1)),
]


def _case(src, dst):
    if src.isupper():
        return dst.upper()
    if src[:1].isupper():
        return dst[:1].upper() + dst[1:]
    return dst


def us_spelling(t):
    t = _RX_ISE.sub(lambda m: _case(m.group(0), m.group(1).lower() + _MAP_SUFFIX[m.group(2).lower()]), t)
    for rx, fn in _WORDS:
        t = re.sub(rx, lambda m, fn=fn: _case(m.group(0), fn(m)), t, flags=re.I)
    return t


def curly(t):
    t = re.sub(r'(^|[\s(\[{—–/])"', '\\1\u201c', t)
    t = t.replace('"', '\u201d')
    t = re.sub(r"(^|[\s(\[{—–/])'", '\\1\u2018', t)
    t = t.replace("'", '\u2019')
    return t


def prose(t, spelling=True):
    if spelling:
        t = us_spelling(t)
    return curly(t)


# inline math: p_f, p_d, p_s, α_n, ε_e, succ_a  -> base + subscript;  "H = 8" -> italic H
MATH = re.compile(r'(?<![\w`])(p|α|ε|succ)_([fsdane])(?![\w])|(?<![\w`])(H)(?= = (?:\d|d\*))')


GENERIC = re.compile(r'([A-Za-zα-ωΑ-Ω]?)([_^])\{([^}]+)\}')


def split_math(t):
    """Yield (text, kind). Generic markup X_{sub} / X^{sup} first, then the legacy p_f / α_n / H = 8 rules."""
    pos = 0
    for m in GENERIC.finditer(t):
        if m.start() > pos:
            yield from _split_math_legacy(t[pos:m.start()])
        base, op, arg = m.groups()
        if base:
            yield base, 'base' if base.isalpha() and len(base) == 1 and base not in 'ΔΣΠ' else 'text'
        one = len(arg) == 1 and arg.isalpha()
        yield arg, ('sub' if one else 'subup') if op == '_' else ('sup' if one else 'supup')
        pos = m.end()
    if pos < len(t):
        yield from _split_math_legacy(t[pos:])


def _split_math_legacy(t):
    pos = 0
    for m in MATH.finditer(t):
        if m.start() > pos:
            yield t[pos:m.start()], 'text'
        if m.group(3):
            yield m.group(3), 'var'
        else:
            yield m.group(1), 'base_upright' if m.group(1) == 'succ' else 'base'
            yield m.group(2), 'sub'
        pos = m.end()
    if pos < len(t):
        yield t[pos:], 'text'


def split_citations(t):
    """IEEE style: "[1, 2]" -> "[1], [2]" (integer citation groups only; intervals such as [0, 0.2] are untouched)."""
    return re.sub(r'\[(\d+(?:,\s*\d+)+)\]', lambda m: ', '.join(f'[{n}]' for n in re.findall(r'\d+', m.group(1))), t)

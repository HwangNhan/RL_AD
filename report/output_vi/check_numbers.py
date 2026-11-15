"""Check that every number of the English chapter appears equally often in the Vietnamese translation.
Usage: python check_numbers.py CHAPTER_3_DRAFT.md [...]"""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EN = os.path.join(os.path.dirname(HERE), 'output')
NUM = re.compile(r'(?<![\w.])[−-]?\d+(?:[.,]\d+)*')


def numbers(path):
    text = open(path, encoding='utf8').read()
    text = re.sub(r'\(fig:[^)]*\)', '', text)          # figure keys
    return collections.Counter(m.group().replace('−', '-') for m in NUM.finditer(text))


ok = True
for name in sys.argv[1:]:
    en, vi = numbers(os.path.join(EN, name)), numbers(os.path.join(HERE, name))
    missing, extra = en - vi, vi - en
    status = 'OK' if not missing and not extra else 'DIFF'
    ok &= status == 'OK'
    print(f'{name}: {status}  en={sum(en.values())} vi={sum(vi.values())}')
    if missing:
        print('  missing in VI:', dict(missing))
    if extra:
        print('  extra in VI  :', dict(extra))
sys.exit(0 if ok else 1)

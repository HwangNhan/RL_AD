"""Cross-reference check of the v3.2 Markdown: every Figure/Table/Algorithm label referenced must be defined, every
Section/Appendix reference must name an existing heading, and no removed figure key may remain. Run from A1."""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
MD = Path('report/v3_2/md')
FILES = ['CHAPTER_1_DRAFT.md', 'CHAPTER_2_DRAFT.md', 'CHAPTER_3_DRAFT.md', 'CHAPTER_4_DRAFT.md', 'CHAPTER_5_DRAFT.md',
         'CHAPTER_6_DRAFT.md', 'APPENDIX_DRAFT.md']
LAB = r'(\d+(?:\.(?:\d+|\?[a-z]+))?)'
text = {f: (MD / f).read_text(encoding='utf8') for f in FILES}
defined = {'Table': set(), 'Figure': set(), 'Algorithm': set()}
heads = set()
for f, t in text.items():
    for ln in t.split('\n'):
        m = re.match(r'^(Table|Algorithm) ' + LAB + r': ', ln)
        if m:
            defined[m.group(1)].add(m.group(2))
        m = re.match(r'^!\[Figure ' + LAB + r': ', ln)
        if m:
            defined['Figure'].add(m.group(1))
        m = re.match(r'^#{1,3} (?:APPENDIX ([A-E]) |CHAPTER (\d) |([0-9A-E]+(?:\.\d+)*)\. )', ln)
        if m:
            heads.add(m.group(1) or m.group(2) or m.group(3))
bad = []
for f, t in text.items():
    body = '\n'.join(ln for ln in t.split('\n') if not re.match(r'^(Table|Algorithm) ' + LAB + ': ', ln))
    for m in re.finditer(r'(Table|Figure|Algorithm) [A-E]\.\?', body):
        bad.append((f, 'unsupported label', body[m.start():m.end()+6]))
    for kind in ('Table', 'Figure', 'Algorithm'):
        for m in re.finditer(kind + r's? ' + LAB, body):
            if m.group(1) not in defined[kind]:
                bad.append((f, f'{kind} {m.group(1)}', body[max(0, m.start() - 60):m.end() + 20].replace('\n', ' ')))
        for m in re.finditer(kind + r's ' + LAB + r'–' + LAB, body):
            if m.group(2) not in defined[kind]:
                bad.append((f, f'{kind}s ..–{m.group(2)}', body[max(0, m.start() - 40):m.end()]))
    for m in re.finditer(r'Sections? (\d+(?:\.\d+)*)(?:[–-](\d+(?:\.\d+)*))?', t):
        for g in (m.group(1), m.group(2)):
            if g and g not in heads and g.split('.')[0] not in ('1', '2', '3', '4', '5', '6') or (g and '.' in g and g not in heads):
                bad.append((f, f'Section {g}', t[max(0, m.start() - 60):m.end() + 10].replace('\n', ' ')))
    for m in re.finditer(r'Appendix ([A-E](?:\.\d+)?)', t):
        g = m.group(1)
        if g not in heads:
            bad.append((f, f'Appendix {g}', t[max(0, m.start() - 60):m.end() + 10].replace('\n', ' ')))
    for key in ('fig3_1_pipeline', 'fig3_physical', 'fig4_1_architecture', 'fig3_0_attack_graph', 'fig3_2_transition', 'fig3_trainloop',
                'fig3_3_schedules', 'fig3_4_classification', 'scr_task_selection', 'fig5_1_profile_returns', 'fig5_4_demo_checkpoints',
                'fig5_3_t2_checkpoints', 'fig11'):
        if key in t:
            bad.append((f, 'removed figure key', key))
print('defined:', {k: len(v) for k, v in defined.items()}, 'headings:', len(heads))
for b in bad:
    print('BAD', b)
print('problems:', len(bad))

"""Patch arch panels (a) and (b): edges must not cross group titles; continuation notes are plain text."""
from pathlib import Path

p = Path(__file__).with_name('make_figures_portrait.py')
s = p.read_text(encoding='utf8')
rep = [
    ("bx(A, 'slice', 25, 290, 230, 42, 'Goal slice within H = 8', kind='rl')", "bx(A, 'slice', 445, 290, 230, 42, 'Goal slice within H = 8', kind='rl')"),
    ("A.text('mnote', 275, 290, 400, 42, 'MemberOf = supporting relation, never an RL action', size=10, italic=True, align='left')",
     "A.text('mnote', 25, 290, 400, 42, 'MemberOf = supporting relation, never an RL action', size=10, italic=True, align='left')"),
    ("A.edge('fgrp', 'slice', exit=(0.2, 1), entry=U)", "A.edge('fgrp', 'slice', exit=(0.85, 1), entry=U)"),
    ("A.edge('slice', 'scope', 'AD facts', exit=D, entry=(0.177, 0), color='#9673a6', width=2)",
     "A.edge('slice', 'scope', 'AD facts', exit=D, entry=(0.8, 0), color='#9673a6', width=2)"),
    ("A.text('cont_a', 360, 948, 320, 26, 'task → continues to panel (b)', size=10, bold=True, align='right', color='#6c8ebf')\n"
     "A.edge('queue', 'cont_a', exit=D, entry=U, color='#6c8ebf', width=2)",
     "A.text('cont_a', 300, 948, 375, 26, 'Deep-analysis queue: task continues to panel (b)', size=10, bold=True, align='right', color='#6c8ebf')"),
    ("B.text('from_b', 20, 8, 660, 26, 'From panel (a): task from the deep-analysis queue', size=10, bold=True, align='left', color='#6c8ebf')",
     "B.text('from_b', 340, 4, 340, 34, 'From panel (a): task from the deep-analysis queue', size=10, bold=True, align='right', color='#6c8ebf')"),
    ("B.edge('from_b', 'mgrp', exit=D, entry=(0.1, 0), color='#6c8ebf', width=2)", "B.edge('from_b', 'mgrp', exit=D, entry=(0.78, 0), color='#6c8ebf', width=2)"),
    ("B.text('cont_b', 440, 800, 240, 80, 'occupancy and same environment → continue to panel (c)', size=10, bold=True, align='right', color='#b85450')\n"
     "B.edge('ev', 'cont_b', exit=(0.85, 1), entry=U, color='#b85450', width=2)",
     "B.text('cont_b', 440, 800, 240, 80, 'Exact policy evaluator: occupancy and the same environment continue to panel (c)', size=10, bold=True, align='right', color='#b85450')"),
]
for a, b in rep:
    assert s.count(a) == 1, a[:70]
    s = s.replace(a, b)
p.write_text(s, encoding='utf8', newline='\n')
print('patched')

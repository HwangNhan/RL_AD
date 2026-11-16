"""Patch fig11: frontend under the ZIP so the upload arrow runs straight down without crossing text."""
from pathlib import Path

p = Path(__file__).with_name('make_figures_portrait.py')
s = p.read_text(encoding='utf8')
rep = [
    ("P.text('tb', 15, 318, 610, 44, 'Transfer boundary: the ZIP file is moved to the analysis workstation. Data transfer only; RL-ADPath runs no '\n       'action against the domain.', size=10, italic=True)",
     "P.text('tb', 15, 316, 440, 50, 'Transfer boundary: the ZIP file is moved to the analysis workstation. Data transfer only; RL-ADPath runs no '\n       'action against the domain.', size=10, italic=True, align='left')"),
    ("P.box('fe', 30, 410, 180, 70,", "P.box('fe', 430, 410, 180, 70,"),
    ("P.box('wk', 430, 410, 180, 70,", "P.box('wk', 30, 410, 180, 70,"),
    ("P.edge('zip', 'fe', 'upload', exit=D, entry=U, points=[(497, 395), (120, 395)])", "P.edge('zip', 'fe', 'upload', exit=D, entry=(0.38, 0))"),
    ("P.edge('fe', 'be', exit=R, entry=L); P.edge('be', 'wk', exit=R, entry=L)", "P.edge('fe', 'be', exit=L, entry=R); P.edge('be', 'wk', exit=L, entry=R)"),
    ("P.edge('wk', 'mdp', exit=D, entry=(0.85, 0), points=[(520, 490), (268, 490)])", "P.edge('wk', 'mdp', exit=D, entry=(0.32, 0))"),
]
for a, b in rep:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
p.write_text(s, encoding='utf8', newline='\n')
print('patched')

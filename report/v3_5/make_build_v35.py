"""Create report/v3_5/build_v35.py from report/v3_4/build_v34.py: source = v3.4 Final, output = v3.5 Final_Candidate, Markdown
from report/v3_5/md, and the v3.5 figure functions (Figure 19 = source PNG byte for byte, Figure 20(a)-(c) = pixel crops)."""
from pathlib import Path

HERE = Path(__file__).parent
s = (HERE.parent / 'v3_4/build_v34.py').read_text(encoding='utf8')
for old, new in [("SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx'",
                  "SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_4_Final.docx'"),
                 ("OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_4_Final_Candidate.docx'",
                  "OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.docx'")]:
    assert s.count(old) == 1, old
    s = s.replace(old, new)
i = s.index('# ---------------------------------------------------------------- figures (v3.4)')
j = s.index('BD.Emitter.figure = figure') + len('BD.Emitter.figure = figure')
fig = (HERE / 'figure_v35_head.py').read_text(encoding='utf8') + (HERE / 'figure_v35_tail.py').read_text(encoding='utf8')
s = s[:i] + fig.lstrip('\n') + s[j:]
assert 'v3_4_Final_Candidate.docx' not in s
(HERE / 'build_v35.py').write_text(s, encoding='utf8', newline='\n')
print('written build_v35.py')

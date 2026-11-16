"""Create report/v3_4/build_v34.py from report/v3_3/build_v33.py: new source/output, portrait figure functions
(figure_v34.py), and a final assertion that every section is A4 portrait."""
from pathlib import Path

HERE = Path(__file__).parent
s = (HERE.parent / 'v3_3/build_v33.py').read_text(encoding='utf8')
s = s.replace("SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx'", "SRC = A1 / 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx'")
s = s.replace("OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx'", "OUT = A1 / 'report/RL_ADPath_Capstone_Report_v3_4_Final_Candidate.docx'")
i = s.index('# ---------------------------------------------------------------- figures: old kept figures + QA-passed PNGs')
j = s.index('BD.Emitter.figure = figure') + len('BD.Emitter.figure = figure')
fig = (HERE / 'figure_v34.py').read_text(encoding='utf8')
fig = fig.replace("EXPORT = json.loads((PORTRAIT / 'export.json').read_text(encoding='utf8').split('\\n', 0)[0][(PORTRAIT / 'export.json').read_text(encoding='utf8').index('{'):])",
                  "_t = (PORTRAIT / 'export.json').read_text(encoding='utf8')\nEXPORT = json.loads(_t[_t.index('{'):])")
assert 'EXPORT = json.loads(_t' in fig
s = s[:i] + fig + s[j:]
# the v3.3 build removed DACL/NSP from the abbreviations; they are already gone in the v3.3 source
s = s.replace("""for r in list(abbr_tbl.rows[1:]):
    if r.cells[0].text.strip() in ('DACL', 'NSP'):          # no longer used after the v3.3 condensation
        r._tr.getparent().remove(r._tr)
LOG.append({'front': 'abbreviations', 'note': 'DACL and NSP removed (no longer used in the text)'})""", '')
old_marker = s[s.index('# controlled marker: centred'):s.index('# consecutive landscape figures')]
s = s.replace(old_marker, "# v3.4: the physical-architecture marker must be gone\nassert not [p for p in d.paragraphs if 'TO BE INSERTED' in p.text], 'marker still present'\n\n")
anchor = "d.save(str(OUT))"
assert s.count(anchor) == 1
s = s.replace(anchor, """from docx.enum.section import WD_ORIENT as _OR
for k, sec_ in enumerate(d.sections):                     # every section A4 portrait (210 x 297 mm)
    sec_.orientation = _OR.PORTRAIT
    sec_.page_width, sec_.page_height = Cm(21.0), Cm(29.7)
    assert sec_.page_width < sec_.page_height
print('sections', len(d.sections), 'all portrait')
""" + anchor)
assert "'arch_overall'" not in s
(HERE / 'build_v34.py').write_text(s, encoding='utf8', newline='\n')
print('written build_v34.py')

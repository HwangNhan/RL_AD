"""Write report/REPORT_V3_2_CHANGELOG.md from report/v3_2/patch_log.json (Markdown patches) and build_log.json (Word-level
front-matter edits and figure placement). Run from A1."""
import json
from pathlib import Path

pl = json.loads(Path('report/v3_2/patch_log.json').read_text(encoding='utf8'))
bl = json.loads(Path('report/v3_2/build_log.json').read_text(encoding='utf8'))
CH = {'CHAPTER_1_DRAFT.md': 'Chapter 1', 'CHAPTER_2_DRAFT.md': 'Chapter 2', 'CHAPTER_3_DRAFT.md': 'Chapter 3',
      'CHAPTER_4_DRAFT.md': 'Chapter 4', 'CHAPTER_5_DRAFT.md': 'Chapter 5', 'CHAPTER_6_DRAFT.md': 'Chapter 6',
      'APPENDIX_DRAFT.md': 'Appendices'}
L = ['# REPORT v3.2 Candidate: change log', '',
     'Base: `report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx` (read only; unchanged, last written 2026-11-15 10:13).',
     'Output: `report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx` and `.pdf`.', '',
     '## How the file was produced', '',
     '- The v3.1 file was copied. Its cover, front matter, styles, page setup, header/footer, TOC/LOF/LOT fields and abbreviation '
     'table were kept and edited in place (python-docx, listed under "Front matter").',
     '- Its body from "CHAPTER 1 - INTRODUCTION" to the end was replaced by Chapters 1–6, the references and Appendices A–E, emitted '
     'from the Markdown sources with the same emitter that produced v3.1 (`report/output_v3/build/build_docx.py`). Headings, captions '
     '(11 pt), tables, equations (17 Word equations) and lists therefore keep the v3.1 formatting.',
     '- Markdown sources: copies of `report/output_v3/*.md` in `report/v3_2/md`, changed only by the logged patches in '
     '`report/v3_2/patches/` (each replacement must match exactly once).',
     '- Word (COM, own instance) updated every field, the TOC and both lists, saved the .docx and exported the PDF.',
     '- Academic references [1]–[26] are taken verbatim from v3.1. The build checks that the first-citation order, and so every '
     'printed number, is identical to v3.1. No reference was added or renumbered.', '',
     '## Front matter (Word level)', '']
for e in bl.get('figures', []):
    pass
front = [x for x in json.loads(Path('report/v3_2/build_log.json').read_text(encoding='utf8')).get('front', [])] if False else None
# front-matter notes are logged by build_v32.py into its LOG list together with the figures
for e in bl['figures']:
    if 'front' in e:
        L.append(f"- **{e['front']}**: {e['note']}")
L += ['', '## Content changes by section', '']
cur = None
for e in pl:
    ch = CH.get(e['file'], e['file'])
    if ch != cur:
        L += ['', f'### {ch}', '']
        cur = ch
    sec = f"§{e['section']}: " if e['section'] and e['section'][0].isdigit() else (f"{e['section']}: " if e['section'] else '')
    L.append(f"- {sec}{e['note']}")
L += ['', '## Figures placed in the report', '',
      '| Figure (source) | Orientation | Inserted width × height (cm) |', '|---|---|---|']
for e in bl['figures']:
    if 'figure' in e:
        L.append(f"| {e['figure']} | {e['orientation']} | {e['widthCm']} × {e['heightCm']} |")
L += ['', 'Old figures kept from v3.1 (evidence-based, portrait): fig5_2 task-level C5 − Dijkstra, fig5_8 technique risk matrix, '
      'fig5_6 Demo1 counterfactuals, fig5_5 Demo methods, figB schedules (Appendix B).',
      '', 'Removed from v3.1: methodology pipeline, generalized deployment (physical), old architecture, Demo1 attack graph, MDP '
      'step, old training loop, step-size schedule, edge classification, selector-v2 screenshot, profile-return bars (all replaced '
      'by the QA diagrams/charts), job lifecycle (not one of the QA diagrams), and both checkpoint curves (no pinned source in the '
      'workspace). fig11 and the 86-box diagram are not inserted.', '']
Path('report/REPORT_V3_2_CHANGELOG.md').write_text('\n'.join(L) + '\n', encoding='utf8')
print('lines', len(L))

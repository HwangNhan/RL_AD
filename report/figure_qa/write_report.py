"""Write report/FIGURE_QA_REPORT.md from qa_layout.json and the visual review notes. Run from A1."""
import hashlib
import json
from pathlib import Path

layout = json.loads(Path('report/figure_qa/qa_layout.json').read_text(encoding='utf8'))
NOTES = {
    'fig01_end_to_end_research_workflow': 'Eight stages and both inputs connected in order; the down arrow turns the row. Legend in 2 rows (it wrapped at 6 per row).',
    'fig02_logical_system_architecture': 'Five layers top to bottom. It was height-limited (7.7 pt); re-laid out at 561 px height so it uses the full width.',
    'fig03_ad_graph_to_mdp_mapping': 'Solid edges are actions, dashed edges MemberOf; the mapping arrow points from the AD panel to the MDP panel. The action column was widened because the longest action name touched the border.',
    'fig04_q_learning_training_loop': 'Loop direction checked: “no” returns to the candidate actions, “yes” leads to reverse replay; the inference exit is labelled “no”. Grey decision diamonds (not choke red).',
    'fig05_c5_t2_training_contracts': 'The dashed C5 → gate edge crossed the Phase 1 box and was removed; the gate text names the locked C5 digest instead. C5 and T2 are both MDP/RL purple.',
    'fig06_experimental_evidence_design': 'Four layers, each with its status. The colour legend was dropped because colour identifies the layer, not a semantic class.',
    'fig07_automatic_overview_planner_v2': 'Order: enumeration → survey → verification → overview → planner → gate → queue → per-pair job. Carries the pair-scope warning.',
    'fig08_exact_choke_verification': 'Fixed: id clash between boxes and edges (two connectors were missing), edge through a decision box, “or” edge replaced by “budget reached”. It was height-limited (7.8 pt); compressed to 567 px. All branches present: blocked alone, reachable?, bypass, ΔV/ΔP, second edge, reachable?, each alone ineffective?, verified choke, high-impact, minimal cut, inconclusive.',
    'fig09_hotspot_vs_choke': 'Conceptual, no values. The choke edge was lengthened so its arrow and label are visible.',
    'fig10_demo3_structural_findings': 'Fixed: arrow to MODIFY_GPO crossed the CONTROL_GPO box; long GPO id broke the box. Wording: jobs created under the planner-v1 snapshot; planner v2 later chose the same two pairs and roles (no retraining); engineering evidence, not part of the 615.',
    'chart01_expected_return_by_profile': 'Methods of the registered layer only (C5, T2 on the same 615 identities, Dijkstra, Topology Greedy labelled historical, DP); no Myopic Greedy; FULL labelled n = 1 and descriptive only; no interval drawn (none defined by the source).',
    'chart02_dp_gap': 'C5 1.149, T2 0.189 over 41 tasks; values recomputed from the pinned task table.',
    'chart03_seed_variability': 'C5 1.040109, T2 0.186833 (123 cells), from the pinned seed-variance file.',
    'chart04_tasks_equal_to_dp': 'C5 11, T2 19 of 41 (tolerance 1e-9); FULL n = 1.',
    'chart05_t2_vs_c5_wdl': 'Win/draw/loss 30/11/0; colours follow the series (T2 orange with hatch, C5 blue).',
}
rows = []
for r in layout:
    stem = r['file'][:-4]
    rows.append(f"| {r['qa']} | {r['file']} | {r['section']} | {r['orientation']} | {r['insertedCm'][0]:.2f} × {r['insertedCm'][1]:.2f} | "
                f"{r['textPt']['body']} / {r['textPt']['title']} / {r['textPt']['smallest']} | PASS | {NOTES[stem]} |")
pdf_sha = hashlib.sha256(Path('report/FIGURE_QA.pdf').read_bytes()).hexdigest()
docx_sha = hashlib.sha256(Path('report/FIGURE_QA.docx').read_bytes()).hexdigest()
md = f"""# Figure QA report (2026-11-15)

Scope: the 10 main diagrams and the 5 numerical charts, each on its own page in `report/FIGURE_QA.docx`. The page size, margins,
fonts and Caption style are those of `report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx`: A4, 2.54 cm margins,
Times New Roman 12 pt, Caption 11 pt bold italic. fig11 (physical placeholder) is not inserted. No source code was changed, no
experiment was run and the report itself was not edited.

## Method

- Inserted size: largest size that keeps the aspect ratio inside the text area (landscape 24.62 × 15.92 cm, portrait
  15.92 × 24.62 cm), minus space for the metadata line and the caption. Every figure is centred, with the caption below and
  “keep with next” on the picture; Word paginated the document to exactly 15 pages, so no figure is split.
- Text size in Word = SVG px size × (inserted width / SVG width) × 0.75 pt/px.
- Rendering: Microsoft Word on this computer (16.0, build 4266) exported `report/FIGURE_QA.pdf`. The pages were rendered to PNG at
  96 DPI (Word at 100 % zoom) and 150 DPI, together with grayscale copies and two contact sheets.
- Every diagram is landscape. A 1000 px diagram on a portrait page would put body text near 5.6 pt. The charts are 640 px wide
  and fit portrait at 9.2 pt.

## Results (after the revisions listed in the notes)

| QA | File | Section | Orientation | Inserted (cm) | Text in Word, pt (body / title / smallest) | Status | Notes |
|---|---|---|---|---|---|---|---|
""" + '\n'.join(rows) + f"""

All 15 items are PASS. Before the revisions, two diagrams were REVISE because they were height-limited:
- fig02, body 7.7 pt;
- fig08, body 7.8 pt.

Every other diagram had body text of 8.9 pt. Diagram text is now 13.5 px, which gives 9.3 to 9.7 pt in Word. The changes were
regenerated from `report/drawio/make_figures.py`. They also include automatic checks for overlap and text overflow; both report
0 issues.

## Grayscale and black-and-white

- **Charts.** C5 blue and T2 orange have almost the same grey value. Every series after the first therefore carries a
  hand-drawn hatch: T2 diagonal, Dijkstra back-diagonal, Topology Greedy dots, DP cross-hatch. The hatch is made of plain lines
  and circles, with no SVG pattern or clipPath, and it follows the series in the legend too. Colour, legend and value labels
  are not the only way to tell the series apart.
- **Contrast.** The validator gave a contrast warning for the aqua, yellow and pink fills. It is handled by the hatch plus the
  data tables. Each chart has a CSV next to it, and the report has the corresponding numeric tables.
- **Diagrams.** Every box is identified by its own text. Colour is redundant, so the grayscale pages
  (`figure_qa/FIGURE_QA_contact_sheet_gray.png`) stay readable.

## Rendering limitation of this Word installation

- Word 16.0 build 4266 is Office 2016 MSI, which does not support SVG images. Inserting SVGs into a document requires
  Office 2019 or Microsoft 365. A probe document with a blank PNG fallback and the SVG attached (`figure_qa/svg_probe.*`)
  exported a blank page, so this Word uses the fallback image. This happened even with the plain chart SVG and in
  compatibility mode 15.
- The fallback PNGs are rendered at 300 DPI, which is about 315 DPI at the inserted size. The PDF figures are therefore raster
  images. The SVG files themselves keep real text: 0 foreignObject and 0 embedded images.
- With Word 2019/365 the same .docx uses the vector SVG.
- To get vector figures from Office 2016, an EMF conversion would be needed, and no converter (Inkscape or LibreOffice) is
  installed here.

## Detailed 86-box architecture (RL_ADPath_Overall_Architecture_v4.drawio)

- On A3 landscape (36.92 × 24.62 cm text area) the drawing fits at a scale of 0.824. Its text is then 6.2 to 6.8 pt: font
  sizes 10–11 px, plus 14 px for the lane titles.
- It also uses 133 HTML labels, which export as foreignObject.
- It is therefore not inserted into the Word appendix. It is handed over as a technical `.drawio` artifact, to be mentioned in
  Appendix A, and as the source from which fig01, fig02, fig07 and fig08 were split.

## Demo3 and evidence wording (for the report text)

- **Demo3 jobs.** The two Demo3 deep-analysis jobs were created under the planner-v1 snapshot. Planner v2 later selected the
  same two pairs with the same representative roles, without retraining. They are engineering evidence and not part of the
  registered 615 runs.
- **Code freeze versus evidence snapshot.** The code freeze is commit `c0dd693` with tag `goal-a-v4-demo-freeze-20261115`. The
  report evidence snapshot is a separate thing:
  - `outputs/review3/rl_goal_a_v4_automatic_overview_v1/demo3_evidence/` (with `DEMO3_EVIDENCE_MANIFEST.json`) lies under
    `outputs/*`, which `.gitignore` excludes, and it is not tracked by git. The report must not say that the Demo3 evidence is
    part of commit `c0dd693`.
  - `report/drawio`, `report/charts` and `report/figure_qa` are also untracked.

## Deliverables

- `report/FIGURE_QA.docx` (SHA-256 {docx_sha[:16]}…) and `report/FIGURE_QA.pdf` (SHA-256 {pdf_sha[:16]}…)
- `report/figure_qa/pages/page_NN_96dpi.png`, `page_NN_150dpi.png` and `page_NN_150dpi_gray.png`: 15 pages each
- `report/figure_qa/FIGURE_QA_contact_sheet.png` and `FIGURE_QA_contact_sheet_gray.png`
- `report/figure_qa/qa_layout.json`: measured sizes
- The scripts that produce these files: `build_figure_qa.py`, `word_to_pdf.ps1` (it never closes a Word instance it did not
  start), `render_pages.py` and `write_report.py`
"""
Path('report/FIGURE_QA_REPORT.md').write_text(md, encoding='utf8')
print('written', len(md))

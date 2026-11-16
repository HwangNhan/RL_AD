# Figure QA report (2026-11-15)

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
| 1 | fig01_end_to_end_research_workflow.svg | §3.2.3 | landscape | 24.62 × 10.36 | 9.6 / 11.6 / 9.6 | PASS | Eight stages and both inputs connected in order; the down arrow turns the row. Legend in 2 rows (it wrapped at 6 per row). |
| 2 | fig02_logical_system_architecture.svg | §3.2.2 | landscape | 24.62 × 14.17 | 9.7 / 11.6 / 9.7 | PASS | Five layers top to bottom. It was height-limited (7.7 pt); re-laid out at 561 px height so it uses the full width. |
| 3 | fig03_ad_graph_to_mdp_mapping.svg | §3.5 | landscape | 24.62 × 12.37 | 9.6 / 11.6 / 9.6 | PASS | Solid edges are actions, dashed edges MemberOf; the mapping arrow points from the AD panel to the MDP panel. The action column was widened because the longest action name touched the border. |
| 4 | fig04_q_learning_training_loop.svg | §3.7.1 | landscape | 24.62 × 13.26 | 9.6 / 11.6 / 9.6 | PASS | Loop direction checked: “no” returns to the candidate actions, “yes” leads to reverse replay; the inference exit is labelled “no”. Grey decision diamonds (not choke red). |
| 5 | fig05_c5_t2_training_contracts.svg | §3.7.8 | landscape | 24.62 × 10.99 | 9.6 / 11.6 / 9.6 | PASS | The dashed C5 → gate edge crossed the Phase 1 box and was removed; the gate text names the locked C5 digest instead. C5 and T2 are both MDP/RL purple. |
| 6 | fig06_experimental_evidence_design.svg | §3.1 | landscape | 24.62 × 10.61 | 9.6 / 11.6 / 9.6 | PASS | Four layers, each with its status. The colour legend was dropped because colour identifies the layer, not a semantic class. |
| 7 | fig07_automatic_overview_planner_v2.svg | §3.9 | landscape | 24.62 × 13.28 | 9.6 / 11.6 / 9.6 | PASS | Order: enumeration → survey → verification → overview → planner → gate → queue → per-pair job. Carries the pair-scope warning. |
| 8 | fig08_exact_choke_verification.svg | §3.10 | landscape | 24.62 × 13.82 | 9.3 / 11.2 / 9.3 | PASS | Fixed: id clash between boxes and edges (two connectors were missing), edge through a decision box, “or” edge replaced by “budget reached”. It was height-limited (7.8 pt); compressed to 567 px. All branches present: blocked alone, reachable?, bypass, ΔV/ΔP, second edge, reachable?, each alone ineffective?, verified choke, high-impact, minimal cut, inconclusive. |
| 9 | fig09_hotspot_vs_choke.svg | §4.9.5 | landscape | 24.62 × 11.14 | 9.6 / 11.6 / 9.6 | PASS | Conceptual, no values. The choke edge was lengthened so its arrow and label are visible. |
| 10 | fig10_demo3_structural_findings.svg | §4.12.4 | landscape | 24.62 × 13.66 | 9.6 / 11.6 / 9.6 | PASS | Fixed: arrow to MODIFY_GPO crossed the CONTROL_GPO box; long GPO id broke the box. Wording: jobs created under the planner-v1 snapshot; planner v2 later chose the same two pairs and roles (no retraining); engineering evidence, not part of the 615. |
| 11 | chart01_expected_return_by_profile.svg | §4.5.1 | portrait | 15.92 × 9.45 | 9.2 / 10.6 / 8.8 | PASS | Methods of the registered layer only (C5, T2 on the same 615 identities, Dijkstra, Topology Greedy labelled historical, DP); no Myopic Greedy; FULL labelled n = 1 and descriptive only; no interval drawn (none defined by the source). |
| 12 | chart02_dp_gap.svg | §4.6.2 | portrait | 15.92 × 9.45 | 9.2 / 10.6 / 8.8 | PASS | C5 1.149, T2 0.189 over 41 tasks; values recomputed from the pinned task table. |
| 13 | chart03_seed_variability.svg | §4.6.4 | portrait | 15.92 × 9.45 | 9.2 / 10.6 / 8.8 | PASS | C5 1.040109, T2 0.186833 (123 cells), from the pinned seed-variance file. |
| 14 | chart04_tasks_equal_to_dp.svg | §4.6.3 | portrait | 15.92 × 9.45 | 9.2 / 10.6 / 8.8 | PASS | C5 11, T2 19 of 41 (tolerance 1e-9); FULL n = 1. |
| 15 | chart05_t2_vs_c5_wdl.svg | §4.6.1 | portrait | 15.92 × 7.91 | 9.2 / 10.6 / 8.8 | PASS | Win/draw/loss 30/11/0; colours follow the series (T2 orange with hatch, C5 blue). |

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

- `report/FIGURE_QA.docx` (SHA-256 cfe36a70234b5d2b…) and `report/FIGURE_QA.pdf` (SHA-256 e841dd03661c2525…)
- `report/figure_qa/pages/page_NN_96dpi.png`, `page_NN_150dpi.png` and `page_NN_150dpi_gray.png`: 15 pages each
- `report/figure_qa/FIGURE_QA_contact_sheet.png` and `FIGURE_QA_contact_sheet_gray.png`
- `report/figure_qa/qa_layout.json`: measured sizes
- The scripts that produce these files: `build_figure_qa.py`, `word_to_pdf.ps1` (it never closes a Word instance it did not
  start), `render_pages.py` and `write_report.py`

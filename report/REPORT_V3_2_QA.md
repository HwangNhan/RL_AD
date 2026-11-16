# REPORT v3.2 Candidate: QA record (2026-11-15)

Files checked: `report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx` (SHA-256 c090c2cd4334e6de…) and
`report/RL_ADPath_Capstone_Report_v3_2_Candidate.pdf` (SHA-256 99a1a30331ba81f3…). The PDF was exported by Microsoft Word on this
computer (16.0, build 4266) after every field, the TOC and both lists were updated. The v3.1 file was only read; it was last written
on 2026-11-15 at 10:13 and is unchanged.

## Counts

| Item | Value |
|---|---|
| Pages | 136 (10 landscape: pp. 27, 30, 31, 34, 48, 49, 58, 64, 90, 100) |
| Figures (captioned, in the List of Figures) | 20: 10 QA diagrams, 5 QA charts, 5 kept evidence figures |
| Tables (captioned, in the List of Tables) | 66 |
| Algorithms | 4 |
| Word equations | 17 (all converted, 0 failures) |
| Academic references | 26; every cited number is listed and every listed reference is cited |
| Table of Contents entries | 96, including Abstract, Acknowledgements, Table of Contents, List of Figures, List of Tables and Abbreviations |
| Remaining markers | 1: `[PHYSICAL ARCHITECTURE FIGURE TO BE INSERTED AFTER FINAL LAB DEPLOYMENT CONFIRMATION]` (§3.2.1, p. 28); not in the List of Figures |

## Pages per part against the agreed target

| Part | Pages | Target |
|---|---|---|
| Front matter | 1–11 (11) | 11–14 |
| Chapter 1 | 12–16 (5) | 6–8 |
| Chapter 2 | 17–24 (8) | 8–10 |
| Chapter 3 | 25–74 (50) | 35–42 |
| Chapter 4 | 75–104 (30) | 25–30 |
| Chapter 5 | 105–113 (9) | 8–10 |
| Chapter 6 | 114–118 (5) | 4–6 |
| References | 119–121 (3) | 3–4 |
| Appendices | 122–136 (15) | 10–15 |
| **Total** | **136** | **105–120** |

**The total is 16 pages over the target, and the whole overrun is in Chapter 3.** Chapter 3 now carries 8 of the 10 landscape
diagrams. Each one needs its own page, and the portrait page before it usually ends early (pp. 26 and 29 are less than half full).
Two condensation passes have already been applied; both are listed in the change log:
- repetition removed;
- the component and state tables were folded into the text;
- Algorithm 3 was removed (its content is in Eq. 3.11 and Figure 6);
- the old job-lifecycle figure was removed;
- the Demo1 worked example was shortened;
- the Demo1/Demo2 overview results were moved to Chapter 4;
- neighbouring landscape diagrams were grouped.

These passes brought the report from 139 to 136 pages. Reaching 120 would need cuts of method content, and I did not make them
without your decision. Candidates are listed in `FINAL_PENDING_ITEMS.md`.

## Automated checks (`report/v3_2/qa_checks.py`, result in `report/v3_2/qa_checks.json`)

| Check | Result |
|---|---|
| Unresolved figure/table labels | 0 |
| "Error! Reference/Bookmark" field errors | 0 |
| Replacement characters (U+FFFD) | 0 |
| Internal file paths in Chapters 1–6 | 0 (paths appear only in Appendices A and E, as provenance) |
| RQ4/RQ5 or "four research questions" | 0 |
| "Automatic selects one suggested task" / "selector v2 is the Automatic selector" | 0 |
| Bootstrap attributed to the C5 study or the T2 evaluation | 0 |
| "615 runs were not rerun" / "no checkpoints exist" | 0 |
| MITRE described as giving numeric probabilities | 0 |
| Planner v2 described as retraining | 0 |
| TOC page numbers equal to the real pages | 96/96 |
| List of Figures / List of Tables entries equal to the captions | 20/20, 66/66 |
| Cross-references in the Markdown (Figure/Table/Algorithm labels, Sections, Appendices) | 0 problems (`check_refs.py`) |
| Reference list identical to v3.1 (text and numbering) | yes; asserted by the build |

The only "placeholder" hit is the caption of Figure 4, which says that the names in the illustrative graph are placeholders. That
is intended.

## Visual check

I looked at every page on the seven contact sheets in `report/v3_2/contact_sheets/` (20 pages each, 96-DPI renders in
`report/v3_2/pages/`). The following pages I also checked at full size: cover, §3.2 with the marker (p. 28), a landscape diagram
(p. 30), the statistics-procedure table (p. 70) and the Appendix A digest tables (p. 122). Findings:

| Area | Result |
|---|---|
| Cover | FPT logo only (QS Stars removed); the 4 members with IDs, the supervisor and the project code; "Ho Chi Minh City, 11/2026"; title unchanged |
| Front matter | Abstract, ACKNOWLEDGEMENTS, TOC (2.5 pp.), LOF, LOT, Abbreviations. A blank page after the List of Tables was found and removed. The abbreviation table runs 7 rows onto p. 11. |
| Figures | All 15 QA figures are centred with the caption directly below. None is split. Landscape sections return to portrait. Text in the figures is 9.1–9.6 pt (diagrams) and 8.8–9.2 pt (charts), the same as Figure QA. Images are the 300-DPI QA PNGs (about 315 DPI at the inserted size). |
| Tables | Long tables repeat their header row and do not split rows (the v3.1 table style). One defect was fixed: the "Statistical unit" header of Table 16 broke inside the word and is now "Unit". |
| Equations | The 17 equations render as Word equations; their numbering is unchanged from v3.1. |
| Headings | No numbered heading is left alone at the bottom of a page. The two automatic hits were TOC lines, which are false positives. |
| Chapter transitions | Every chapter, the references and every appendix start on a new page. |
| References | Pages 119–121 keep IEEE format and numbering [1]–[26]. |
| Appendices | A–E with the new tables numbered 50–66. |

Not checked: rendering in Word 2019/365 or LibreOffice. The figures are PNG, so they do not depend on SVG support. Margins
(2.54 cm), Times New Roman, the heading hierarchy, the 11-pt Caption style and the page numbering are inherited from the v3.1
file, which was copied, not rebuilt.

## Number provenance of the new content

| Content | Source (read only) |
|---|---|
| Demo3 overview 37 / 5 / 32 / 30 / 2, 122 cut sets, 7.9 s | `outputs/review3/rl_goal_a_v4_automatic_overview_v1/demo3_evidence/overview/overview.json` (SHA-256 59aa2073…) |
| Planner v2: 30 distinct pairs, 60 incidences, 2 proofs, 1 group, 0 unrepresented; Demo1 5/8, Demo2 6/11 | `PLAN_V2_DEMOS.txt` in the same folder |
| Demo3 deep results, verification, cut sets, fallback 1/22 and 0/10, 17/17 checks | `demo3_evidence/<job>/result.json` and `DEMO3_EVIDENCE_MANIFEST.json` (SHA-256 b862f058…) |
| Demo3 collector and object counts | metadata of `Demo3_KG_3x2_BloodHound.zip` (SHA-256 bf13d6ba…) |
| Planner ranking keys, contracts | frozen source c0dd693 (`grounded_v4_representative_planner.py`, `grounded_v4_structural.py`, `grounded_v4_overview.py`) |
| Statistical procedures | the stored scripts: `v4_aggregate_correction_v1.py` (C5), `test_q_vs_dijkstra.py`, `run_t2_615.py` (T2), `closure_stats.py` (development), OOS `analyze.py` |
| T2 test values with the supplementary Wilcoxon (Appendix C.2) | stored `SUMMARY.json` (SHA-256 6491b04d…, checked by the build) |
| Distinct chokes and cut sets (Appendix D.1) | stored `CHOKE_UNIQUE.json` (SHA-256 82ae8741…, checked by the build) |
| Freeze and test status | the freeze records of this session: 88/88; verify_release 615; 591 passed, 5 failed, 24 errors, 7 skipped; Vitest 577/578 |

No experiment was run, no source file was changed, and no result was recomputed with a different procedure.

One statistical point differs from the wording of the request. In the stored scripts, bootstrap intervals (10,000 resamples,
seed 20261110) are used by the OOS analysis and also by the development rounds (`closure_stats.py`). The report therefore states
bootstrap for both of these descriptive layers, and for neither the C5 study nor the T2 evaluation.

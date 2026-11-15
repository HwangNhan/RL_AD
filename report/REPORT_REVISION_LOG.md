# Report revision log — final review

## 1. Input file

| Item | Value |
|---|---|
| File | `report/output/RL_ADPath_Capstone_Report_Full_Draft.docx` (newest match of `RL_ADPath_Capstone_Report_Full_Draft*.docx`; no match directly in `report/`) |
| SHA-256 | `04bc918150af7fe25eef5e2157221fc92b4e5d83106ac3a13909f6fb8383df33` |
| Last modified | 2026-11-13 11:26:05 (+07:00) |
| Backup | `report/backup_20261113_final_review/` (DOCX, Markdown chapters, references list, original architecture PNG, build scripts); the input file itself is not modified |
| Pre-edit audit | `report/REPORT_PRE_EDIT_AUDIT.md` |

## 2. Output files

| File | SHA-256 |
|---|---|
| `report/RL_ADPath_Capstone_Report_Final_Reviewed_Portrait.docx` (**final version, all pages portrait**) | `d31d5448e501a948b2ed1ee52ebb68f0f80ff5563b4b3e8bf5df2585fb086eca` |
| `report/RL_ADPath_Capstone_Report_Final_Reviewed_Portrait.pdf` (**final version**) | `e83d6676ffdd3a84d3b5b476776fda701dde169cf432e9119aa0961caee67ff7` |
| `report/RL_ADPath_Capstone_Report_Final_Reviewed.docx` / `.pdf` | superseded (contain two landscape pages); the DOCX could not be overwritten because a background Word automation process kept it locked |
| `report/drawio/RL_ADPath_Overall_Architecture_v2.drawio` (new, editable) | `71e87eb2def2bfc7beda813c088ca5c6f59b23c8afc699b313f11c446cbff4cb` |
| `report/drawio/RL_ADPath_Overall_Architecture_v2.png` | `552885bc31127984b2cbe41ff52abe5934c6c94b3ad135708be463013a67324d` |

The DOCX was built from the synchronized Markdown sources (`report/output/CHAPTER_3..6_DRAFT.md`, `APPENDIX_DRAFT.md`), then opened in Word, where all fields, the table of contents, the list of figures and the list of tables were updated and saved; the PDF was exported from the same Word session. Consistency check after the last build (portrait version): the Word-saved DOCX equals a fresh build from the Markdown (3,368 paragraphs, 0 differences); all 248 Markdown headings and captions appear in the DOCX and in the PDF; all 1,538 body paragraphs appear in the PDF. Git: no tracked file changed; source code, datasets and evidence were only read.

## 3–7. Counts before and after

| Item | Before | After |
|---|---|---|
| Pages (A4) | 104 | 109 (Chapters 3–6: pp. 20–100 = 81 pages; Appendices A–C: pp. 104–109) |
| Figures | 11 | 16 (14 in the body, 2 in Appendix B) |
| Tables | 74 | 76 (70 in the body, 6 in the appendices) |
| Algorithms rewritten | – | 5 of 5 (two logic corrections: Alg. 4, Alg. 5) |
| Equations audited | – | 17 of 17 (12 corrected in notation or rendering, 1 clarified in the text) |
| Words in Chapters 3–6 | 27,250 | 28,636 |

Table changes: removed from the body — module-size table, request-field table, result-record field table, verification-output field table (replaced by prose); moved to Appendix B — API endpoints; added — notation table (Table 4) and the appendix tables (code versions and digests, plan digests, Q digests, evidence records, component traceability). Table and algorithm captions are now above the object with the source line below; figure captions stay below. Long figure captions were shortened to titles; the explanation moved into the text.

## 8. Figures

See `FIGURE_DECISION_MATRIX.md`: 3 kept, 6 modified, 1 replaced (architecture), 2 moved to the appendix, 4 added (attack-graph semantics, Automatic task-selection screenshot, verified-choke graph screenshot, before/after counterfactual), 1 requested figure not added (lab deployment: no verified asset).

## 9. Source paths and code names removed from the body

All 472 code spans, 92 `.py` file names, 29 evidence-folder paths, test-file names, function and class names (e.g. task builder, exact solver, verifier, worker functions), constants, JSON field names, line numbers, commit hashes and digests were removed from Chapters 3–6 or replaced by component names (Dataset Intake and Validation, Pair Survey, Automatic Task Selector, Resource Gate, Finite-Horizon MDP Environment, Exact Policy Evaluator, Choke-Point Verifier, Result Store, …). Chapter 4 was rewritten at component level with every number, limit and fail-closed rule preserved. Commit hashes and digests are in Appendix A; module names only in Appendix C (traceability, no line numbers). The builder no longer inserts zero-width characters.

Final QA of the body of Chapters 3–6: `.py` 0, `src/` 0, `tests/` 0, `outputs/` 0, `frontend/` 0, `C:\` 0, “Figure .”/“Table .”/“Algorithm .” 0, zero-width characters 0, raw LaTeX 0, broken references 0, [A#] 0, code spans 0, underscore subscripts 0, `<-` 0, snake_case identifiers 0. Captions: Figures 1–16, Tables 1–76, Algorithms 1–5, no duplicates or gaps. All 109 pages are portrait (the two wide figures, 6 and 16, are turned 90° on their own pages); no blank pages; page numbers continuous 2–109; no heading or caption alone at a page bottom.

## 10. Citations

IEEE references [1]–[24] unchanged in content and order (Chapter 1–2 references [1]–[10] verbatim). The internal artifact labels [A1]–[A14] (92 occurrences) were removed from the text; the evidence records are listed in Appendix A.3 with human-readable names, not as references. Tables and figures based on project data carry “Source: Authors’ experimental results / implementation / experimental design / analysis”. In Chapters 1–2 only the roadmap bullet of §1.6 was changed (it announced the removed artifact list; it now announces the appendices).

## 11. Claims toned down or corrected

- §3.1 and Figure 1: the verifier checks every modeled action edge; remediation proposals are not “verified” (previously implied).
- Phase 4 of the architecture is labelled “proposals only; not verified chokes”; the administrator loop is labelled manual and outside the system.
- Topology Greedy is labelled historical wherever the 615 study is shown.
- T2 status unchanged everywhere: engineering release, post-hoc, development-frozen, no fresh confirmatory holdout, 10.7% fallback on VerifiedChoke v2; no “scientifically confirmed”, “always wins” or “beats DP” wording.
- Algorithm 4 and 5 now state the actual checks (transition-level accumulation; P′(goal) ≤ ε).

## 12. Remaining limitations

- Body font is Times New Roman 13 pt with 1.15 spacing, following the FPT sample report (the prompt prefers 12 pt only when no school template exists).
- The architecture PNG was rendered by the project’s own SVG renderer from the same layout as the new `.drawio` file, because draw.io desktop is not installed; opening the `.drawio` file in draw.io reproduces the layout and allows re-export.
- The two screenshots come from release tests run before the final UI commits; the cropped panels contain no element that changed later (the removed “Overlay only” button is cropped out).
- No lab-deployment figure: there is no verified record of the lab topology.
- Equation 3.16 is wide; Word places its number below the case block.
- Cover: the student ID of one member and the city on the date line are still missing (open issue O-18); web references [14]–[16] still need URLs and access dates (O-03).
- QA of the final file was done with Word (render, field update) and PyMuPDF; no manual review by a native English editor.

## Final status

REPORT_FINAL_REVIEW_ACCEPTED

Basis: no locked number changed and no training, tuning or source change was performed; Chapters 3–6 audited and revised; figures decided and regenerated; equations and algorithms corrected and checked in the PDF; no file or line names in the body; spelling and spacing checks clean; TOC, list of figures and list of tables updated by Word; full PDF rendered and inspected (contact sheets of all pages, zoomed checks of every changed page and every equation). The remaining items in section 12 are owner inputs or documented choices, not defects of the revision.

## 2026-11-14 — v2 restructured (AVIPS-style, English)
- New file `report/RL_ADPath_Capstone_Report_v2_Restructured.docx/.pdf` (112 pp; body Ch1–6 pp. 12–100); originals untouched.
- Sources: `report/output_v2/` (md via `compose/ch1..ch6.py`, `compose/app.py`; build `output_v2/build/build_docx.py`, abstract in `ch12_fixes.py`).
- Six chapters + Appendices A–D (C = per-task C5/T2 from T2_TASKS.csv; D = Demo records from DEMO_READINESS.json).
- No new experiments; no code/data/manifest/seed/reward changes. Notes: `report/v2_notes/{CHANGES,MISSING_INFO,QA_SUMMARY}.md`.

## 2026-11-14 — v3 Final Review
- New file `report/RL_ADPath_Capstone_Report_v3_Final_Review.docx/.pdf` (113 pp, PDF/A, fonts embedded); originals and v2 untouched.
- Sources `report/output_v3/` = v2 md + `compose/patch_v3*.py`; Table 3 data cells verified from full texts of [4], [5], [6], [18].
- Evidence package `report/RL_ADPath_Evidence_Package_v3.zip` (1,945 files); `tools/verify_report_numbers.py` 64/64 OK.
- Notes: `report/v3_notes/{CHANGELOG_v3,HANDOVER_v3}.md`. No new experiments; no code/data/result changes.

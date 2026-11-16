# REPORT v3.3 Final_Candidate: QA record (2026-11-15)

Checked: `report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx` and `.pdf`. The PDF was exported by Microsoft Word 16.0
(build 4266) after every field, the TOC and both lists were updated.

## Counts

| Item | Value |
|---|---|
| Pages | 93 (landscape: pp. 26, 28, 31, 39, 44, 47, 63, 69, 87) |
| Figures / tables / algorithms (captioned) | 19 / 56 / 1 |
| Word equations | 17 (0 conversion failures) |
| References | 26, IEEE numbering unchanged; 0 cited-not-listed, 0 listed-not-cited |
| TOC entries | 73, including the six front-matter entries; page numbers equal to the real pages |
| LOF / LOT entries | 19/19, 56/56 |
| Remaining markers | 1: the Physical Architecture marker in §3.2.1 (not in the List of Figures) |

**Page target.** The report has 93 pages against a target of 98–105, so it is 5 pages short of the lower bound. Chapter 3 (27),
Chapter 4 (21) and the appendices (10) are at or near their budgets. Chapters 1 (5), 2 (7), 5 (7) and 6 (3) are 1–2 pages under
each, because their duplicated content was removed. The appendices are one page over their 7–9 target, because the Demo1/Demo2
job records were kept as provenance. A first pass reached 85 pages. I then put back only content that adds evidence or
explanation, and did not pad.

## Full-text search (PDF)

| Term | Hits | Note |
|---|---|---|
| TODO / TBD | 0 / 0 | |
| TO BE INSERTED | 1 | the Physical Architecture marker only |
| branch tago | 0 | |
| Error! / Reference source not found | 0 / 0 | |
| planner-v1 | 5 | Demo3 provenance (§4.12.3, Appendix E) and the contract table, where v1 is "kept readable as history"; all historical |
| planner-v2 | 4 | the contract of §3.9.2 and the provenance sentence; correct |
| 615 | 100 | |
| Unavailable | 3 | the registered C5 fallback (§3.7.3, Table 9, Table 42); never replaced by the Demo values 3/42 or 6/56 |

## Other checks

- **Labels and fields.** 0 unresolved labels, 0 field errors, 0 U+FFFD.
- **Internal paths.** None in Chapters 1–6. The paths in Appendix A.2 are provenance.
- **Forbidden statements, 0 hits each:**
  - RQ4/RQ5;
  - "Automatic selects one suggested task";
  - selector v2 as the Automatic selector;
  - bootstrap attributed to C5 or T2;
  - "615 runs were not rerun";
  - "no checkpoints exist";
  - MITRE giving numeric probabilities;
  - planner v2 retraining.
- **Cross-references.** All Markdown cross-references (Figure/Table/Algorithm labels, Sections, Appendices) were checked by
  `report/v3_3/check_refs.py`: 0 problems.
- **Abbreviations.** Every abbreviation in the table occurs in the text. DACL and NSP were removed because they no longer occur.
- **Numbers.** No scientific number changed. See the change log for the token comparison with v3.2.

## Visual check

I looked at every page on the five contact sheets in `report/v3_3/contact_sheets/` (96-DPI renders in `report/v3_3/pages/`).
Results:
- Captions stay with their figures, and no figure is distorted.
- Small tables are not split.
- There is no blank page.
- No reference stands alone on a page (the references now take pp. 82–83).
- No heading is left alone at the bottom of a page. The two automatic hits are TOC lines, which are false positives.

Text in the QA diagrams and charts is unchanged from Figure QA: 9.1–9.6 pt in diagrams, 8.8–9.2 pt in charts.

Known, accepted items:
- **Abbreviations.** The table runs a few rows onto p. 11, as in v3.2.
- **Chapter endings.** The last page of a chapter is sometimes short, because each chapter starts on a new page.
- **Overall architecture (Figure 18, Appendix A.3).** It is not legible in print: labels 4.2–5.8 pt, about 173 DPI. It is
  included as a technical overview only. The full PNG and the .drawio file are delivered separately.

Not checked: Word 2019/365 or LibreOffice rendering. Figures are PNG, so they do not depend on SVG support.

## Points that differ from the wording of the request

1. **Research questions.** The request lists the RQs as:
   - "RQ1: effectiveness of Q-learning/C5 against the baselines";
   - "RQ2: effect of the profiles and task structure";
   - "RQ3: choke points".

   The report keeps the three RQs fixed verbatim in the previous instruction (RQ1: explicit, reproducible MDP; RQ2: Q-learning
   against shortest-path baselines and DP; RQ3: verified choke points and coverage-aware analysis). The profile and
   task-structure findings are answered under RQ2. Changing the RQs would require your confirmation.
2. **Bootstrap.** The request says bootstrap should appear only where the OOS source uses it. The stored development script
   (`closure_stats.py`) uses the same bootstrap (10,000 resamples, seed 20261110). Table 14 therefore states it for the
   development rounds as well, with the note "the same stored script as the OOS check". The K1 bootstrap interval was removed
   from Chapter 4.

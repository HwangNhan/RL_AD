# Final Visual and Automated QA

Files checked:
- `RL_ADPath_Capstone_Report_Final_Concise.pdf` (94 pages, Word export)
- `RL_ADPath_Capstone_Report_Final_Concise.docx` (Word-saved; compatibilityMode 15, so it no longer opens in Compatibility Mode)

Latest revision: proposal alignment (see REPORT_REVISION_LOG.md §9).

## Automated scans (DOCX, whole document)

| Scan | Hits |
|---|---|
| `.py`, `src/`, `tests/`, `outputs/`, `frontend/`, `C:\` | 0 |
| "Figure ." / "Table ." / "Algorithm ." (empty number) | 0 |
| zero-width characters | 0 |
| double spaces | 0 |
| raw LaTeX, backticks, `<-` arrows | 0 |
| caret notation (`^(`, `^{`) in prose | 0 (one case on p. 32 fixed in this revision) |
| underscore subscripts in prose | 0 (one case on p. 32 fixed). The remaining underscores are identifiers: action types such as ADD_MEMBER, profiles such as FULL_PROFILE, and real Demo2 object names such as RLD2.SAFE_SVC |
| straight quotes in prose | 0 |
| broken cross-references / `[A#]` citations | 0 |
| unresolved fields in the PDF ("Error!", "??") | 0 |
| placeholders in the references | 0 |
| hex digests outside Appendix A | 0 (the 10 body hits are numeric seeds) |
| duplicate or missing caption numbers | none: Figures 1–17, Tables 1–47, Algorithms 1–5 (each also listed once in the LoF/LoT) |
| blank pages | none |
| landscape pages | none (all A4 portrait, by the user's decision) |

## Consistency

- Fresh rebuild vs the official DOCX (Chapter 3 to end): 2,626 vs 2,626 paragraphs, 0 differences.
- 203 Markdown headings and captions of Chapters 3–6 and the appendix: 0 missing in the DOCX, 0 missing in the PDF.
- DOCX paragraphs (> 25 chars) not found in the PDF: 0 of 1,120.
- TOC, List of Figures and List of Tables were updated by Word in two passes (update, then page numbers after repagination). Every chapter, reference and appendix entry in the DOCX TOC matches its PDF page.

## Layout

All 94 pages are A4 portrait. Page numbers are continuous from 2 to 94 (cover unnumbered).

| Part | Pages |
|---|---|
| Front matter | 1–11 |
| Ch1 | 12–14 |
| Ch2 | 15–20 |
| Ch3 | 21–44 |
| Ch4 | 45–56 |
| Ch5 | 57–82 |
| Ch6 | 83–89 |
| References | 90–91 |
| Appendix | 92–94 |

## Visual inspection

- All 88 pages were inspected on contact sheets after the Chapter 2 rewrite and the change to compatibilityMode 15 (pages 1–18, 19–36, 37–54, 55–72, 73–88).
- Inspected at zoom: Chapter 1 (pp. 12 and 14), every page of Chapter 2 (pp. 15–20, including Table 1 across pp. 18–19), eq. 3.5 with Figure 3 (p. 29), Algorithm 1 (p. 32), the five algorithms in the previous revision, Figure 6 (portrait) and the references.
- Found and fixed in this revision:
  - the Chapter 3–6 bullets of §1.6 were missing in an intermediate build (key collision in the build script); fixed and verified;
  - raw "α_n²" and "n^(−1/4)" on p. 32; fixed.
- No overflowing tables, clipped figures, orphaned captions or font fallback in equations were found.

Minor, accepted: some pages end short because the next chapter, list or large table starts on a new page.

Rendering note: QA was done on the Word-exported PDF.

Revision 4 check:
- Pages 60–61 (new §5.6.6 and Table 21) were inspected at zoom.
- Pages 55–89 were inspected on contact sheets after the one-page shift.
- The TOC matches the PDF: Ch1 12, Ch2 15, Ch3 21, Ch4 43, Ch5 55, Ch6 79, References 85, Appendix A 87, Appendix B 88.

Revision 5 check:
- Inspected at zoom: Table 4 (p. 26); §5.13.3–5.13.4 with Table 38 and Figure 15 (pp. 76–77); Table 41 (p. 84).
- All 94 pages were inspected on contact sheets.
- One defect was found and fixed: a literal "\\*" on p. 77.

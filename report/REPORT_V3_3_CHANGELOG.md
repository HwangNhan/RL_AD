# REPORT v3.3 Final_Candidate: change log

- **Base:** `report/RL_ADPath_Capstone_Report_v3_2_Candidate.docx`, read only and unchanged (SHA-256 c090c2cd…).
- **Output:** `report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx` (SHA-256 0065d166…) and `.pdf` (SHA-256 ef7865be…).
- **Status:** editorial work only. No source code was changed, no experiment was run, and no number was created or recomputed.

## How it was built

- **Base file.** The v3.2 file was copied: cover, front matter, styles, margins, page numbering, TOC/LOF/LOT fields and the
  abbreviation table.
- **Body.** The body from Chapter 1 onwards was emitted again from the Markdown in `report/v3_3/md` with the same emitter as
  before. Body text stays Times New Roman 12 pt and captions 11 pt.
- **Chapters 4 and appendices.** Their data tables were copied verbatim from v3.2 by script (`build_ch4.py`, `build_app.py`);
  only the prose was rewritten.
- **References.** References [1]–[26] are taken verbatim from v3.2. The build asserts that the first-citation order, and so
  every printed number, is unchanged.
- **Word.** Word updated every field, the TOC and both lists, and exported the PDF.

## Size

| | v3.2 Candidate | v3.3 Final_Candidate |
|---|---|---|
| PDF pages | 136 | 93 |
| Words (whole PDF) | 45,801 | 29,591 |
| Captioned figures / tables / algorithms | 20 / 66 / 4 | 19 / 56 / 1 |

| Part | v3.3 pages | Target |
|---|---|---|
| Front matter | 1–11 (11) | 10–11 |
| Chapter 1 | 12–16 (5) | 6–7 |
| Chapter 2 | 17–23 (7) | 9–10 |
| Chapter 3 | 24–50 (27) | 25–28 |
| Chapter 4 | 51–71 (21) | 20–23 |
| Chapter 5 | 72–78 (7) | 8–9 |
| Chapter 6 | 79–81 (3) | 4–5 |
| References | 82–83 (2) | 3–4 |
| Appendices | 84–93 (10) | 7–9 |

## Changes by part

### Chapter 1

- Contributions moved here from Chapter 2, as four short items mapped to the RQs (§1.5, now "Significance and
  Contributions").
- The thesis-structure table was updated.

### Chapter 2

- Regrouped into the five requested groups:
  - 2.1 AD attack graphs and BloodHound;
  - 2.2 attack-path finding and baselines;
  - 2.3 RL;
  - 2.4 choke points, edge blocking and remediation;
  - 2.5 synthesis and research gap.
- The text of the reviewed studies is unchanged.
- The duplicated contributions section was removed (now in §1.5).

### Chapter 3 (17,032 → 8,757 words)

- **Rewritten without repetition:**
  - data collection, intake and task build condensed into prose;
  - the MDP is split into state/actions/horizon, transitions and status of the probabilities (§3.5.3, with the required
    wording);
  - C5 hyper-parameters and T2 contract merged into one table (C5 fallback "Unavailable");
  - the structural planner v2 ranking table compacted;
  - the statistics procedure table kept (§3.11.3);
  - reproduction facts kept (615/615 re-execution, Q SHA and rows; 15-run checkpoint reproduction; episode-50,000 gate
    615/615).
- **Removed:**
  - pseudocode of the task build, exact evaluation and single-edge verification (Figure 6 shows the verification);
  - the selector-v2 ranking table (one sentence now: Manual ordering only);
  - the Demo-analysis order-of-operations table;
  - API and implementation detail.
- **Kept:** Algorithm 1 (Q-learning) and a shortened Demo1 worked example (§3.10.4).
- **Figures:** six core figures kept (evidence layers, logical architecture, AD → MDP, C5/T2 contracts, automatic
  analysis/planner v2, exact choke verification). The end-to-end workflow and training-loop diagrams were removed from the
  report; their content is in §3.2.2 and Algorithm 1, and the files remain in `report/drawio/figures/`.

### Chapter 4 (11,151 → about 7,700 words)

- Section numbers 4.1–4.13 are unchanged.
- Prose was shortened so that it states trends, not every value of the tables; every numerical table of the five evidence
  strands is kept.
- Demo1 and Demo2 are now one summary table, the Demo1 verification table and one paragraph. The Demo1/Demo2 overviews are
  one paragraph (§4.12.2).
- Demo3 is kept in full, with the required provenance sentence (§4.12.3).
- The release validation, freeze acceptance and full regression are kept as three tables, with the two test groups apart.
- 4.13 has one subsection per RQ.
- No long SHA appears in Chapter 4.

### Chapter 5

- Organized as: objectives and proposal; RQ1; RQ2; RQ3; previous studies; practical implications; threats; limitations.
- The threats table was merged from 17 rows to 9.
- Limitations are now a table (limitation, effect, future work), which replaces the limitations table of Chapter 6.

### Chapter 6

- Organized as: answers to RQ1–RQ3; main contributions (scientific S1–S5, engineering E1–E3); prioritized future work;
  final conclusion.
- The summary and the duplicate limitations table were removed.

### Appendices

- **A:** code freeze and contracts; reproduction and evidence package; technical overview of the architecture.
- **B:** development history with Table 47, the step-size figure, the OOS and readiness tables, and failed gates.
- **C:** T2 tests with the supplementary Wilcoxon.
- **D:** distinct chokes and the Demo3 cut sets.
- **E:** Demo3 provenance and the Demo1/Demo2 job records.
- **No longer in the Word file:** the reproduction commands, the digest/plan table, the per-task T2 development table, the
  41-task per-task means and the Demo1 decision table. The text says: "Available in the accompanying evidence package."

### Front matter

- The abbreviations DACL and NSP were removed because they no longer occur in the text.

## Overall architecture

- **File used:** `report/drawio/RL_ADPath_Overall_Architecture_v4.drawio.png` (1542 × 922 px).
- **Placement:** on an A4 landscape page it fits at 22.61 × 13.52 cm. Its 10–11 px labels then print at 4.2–4.6 pt (titles
  5.8 pt), at about 173 DPI.
- **Rule applied:** this is below the 8.5-pt limit, so the image is placed in Appendix A.3 as a technical overview
  (Figure 18), with the requested caption.
- **Chapter 3:** uses the reduced five-layer diagram (Figure 2). §3.2.2 describes the six phases and states that the
  full-resolution PNG and the editable Draw.io file are delivered with the report.
- **Not physical architecture:** the image is not used as the physical architecture.

## Mandatory fixes

1. **Appendix A sentence.** It now reads: "The code, configuration, and research dataset are contained in release commit
   d333dd2; frozen commit c0dd693 preserves the same model and Demo source digests and the same 615 registered rows." The
   text contains no "branch tago" (0 hits).
2. **Technical strings.**
   - Paths and digests were moved out of prose into tables (left-aligned cells) or into the evidence package.
   - Every remaining paragraph with a path, digest, file name or code span is left-aligned, never justified.
   - Code spans are set in Consolas 10 pt, with a break opportunity after "/".
3. **Physical marker.** Not yet removable: the physical deployment is unconfirmed. The file is therefore named
   Final_Candidate, and the marker is the only remaining marker.

## Layout fixes

- Reference entries are spaced 2 pt (was 4 pt), so the last reference no longer stands alone on a page. Font and size are
  unchanged.
- Tables of up to 12 rows and 1,500 characters are kept on one page.
- Landscape figures were placed at the end of their subsections, so the pages before them are filled.

## Scientific numbers changed

None.

- An automated comparison found 610 numeric tokens in v3.3. All are present in v3.2 except section numbers and three rounded
  forms of values already reported (0.18 = 0.1787, 27.39 = 27.3943, −1.08 = −1.0762).

# REPORT v3.4 Final: change log and QA (2026-11-15)

## Files

| File | SHA-256 |
|---|---|
| `report/RL_ADPath_Capstone_Report_v3_4_Final_Candidate.docx` | 5ef18418… |
| `report/RL_ADPath_Capstone_Report_v3_4_Final_Candidate.pdf` | f22b71f5… |
| `report/RL_ADPath_Capstone_Report_v3_4_Final.docx` | same bytes as the Final_Candidate .docx |
| `report/RL_ADPath_Capstone_Report_v3_4_Final.pdf` | same bytes as the Final_Candidate .pdf |

The Final copies were made only after the five conditions of the request were met (see QA below). The base,
`report/RL_ADPath_Capstone_Report_v3_3_Final_Candidate.docx`, was only read and is unchanged (SHA-256 0065d166…).

This is editorial work only. No source code was changed, no experiment was run, and no number, statistical conclusion,
SHA, commit, tag or provenance was changed. The three RQs are unchanged.

## What changed

### 1. Every page is A4 portrait

The document now has one section, 21.0 × 29.7 cm portrait. All 97 PDF MediaBoxes are 595.3 × 841.9 pt with rotation 0. No
figure or table is rotated.

### 2. Diagrams laid out again in portrait

The nine diagrams that were landscape were laid out again in portrait from the same draw.io content:
- evidence layers;
- logical architecture;
- AD → MDP;
- C5/T2 contracts;
- automatic analysis and planner v2;
- exact choke verification;
- hotspot versus choke;
- Demo3 findings;
- the new physical architecture.

Boxes, labels and arrows are unchanged. Generator: `report/drawio/make_figures_portrait.py`; sources and exports are in
`report/drawio/figures_portrait/`. Each diagram is printed 15.92 cm wide, so its body text is 8.95–9.87 pt.

### 3. Physical Architecture (§3.2.1, Figure 2, p. 27)

- The marker was removed and the required deployment paragraph inserted, with a role-based diagram and the requested
  caption.
- Diagram files: `report/drawio/fig11_physical_architecture.drawio`, `.png` and `.svg`.
- The diagram shows two trust boundaries (the controlled AD lab and the offline analysis workstation) and the transfer
  boundary. Solid arrows are data flow; dashed arrows are manual remediation and re-collection outside RL-ADPath, explained
  in a legend.
- No IP address, subnet, host name or number of machines is shown.

### 4. Overall architecture: Figure 19(a)–(c), Appendix A.3, pp. 88–90

The figure number is 19 rather than 18 because the physical figure was inserted earlier. Word renumbered it automatically.

- **Source.** `RL_ADPath_Overall_Architecture_v4.png` (same content as the `.drawio`).
- **Why it was redrawn.** Cropping that PNG cannot reach 8.5 pt on a portrait page: a full-height crop is limited to about
  7 pt. The three panels were therefore drawn again from the same boxes, labels and arrows (`make_overall_v4.py`).
- **Panels:**
  - (a) Phases 1–2;
  - (b) Phase 3;
  - (c) Phases 4–6.

  Each panel is on its own portrait page, at 8.56–8.74 pt.
- **Arrows that cross panels** carry the labels "continues to panel (b)", "From panel (a)" and "From panel (b)".
- **Captions and fields.** Panel (a) uses a normal SEQ field. Panels (b) and (c) use `SEQ Figure \r 19`, so all three
  appear in the List of Figures.
- **Text.** §3.2.2 and Appendix A.3 use the required sentences and the full artifact names. The full PNG and the .drawio are
  delivered separately. The figure is not called physical architecture.

### 5. Demo3 deep-analysis table

The table was split into Table 36 (primary, RLN3.SVCB) and Table 37 (bypass control, DUNG.USER). Both have the same six
columns and the same decimals, and every value is unchanged.

### 6. Other edits

- Appendix A.2: the sentence now reads "These materials are available in the accompanying evidence package."
- Charts and the five evidence figures were already portrait and are unchanged.

## QA (`report/v3_4/qa_v34.py`, results in `report/v3_4/qa_v34.json`)

| Check | Result |
|---|---|
| Pages | 93 (v3.3) → 97 |
| A4 portrait | 97/97 pages; MediaBox {595.3 × 841.9}; 1 DOCX section, portrait |
| Renders | 96 DPI (`report/v3_4/pages96`) and 150 DPI (`report/v3_4/pages150`); contact sheets in `report/v3_4/contact_sheets` |
| Markers, TODO, TBD, "TO BE INSERTED" | 0 |
| "Error!", "Reference source not found", "Bookmark not defined" | 0 |
| U+FFFD; unresolved labels | 0; 0 |
| "branch tago" | 0 |
| planner-v1 / planner-v2 | 5 / 4, all historical provenance or the contract name |
| Unavailable | 3, all the registered C5 fallback |
| TOC / LOF / LOT | 73 / 22 / 57 entries; page numbers equal to the real pages; LOF lists Figure 19(a), 19(b) and 19(c) |
| References | 26 listed; 0 cited-not-listed; 0 listed-not-cited |
| Smallest text in a diagram | 8.56 pt (Figure 19(c)); every other diagram ≥ 8.74 pt |
| Visual check | Every page on the contact sheets; Figure 2, Figure 19(c) and the Demo3 tables checked at 150 DPI. No overflow, clipping, distortion or blank page; no caption separated from its figure. Long tables continue with a repeated header. |
| Key numbers | 41 tasks, 3 manifests, 5 Q seeds, 615 runs, H = 8, 50,000 / 200,000 episodes, 1.149 → 0.189, 11 → 19 of 41, 1.040109 → 0.186833, 30/11/0, 37 of 37, 5 / 32 / 30 / 2, 30 distinct pairs, 60 incidences, RLN3.SVCB and DUNG.USER: all present and identical to v3.3 |
| Numeric tokens in v3.4 that are not in v3.3 | none |

## Scientific content changed

None.

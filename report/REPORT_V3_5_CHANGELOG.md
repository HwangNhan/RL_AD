# REPORT v3.5 Final: change log and QA (2026-11-15)

## Files

| File | SHA-256 |
|---|---|
| `report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.docx` | f55ce7e9… |
| `report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.pdf` | efec0aa4… |
| `report/RL_ADPath_Capstone_Report_v3_5_Final.docx` / `.pdf` | same bytes as the Final_Candidate files |

Base: `report/RL_ADPath_Capstone_Report_v3_4_Final.docx`, only read (SHA-256 5ef18418…, unchanged). This round fixes diagrams and
layout only. No code was changed, nothing was rerun, and no number, RQ or conclusion changed.

## 1. Logical architecture: source embedded byte for byte

- **Source.** `report/drawio/RL_ADPath_Overall_Architecture_v4.drawio.png`, 1542 × 922 px, SHA-256
  `ac2096236aa69e6b341b09e3e63631b076bc6de18f1a848a435eec0a3f9bbfbc`.
- **Figure 19** (Appendix A.3, p. 87), "Complete logical architecture of RL-ADPath": the PNG file itself, 15.92 cm wide (full text
  width) and 9.52 cm high, original aspect ratio. Its caption is on the same page.
- **Check.** In the final DOCX (after Word saved it), `word/media/image20.png` has exactly this SHA-256.
- **Crops.** The redrawn Figure 19(a)–(c) of v3.4 were removed. They were replaced by Figure 20(a)–(c) (pp. 88–90), which are
  pixel crops of the same PNG (`report/v3_5/crops/`, `crops.json`). The crops use PIL `crop()` only, with no resampling, and
  every pixel was checked against the source. Each crop is printed at a uniform scale on its own portrait page.

| Panel | Source box (x0, y0, x1, y1) | Content | Media file |
|---|---|---|---|
| 20(a) | 0, 0, 630, 922 | Phases 1–2 and the "AD facts" and "task" arrows | image21.png |
| 20(b) | 576, 0, 1006, 922 | Phase 3, the incoming "task" arrow, and the "occupancy" and "same environment" labels | image22.png |
| 20(c) | 912, 0, 1542, 922 | Phases 4–6 with the "occupancy", "same environment", "proposals" and "verdicts" arrows | image23.png |

- **Continuation notes** are in the text, outside the images.
- **Logic check against the 20-step flow.** All 20 steps and all the required distinctions are present. Two points are reported
  rather than fixed, because the source must not be changed:
  - In Phase 5, an arrow runs from "High-impact edge" to "No effect (bypass exists)". The text (Eq. 3.16) treats these as two
    alternative classes on the "goal still reachable" branch, not as a sequence.
  - The box "ΔV or ΔP(goal) > 0" simplifies the text's threshold, which is > 10⁻⁹ or a larger d\*.

## 2. Physical Architecture (Figure 2, p. 27)

The Draw.io source was edited (`report/drawio/make_figures_portrait.py` → `fig11_physical_architecture.drawio/.png/.svg`).
The v3.4 files are kept in `report/v3_5/fig11_v34_backup/`.

- **Trust boundary 1** is now "Controlled lab network (authorized collection)". It contains a new solid box, "Domain-joined Windows
  collection host / SharpHound runs under an authorized domain account". SharpHound and the ZIP sit inside that box.
- **Collection flow.** The host queries the DC and the authorized domain-joined clients ("query"). SharpHound produces the ZIP,
  and the ZIP is uploaded to the analysis workstation. The transfer note reads "no action is run against the live domain".
- **Trust boundary 2** is now "Analysis workstation (one host, offline)". It holds the frontend, FastAPI backend, isolated
  worker, NetworkX/MDP, policies, verifier and "Result and evidence storage".
- **Unchanged.** The feedback loop (administrator → manual change → re-collection → re-upload) and the caption are unchanged.
- **Not shown.** The figure has no IP address, subnet, machine count or VPS, and does not mention Tailscale.
- **Text.** The paragraph in §3.2.1 was updated to match the figure.

## 3. Layout and numbering

- **p. 28.** The six-phase paragraph of §3.2.2 was moved before Figure 3, with its text unchanged. Page 28 now holds both
  paragraphs of §3.2.2 instead of one. No font size was changed.
- **References** run from p. 84 to p. 85; p. 85 carries [13]–[26], so no entry stands alone.
- **Figure numbers.** 19 is now the full original image (it was the redrawn panels 19(a)–(c)). 20(a)–(c) are the crops (20 was
  the step-size schedules). The step-size schedules are now 21. The LOF has 23 entries with no duplicate numbers. Panels
  (b) and (c) use `SEQ Figure \r 20`.

## QA (`report/v3_5/qa_v35.py`, `qa_v35.json`, renders in `pages96`/`pages150`, `contact_sheets`)

| Check | Result |
|---|---|
| Pages | 97, all A4 portrait (MediaBox 595.3 × 841.9, rotation 0); 1 DOCX section |
| TODO / TBD / TO BE INSERTED / Error! / Reference source not found / Bookmark not defined | 0 |
| Unresolved labels; TOC/LOF/LOT page mismatches | 0; 0 (TOC 73, LOF 23, LOT 57) |
| References | 26 listed, 0 cited-not-listed, 0 listed-not-cited |
| Numeric tokens v3.5 vs v3.4 | identical in both directions, same counts; RQ1/RQ2/RQ3 occurrences identical |
| Visual check | all 97 pages on the contact sheets; pp. 27–30 and 86–91 in detail; no blank page, no detached caption, no distortion |

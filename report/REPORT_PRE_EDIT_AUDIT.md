# Pre-edit audit — RL-ADPath capstone report (Stage 1)

Audited input: `report/output/RL_ADPath_Capstone_Report_Full_Draft.docx`, SHA-256 `04bc918150af7fe25eef5e2157221fc92b4e5d83106ac3a13909f6fb8383df33`, last modified 2026-11-13 11:26:05 (+07:00). Backup copy: `report/backup_20261113_final_review/` (DOCX, chapter Markdown, figure PNG, build scripts). The requested search pattern `report/RL_ADPath_Capstone_Report_Full_Draft*.docx` has no match directly in `report/`; the newest match is the file above in `report/output/`.

The DOCX is generated from the chapter Markdown files (`report/output/CHAPTER_3..6_DRAFT.md`) by `report/output/build/build_docx.py`. A fresh build was compared paragraph by paragraph with the 11:26 file: the only difference is that the section "PROJECT EVIDENCE ARTIFACTS" ([A1]–[A14]) had been deleted by hand in Word. All edits were therefore made in the Markdown sources and the builder, and the final DOCX was regenerated.

## 1. Inventory (before editing)

| Item | Count |
|---|---|
| Pages (A4, Word render) | 104 |
| Chapters 3–6: words | 27,250 |
| Tables (Ch. 3–6) | 74 (Ch. 3: 7, Ch. 4: 29, Ch. 5: 34, Ch. 6: 4) |
| Figures (Ch. 3–6) | 11 |
| Algorithms | 5 |
| Display equations | 17 (all in Ch. 3) |
| IEEE citations in Ch. 3–6 | 122 citation marks, references [11]–[24] |
| Internal artifact citations [A1]–[A14] | 92 (Ch. 3: 13, Ch. 4: 22, Ch. 5: 57) |
| Code spans (file, function, field names) | 472 (Ch. 4 alone: 286) |
| `.py` file names | 92 |
| Evidence folder paths (`outputs/…`, `rl_goal_a_v4_…`) | 29 |
| Hexadecimal digests in the text | 42 |
| Zero-width spaces | inserted by the builder after `/`, `_`, `.` in every code span |
| Captions | below every object, also below tables and algorithms |

## 2. Content that is correct and kept

Model definition (H = 8, 12 action types, three outcomes with p_s + p_f + p_d = 1, STOP), C5 Frozen reward (−1 / +99 / −51 net), the four current methods, the 615-run results, the development / OOS / readiness outcomes of T2 with their failed gates, the T2 status (engineering release, post-hoc, development-frozen, no fresh holdout, 10.7% fallback on VerifiedChoke v2), the verified-choke methodology and results (67 chokes, 18 cut sets), Demo results, threats to validity. All numbers were left unchanged.

## 3. Findings

| # | Category | Finding | Location (draft) |
|---|---|---|---|
| 1 | Duplication | Module table (Table 8) and module-size table (Table 9) list the same files twice; request fields (Table 23), result fields (Table 26) and verification output (Table 28) list JSON keys | Ch. 4 |
| 2 | Missing citation | none found for academic claims; [A#] used as if they were references | Ch. 3–5 |
| 3 | Claim beyond evidence | Ch. 3.1 said that “the candidate remediation edges are verified”; the verifier checks every action edge, not only remediation proposals | Ch. 3.1, Figure 1 |
| 4 | Notation | detection flag and shortest distance both written `d`; episode index and candidate edge both written `e`; occupancy without a symbol; `t < H` with `t` undefined; `R(s,a,o)` with an outcome instead of a state | Ch. 3 |
| 5 | Formula rendering | `\Big\{` in Eq. 3.14 not converted (literal “\{”); `cases` braces not stretched (3.5, 3.11, 3.16); `\qquad` dropped (3.3, 3.12) | Ch. 3 |
| 6 | Source-code syntax in algorithms | `<-`, `in`, `argmin_{b in C}`, `trace.append`, `reversed(trace)`, constant names `PHASE_BOUNDARY`, no Input/Output in Alg. 3–5, Alg. 4 labelled “simplified from goal_a_v3/exact.py” | Ch. 3–4 |
| 7 | Algorithm 4 logic | the draft returned the goal/detection indicator at the terminal state; the implementation adds them on the transition and does not recurse into a terminal successor | Ch. 4.8 |
| 8 | Figures | ASCII math (`<=`, `->`, `p_s`, `dV`, `alpha_n`), a function name (`build_research_task`) and a file path (`TASK_TABLE.csv`) inside images; module names (`grounded_v4_api.py`, …) in the architecture figure; MemberOf dashes not drawn (renderer ignores `stroke-dasharray`) | Fig. 1–6, 8 |
| 9 | Tables | many design tables could be prose; captions below tables | Ch. 4–5 |
| 10 | File names in body | 92 `.py`, 29 evidence paths, test file names, commit hashes, JSON keys, constants | Ch. 3–6 |
| 11 | Layout | Letter → A4 already done; T2 development figure too small at portrait width; long figure captions make the List of Figures hard to read | Ch. 5, front matter |
| 12 | Chapter 1–2 | §1.6 still announced “PROJECT EVIDENCE ARTIFACTS [A1]–[A14]” | Ch. 1 |

The decisions taken for each finding are recorded in `REPORT_REVISION_LOG.md`, `FIGURE_DECISION_MATRIX.md` and `MATH_ALGORITHM_AUDIT.md`.

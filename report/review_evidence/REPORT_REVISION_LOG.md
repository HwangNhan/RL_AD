# Report Revision Log — Concision, Source Verification and Citation Audit

Date: 2026-11-13. Scope: files under `report\` only. No commit, no push.

## 1. Input and output

| Item | Value |
|---|---|
| Input | `report\RL_ADPath_Capstone_Report_Final_Reviewed_Portrait.docx` |
| Input size / mtime | 2,853,060 B / 2026-11-13 19:50:36 +07:00 |
| Input SHA-256 | d31d5448e501a948b2ed1ee52ebb68f0f80ff5563b4b3e8bf5df2585fb086eca (unchanged after this pass) |
| Backup | `report\backup_20261113_concise\` (input DOCX + PDF, Chapter 3–6 and appendix Markdown, build scripts, drawio) |
| Output DOCX | `report\RL_ADPath_Capstone_Report_Final_Concise.docx`, 2,670,534 B, Word-saved (TOC, LoF and LoT updated after repagination; compatibilityMode 15), SHA-256 c3dfeff1aa72b915a376ec1e474a77b86398556a2761828e05734917dda6c206 |
| Output PDF | `report\RL_ADPath_Capstone_Report_Final_Concise.pdf`, 2,638,455 B, 94 pages, all portrait, SHA-256 59f6bfc30e6fcd570637482e9957aeae88bbb074722fe97ad850e680b2ba199b |
| Renderer | Microsoft Word (COM, fields + TOC updated), PDF export |

## 2. Size before / after

| Measure | Input (Portrait) | Output (Concise) | Spec target |
|---|---|---|---|
| Pages | 109 | 94 | ≈ 95–102 |
| Chapters 3–6 | ≈ 85 pp | 69 pp (p. 21–89); Chapter 2 6 pp (p. 15–20) | ≈ 70–80 |
| Captioned tables | 76 | 47 | ≈ 45–55 |
| Figures | 16 | 17 (15 main + 2 appendix) | ≈ 14–17 main |
| Algorithms | 5 | 5 | — |
| Display equations (OMML) | 17 | 17 | — |

**Deviation (documented, not forced):** the report is below the page and table targets. The spec says "do not force these counts; no filler". The removed material was inventory (API, JSON, cache, tests, files, traceability) or duplicated numbers already given in prose. No content was added to reach the target.

## 3. Structural changes

- §3.3.1 rewritten with the text given in the spec. MemberOf is explained once there; the other chapters refer back to it.
- Table 3 (Table 2 before revision 2) merged with the old enabling-facts table (Table 11): Action type | Family | Enabling condition | Effect.
- Chapter 4 rewritten as §4.1–4.12. Removed:
  - API endpoint, JSON schema, cache-key, test-suite, file and traceability inventories;
  - the evidence-layer table (old Table 31);
  - the survey-status table (old Table 20).
- §5.4 rewritten:
  - ADSynth provenance [11]: seed 20261107; 387 nodes; 1,702 edges; 80 augmentation edges;
  - task-set table with "OOS (same graph)";
  - new §5.4.3 on Demo provenance.
- Chapter 5 tables converted to prose: 33, 36, 40, 44, 45, 48, 53, 54, 60, 63. All numbers were kept verbatim.
- Moved to Appendix B: the T2 per-task development table and the Demo1 decision table.
- Chapter 6: contribution table converted to a list.
- Appendix B.2 (API) and Appendix C (source traceability) removed. The appendix is now:
  - A: reproducibility record;
  - B.1: schedules figure;
  - B.2: T2 development figure + table;
  - B.3: Demo1 decisions table.
- Authorship: one convention sentence in §3.1 ("Unless otherwise indicated, figures and tables in this report were produced by the authors.") replaces the repeated "Source: Authors".
- Typography:
  - body Times New Roman 12 pt; US English;
  - automatic hyphenation on, but suppressed for headings, captions and non-justified paragraphs;
  - "95 %" normalized to "95%".
- All pages are A4 portrait, by the user's decision (see §4, row 1). Figure 6 (architecture, p. 44) and Figure 15 (p. 88) are placed at full text width. Page numbering is continuous from 2 to 89.
- Algorithms are typeset as academic pseudocode, replacing the earlier monospace code box, which broke lines mid-word (e.g. "fai / ls") and showed Consolas fallback glyphs for subscripts. The new layout:
  - Times New Roman 11 pt;
  - bold keywords; right-aligned line numbers;
  - indentation levels as paragraph indents, so wrapped lines hang under the statement;
  - italic ▷ comments; real Word subscripts;
  - non-breaking "x = value";
  - top and bottom rules only.
  The algorithm content is unchanged.
- §3.3.1: the Figure 2 sentence now says that Demo1 is a SharpHound collection from the project's controlled lab (Section 5.4.3).

## 4. Conflicts and discrepancies

| # | Conflict | Resolution |
|---|---|---|
| 1 | The spec requires a dedicated landscape section for the architecture figure; the user asked (2026-11-13, after the first Concise render) for all pages to stay portrait. | **User decision applied:** Figure 6 (p. 44) and Figure 16 (p. 87) are now full-width figures on portrait pages, without rotation. The document has no landscape page. |
| 2 | An earlier internal summary listed 10 technique types; the code implements 12 action types. | The report follows the code (§3.3.2 records the discrepancy). |
| 3 | The U(0, 0.2) "independent" setting had been attributed to [18] (arXiv preprint). | Re-attributed to the peer-reviewed version [4] (Goel et al., ACM TELO 2025). The outcome model in §3.4.5 still cites [18], where it is described. |
| 4 | The Ch1 claim "insecure drift [3]" did not match [3]. | Narrowed and re-cited to [7] (see CITATION_AUDIT.md). |
| 5 | The DQN mentions in §3.1 and the Ch6 limitations table overstated the prior work. | Replaced with "PPO / RL-assisted EDO" per [4], [6]. |
| 6 | Topology Greedy appears in the 615-run study but not in Demo jobs. | Labelled historical everywhere (Table 8). |
| 7 | The construction record of the VerifiedChoke v2 dataset is not in the project evidence. | §5.4.3 states that its exact provenance is not stated further. |

## 5. Build reproduction

From `report\output\build`:
```
RLAD_OUT=<scratch>/fresh  RLAD_FULLNAME=<report>/RL_ADPath_Capstone_Report_Final_Concise.docx  python build_docx.py
word2pdf.ps1 -In <docx> -Out <pdf> -UpdateToc 1
```
A fresh rebuild to a scratch path differs from the official DOCX in 0 of 2,626 paragraphs (Chapter 3 to end).

## 6. Revision 2 (2026-11-13): issues from the self-assessment

The self-assessment raised three issues: Chapter 2 too short, non-significant statistics, and weak generalization. It also listed four items outside its scope: the template, plagiarism, Compatibility Mode, and the advisor's feedback of 2026-11-08. Rules for this revision:
- No new experiment, run or result.
- Every statement about another work is checked against its full text or its official abstract (CITATION_AUDIT.md §4).

| Issue | What was done | What remains |
|---|---|---|
| Chapter 2 only ≈ 850 words | Rewritten from `CHAPTER_2_DRAFT.md` (≈ 2,540 words, 6 pages): §2.1 AD attack graphs, BloodHound/SharpHound, synthetic data, Kerberoasting detection; §2.2 edge blocking (shortest-path and probabilistic attackers, administrator-in-the-loop); §2.3 learning attackers; §2.4 RL and exact-planning foundations, including why a weighted path differs from a policy; §2.5 comparison table (new Table 1); §2.6 research gaps; §2.7 summary; §2.8 contributions mapped to the gaps | — |
| Statistics: no Holm p < 0.05 | Wording corrected in §5.15 and §5.17. The registered test is Q − best baseline. The contrast with Dijkstra alone was not a registered test, so its 28 task wins are descriptive. No new p-value was computed, because a post-hoc test after a failed primary test would not be valid evidence | The result itself cannot change without a new pre-registered study |
| Generalization: one synthetic graph, no fresh holdout | Already stated in §5.4, §5.8, §5.16, §6.5 and Table 41 (future work F1). Chapter 2 now also states that the reviewed studies mainly use synthetic graphs | Needs a new, unseen AD collection; out of scope (no new runs) |
| Advisor: choke at node level? | §3.10.1: chokes are defined on action edges because a remediation removes a privilege. A node through which every route passes appears through the action edges that give control of it | — |
| Advisor: failure vs dead end vs blocked | §3.4.5: definitions added | — |
| Advisor: RL vs weighted tree | §2.4: a weighted path fixes the action sequence, while a policy conditions on outcomes. The −ln p_s planner [3] remains unevaluated (already stated in §3.8 and §5.15) | A probability-aware static planner baseline would need a new run |
| Compatibility Mode | Saved with compatibilityMode 15 (Word 2013+ layout); all pages re-inspected | — |
| Chapter 1 accuracy | Tier sentence re-cited to ADSynth [11], which describes Tier 0/1/2 (it was [2, 3], which do not); "harvest" → "harvests"; "revolutionized" removed; "demonstration labs" → "demonstration datasets"; §1.6 bullets for Chapters 2 and 4 updated | — |
| Notation | Raw "α_n²" and "n^(−1/4)" in §3.6.5 fixed | — |
| Template / plagiarism | Not checkable here: no official rubric file, and no plagiarism service was used | Check with the department template and the university's plagiarism tool |

Table numbering: the new comparison table is Table 1, so every later table moves up by one (main text Tables 1–41 after revision 4, Appendix A Table 42, Appendix B Tables 43–44). Cross-references are generated by the build and were re-checked (0 broken).

## 7. Revision 3 (2026-11-13): dark task-graph screenshot removed

- Old Figure 9, a screenshot of the Demo1 task graph in the dark web interface, was removed at the user's request. It was hard to read and duplicated other figures: Figure 2 draws the same Demo1 graph in a print-friendly form, Figure 11 shows the verified chokes, and Figure 7 already shows the interface.
- The image was not brightened or color-inverted, so the report never shows the interface differently from how it looks.
- §4.10 now names the two verified chokes in the text: AdminTo GG_RLD1_W02_ADM → RLAD-WIN02 and HasSession RLAD-WIN02 → RLD1.DA (Section 5.9.4).
- Figures 10–16 became 9–15. The page count is unchanged (88).

## 8. Revision 4 (2026-11-13): probability-weighted static planner

At the user's request, the missing baseline was evaluated **on the existing dataset only**. The user decided not to create a new dataset, so the holdout and confirmatory items stay limitations.

- **New analysis.** Folder `outputs/review3/v4_weighted_dijkstra_v1/` (new files only; `outputs/` is git-ignored). Its contents:
  - `PLAN.md`, written before any computation, SHA-256 11d70dfaf84175729020c78f94e1343acabcd4a9fafd8e67e393a63c1823b400;
  - `run_weighted_dijkstra.py` (ab8900b4…);
  - `W_DIJKSTRA_ROWS.csv` (965e2716…), `W_DIJKSTRA_TASKS.csv` (c26eda0d…), `SUMMARY.json` (e6a8aee1…), `run.log`.
- **Inputs, read-only.** Dataset 5859eabe…; task plan c6024a4b…; the 615 locked rows. The code under `src/` was imported, not modified; bytecode writing was disabled.
- **Method.** W-Dijkstra uses the same structural successors and the same static-abort semantics as the locked fixed Dijkstra, but with edge weight −ln p_s. It is evaluated with the same exact evaluator. No training, no new Q-table, no new dataset.
- **Reproduction gate: PASS.** In 123 of 123 task–manifest pairs, the DP value, the fixed Dijkstra path and its return equal the locked rows within 1e-9. W-Dijkstra ≤ DP in every pair.
- **Results.** Task-level means, Q being the locked mean of 5 seeds:

| Profile | Q − W-Dijkstra | Q vs W-Dijkstra W/D/L | W-Dijkstra − Dijkstra |
|---|---|---|---|
| ACL | +4.341 | 10/0/0 | +6.284 |
| MIXED | +5.244 | 10/0/0 | +8.488 |
| FULL | +3.532 | 1/0/0 | +11.883 |
| GPO | +0.695 | 7/0/3 | 0 |
| KERBEROS | −1.076 | 0/6/4 | 0 |
| All 41 tasks | +2.331 | 28/6/7 | +3.893 |

- **Reporting.** Descriptive only, with no p-value, because the analysis was not in the registered plan.
- **Report changes:**
  - new §5.6.6 with Table 21;
  - §3.8, §5.15 RQ2, §5.16 threats row, Chapter 6 RQ2 answer, limitations row and future-work item F2 (now "re-planning" baseline);
  - §2.4 cross-reference, Abstract clause, Appendix A plan digest.
- **Still open.** Statistics: the registered test is unchanged and not significant after Holm. Generalization: one synthetic graph and no fresh holdout, kept as a limitation by the user's decision.

## 9. Revision 5 (2026-11-13): alignment with the registered proposal

The user excluded Neo4j and the Demo datasets from the comparison. The research data are ADSynth V2 only. Rules for this revision:
- No assumption: no probability, weight or threshold was introduced.
- Code first, documentation second.

**Code.** New folder `outputs/review3/v4_proposal_alignment_v1/`, git-ignored, new files only:
- `PLAN.md`, written before computation, SHA-256 2a2685c2d199e7e21624473d417553d4f08be49a67e5621e53fac09c8c2b0ff4;
- `run_alignment.py` (45a7f60d…), `SUMMARY.json` (b3751e76…), `TECHNIQUE_TABLE.csv` (1a99492c…), `NODE_CHOKES.csv` (70acaf7b…), `TECHNIQUE_TASK_ROWS.csv`, `RECURRENCE_VS_VERIFIED.json`, `run.log`.

The script uses only the registered verifier (`counterfactual`) and the exact solver, imported read-only.

**Reproduction gate: PASS.** All 67 verified chokes were re-proven on the full model, and the baseline P(goal) of every task matched.

**Report figures.** Two new functions in `report/output/build/make_figures.py`, `fig5_7` and `fig5_8`. They can be run alone with `python make_figures.py fig5_7 fig5_8`.

| Proposal item | Result | Report |
|---|---|---|
| Technique scoring (MITRE, exploitability, detection) | No per-technique probability exists in any source, so none was invented. MITRE techniques were verified on the ATT&CK pages: T1098, T1098.007, T1003.001, T1021.002, T1484.001, T1558.003. ACL/ownership, key-credential, LAPS and host-identity actions are marked "no verified mapping". The audit events come from the BloodHound edge pages: 4728, 4724, 4670/4662, 4697, 5136/4768, LDAP-only; 4769 comes from [23] | Table 4 (§3.3.2); §3.5.1 paragraph on how p_s and p_d score each action; reference [16] widened to the ATT&CK pages used |
| Choke = edges recurring on high-value paths | DP occupancy (locked): one edge per task is attempted in every episode, and it is a verified choke in 10 of 41 tasks. The top edge is the choke in 10 of the 27 tasks that have one. In all 14 tasks without one, the top edge is high-impact only. All 67 chokes are used, with occupancy ≥ 0.30 | §5.13.3 |
| Node-level chokes (advisor) | 129 nodes tested and 47 verified node chokes (27 users, 10 computers, 10 GPOs). 27 of them are not explained by an incoming single-edge choke. All lie in the same 27 tasks as the edge chokes, and none is found in the 14 multi-route tasks | §3.10.1, §5.13.4 |
| Risk matrix | Table 38 + Figure 15: per technique, DP attempts × ΔP(goal) when all of its actions are blocked. Blocking all ADD_MEMBER actions was inconclusive in 14 tasks (slice/full-model disagreement or state limit), reported with an asterisk and excluded from the mean | §5.13.4 |
| Benchmark chart | Figure 11 (Q, W-Dijkstra, Dijkstra, DP per profile), labelled descriptive | §5.6.6 |
| Overall alignment | Table 41: proposal item → delivered → difference and reason | §6.3.1 |

**Corrections caught during this revision:**
- A drafted sentence ("every technique with verified chokes lies in the upper half of the impact range") was false: SESSION_CREDENTIAL_ACCESS has a mean impact of 0.121 but 10 chokes. It was rewritten before the build.
- Citing [23] in Chapter 3 would have renumbered the references, because the build numbers them by first appearance and Chapter 1 is not remapped. The citation was replaced by a cross-reference to §2.1.4, and the reference remap is the identity again.
- A literal "\*" in a note was fixed.

**Checks:**
- 94 pages, all portrait; Figures 1–17, Tables 1–47, Algorithms 1–5; no broken reference or unresolved label.
- TOC matches the PDF: Ch1 12, Ch2 15, Ch3 21, Ch4 45, Ch5 57, Ch6 83, References 90, Appendix A 92, Appendix B 93.
- Fresh rebuild: 0 differences in 2,626 paragraphs. 203 headings and captions, 0 missing.

## 10. Vietnamese edition (2026-11-14)

New files only; the English report is unchanged (DOCX c3dfeff1…, PDF 59f6bfc3…).

**Output:** `report/RL_ADPath_Capstone_Report_Final_Concise_VI.docx` (SHA-256 e6db70ac…65bc) and `.pdf` (ee265d0d…6ad9). 96 pages, all portrait.

**Method:**
- Chapters 2–6 and the appendices were translated into `report/output_vi/*.md`. Numbers, equations, figure keys and pseudocode were kept as they are.
- `build_docx.py` was run with `RLAD_MD=report/output_vi`; the build script was not changed.
- `report/output_vi/vi_postprocess.py` (with `front_vi.py`) translates the cover, abstract, acknowledgement, list headings and Chapter 1. It also turns the caption and cross-reference labels into Vietnamese (Bảng / Hình / Thuật toán / Mục / Chương / Phụ lục), switches off English hyphenation and sets the language to vi-VN.
  - Counts: paragraphs 51, caption labels 69, cross-reference tokens 196, cells 9, headings 6.
- The PDF was rendered with Word (TOC update, repaginate, page numbers).

**Checks:**
- `check_numbers.py`: the multiset of numbers in each Vietnamese chapter matches the English one. The only extras are the digit 0 (where the English text says "zero") and 11 (from "tháng 11").
- No landscape page, no "Error!" or "??", and no English Table/Figure/Section/CHAPTER labels left in the PDF.
- All 96 pages were reviewed on contact sheets; the cover, abstract, pages 29, 34 and 86 were also reviewed zoomed.

**Kept in English on purpose:** the references (IEEE entries), algorithm pseudocode, text inside figures and the screenshot, abbreviation expansions, technical identifiers (node names, edge types, digests).

## 11. Revision 6 (2026-11-14): response to the external review

The previous versions are kept in `report/previous_versions/before_rev6_2026-11-14/`.

**New outputs (SHA-256):**
- EN: DOCX 273d4f1c…8a2a, PDF 50813f9b…197b; 93 pages, 45 tables, 17 figures.
- VI: DOCX 6652b919…a7b, PDF 8b64ae50…197b; 98 pages.

**1. Re-planning baseline (code first).**
- New supplementary analysis in `outputs/review3/v4_replanning_dijkstra_v1/`. The plan (PLAN.md, b1f89077…) was written before the run.
- RW-Dijkstra re-plans the −ln p_s path in every state. The reproduction gate passed on 123/123 pairs: DP, Dijkstra and Topology Greedy all reproduced within 1e-9.
- **Result, unfavourable to Q:** RW-Dijkstra is above Q on ACL, MIXED and FULL (Q − RW −0.315 / −1.134 / −2.066). Over all 41 tasks Q − RW is −0.497, and Q wins/draws/loses 10/7/24. Q is above RW only on GPO (+0.695).
- The text was also wrong in one place: Topology Greedy already re-plans (`baselines.Greedy`), so the old sentence "no re-planning static planner was evaluated" was removed.
- Report changes:
  - new §5.6.7 with Table 5.?x;
  - Figure 5.?w now has 6 series;
  - §3.8.1, §3.8.4 and Table 7 updated;
  - discussion, threats to validity, summary, abstract, RQ2, findings, limitations and conclusion updated;
  - F2 replaced (it is done); the new F2 compares learning with planning on estimated probabilities.

**2. Data.**
- §5.4.1 now states the 80 augmentation edges by role, measured from the dataset: ACL 30, MIXED 30, GPO 15, FULL 2, 3 continuation edges, plus 1 synthetic SPN. A matching threat-to-validity row was added.
- VerifiedChoke v2 was removed from the evaluation (old §5.11, Tables 56–58), because no construction record exists. It remains only in the gate record (D4) and in the ZIP digest list.
- Figures 13 and 14 now show two Demos. The count of supporting relations is now 102 / 103, taken from `rl_goal_a_v4_verified_choke_v1/DEMO*_VALIDATION.json`.

**3. T2.**
- §5.7 is now a summary that states the post-hoc release and the 10.7% fallback directly.
- The details moved to Appendix B.1–B.5; B.6 is the Demo1 decisions.

**4. Consistency.**
- "Chapters 1–2" wording was removed from §3.1, §6.1 and Table 6.5; F9 was deleted.
- Objectives 1 and 3 were merged (the action mask moved into objective 1). Objective 3 is now training and evaluation; objective 4 is choke verification.

**5. Administrative.**
- Phùng Gia Đức SE183187 added to the cover and the acknowledgement. The user confirmed this ID on 2026-11-14.
- Supervisor name unchanged; the user confirmed it.

**6. Length.** Chapter 5 went from 740 to 583 Markdown lines.

**Checks:**
- EN QA: 0 broken references; Figures 1–17, Tables 1–45 and Algorithms 1–5 with no gaps or duplicates; no landscape page.
- VI: `check_numbers.py` shows OK on Ch2, Ch6 and the Appendix; the only differences elsewhere are the known benign 0 and 11. No English Table/Figure/Section label is left.
- No `src/` file was changed.

## 12. Revision 7 (2026-11-14): probability-aware planners removed from the report

**User decision:** compare only with the planners of the original study, which are the static Dijkstra plan, Topology Greedy (registered; it is used by the Holm test), Myopic Greedy and DP.

**Removed from both editions:**
- §5.6.6 (W-Dijkstra) and §5.6.7 (RW-Dijkstra), with their table and Figure 5.?w;
- the related sentences in the abstract, Ch3 §3.8.1, the discussion, threats to validity, summary, C2/C3, Table 6.?p, RQ2, finding 1, limitations, F2 and the conclusion;
- the two plan rows in Appendix A.

**How the text now reads:**
- Probability-aware planners are described as "outside the scope of this study".
- F2 now proposes them as *registered* methods in a new contract. This has not been done: both analyses were supplementary only.
- The discussion uses the registered Q − best baseline (+3.93 / +4.13 / +4.04 against Topology Greedy) as the conservative comparison.

**What was kept from revision 6:** VerifiedChoke v2 out of the evaluation, the 80 augmentation edges by role, the §5.7 summary with Appendix B, the objectives merge, SE183187 and the Topology Greedy description.

**Evidence:** the evidence folders `outputs/review3/v4_weighted_dijkstra_v1` and `v4_replanning_dijkstra_v1` are kept unchanged and are not cited in the report. The revision-6 files are in `report/previous_versions/rev6_with_RW_Dijkstra_2026-11-14/`.

**Results:**
- EN: 91 pages, 43 tables, 16 figures, 0 broken references.
- VI: 93 pages, no English labels left.
- check_numbers: OK, apart from the known 0 and 11.

## 13. RW-Dijkstra evidence removed from the project (2026-11-14)

**User decision:** the project baseline has been the static Dijkstra plan since the start. It computes the fewest-hop path once and stops at the first failure.

**What was done:**
- `outputs/review3/v4_replanning_dijkstra_v1/` (7 files) was moved out of the project to `Desktop/A1_historical_evidence/removed_2026-11-14/`. It was not deleted permanently.
- `fig5_7()`, which read that folder, was removed from `make_figures.py`, together with the unused fig5_7 image files.

**Effect on the report:** none. Revision 7 already contained no reference to it.

**Not changed:** `outputs/review3/v4_weighted_dijkstra_v1/` stays in place, because it was not part of this request.

## 14. Fix (2026-11-14)

Ch2 (EN and VI) still pointed to the removed Section 5.6.6. It now points to Section 5.6, the comparison with the fixed plan. A cross-reference check now finds 0 references to missing sections. EN 91 pp, VI 93 pp.

## 15. Datasets reduced to two (2026-11-14)

**User decision:** at most two datasets, which are ADSynth V2 (research) and Demo1/Demo2 (team lab, demonstration only).

**Moved out of the project (not deleted):** 50 old dataset files, 14.6 MB plus the V1-era candidates. They went to `Desktop/A1_historical_evidence/removed_datasets_2026-11-14/`; MANIFEST.tsv lists the path, SHA-256 and size of each file. The files were:
- ADSynth V1 (4 files);
- R3 (`ad_r3.jsonl`, params and ZIP);
- the Review 2 graph ZIPs (`outputs/v2`, `v2_1`, `v2_2`);
- the retired A3 ZIPs;
- the V2 build candidates a/b/c/d and pre_amendment;
- the V1-era GPO candidates 1–4;
- the synthetic test ZIPs.

**Effect:**
- The report is not affected.
- Older pages and tests that read these files (Review 2, R3, V1 builder tests) will now fail until the files are restored.
- `datasets/README.md` was rewritten; it previously still named V1 as active.

**Report:** §5.4.3 (EN and VI) now describes VerifiedChoke v2 accurately: it carries the Demo2 collection identifier, adds objects that create several routes and one designed choke, has no construction record, and is not a dataset of the report. It appears only in the D4 gate outcome.

**Results:** EN 91 pages and VI 93 pages; QA shows 0 broken references and no English labels in VI.

## 16. Full re-run and number audit (2026-11-14)

See `outputs/review3/v4_full_rerun_20261114/RESULT.md`.

**What was checked:**
- 615/615 runs re-executed, with identical Q SHA values and rows.
- The verified-choke contract on 41 tasks and both sensitivity analyses were recomputed; the results are identical.
- An independent recomputation of every number in the registered-study, development, OOS, Demo, statistical-test, sensitivity, choke and remediation tables found 0 differences.

**Report change:** a single validation-table row records the re-run.

**Output:** EN 91 pages, VI 94 pages; QA shows 0 broken references.

## 17. Test against the proposal benchmark (2026-11-14)

**Change:** a task-level test of Q − Dijkstra was added. Dijkstra is the benchmark named in the registered capstone proposal.
- Data: the same 615 registered rows; no new runs and no assumption.
- Procedure: the same as the V4 test (exact sign-flip permutation, Holm over 4 profiles, t-interval, exact Wilcoxon).
- Script and output: `outputs/review3/v4_full_rerun_20261114/test_q_vs_dijkstra.py` and `Q_VS_DIJKSTRA_TEST.json`.

**Result:**
- ACL and MIXED: 10/0/0 task wins each, permutation p = 0.00195, **Holm-adjusted p = 0.0078**.
- GPO: Holm-adjusted p = 0.260.
- KERBEROS: Holm-adjusted p = 0.250 (Q lower).

**Labelling:** the test is labelled everywhere as added after the V4 plan. It is reported next to the primary V4 test, which compares Q with the best baseline and remains not significant, and never replaces it.

**Places updated:** abstract, §3.11 plan, new Table 5.?d in §5.10.1, the RQ2 discussion, the Ch5 summary, Table 6.?p, RQ2 in Table 68, the statistics limitation and the final conclusion. All are in EN and VI.

**Output:** EN 93 pages, VI 94 pages; QA shows 0 broken references.

## 18. Literature search on measured detection probabilities (2026-11-14)

**Question:** is there a published source that measures p_f or p_d per AD technique?

**Answer: no.** The closest measured data are evaluations of commercial detection products. Both PDFs were read in full and are kept in `review_evidence/literature/`.
- **Shen et al., ASIA CCS 2024 (arXiv:2401.15878), Fig. 5.** In the 2022 MITRE ATT&CK Evaluation (Wizard Spider + Sandworm), the Kerberoasting step T1558.003 had 100% visibility across the evaluated EDRs, and 21 of 22 EDRs blocked the scenario.
- **Outkin et al., arXiv:2107.04075, Table IV.** Per-step detection shares from the 2018 APT3 evaluation (12 vendors) range from 0.0 to 0.75, depending on defender capability.

These measure product visibility of emulated steps, not a probability per AD edge, so they cannot replace [18]. They do show that detection depends on the deployed monitoring.

**Report changes (EN and VI):**
- Ch2 research gap 4, the external-validity threat row and the model-assumption limitation now cite these sources [23], [24]. They state that U(0, 0.2) describes a weakly monitored domain.
- The abstract and the final conclusion now state that the advantage over Dijkstra kept its sign on the multi-route profiles under every sensitivity regime. This is verified from Table 61.
- The references now run to 26, renumbered by first appearance: the Kotlaba papers are now [25] and [26].

**No AI-generated or assumed number was added.**

**Output:** EN 94 pages, VI 96 pages; 0 broken references.

## 19. C5 and T2 on the same 615 identities (2026-11-14)

**What was run:** T2 Staged (200,000 episodes) on all 615 registered identities, under a plan hashed before the runs. Details are in `outputs/review3/v4_t2_registered_tasks_20261114/RESULT.md`.

**Gate:** 615/615. The T2 checkpoint at episode 50,000 equals the C5 Q digest for every identity, the baselines are reproduced, and 0 runs have T2 > DP.

**Report changes (EN and VI):**
- §5.6 is now "The 615-identity study: C5 and T2". It states the chronology honestly: C5 was run first; T2 was developed afterwards and evaluated under a plan locked on 2026-11-14.
- New §5.6.6 with two tables, and a T2 test table in §5.10.1 (three families, Holm).
- Figure 10 now includes T2.
- Updated text: the RQ2/RQ3 discussion, the Ch5 summary, §5.7, the §3.11 plan, Ch6 (summary, C3, C4, RQ2, RQ3, T2 status, conclusion), the abstract and an Appendix A plan row.

**Key results:**
- T2 is significant against Dijkstra and against the best baseline on ACL, GPO and MIXED (Holm-adjusted p ≤ 0.016).
- DP − T2 is 0.189, against 1.149 for C5.
- T2 is at least as good as C5 on all 41 tasks (30 wins, 11 draws, 0 losses).

**Reported unfavourable details:**
- 1 run with an initial STOP although DP = 4.188.
- Fallback up to 0.43 on the largest tasks.
- KERBEROS −0.093.
- The development gates remain failed.

**Output:** EN 97 pages, VI 99 pages; 0 broken references.

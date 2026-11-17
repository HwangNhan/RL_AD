# RL-ADPath Capstone Report v3.6 Final: changelog

Date: 2026-11-17. v3.6 is a copy of v3.5 with the corrections listed below. No source code, configuration, dataset, evidence or test was changed, no experiment was re-run, and the source submission ZIP was not modified.

## Files

| Role | File | SHA-256 |
|---|---|---|
| Input (only read) | `report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.docx` | `f55ce7e918c8315dd2fcde9a976f9bc796d74ab137caf46c9df5823de7c39354` (unchanged) |
| Input (only read) | `report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate.pdf` | `efec0aa4061d6dce02015ac0bc8322807fd55ff0e0506e7436f0a67c81f5b8ca` (unchanged) |
| Output | `report/RL_ADPath_Capstone_Report_v3_6_Final.docx` | `bfef4cb0303f96dfd57de6f26aba153f6e962901acccbafb23a44c6d3f5a5720` |
| Output | `report/RL_ADPath_Capstone_Report_v3_6_Final.pdf` | `c78d3df8542f584a1c90c743f598b19f6033f6424654442fe3a1df8a45ba8f41` |
| Not modified | `RL_ADPath_Submission_20261116.zip` (Desktop) | `b6e54df3fa9e97a2938eb5c15618168f77d2556238151e85f341d0f02a3d2a89` (unchanged) |

Method: python-docx edits on a copy of the v3.5 DOCX (13 edits, each asserting the exact old text first); fields, TOC, List of Figures and List of Tables updated and the PDF exported with Microsoft Word (`report/v3_2/word_update_pdf.ps1`, the same procedure as v3.2–v3.5).

## 1. d* and the horizon (Section 3.5.1)

| Source | d* found |
|---|---|
| Section 3.5.1 of v3.5 | "d* between 2 and 5" |
| Table 17 of v3.5 (41 registered tasks) | ACL 2, KERBEROS 3, GPO 6, MIXED 2, FULL 2; all 41 tasks: min 2, median 2, max 6 |
| Registered task plan `outputs/review3/rl_goal_a_v4_completion_v1/codex_patch/TASK_PLAN_V4.json` (SHA-256 `c6024a4b…`, pinned in `FULL_PLAN_V4.json`) | `d_star` per profile ACL 2–2, KERBEROS 3–3, GPO 6–6, MIXED 2–2, FULL 2; all 41 tasks 2–6; `horizon` = 8 |

Section 3.5.1 and Table 17 describe the same 41 registered tasks, so the range was corrected to 2–6. No other passage of the report states a d* range.

- Old: "All methods use the same fixed horizon H = 8, an internal design constant that leaves room for failures and detours on tasks with d* between 2 and 5 while keeping exact DP and verification tractable."
- New: "All methods use the same fixed horizon H = 8, an internal design constant that leaves room for failures and detours while keeping exact DP and verification tractable. The shortest-path lengths of the registered tasks range from d* = 2 to d* = 6, while all methods are evaluated under the fixed horizon H = 8."
- The horizon stays H = 8 everywhere (24 occurrences of "H = 8" in the PDF; the registered plan also records `horizon` = 8).

## 2. Experimental environment (Section 4.2, Table 15)

Read on 2026-11-17 with read-only commands (`Get-CimInstance Win32_Processor`, `Win32_ComputerSystem`, `Win32_PhysicalMemory`, `Win32_OperatingSystem`, the `DisplayVersion` registry value, `python --version`, `node --version`, `npm --version`). No serial number, product key or user name is reported.

- Operating system: "Windows 11 Home (64-bit)" → "Windows 11 Home Single Language, version 25H2 (OS build 26200), 64-bit".
- New row CPU: 13th Gen Intel Core i7-13620H; 10 cores, 16 logical processors.
- New row Memory (RAM): 32 GiB installed (2 modules); 31.7 GiB usable by Windows.
- Node / frontend: "Node 24.21.0; …" → "Node.js 24.21.0; npm 11.19.0; …". Python 3.14.8 unchanged.
- Sentence added after Table 15: the values were read with read-only system queries on the workstation that holds the project workspace (2026-11-17).

## 3. Test status (Section 4.12.4, Table 40)

- First paragraph rewritten: Table 40 now gives the test status of the final source submission (2026-11-16) in three scopes kept apart.
- Table 40 caption: "Full repository regression (2026-11-15)" → "Test status of the final source submission (2026-11-16)".
- Table 40 rows (old: "Backend tests of the whole repository 591 passed, 5 failed, 24 errors, 7 skipped"; "Frontend tests (Vitest) 577 of 578 passed"):

| Scope and suite | Result |
|---|---|
| Acceptance scope: frozen release suite | 160 passed, 0 failed, 2 skipped |
| Acceptance scope: acceptance suite (10 test files) | 272 passed, 0 failed, 10 skipped; passed in each of 3 consecutive runs (401–443 s per run) |
| Acceptance scope: frontend type check / lint / build | passed |
| Full historical repository suite (3,617 tests collected, 1 deselected, 3,616 run) | 3,370 passed, 102 failed, 75 errors, 69 skipped (39 min); not fully passing |
| Frontend tests (Vitest), workspace run of 2026-11-15 | 577 of 578 passed (kept, now dated) |

  Source: the closure runs of 2026-11-16 on the submission folder (pytest output "3616/3617 tests collected (1 deselected)" and "102 failed, 3370 passed, 69 skipped, 1 deselected, 75 errors"). Vitest was not re-run at the closure, so its row keeps its 2026-11-15 date.
- Paragraph after Table 40 rewritten: the full historical suite does not fully pass; the three groups of failures; no test was deleted, weakened or additionally skipped; release and acceptance passing does not imply that the historical tests pass.
- New paragraph "Windows worker tests": the venv launcher starts a child Python process, so the PID returned by Popen differs; started through the launcher six worker-observability tests fail (release suite 154 passed, 6 failed, 2 skipped); the validated invocation uses `sys._base_executable` with `PYTHONPATH` set to the venv `site-packages`; a launcher property, not an algorithm change; the report does not claim that the launcher invocation passes those six tests.
- Table 38, Table 39, Table 43 and Table 44 are unchanged (Table 44 already states "repository suite not fully green").

## 4. Appendix A

- Table 46: three rows added: Submission snapshot (branch tago, HEAD 19856e0, two commits after the freeze, scientific core unchanged); Final source submission package (`RL_ADPath_Submission_20261116.zip`, SHA-256 `b6e54df3…3d2a89`, 4,634 files, 39.18 MiB); Release verification of the package (`verify_release`: 615 registered identity and result records).
- Section A.2: two paragraphs added: the content of the package (source code, research dataset, locked evidence and results, Demo inputs, dependency specifications and lock files, Vietnamese and English READMEs, START_HERE.md, PROVENANCE.md, EXCLUSIONS.md, SUBMISSION_MANIFEST.json, SHA256SUMS.txt, the v3.5 DOCX/PDF as they stood when the package was built; no runtimes or caches); SHA-256 confirms integrity, not re-execution; `verify_release` checks the 615 records; the two historical fixtures are test fixtures, not research datasets; the package and report v3.6 are separate deliverables and the package was not modified to embed v3.6.

## 5. Neo4j (Chapter 5, Table 42)

- Old row: "Graph database (Neo4j) | Not used | The SharpHound JSON is read directly into the fact model".
- New row: "Not used in the released analysis path | Neo4j/BloodHound was considered in the initial architecture. The released implementation parses SharpHound JSON directly into the in-memory graph model to reduce deployment dependencies and preserve deterministic processing. An opt-in Neo4j bridge (CSV export, hash-checked read-back) exists in the code but was not verified against a running Neo4j database. The team still has to confirm this change with the supervisor."
- Deviation from the requested wording: the phrase "used as a reference/validation workflow" was **not** written, because no evidence supports it. `src/rladpath/neo4j_bridge.py` and the opt-in path in `src/rladpath/pipeline.py` exist, but `docs/HANDOVER_AND_RUN_GUIDE.md` states that no real Neo4j database was verified. No approval by the supervisor is claimed. Neo4j appears nowhere else in the report.
- **For the team:** if the approved proposal makes Neo4j mandatory, confirm the change with the supervisor.

## 6. T2 limitations (unchanged)

Checked, not edited: C5 is the registered configuration; T2 is post-hoc, developed after the C5 results; T2 failed G5, V1, V7 and D4 (confirmed by `outputs/review3/rl_goal_a_v4_t2_engineering_release_v1/RELEASE_DECISION.json`); T2 is an engineering/Demo policy and is not confirmatory evidence; the 615 runs are not 615 independent environments; pf and pd are simulation parameters; one synthetic graph limits generalization. Counts in the v3.6 PDF: "G5" 8, "V7" 7, "D4" 6, "post-hoc" 14, "not 615 independent" 1.

## 7. QA (2026-11-17)

- 99 pages (v3.5: 97); 99/99 MediaBoxes A4 portrait, rotation 0; every DOCX section 21.0 × 29.7 cm portrait; no landscape section.
- Every page rendered at 96 and 150 DPI and inspected on contact sheets; the edited pages (35, 53, 73, 75, 87–89) inspected at 150 DPI.
- 0 blank pages; 0 TOC/LOF/LOT page mismatches (TOC 73 entries, LOF 23, LOT 57); 23 figure and 57 table captions, the same as v3.5; 26 references.
- 0 "Error!", "Reference source not found", "Bookmark not defined", TODO, TBD or "TO BE INSERTED"; "placeholder" 2 (the caption of Figure 4, "names are placeholders", unchanged from v3.5); "all tests passed" 0.
- DOCX ↔ PDF: every body paragraph and every table cell of the DOCX is found in the PDF text (captions are compared without their field numbers).
- Sentence-level diff against the v3.5 PDF: only the edits above, plus TOC page numbers and table-header repetitions shifted by the two extra pages.
- Figure 19 (`RL_ADPath_Overall_Architecture_v4`) and Figures 20(a)–(c) are kept unchanged.
- Known layout note: the three new rows of Table 46 move Table 47 (kept on one page) to the next page, which leaves about a third of page 87 empty. The empty space at the bottom of page 53 already existed in v3.5.

## Not done

- The Vietnamese edition (`RL_ADPath_Capstone_Report_v3_5_Final_Candidate_VI.*`) was not updated.
- Nothing was committed.

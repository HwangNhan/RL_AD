# FINAL PENDING ITEMS: RL_ADPath_Capstone_Report_v3_5_Final

v3.5 (2026-11-15): the logical-architecture PNG is embedded byte for byte (Figure 19, `word/media/image20.png`, SHA-256 ac209623…), Figures 20(a)–(c) are pixel crops, and the physical architecture shows the domain-joined collection host and the single-host analysis workstation; `RL_ADPath_Capstone_Report_v3_5_Final.docx` and `.pdf` were therefore created. The v3.4 release conditions below still hold. Page count is 97 (the v3.5 request suggested about 98–102); no content was added to reach it.

The release conditions of the v3.4 request are met, so `RL_ADPath_Capstone_Report_v3_4_Final.docx` and `.pdf` were created
(the same bytes as the Final_Candidate). These conditions are:
- the Physical Architecture is inserted;
- every page is A4 portrait;
- every field is updated;
- the PDF QA passed;
- no marker or placeholder remains.

| # | Item | Status |
|---|---|---|
| 1 | Physical Architecture | Done: Figure 2 (§3.2.1, p. 27), by role; v3.5 adds the domain-joined Windows collection host and labels boundary 2 "Analysis workstation". No IP, subnet or machine count; Tailscale not confirmed, not shown. If the team later confirms machine counts, they can be added to `fig11_physical_architecture.drawio`. |
| 2 | Supervisor and team review | Recommended before submission; not part of the automated QA. |
| 3 | Evidence package | `RL_ADPath_Evidence_Package_v3.zip` does not yet contain the Demo3 snapshot (`outputs/review3/rl_goal_a_v4_automatic_overview_v1/demo3_evidence`), which the report cites. Add it before release. |
| 4 | Word version | Rendered and checked with Word 2016 (16.0, build 4266) only. |
| 5 | Commit | The report files are not committed. Keep them out of the code-freeze tag; if committed, use a separate commit with explicit paths. |
| 6 | Logical-architecture source | Figure 19 must stay byte-identical to `RL_ADPath_Overall_Architecture_v4.drawio.png`. If the PNG is re-exported, rebuild v3.x and re-verify the `word/media` SHA. Two drawing nuances are reported, not fixed (see REPORT_V3_5_CHANGELOG.md §1). |

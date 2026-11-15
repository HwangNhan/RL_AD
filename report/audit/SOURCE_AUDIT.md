# SOURCE_AUDIT — S01–S20 of `report/notebooklm.docx` (audit date 2026-11-12)

## 0. Inputs read

| Input | Status |
|---|---|
| `report/notebooklm.docx` | Read in full: 799 non-empty paragraphs/table rows, 113,520 characters. Sections S01–S20 all present, plus the IEEE list, the claim matrix, the "NOT SUPPORTED" list and the missing-source tracker. **No Source ID is missing.** |
| `report/schemas` | **Does not exist.** The `report/` folder contains only `notebooklm.docx`. The repository folder `A1/schemas/` (2 JSON Schemas + `examples/`) was read instead; it defines data contracts (`data_quality_report`, `v22_unified_result`) and carries no report structure. The report structure was taken from the user's prompt and from the FPT template `Downloads/IAP491_CP_StudentsGuideForm for Research Based Thesis.docx` (English required; IEEE numbered references). |
| Current Word report with Chapters 1–2 | `Downloads/Active_Directory_RL_Report.docx` (2026-11-05). Front matter, Chapter 1, Chapter 2 and references [1]–[10]. English, Times New Roman 12 pt, US Letter, 2.54 cm margins. Headings use bold Normal text (15 pt chapters, 13 pt sections), not Word heading styles. 12 pages when rendered by Word. |
| Local full texts used for verification | `Downloads/`: `SuttonBartoIPRLBook2ndEd.pdf`, `123918.pdf`, `2308.12086v2.pdf`, `2204.03397v3.pdf`, `2212.04326v1.pdf`, `89550.pdf`, `102028.pdf`, `Security and Communication Networks - 2019 - Zeng - ….pdf`, `410500a066.pdf` (ADSynth). Searched with PyMuPDF; page numbers below are PDF pages unless "printed p." is stated. |
| Not available locally | Watkins & Dayan (S02), Dijkstra (S03), Goel ESORICS (S06), Zhang IJCAI (S07), Guo AAAI-22 (S08), Ngo dissertation (S10), Le et al. (S13), Terranova (S14), all web documents (S15–S18). |

**Verification levels:**
- **VERIFIED**: checked against a local full text.
- **METADATA-ONLY**: bibliographic data consistent with a publisher index, but the claim text was not checked.
- **UNVERIFIED**: no full text available, or a page, section or quote could not be found.
- **REJECT**: contradicted by the file.

## 1. Per-source audit

### S01 — Sutton & Barto, *Reinforcement Learning: An Introduction*, 2nd ed.
- **Metadata:** MIT Press, 2018. This is already reference [10] in Chapter 2 and keeps that number. The local file `SuttonBartoIPRLBook2ndEd.pdf` is **not** the 2018 printed book: it is the "Second edition, in progress" draft (©2014, 2015; PDF created 2015-04-12; 352 pages).
- **Pages:** the notebook's page numbers (p. 131, p. 33, p. 28, p. 199) cannot be confirmed from the local draft. In the draft, the Q-learning update is eq. (6.6) in Sec. 6.5 (draft p. 157), the Robbins–Monro conditions are eq. (2.7) (draft PDF p. 53), and the greedy-selection sentence is in Ch. 2 (draft PDF p. 48).
- **Decision:** cite S01 **by chapter or section only**; every page number is marked UNVERIFIED.
- **Valid claims (VERIFIED, wording in the draft):**
  - Q-learning is off-policy TD control that directly approximates q*.
  - Stochastic-approximation step sizes need Σα = ∞ and Σα² < ∞ for convergence with probability 1.
  - "Greedy action selection always exploits current knowledge to maximize immediate reward."
  - A finite MDP is an MDP with finite state and action sets.
- **Claims to correct:**
  - The notebook's occupancy formula, a discounted limit d(s), is a NotebookLM construction. The project's occupancy is the exact probability, in a finite-horizon episode, that a policy attempts an edge. Cite S01 only for the general idea of an on-policy distribution, not for the formula (PARTIAL).
- **Claims to reject:** none. The notebook itself correctly warns that α = c/√n does not satisfy Robbins–Monro, which matches the project's root-cause report.
- **Chapters:** 3, 5.

### S02 — Watkins & Dayan, "Q-learning", *Machine Learning* 8(3–4):279–292, 1992, doi:10.1007/BF00992698
- **Metadata:** METADATA-ONLY; consistent with the standard record. No local full text.
- **Valid claims:**
  - Tabular Q-learning converges to Q* with probability 1 when all state–action pairs are updated infinitely often under suitable step sizes. This is the classic result; quotes and pages are UNVERIFIED.
- **To correct:** do not quote the notebook's quotation marks verbatim; paraphrase only.
- **Chapters:** 3, 5. New reference **[12]**.

### S03 — Dijkstra, "A note on two problems in connexion with graphs", *Numer. Math.* 1:269–271, 1959, doi:10.1007/BF01386390
- **Metadata:** consistent with the Springer record. A web search earlier in this session returned DOI 10.1007/BF01386390, vol. 1, pp. 269–271. No local full text.
- **Valid claim:** Problem 2 finds the path of minimum total length between two nodes with non-negative edge lengths.
- **Correct:** the notebook's "Claim 2" quote, about the tree of minimum total length, belongs to Problem 1 and does not support hop counting. The hop-count use (unit cost) is an application stated by this project, not a claim of the paper.
- **Chapters:** 3, 4. New reference **[19]**.

### S04 — Rigaki, Lukáš, Catania, Garcia, "Out of the cage…", ICAART 2024, vol. 3, pp. 774–781, doi:10.5220/0012391800003636
- **Metadata:** VERIFIED (`123918.pdf`, PDF p. 1 footer: "Volume 3, pages 774-781", DOI printed).
- **Valid claims:**
  - Reward of −1 per step, 100 for reaching the goal and −50 on detection, with goal and detection terminating the episode. VERIFIED at **PDF p. 3 = printed p. 776**. The notebook's "p. 775 / PDF p. 2" is **wrong**.
  - The tabular Q-learning baseline was trained for 50,000 episodes. VERIFIED, PDF p. 5 (printed p. 778), Sec. 6.1.1.
- **To reject:** the quote "easily solves all scenarios, achieving an almost perfect score" was **not found** in the file → UNVERIFIED; it is not used. NetSecGame is not an AD environment, so the reward weights are a precedent, not a measurement.
- **Chapters:** 3, 4. New reference **[13]**.

### S05 — Goel, Ward, Neumann, Neumann, Nguyen, Guo, "Defending Active Directory by combining neural network based dynamic program and evolutionary diversity optimisation"
- **Metadata:** the local file is arXiv:2204.03397**v3** (12 pages, "A PREPRINT"). The GECCO 2022 venue, pages 1191–1199 and DOI 10.1145/3512290.3528738 are **not printed** in the preprint → METADATA UNVERIFIED. Decision: cite the verified arXiv v3.
- **Valid claims (VERIFIED):**
  - Each edge has a detection probability pd(e) that ends the attack and a failure probability pf(e) that does not end it, with ps(e) = 1 − pd(e) − pf(e) (PDF p. 2 and p. 4, Sec. 3).
  - In the independent setting, pf and pd are drawn from a uniform distribution on [0, 0.2] (PDF p. 9).
  - The attacker's problem is #P-hard (abstract, PDF p. 1–2).
- **To correct:** "Pearson > 0.95 on 4,000 nodes" was not checked → UNVERIFIED, not used. RL-ADPath does **not** implement NNDP or EDO.
- **Chapters:** 3, 5. New reference **[18]**.

### S06 — Goel et al., "Optimizing cyber defense in dynamic Active Directories through reinforcement learning", ESORICS 2024
- **Metadata:** already **[6]** in Chapter 2 (pp. 332–352). No local full text. Notebook quotes (50 % HasSession, B_max = 50, PPO results) are UNVERIFIED.
- **Use:** general context only, i.e. RL has been applied to AD defence. No numbers are cited.
- **Chapters:** 5 (related work contrast).

### S07 — Zhang, Ward, Nguyen, "Practical anytime algorithms for judicious partitioning of Active Directory attack graphs", IJCAI 2024
- **Metadata:** UNVERIFIED; no local file, no DOI.
- **Notebook errors:** item 3 of the "NOT SUPPORTED" list attributes the Min-Cut/Ford–Fulkerson description to S07; that is NotebookLM's own text.
- **Decision:** **not cited.** The single-edge versus cut-set distinction is argued from the project's own definitions and from [3], [5].

### S08 — Guo, Li, Neumann, Neumann, Nguyen, "Practical fixed-parameter algorithms for defending Active Directory style attack graphs", AAAI-22
- **Metadata:** already **[5]** in Chapter 2.
  - **Discrepancy:** Chapter 2 gives pp. 9361–9368, the notebook pp. 9360–9367, and DOI 10.1609/aaai.v36i9.21167 is unverified. The reference is kept as printed in Chapter 2 and the discrepancy is flagged.
  - The arXiv v1 of S09 (reference list, PDF p. 11) confirms the title, the authors and "The 36th AAAI Conference on Artificial Intelligence (AAAI), Vancouver, Canada, 2022".
- **Valid use:** the defender-blocking / shortest-path attacker framing (general, as in Chapter 2).
- **Chapters:** 3, 5.

### S09 — Guo, Ward, Neumann, Neumann, Nguyen, "Scalable edge blocking algorithms for defending Active Directory style attack graphs"
- **Metadata:** already **[3]** in Chapter 2 (AAAI 2023, vol. 37, no. 5, pp. 5649–5656). The local file is arXiv:2212.04326v1; the AAAI pages are not verifiable from it.
- **Valid claims (VERIFIED in arXiv v1):**
  - The attacker's success-maximising path is found with Dijkstra's algorithm on distances −ln(1 − f(e)) − ln(1 − B(e)) (PDF p. 4).
  - The experiments set the HasSession failure rate to 0.2 and the AdminTo/MemberOf rates to 0.05 (PDF p. 9).
- **To correct:** "blocking = failure rate raised to 1" is a paraphrase; the paper models blocking through B(e) in the product (PARTIAL).
- **Chapters:** 3 (probability-aware Dijkstra as a not-implemented alternative), 5.

### S10 — Q. H. Ngo, PhD dissertation, University of Adelaide, 2026 (arXiv:2607.22009)
- **Metadata:** UNVERIFIED; no local file.
- **Decision:** **not cited.** The notebook's "choke points are edges that lie on a large number of attack paths" and "63.8 %" quotes cannot be checked.

### S11 — notebook: Kotlaba et al., "Towards automated attack path generation and verification in Active Directory", ICISSP 2020, pp. 432–439, doi:10.5220/0008955004320439
- **REJECT (misattribution).** The local file `89550.pdf`, which carries exactly that DOI and page range, is **"Active Directory Kerberoasting Attack: Monitoring and Detection Techniques"** by L. Kotlaba, **Simona** Buchovecká and R. Lórencz (the notebook writes "Stanislava"), ICISSP 2020, pp. 432–439. It is not about attack-path verification; the words "BloodHound" and "verification" do not occur.
- **Consequence:** the notebook's S11 claims (12 verified paths, a PowerShell pipeline) have no source and are **not used**.
- **Replacement:** the real paper is cited as new reference **[23]**, for the claim that Kerberos service-ticket requests are audited as Event ID 4769 (VERIFIED, PDF p. 5).

### S12 — notebook: Kotlaba, Buchovecká, Lórencz, "…Kerberoasting attack: Monitoring and detection techniques", ICISSP 2021, pp. 376–383, doi:10.5220/0010202803760383
- **Title CORRECTED.** The local `102028.pdf` with that DOI and pages is **"Active Directory Kerberoasting Attack: Detection using Machine Learning Techniques"** (ICISSP 2021).
- **VERIFIED:**
  - Event ID 4769 is the detection basis (PDF p. 3).
  - The test split is 1 week, 1,489 events, 3 malicious (PDF p. 5).
  - One-Class SVM and LOF are the methods (PDF p. 3).
- **UNVERIFIED:** the notebook's TP/FP counts (2/3 with 31 FP, 3/3 with 34 FP) and the "≥ 15 requests per minute" rule were not located in the extracted text and are not used.
- **Chapters:** 5 (threats to validity: no measured pd), 6. New reference **[24]**.

### S13 — "N. Le et al.", "Automated security hardening of Active Directory using reinforcement learning", AutonomousCyber '24, doi:10.1145/3689933.3690834
- **UNVERIFIED:** incomplete author list ("et al." without names), no local file.
- **Decision:** **not cited.**

### S14 — Terranova, Lahmadi, Chrisment, RAID 2024
- **Metadata:** already **[9]** in Chapter 2. **Discrepancy:** Chapter 2 gives pp. 1–16, the notebook pp. 1–17.
- **Content:** no local file; quotes UNVERIFIED.
- **Use:** general context only (DRL attack-path prediction on CyberBattleSim; action masking is used in prior work).
- **Chapters:** 3, 5.

### S15 — SpecterOps, "About BloodHound Edges" (web)
- **Metadata:** the notebook states "URL NOT AVAILABLE" and gives no access date. The quotes cannot be checked offline.
- **Decision:** cited as **[14]** for the qualitative semantics of GenericAll, WriteDacl, WriteOwner, AddMember, MemberOf, AdminTo and HasSession only. The URL and access date must be completed by the authors before submission (OPEN_ISSUES O-03).

### S16 — SpecterOps, "SharpHound Data Collection and Permissions" (web)
- **Same status as S15.** Cited as **[15]** for "SharpHound collects AD objects, ACLs and sessions and outputs JSON files for BloodHound". This is partly corroborated by ADSynth [11] (PDF p. 5: output "in a JSON format … loaded and processed in BloodHound"). URL and access date missing (O-03).

### S17 — Microsoft, "[MS-DTYP] Access Check Algorithm Pseudocode" (web)
- **UNVERIFIED** (no URL, no access date).
- **Decision:** **not cited.** It is not needed: the project does not model the Windows access-check algorithm.

### S18 — MITRE ATT&CK, T1558.003 Kerberoasting (web)
- **Metadata:** the technique ID is stable. The notebook gives no URL; the canonical form `https://attack.mitre.org/techniques/T1558/003/` is used, with the access date left for the authors (O-03).
- **Valid claim:** Kerberoasting requests service tickets for SPN accounts and cracks them offline (qualitative).
- **Use:** new reference **[16]**.

### S19 — notebook: Zeng, Liu, Liu, Fang, "Survey of attack graph analysis methods from the perspective of data and decision", *Secur. Commun. Netw.*, 2019, art. 2039063
- **CORRECTED METADATA.** The local file states on PDF p. 1:
  - title: "Survey of Attack Graph Analysis Methods from the Perspective of Data **and Knowledge Processing**";
  - authors: **Jianping Zeng, Shuang Wu, Yanyu Chen, Rui Zeng, Chengrong Wu**;
  - *Security and Communication Networks*, vol. 2019, **Article ID 2031063**, 16 pages, doi:10.1155/2019/**2031063**.
- The notebook's title, author list and DOI are all **wrong**.
- **VERIFIED:** the Markov models used in attack-graph analysis are MC, MDP, HMM and POMDP (PDF p. 7).
- **UNVERIFIED:** the quote "state space explosion remains the primary bottleneck" was **not found**. The state-explosion argument is therefore made from project evidence (the resource gate) and not cited to S19.
- **Use:** Chapter 3, new reference **[17]**, with the corrected metadata.

### S20 — Nguyen, Falkner, Nguyen, "ADSynth: Synthesizing realistic Active Directory attack graphs", DSN 2024, pp. 66–74, doi:10.1109/DSN58291.2024.00021
- **Notebook status "MISSING" is wrong:** the full text is local (`Downloads/410500a066.pdf`, 9 pages).
- **VERIFIED:**
  - DSN 2024 header and DOI on printed p. 66.
  - Existing generators (DBCreator, BadBlood, ADSimulator) do not model a tier structure and assign access control at random (PDF p. 1–2).
  - ADSynth builds a tier structure following Microsoft guidance (PDF p. 3).
  - The output is a Neo4j JSON graph that can be loaded in BloodHound (PDF p. 5).
- **Chapters:** 3, 5, 6. New reference **[11]**.

### Statistics references (notebook "MISSING SOURCES TRACKER")
- **Wilcoxon (1945):** *Biometrics Bulletin* 1(6):80–83. Full text MISSING; DOI not verified, so none is printed. Reference **[20]**.
- **Holm (1979):** *Scand. J. Statist.* 6(2):65–70; JSTOR stable 4615733 (from the earlier publisher-index search). Full text MISSING. Reference **[21]**.
- **Efron (1979):** *Ann. Statist.* 7(1):1–26, doi:10.1214/aos/1176344552 (Project Euclid record). Full text MISSING. Reference **[22]**.
- **Use:** cited only as the origin of the methods.

## 2. Summary of audit decisions

| ID | Decision | IEEE no. |
|---|---|---|
| S01 | USE, cite sections only (local copy is the 2015 draft) | [10] (existing) |
| S02 | USE, metadata only, paraphrase | [12] |
| S03 | USE, metadata confirmed; Claim 2 corrected | [19] |
| S04 | USE; page corrected to printed p. 776; "almost perfect" quote rejected | [13] |
| S05 | USE as arXiv v3 (verified); GECCO metadata unverified | [18] |
| S06 | Context only | [6] (existing) |
| S07 | NOT CITED (unverified) | – |
| S08 | Context only; page-range discrepancy flagged | [5] (existing) |
| S09 | USE (verified in arXiv v1) | [3] (existing) |
| S10 | NOT CITED (unverified) | – |
| S11 | REJECT (misattributed); real paper at that DOI cited instead | [23] |
| S12 | USE with corrected title; partial | [24] |
| S13 | NOT CITED (author list incomplete) | – |
| S14 | Context only | [9] (existing) |
| S15 | USE qualitatively; URL/date missing | [14] |
| S16 | USE qualitatively; URL/date missing | [15] |
| S17 | NOT CITED | – |
| S18 | USE qualitatively | [16] |
| S19 | USE with corrected title, authors and DOI; state-explosion quote rejected | [17] |
| S20 | USE (verified; full text exists locally) | [11] |
| Wilcoxon / Holm / Efron | method origin only; full text missing | [20] / [21] / [22] |

## 3. Notebook "NOT SUPPORTED" list — confirmed against the project

| Rule | Confirmed? | Project evidence |
|---|---|---|
| 1. No external source for H = 8, T2 200k, 615 runs | Yes | `env/goal_a_v4/mdp.py:70–86`; `training/q_trainer_staged.py:30–31`; `rl_goal_a_v4_correction_v1/` |
| 2. Occupancy ≠ verified choke ≠ topological choke | Yes | `api/goal_a_v4_verified_choke.py` (`HOTSPOT_WARNING`, `_classify`) |
| 3. Single-edge test ≠ min-cut | Yes | the project reports single-edge chokes and minimal cut sets separately (`verifiedMinimalCutSets`); its exhaustive search covers pairs only |
| 4. Bellman contraction ≠ monotone reachability closure | Yes | the fixed-point proof is `monotone_closure`, a least fixed point over effects; no contraction argument is used |
| 5. Simulation probabilities are not real probabilities | Yes | pf/pd ~ U(0, 0.2) sampled per edge (`grounded_transition_v2.py`), stated as simulation |
| 6. Event IDs are not pd values | Yes | the model has no Event-ID mapping |
| 7. α = c/√n violates Robbins–Monro | Yes | `rl_goal_a_v4_final_technical_closure_v1/ROOT_CAUSE_REPORT.md`; FINAL_HANDOFF Q9 |

## Audit result

`INPUT_ACCEPTED_FOR_CHAPTER_3_6`: all of S01–S20 were read and audited. 13 sources are used; S07, S10, S13 and S17 are not cited (unverified); S11 is rejected and replaced by the real paper at its DOI. No blocking evidence gap remains (see OPEN_ISSUES.md).

## Final IEEE numbering

The IEEE numbers in this file are the final numbers of the Word drafts (update of 2026-11-12: academic references are [1]–[24]; the 14 internal evidence documents of the project are listed separately as Project Evidence Artifacts [A1]–[A14]). New references are numbered in order of first citation in Chapters 3–6; the full list is in `report/output/REFERENCES_USED.md`.

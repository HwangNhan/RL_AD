# CHAPTER_3_6_OUTLINE

**Language and style:** English, matching Chapters 1–2.
- Times New Roman 12 pt, single spacing.
- Chapter headings "CHAPTER n. TITLE"; section headings "n.m. Title".
- IEEE numeric citations, continuing from [10].

**Target length:** 70–90 pages in total (Chapter 3: 17–21, Chapter 4: 22–27, Chapter 5: 25–33, Chapter 6: 6–9).

## CHAPTER 3. METHODOLOGY / PROPOSED APPROACH

| Section | Content | Main evidence | Figures / tables / equations |
|---|---|---|---|
| 3.1 Introduction | research design; what is and is not implemented (relation to the Ch. 1–2 objectives) | CURRENT_SYSTEM_FACTS | Fig 3.1 methodology pipeline |
| 3.2 Objectives and RQs | RQ1–RQ4 and their operational measures | – | Table 3.1 |
| 3.3 AD attack-graph representation | objects, relations, 12 action types, supporting relations, profiles | `model.py` (v3/v4), `task_profiles.py` | Tables 3.2–3.4 |
| 3.4 MDP formulation | state, decision key, Goal A, actions, mask, STOP, transition, H = 8 | `grounded_transition_v2.py`, `mdp.py` | Eqs 3.1–3.6, Fig 3.2 |
| 3.5 Reward formulation | C5 Frozen, nets, return, precedent [13] | `reward_grounded_v2.py` | Eqs 3.7–3.8, Table 3.5 |
| 3.6 Tabular Q-learning | update, count-based exploration, reverse replay, α schedule, Robbins–Monro | `q_trainer_counted.py` | Eqs 3.9–3.11, Alg 3.1, Table 3.6 |
| 3.7 T2 Staged Q-policy | design, phases, no reset, inference rule, contract | `q_trainer_staged.py`, `grounded_v4_q_policy.py` | Eq 3.12, Fig 3.3, Table 3.7 |
| 3.8 Baselines | Dijkstra (unit cost, fixed plan), Myopic, DP (exact), Topology Greedy (historical) | `baselines.py`, `MyopicGreedyV1`, `exact.py` | Eqs 3.13–3.15, Alg 3.2, Table 3.8 |
| 3.9 Survey and automatic selection | statuses, lexicographic key, resource gate | `grounded_v4_selector.py`, `recommender.py`, `resource_gate.py` | Tables 3.9–3.10 |
| 3.10 Verified choke methodology | hotspot / high-impact / choke / cut set; proofs | `goal_a_v4_verified_choke.py` | Eqs 3.16–3.18, Alg 3.3, Fig 3.4, Table 3.11 |
| 3.11 Metrics and statistics | return, P(goal), P(det), E[actions], P(stop); task unit; permutation, Wilcoxon, Holm, bootstrap | correction_v1 METHOD | Table 3.12 |
| 3.12 Reproducibility methodology | locks, pre-registration, SHA, clean-room, layers of evidence | integrity | Table 3.13 |
| 3.13 Summary | – | – | – |

## CHAPTER 4. SYSTEM DESIGN AND IMPLEMENTATION

| Section | Content | Figures / tables |
|---|---|---|
| 4.1 Introduction | – | – |
| 4.2 Overall architecture | layers and modules | Fig 4.1, Table 4.1 |
| 4.3 SharpHound intake | limits, identity, errors | Table 4.2 |
| 4.4 Attack-graph construction | facts, slice, profile, universe, manifest | Alg 4.1, Table 4.3 |
| 4.5 Environment | classes, APIs, guards | Table 4.4 |
| 4.6 Reward implementation | function, guards, integrity | Table 4.5 |
| 4.7 Q-learning/T2 implementation | trainer, staged, policy, diagnostics, checkpoints | Table 4.6, Alg 4.2 |
| 4.8 Baselines | code, invariants | Table 4.7 |
| 4.9 Survey and selection | – | Table 4.8 |
| 4.10 Worker, cache, lifecycle | – | Fig 4.2, Tables 4.9–4.10 |
| 4.11 Verified choke implementation | – | Table 4.11 |
| 4.12 Backend/API | endpoints | Table 4.12 |
| 4.13 Frontend | pages, tabs | Table 4.13 |
| 4.14 Graph visualisation | roles, views | Table 4.14 |
| 4.15 Persistence and historical compatibility | – | Table 4.15 |
| 4.16 Integrity and reproducibility controls | – | Table 4.16 |
| 4.17 Summary | – | – |

## CHAPTER 5. EXPERIMENTAL RESULTS AND EVALUATION

| Section | Main tables / figures |
|---|---|
| 5.1–5.5 Setup | Tables 5.1–5.4 (environment, data, studies, metrics) |
| 5.6 615 C5 study | Tables 5.5–5.6, Figs 5.1–5.2 |
| 5.7 Q-policy development | Tables 5.7–5.9, Fig 5.3 (reuse of the T2 checkpoint figure, with provenance) |
| 5.8 T2 engineering release | Tables 5.10–5.11 |
| 5.9–5.11 Demo1, Demo2, VerifiedChoke v2 | Tables 5.12–5.17, Figs 5.4–5.5 |
| 5.12 Statistical analysis | Tables 5.18–5.19 |
| 5.13 Choke and remediation | Tables 5.20–5.22 |
| 5.14 System validation and clean-room | Table 5.23 |
| 5.15 Discussion | – |
| 5.16 Threats to validity | Table 5.24 |
| 5.17 Summary | – |

## CHAPTER 6. CONCLUSION AND FUTURE WORK
6.1–6.7. Table 6.1 (RQ → answer → evidence), Table 6.2 (limitations), Table 6.3 (future work, with acceptance criteria).

## Status
`INPUT_ACCEPTED_FOR_CHAPTER_3_6` (see the end of SOURCE_AUDIT and OPEN_ISSUES; no blocking evidence gap).

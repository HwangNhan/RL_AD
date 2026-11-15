# Claim–Source Matrix

Claim types:
- A: implemented (current code)
- B: measured (locked evidence)
- C: academic (reference)
- D: design decision
- E: limitation

Order of authority: current code > locked evidence > NotebookLM academic sources > DOCX > sample PDF (format only).

## 1. The 17 claim boundaries (all present in the final text)

| # | Boundary | Type | Where stated | Source |
|---|---|---|---|---|
| 1 | C5 Frozen reward: −1 per action, +100 goal, −50 detection | A | §3.5.1, Table 6 | reward module (digest in App. A) |
| 2 | H = 8 for Demo and research tasks | A/D | §3.4.4, §4.3 | task builder |
| 3 | Demo uses four methods: Q-learning, Dijkstra, Myopic Greedy, exact DP | A | §3.8, Table 8, §4.6 | method-set contract |
| 4 | Topology Greedy is historical (615-run study only) | A/B | Table 8, §3.8.4 | Demo job method list |
| 5 | T2 = 200,000 episodes; phase boundary at 50,000 | A | §3.7.2, Table 12 | T2 contract |
| 6 | DP is the optimum only within the model | D/E | §3.8.5, §5.15 | exact solver |
| 7 | Q never exceeds DP (DP − Q ≥ 0) | A/B | §3.8.5, §5.1, Alg. 4 | evaluator; all results |
| 8 | A verified choke requires the exact single-edge counterfactual | A | §3.10, Alg. 5, §4.9 | verifier |
| 9 | Occupancy gives hotspots only, never proof of a choke | D | §3.10.1, §5.1, Fig. 5 | verifier classes |
| 10 | MemberOf is a supporting relation, never an RL action | A | §3.3.1 (once), Fig. 2 | action model + provenance module |
| 11 | Task selection reads no Q or DP result | A | §3.9.2, Fig. 6 | selector v2 |
| 12 | C5 (615 study) and T2 (Demo) results are kept distinct | D | §5.4.2 (Table 17), §5.8.3 | evidence records |
| 13 | Same-graph OOS is not an external holdout | E | §5.4.2, §5.8.1, §6.5 | OOS plan |
| 14 | No fresh holdout exists | E | §5.8.3, §6.5 | release decision record |
| 15 | The 10.7% fallback rate is a limitation | E | §5.8.3, Table 38, Table 40 | T2 release record |
| 16 | Simulated detection is not a real SOC rate | E | §3.4.5 ("simulation assumptions … not measured … rates") | — |
| 17 | Demo success is not universal | E | §5.4.3 ("do not indicate performance on arbitrary AD environments"), §6.5 | — |

## 2. Other key claims

| Claim | Type | Source |
|---|---|---|
| 615 runs: mean expected return per profile for Q, Dijkstra, Topology Greedy and DP (Table 18) | B | locked 615 evidence |
| ADSynth V2: 387 nodes, 1,702 edges, 80 augmentation edges, seed 20261107 | B | dataset record; digest in App. A |
| ADSynth follows the tiered model and writes BloodHound JSON | C | [11] |
| Demo1/Demo2 collected with SharpHound 2.17.1.0, Default + LoggedOn | B | ZIP metadata |
| Demo2: C5 13.8781, K1 24.3299, T2 27.2155 | B | Demo exports |
| Verified chokes Demo1/Demo2/VC v2: 2/2/1 | B | Demo exports |
| Kerberoasting abstraction | C | [16], [23], [24] |
| Q-learning convergence conditions | C | [10], [12] |
| Holm, Wilcoxon and bootstrap methods | C | [20]–[22] |

## 3. Revision 2: Chapter 2 claims

All Chapter 2 claims about other works are type C (academic). Their sources are listed per reference in CITATION_AUDIT.md §4. The following Chapter 2 statements are about RL-ADPath itself:

| Claim | Type | Where else stated |
|---|---|---|
| RL-ADPath belongs to the Markov-model family of attack-graph analysis | D | §3.4 |
| Detection probabilities are simulation assumptions | E | §3.4.5, §5.16 |
| The action mask is exact because the action set is known before training | A | §3.4.3 |
| The reward weights are adopted from NetSecGame and tested with other weights | D/B | §3.5, §5.12.3 |
| A policy conditions on outcomes; a weighted path does not; the −ln p_s planner was not evaluated | D/E | §3.8, §5.15 |
| RL-ADPath does not optimize a blocking budget | D/E | §5.15 |
| The research gaps (§2.6) are what RL-ADPath measures; they are not claims that other works lack something | D | — |

## 4. Revision 4: supplementary W-Dijkstra claims

| Claim | Type | Source |
|---|---|---|
| W-Dijkstra reproduces the locked DP and fixed-Dijkstra values in 123/123 pairs | B | `outputs/review3/v4_weighted_dijkstra_v1/SUMMARY.json` |
| Q − W-Dijkstra: ACL +4.341, MIXED +5.244, FULL +3.532, GPO +0.695, KERBEROS −1.076; Q wins every ACL, MIXED and FULL task | B (supplementary, descriptive) | W_DIJKSTRA_TASKS.csv / SUMMARY.json |
| W-Dijkstra − Dijkstra: ACL +6.284, MIXED +8.488, FULL +11.883; identical on GPO and KERBEROS | B | SUMMARY.json |
| The remaining gap reflects re-planning and stopping, which a static path cannot do | D (interpretation; both planners share the probabilities and static-abort semantics) | §5.6.6 |

## 5. Revision 5: proposal-alignment claims

| Claim | Type | Source |
|---|---|---|
| MITRE technique per action type (only where the ATT&CK page explicitly covers it) | C | attack.mitre.org pages T1098, T1098.007, T1003.001, T1021.002, T1484.001, T1558.003 [16] |
| Audit events per BloodHound edge | C | BloodHound edge pages, Opsec Considerations [14]; 4769 [23] |
| Top-occupancy edge is a verified choke in 10 of 27 choke tasks; 14 no-choke tasks → high-impact edge | B | POLICY_HOTSPOTS.csv (locked) via RECURRENCE_VS_VERIFIED.json |
| 47 verified node chokes of 129 tested; same 27 tasks | B (supplementary) | NODE_CHOKES.csv, SUMMARY.json |
| Technique risk matrix values | B (supplementary) | TECHNIQUE_TABLE.csv |

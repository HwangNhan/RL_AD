# Unsupported Claims — Removed, Narrowed or Disclosed

| # | Claim (input) | Action |
|---|---|---|
| 1 | AD environments "inevitably undergo insecure drift" [3] | Narrowed; re-cited [7] |
| 2 | 2-hop EDR/SIEM-loud path vs 4-hop silent path [6, 9] | Kept as an uncited illustration ("For example, …") |
| 3 | "hundreds of thousands of edges … thousands of redundant shortest paths" | Replaced by the measured figures reported in [3] and [7] |
| 4 | GoodHound / PlumHound prioritize by shortest-path counts [3, 7] | Removed (no source in the reference list) |
| 5 | Goel et al. used DQN | Corrected to PPO (+ GNNDP in [8]); also corrected in §3.1 and the Ch6 limitations table |
| 6 | F-ACT model in [7] | Removed |
| 7 | [9] supports action masking | Corrected: [9] reports masking problems; the reason the mask is exact here is stated |
| 8 | "[6] trains defenders with deep RL" | Corrected to the co-training setup of [6] |
| 9 | Demo datasets described as "synthetic labs" | Corrected: Demo1/2 are SharpHound collections from the team's controlled lab; the provenance of VerifiedChoke v2 is not documented and is stated as such |
| 10 | Real SOC detection | Disclosed: p_f, p_d are simulation assumptions, not measured rates (§3.4.5) |
| 11 | Cross-platform reproduction | Disclosed as not measured |
| 12 | Frequency of STOP selected by the smallest-identifier fallback | Disclosed as not measured (Tables 38, 40) |

No claim in the final text relies on a source that was not checked. The residual metadata uncertainties are listed in CITATION_AUDIT.md §3.

## Revision 2 (Chapter 2 rewrite)

| # | Claim (previous Chapter 2) | Action |
|---|---|---|
| 13 | "proving that exact interdiction is NP-hard and W[1]-hard with respect to defender budget [3], [5]" | NP-hardness kept for [3]; W[1]-hardness cited to [5] only |
| 14 | "Robbins et al. (2016) commercialized AD attack graph analysis" | Replaced: "published by SpecterOps [2]" |
| 15 | "[9] demonstrated that PPO achieves high generalization when exposed to randomized topology snapshots" | Removed; not verifiable from an accessible source |
| 16 | "[9] utilized ... CyberBattleSim" | Removed; not verifiable |
| 17 | Summary: EDO + RL "produces near-optimal, robust security configurations that scale to large enterprise networks" | Removed (overstatement); replaced by the reported results of the cited works |
| 18 | Chapter 1: tier model cited to [2, 3] | Re-cited to [11], which describes the tiers |
| 19 | §5.15: "the corrected task-level tests do not establish the advantage [over the fixed plan]" | Corrected: the registered test is Q − best baseline; the wins against Dijkstra are descriptive |
| 20 | "A probability-aware static planner was not evaluated" (§3.8, §5.15, §5.16, Ch6) | Now evaluated as a supplementary, non-registered analysis (§5.6.6); the statements were updated. A re-planning variant is still not evaluated |

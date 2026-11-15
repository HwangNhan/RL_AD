# Citation Audit

Method:
- Each in-text citation was checked against the cited source.
- Academic sources were checked through NotebookLM (source-scoped `chat_ask` / `source_read`) where the paper is in the notebook. Metadata was checked through Crossref (single-DOI lookups), OpenAlex, publisher landing pages and PDF title pages. DBLP and Semantic Scholar were unavailable (HTTP 429 or blocked).
- No citation, DOI or metadata was invented. Where something could not be verified, this is stated.

## 1. Chapter 1–2 citation corrections

| Original statement → citation | Problem | Correction |
|---|---|---|
| "over 90% of Fortune 1000 enterprises [1, 2]" | Neither [1] nor [2] states this figure | "approximately 90% of Fortune 1000 companies [4]" (stated in the introduction of [4]) |
| "fewest hop counts [2, 5]" | [5] is FPT edge blocking, not hop-count tools | [4, 18] |
| "'insecure drift' [3]" | The term does not occur in [3] | Rewritten: accumulation of security exceptions and cross-tier misconfigurations [7] |
| "cross-tier misconfiguration edges [2, 4]" | Cross-tier misconfiguration is the topic of [7]; [6] covers dynamic AD | [6, 7] |
| "identity snowball attacks [1, 5]" | The term comes from [1] only | [1] |
| "SOC alerts [8]" | [8] (GNNDP) does not discuss SOC | [4] (detection probabilities in the attacker model) |
| 2-hop vs 4-hop EDR/SIEM example [6, 9] | No cited source makes this specific claim | Rephrased as a generic, uncited illustration |
| "obsolete as session states fluctuate [5, 8]" | [6] is the dynamic-AD source | [6] |
| "tens of thousands of nodes … hundreds of thousands of edges … thousands of redundant shortest paths [2, 4]" | Not supported as stated | "tens of thousands of nodes [3]" and the real-organization graph of 125,444 nodes / 1,195,432 edges [7] |
| GoodHound / PlumHound sentence [3, 7] | Neither source covers these tools | Sentence removed |
| "Goel et al. … GNNDP and DQN [4, 6]" | DQN is not used in [4] or [6]; GNNDP is in [8] | PPO attackers [4, 6]; GNNDP [8] |
| "during training [9, 10]" | [10] is a textbook | [9] |
| "APR and F-ACT … [7, 8]" | F-ACT is not in [7]; [8] is unrelated | APR only [7] |
| "#P-hard [4, 6]" | Stated in [4] and [18] | [4, 18] |
| "session dynamics [2, 5, 9]" | — | [4, 6, 18] |

## 2. Chapter 3–6 citation corrections

- §3.3.1 cites BloodHound [2], [14] for the graph model and SharpHound [15] for collection (spec text).
- Action mask: the earlier claim implied that [9] endorses masking. [9] discusses masking critically: it can hinder learning when validity depends on discovery order. The sentence now reports this and explains why the mask is exact in RL-ADPath.
- U(0, 0.2) "independent" setting: [18] → [4].
- Dijkstra description: reworded to match [19] ("minimum total length between two given nodes … branch lengths are given").
- §2 / §5.15: "trains defenders with deep RL [6]" → "co-trains an RL attacker and an RL-assisted evolutionary defender [6]".
- Kerberoasting [16], [23], [24]; Watkins & Dayan [12]; Sutton & Barto [10]; statistics [20]–[22]: claims match the sources.

## 3. Residual uncertainties

| Ref | Status |
|---|---|
| [2] BloodHound | The repository URL was verified. The author string "A. Robbins, R. Vazarkar, R. W. Schroeder" (DEF CON 24, 2016 talk) was not verified against a primary page. |
| [8] GNNDP | Cited as arXiv:2505.11710v2. A peer-reviewed venue could not be confirmed, so no venue is claimed. |
| [14], [15], [16] | Web documentation. Access date Nov. 13, 2026. Content may change. |

Placeholders remaining ("to be confirmed", "to be recorded", "URL", "TBD"): **0**.

## 4. Revision 2: Chapter 2 rewrite — source verification

Every statement about another work in the new Chapter 2 was checked against one of three kinds of source:
- **(P)** the full text, from a local PDF;
- **(A)** the official abstract (arXiv abstract page, Crossref metadata, the Microsoft Research publication page);
- **(E)** a statement already verified in the earlier audit.

| Ref | Source used | Statements supported |
|---|---|---|
| [1] | (A) Microsoft Research page; Crossref | Heat-ray combines ML, combinatorial optimization and attack graphs; 96% reduction of machines usable for a large-scale identity snowball attack, in an organization with several hundred thousand users and machines |
| [3] | (P) arXiv:2212.04326v1 | AD attack-graph definition; snowball attack; BloodHound path length in hops; failure rates; max-success-rate attacker; NP-hardness (also for constant path length); tree-decomposition DP; DP → RL environment (anytime, no optimality guarantee); non-splitting paths + MIP; tens of thousands of nodes; DBCreator and ADSimulator; −ln(1 − f(e)) edge distance |
| [4] | (A) Crossref abstract | Stackelberg game; #P-hard; NN-approximated DP as EDO fitness; second approach with an RL policy whose critic assists the EDO defender; U(0, 0.2) independent setting (E) |
| [5] | (A) arXiv:2112.13175 abstract | Shortest-path attacker with random entry; defender lengthens shortest paths; W[1]-hard in the budget even with constant path length; FPT algorithms (entry nodes, tree decomposition, splitting nodes); GCN heuristic |
| [6] | (A) arXiv:2406.19596 abstract and HTML full text | Dynamic AD; HasSession edges active with 50% probability (§1, §3); attacker trained with PPO (§4.2); RL-assisted EDO defender using the attacker’s critic (§4.4) |
| [7] | (A) IJCAI proceedings page | APR problem: wizard proposes paths, administrator removes one edge, minimize expected interactions; #P-hard; exact, approximation and heuristic algorithms; synthetic graphs and the graph of a real organization |
| [8] | (A) arXiv:2505.11710 abstract | Co-evolution; GNN-approximated DP; EDO; FPT graph reduction; within 0.1% of optimal on r500 |
| [9] | title (Crossref) + (E) | Deep RL for attack-path prediction (formulation, generalization, evaluation); the action-masking remark |
| [11] | (P) DSN 2024 paper | Real data confidential; existing generators assign access control randomly and lack the tier model; metagraphs; JSON loadable in BloodHound; Tier 0/1/2 description and cross-tier credential rule |
| [13] | (P) arXiv:2308.12086v2 | NetSecGame; LLM agents in NetSecGame and CyberBattleSim; tabular Q-learning baseline in NetSecGame; reward −1 / +100 / −50 |
| [16] | (E) | Kerberoasting T1558.003 |
| [17] | (A) Crossref abstract | Five categories of attack-graph analysis methods |
| [18] | (P) arXiv:2204.03397v3 | Detection and failure probabilities; retry after failure; #P-hard attacker and defender (budget one); MDP with 3^|E| states; NSP kernelization; NN + EDO; R500 within 1% of the optimal defence; BloodHound uses Dijkstra in hops; "most popular tool" |
| [23] | (P) ICISSP 2020 paper | Monitoring through event 4769 |
| [24] | (P) ICISSP 2021 paper | Signature-based detection gives many false alerts; One-Class SVM and LOF on data from a real AD environment |
| [10], [12], [19] | (E) | MDP and DP; Q-learning convergence conditions; Dijkstra |

Removed or corrected during the rewrite:
- "W[1]-hard" had been attributed to [3] together with [5]. It is stated only in [5], and is now cited to [5] alone.
- Two claims about [9] could not be verified, because the ACM page returned 403, HAL blocked access and there is no arXiv version. Both were removed: that the work used CyberBattleSim, and that "PPO achieves high generalization with randomized topology snapshots".
- "Robbins et al. commercialized" (the authors of [2] are unverified, and BloodHound is open source) became "published by SpecterOps".
- "Goel et al. (2023, 2024, 2025)": the years were replaced by the cited works.
- The old summary claim "produces near-optimal, robust configurations that scale to large enterprise networks" was removed as an overstatement.
- Chapter 1: the tier-model sentence was cited to [2, 3], which do not describe tiers. It is now cited to [11].

The NotebookLM evidence packet in the session notes was **not** used as a source. It contains metadata that contradicts Crossref: the authors, title and DOI of [17], and the years of the two Kotlaba papers.

## 5. Revision 5

- Reference [16] was widened from the single Kerberoasting page to the MITRE ATT&CK techniques used in Table 4. Each technique was checked on its ATT&CK page on 2026-11-13: T1484.001 GPO modification; T1098.007 adding accounts to domain groups; T1098 modifying credentials (its page does not mention ACLs, DACLs or ownership); T1003.001 LSASS; T1021.002 admin shares. T1556 does not mention msDS-KeyCredentialLink, so no mapping is given for that action.
- The audit events in Table 4 come from the Opsec Considerations of the BloodHound edge pages under [14]: AddMember, ForceChangePassword, GenericAll, WriteDacl, WriteOwner, AdminTo, HasSession, AddKeyCredentialLink, ReadLAPSPassword and GenericWrite.
- Numbering is unchanged; the reference remap is the identity.

"""v3 final-review patch: exact, single-match replacements on the v2 chapter Markdown (output_v3).
Every replacement must match exactly once; the script aborts otherwise. Run once on a fresh copy of output_v2."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MD = os.path.dirname(HERE)

EDITS = {
'CHAPTER_2_DRAFT.md': [
    ('Table 2.1 compares the reviewed AD studies with RL-ADPath. "Not verified here" means that the data of the study could not be confirmed from the sources available for this review (the citation audit used the abstract only).',
     'Table 2.1 compares the reviewed AD studies with RL-ADPath. The data and attacker-model columns of [4], [5], [6] and [18] were checked against the model and experiment sections of their full texts.'),
    ('| Guo et al. [5] | Not verified here | Shortest unblocked path (hops), random entry node |',
     '| Guo et al. [5] | One synthetic DBCreator graph, R2000 (5,997 nodes, 18,795 edges; AdminTo, MemberOf, HasSession), and its acyclic variant | Shortest attack path (hops) from an entry node drawn at random |'),
    ('| Goel et al. [18] | Synthetic graphs (R500) | Adaptive policy with failure and detection; retries after a failure |',
     '| Goel et al. [18] | Synthetic DBCreator graphs (R500, R1000, R2000) | Adaptive policy with failure and detection; after an undetected failure it continues with other unattempted edges (the failed edge is not retried) |'),
    ('| Goel et al. [4] | Not verified here | As in [18] | NN-approximated DP; RL policy with critic; EDO | Diverse blocking plans | Simulated probabilities, U(0, 0.2) |',
     '| Goel et al. [4] | Synthetic DBCreator graphs R500 to R4000 (up to 12,001 nodes and 45,780 edges; HasSession, MemberOf, AdminTo) | As in [18] | NN-approximated DP; RL policy with critic; EDO | Diverse blocking plans | Simulated probabilities: independent U(0, 0.2) and correlated variants |'),
    ('| Goel et al. [6] | Not verified here | PPO attacker on dynamic graphs (HasSession active with 50%) |',
     '| Goel et al. [6] | Synthetic DBCreator graphs r1000, r2000, r4000 (AdminTo, HasSession, MemberOf) | PPO attacker on dynamic graphs (each HasSession edge active with probability 0.5); explores unattempted edges until detection or exhaustion |'),
    ('4. **Verified remediation.** Every candidate edge is classified by exact single-edge counterfactual analysis into policy hotspots, high-impact edges and verified chokes,',
     '4. **Verified remediation.** Every candidate edge is classified by exact single-edge counterfactual analysis into policy hotspots, high-impact edges and verified chokes (incomplete checks are reported as inconclusive),'),
],
'CHAPTER_3_DRAFT.md': [
    ('Figure 3.?p shows the deployment. Data are collected in the team’s controlled AD lab by SharpHound and transferred as a ZIP archive to an analysis workstation, where all modeling, training, evaluation and verification run offline. Nothing is executed against the lab or any production system. The figure shows roles only. The project records do not identify the host names of the domain controller and of the collection host, the network addresses or the number of machines, so these details are omitted rather than assumed.',
     'Figure 3.?p shows a generalized deployment with the known roles. The only interaction with the lab is data collection: SharpHound, run with a domain account on a collection host, queries the directory and the sessions of the domain-joined machines, and its output is transferred as a ZIP archive to an analysis workstation. After collection, RL training, policy evaluation and choke verification run offline and do not execute attack techniques against the live lab or any production system.'),
],
'CHAPTER_4_DRAFT.md': [
    ('- **Fallback.** The unseen-state fallback stays low on the single-chain profiles but reaches 0.381 (MIXED) and 0.433 (FULL) in single runs of the largest tasks.',
     '- **Fallback.** The unseen-state fallback rate of T2 stays low on the single-chain profiles but reaches 0.381 (MIXED) and 0.433 (FULL) in single runs of the largest tasks.'),
    ('- **Paired T2 evaluation on the same identities.** T2 was at least as good as C5 on all 41 tasks and was 0.189 below the optimum on average.',
     '- **Paired T2 evaluation on the same identities.** At the task level, T2 was at least as good as C5 on all 41 tasks (30 wins, 11 draws) and was 0.189 below the optimum on average.'),
    ('Policy hotspots and policy-based remediation sets are not a substitute for this verification: remediation sets were effective only on the 27 tasks that have a single-edge choke.',
     'Policy hotspots and policy-based remediation sets are not a substitute for this verification: in the original C5 study, remediation sets were effective only on the 27 tasks that have a single-edge choke.'),
],
'CHAPTER_5_DRAFT.md': [
    ('RL would be needed where the model is too large for DP or is unknown. That regime was not tested; it is future work (F7).',
     'RL may be useful when exact planning is intractable or the transition model is unavailable; this regime was not evaluated in this project (future work F7). What this study measures is whether a policy can be learned and how far it stays from the optimum; the verifier works independently of RL.'),
    ('- **Remediation edges are verified rather than optimized.** Each candidate edge receives a proof of necessity, instead of being chosen by a blocking budget [3], [5].',
     '- **Remediation edges are verified rather than optimized.** Each candidate is checked by counterfactual analysis instead of being chosen by a blocking budget [3], [5]. Verified chokes receive unreachability proofs, while reachable cases receive bypass witnesses where available. Incomplete checks remain inconclusive.'),
    ('In the multi-route profiles, the learned attacker reached the goal noticeably more often than the fixed plan (for example P(goal) 0.829 vs 0.686 in MIXED).',
     'In the multi-route profiles, the learned C5 attacker reached the goal noticeably more often than the fixed plan (for example P(goal) 0.829 vs 0.686 in MIXED, Table 38).'),
],
'CHAPTER_6_DRAFT.md': [
    ('1. **Formulation.** AD privilege escalation towards Domain Admins was formulated as a finite-horizon MDP with H = 8 over SharpHound-style facts. It has 12 action types in three technique families (ACL abuse, Kerberos and host credential access, GPO abuse). MemberOf is treated as a supporting relation, not as an action. Each action has three stochastic outcomes, success, non-terminal failure and terminal detection, following the attacker model of [18], and the episode is scored with the three-part reward of [13].',
     '1. **Formulation.** AD privilege escalation towards Domain Admins was formulated as a finite-horizon MDP (H = 8, 12 action types, three exclusive outcomes per attempt, STOP) over SharpHound-style facts, following the attacker model of [18] and the reward of [13] (Sections 3.4–3.6).'),
    ('''2. **Learning and references.** Tabular Q-learning attackers [10], [12] were trained with count-based exploration, reverse replay and a goal-aware candidate filter. They were compared, under exact evaluation in the same environment, with:
   - the fixed unit-cost shortest-path baseline (Dijkstra [19], execution stopping after the first failure);
   - a re-planning fewest-hop planner (Topology Greedy);
   - a one-step Myopic Greedy policy;
   - the exact DP optimum.''',
     '2. **Learning and references.** Tabular Q-learning attackers [10], [12] were compared under exact evaluation with the fixed unit-cost shortest-path baseline (Dijkstra [19]), Topology Greedy, Myopic Greedy and the exact DP optimum (Sections 3.7–3.8).'),
    ('5. **Verification.** An exact counterfactual verification separated policy hotspots, high-impact edges, verified single-edge chokes and minimal cut sets. Every verdict was proven on the full model.',
     '5. **Verification.** An exact counterfactual verification separated policy hotspots, high-impact edges, verified single-edge chokes and minimal cut sets. Every reported choke and cut set was proven on the full model; incomplete checks are reported as inconclusive.'),
    ('6. **System.** An application was built around these components: intake of SharpHound ZIPs, a pair survey, automatic task selection, a resource gate, an isolated worker, fail-closed caching, a task graph, result tabs and exports.',
     '6. **System.** An analysis application wraps these components (Section 3.2).'),
    ('7. **Reproducibility.** Integrity locks, pre-registered plans, a clean-room replication of the release commit and a full re-run on 2026-11-14 make the results reproducible.',
     '7. **Reproducibility.** Integrity locks, pre-registered plans, a clean-room replication of the release commit and a full re-run on 2026-11-14 support reproduction; the evidence outside the release commit is listed in Appendix A.2.'),
    ('4. **Choke points are verified, not inferred.** They are found by proof, not by frequency. Policy-based remediation fails where no single-edge choke exists.',
     '4. **Choke points are verified, not inferred.** They are found by proof, not by frequency. Remediation by the top-3 edges of a policy (measured for C5) fails where no single-edge choke exists.'),
],
}


def main():
    for name, pairs in EDITS.items():
        p = os.path.join(MD, name)
        s = open(p, encoding='utf-8').read()
        for old, new in pairs:
            n = s.count(old)
            if n != 1:
                sys.exit(f'{name}: expected 1 match, found {n}: {old[:90]}')
            s = s.replace(old, new)
        open(p, 'w', encoding='utf-8', newline='\n').write(s)
        print(name, len(pairs), 'edits')


if __name__ == '__main__':
    main()

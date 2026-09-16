# Capstone compliance audit — 2026-09-16

## Scope and conclusion

NOT 100% compliant. Audited the four Python modules, datasets, existing result
artifacts, and 22 passing tests. CAPSTONE_PROJECT_REGISTER.docx is not present
in this workspace; comparison uses the registration text previously supplied
in the conversation. This is not certification against an unseen revised DOCX.
No implementation or datasets were modified during this audit.

The registration calls for real lab extraction, stealth-aware RL, Dijkstra
comparison, choke points and quantified security improvement. The explicit
90% threshold and exact reward coefficients come from later user requirements,
not the supplied registration. Q-learning/DQN are examples there, so selecting
MaskablePPO does not itself violate the registration.

## Checklist

| Requirement | Status | Evidence / required correction |
|---|---|---|
| Numeric Dict observations | PASSED | ad_attack_env.py:241,253: all fields numeric, fresh arrays. |
| Progress masking | PASSED | ad_attack_env.py:112: requires prerequisites and at least one new effect. |
| Independent observations/masks | PASSED | ad_attack_env.py:253,264,277; mutation tests pass. |
| Gymnasium reset/step contract | PASSED | ad_attack_env.py:286,300; checker passes. |
| Complete Markov observation with timeout reward | FAILED | ad_attack_env.py:241,307,340: remaining time omitted despite time-dependent -200. Add time to state/observation and align horizon semantics with training. |
| Detection sampling and -100 | PASSED | ad_attack_env.py:318: seeded RNG, effects withheld on detection; timeout may add another -200. |
| Requested stealth reward | PASSED | ad_attack_env.py:331: exact formula; exploitability is shaping only. |
| Requested timeout penalty | PASSED | ad_attack_env.py:342: applied in all return paths when target uncontrolled. |
| Goal/timeout semantic consistency | WARNING | ad_attack_env.py:328,342: DOMAIN_ADMIN without target capture may count as success yet receive -100 at horizon; explicitly choose/document a single objective. |
| ATT&CK scoring provenance and risk matrix | WARNING | datasets/technique_scoring_reference_large.csv:1: all 22 rows match 550 log records, but empirical origin not established; publish lab provenance, uncertainty, impact and misconfiguration mapping. |
| ATT&CK ID validation | FAILED | datasets/technique_scoring_reference_large.csv:6: T1558.003b is a local variant, not official Kerberoasting ID; use separate variant_id with canonical T1558.003. Update matching log records consistently. |
| Scalable identity/privilege semantics | WARNING | ad_attack_env.py:32; datasets/ad_graph_scored.json:50: global credential types and scenario-granted replication rights need account/target scope and evidence before large-graph use. |
| MaskablePPO/MultiInputPolicy/ActionMasker | PASSED | train_maskable_ppo.py:109,113; masked prediction at line 70. |
| Synthetic success >90% | WARNING | reports/synthetic_benchmark.json: observed 90.2%, CI 88.20–91.89%; population rate is capped at 90% by unavoidable 0.10 first-step detection. No repeated Phishing/timeouts. |
| Model and convergence artifacts | PASSED | train_maskable_ppo.py:118,139; both progress runs have ZIP and PNG. A plotted curve is not proof of convergence. |
| Three-policy evaluation | PASSED | research_benchmark.py:187; all three tested for 1000 episodes using same seed range. |
| Baseline and path-risk coverage | WARNING | research_benchmark.py:76,176,191: executable baseline is state-expanded Dijkstra, static node path only diagnostic; route survival exported only for Dijkstra. Add explicit feasible static baseline and comparable PPO/random stealth/path-value outputs. |
| Single-edge/node cut verification | PASSED | research_benchmark.py:135: removes candidates, re-searches paths allowing rerouting. Edge cuts operate on source-target pairs, not individual techniques. |
| Capstone security posture improvement | FAILED | research_benchmark.py:149: only 0/100 reachability for one entry/goal, not risk reduction across scenarios; add before/after risk and success evaluation, multi-entry/goal aggregation and uncertainty. |
| Confidence intervals/multiple seeds | WARNING | research_benchmark.py:86,125: Wilson CI for success only; one training seed. Add reward/length SD or CI, independent training seeds and held-out scenarios. |
| Consistent horizon in planner | WARNING | research_benchmark.py:35: ignores 50-step bound, env evaluation enforces it; align depth/horizon for larger graphs. Current 5-step results unaffected. |
| Reproducibility | WARNING | train_maskable_ppo.py:144; research_benchmark.py:166: dataset hash checked, but code version/environment rules, model hash and dependency versions not recorded. |
| Large-graph connectivity | FAILED | prepare_ad_graph.py:57: diagnostic entry hardcoded; no path to either DC. Select actual entry/initial access and fix evidenced relationships. |
| Executable expanded RL dataset | FAILED | prepare_ad_graph.py:67,85: exports node-link JSON only, rl_export_ready=False; datasets/ad_graph_expanded.json absent. Implement reviewed relation-to-action conversion. |
| Multipath and RL advantage | FAILED | both benchmarks identical across policies; small graph has one feasible action per step. Need validated short/noisy and long/stealthy routes; report superiority only if measured. |
| ADDS/SharpHound/Neo4j evidence | FAILED | datasets/sharphound_sample_large.json:2 identifies synthetic sample. No evidence of complete lab extraction/Neo4j pipeline in this workspace; coordinate Member 1/2 deliverables. |
| Training only on graph, no live attacks | PASSED | environment and training perform symbolic transitions. |

FAILED means the criterion is unmet or not evidenced in this repository; it
does not claim that other team members have not completed separate work.

## Critical reproducer: hidden time

Two environments use max_steps=2 and seed=42. In B, execute masked action 5
once; AD state stays identical to fresh environment A. Observations compare
equal. Execute action 0 in both: A returns reward -2, nonterminal; B returns
-202 and truncated=True. Thus the observation omits a reward-relevant variable.

The deadline penalty also makes the claimed external time limit part of the
task objective. SB3-contrib's installed ppo_mask.py:254–260 bootstraps truncated
episodes. Decide between a true finite-horizon failure (remaining time visible,
terminal task deadline) and an external rollout cutoff (truncation and coherent
continuation value). Do not silently change the explicitly requested flags;
document the revised research contract first, then update code/tests/models.

Gymnasium guidance: https://gymnasium.farama.org/main/tutorials/handling_time_limits/
MaskablePPO: https://sb3-contrib.readthedocs.io/en/master/modules/ppo_mask.html
Canonical Kerberoasting: https://attack.mitre.org/techniques/T1558/003/
DCSync permissions context: https://attack.mitre.org/techniques/T1003/006/

## Measurement and methodological limitations

- Synthetic PPO: 902/1000 wins, mean return 75.89. Scored PPO: 5/1000,
  mean return -103.11012. Dataset hashes match the saved reports.
- Both use one mandatory five-action progression. The mask, not learned
  preference, determines the action sequence. Training longer cannot create
  an alternative route or increase survival beyond the configured chain.
- Scored chain survival is 0.3483648%; 0.5% observed is consistent with the CI.
- Fixed independent detection risks compound as 1-product(1-p). On a static
  graph, maximizing survival can be rewritten using additive -log(1-p) costs.
  Therefore nonlinearity of cumulative detection alone does not establish an
  advantage over weighted Dijkstra. The state-dependent prerequisite problem
  is the meaningful distinction; state-expanded Dijkstra already models it.
- State-graph enumeration caps at 50000 states; this is not a scalability
  demonstration for 241 AD objects. 188 normalized relations include wildcard
  expansion, not 188 independently observed attack opportunities.
- Source metadata, logs and score table must distinguish synthetic trials,
  assumed probabilities and measured lab observations. ATT&CK IDs alone do not
  establish technique effect correctness or validate numerical probabilities.

## Remediation order

1. Resolve hidden-time/timeout semantics and goal consistency; add regression
   tests for observation sufficiency and timeout bootstrapping.
2. Correct technique IDs and document risk-score provenance/uncertainty.
3. Agree entry/goal, identity-scoped credentials and relation effects with
   Member 2; integrate validated data from Member 1, then export expanded RL JSON.
4. Build validated alternative routes; train multiple independent seeds and
   evaluate held-out scenarios, preserving all failed runs.
5. Extend metrics to path risk/value and before/after remediation; label local
   reachability percentages narrowly. Capture code/model/dependency provenance.

# Dataset roles

- `ad_graph_synthetic.json`: restored four-node/six-action regression fixture.
  Phishing detection is 0.10; other detection values and all exploitability
  scores remain zero in this regression fixture. Zero exploitability here is a neutral reward fixture value,
  not a measured probability of failure.
- `test_deadlock.json`: same fixture with all edges disabled.
- `ad_graph_scored.json`: same abstract topology, with detection/exploitability
  copied by MITRE ID from `technique_scoring_reference_large.csv`. Phishing has
  no matching CSV row and uses an assumed detection probability of 0.10 and exploitability of 0. Do not interpret
  these placeholders as empirical estimates.
- The existing large JSON and CSV input files are preserved. The large JSON is
  not directly loadable by the environment; scored topology is NOT an automatic
  conversion of the SharpHound-style data.

The synthetic transitions simplify AD behavior. In particular, Credential
Access grants replication rights as a scenario assumption; memory dumping alone
does not establish those permissions. Technique IDs annotate the scenario;
MITRE ATT&CK does not supply these numerical probabilities.

Required graph fields: entry_node, target_node, actions. Optional active_edges
contains [source, target] pairs. Each action has source_node, target_node,
technique_name, req_privilege, req_credentials, granted_privilege,
granted_credentials, detection_prob. Optional exploitability_score defaults to
0 for backward compatibility; mitre_id defaults to UNMAPPED. Privileges use enum
names; credentials use enum values. Action order defines policy action IDs.

Reward on a surviving nonterminal action is exactly
`-1 - 10*detection_prob + 2*exploitability_score`. The score is reward shaping,
not an additional stochastic exploit-success mechanism. Detection ends before
state effects for -100; success overrides step reward with +100. Deadlock keeps
the existing -100 rule. A positive step reward may incentivize repeated actions.

Run `python train_maskable_ppo.py` for the regression fixture, or:

```
python train_maskable_ppo.py --dataset datasets/ad_graph_scored.json --output-dir runs/scored
```

Default PPO settings: 30000 requested steps, rollout size 2048, batch size 64,
learning rate 0.0003, gamma 0.99, entropy coefficient 0.01, seed 42. Complete
rollouts may yield 30720 actual steps. Outputs include model ZIP, episode CSV,
return plot, and JSON evaluation with dataset hash. Keep the exact dataset and
action ordering with each model. The historical 20-step random demo is labeled
separately from the freshly evaluated random policy on the selected dataset.
One deterministic-policy rollout with stochastic SOC detection is not proof of
optimality or a statistically meaningful benchmark.

## Progress and timeout update

Actions that add no controlled node, higher target privilege, or new credential
are masked out, including movement-only repeats. Every timeout without control
of the configured target adds -200 to the base reward, including invalid actions,
detection and deadlock. Capturing the target on the last step avoids this penalty;
Domain Admin without target capture does not. Phishing detection 0.10 is a scenario
assumption, not a measured CSV value. Previously saved models and evaluation
artifacts describe older rules and must be retrained/re-evaluated.

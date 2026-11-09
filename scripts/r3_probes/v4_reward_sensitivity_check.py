"""Post-run checks for the reward-sensitivity runs (read-only).

1. Weight identity: for every run and method, return == goal*P(goal) + detection*P(detected) + step*E[actions] under that
   run's own regime weights. This shows the evaluator really used the patched weights (not just a patched variable).
2. No Q run above exact DP (Q <= DP + 1e-9) in any regime.
3. Policy change: how many runs have a Q-table SHA different from the base run of the same identity (the reward change
   reached training).
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/review3/rl_goal_a_v4_reward_sensitivity_v1'
plan = json.loads((OUT / 'PLAN.json').read_text(encoding='utf-8'))
regimes = plan['regimes']
rows, worst, above_dp, changed = [], 0.0, [], 0
for run in plan['runs']:
    base = json.loads((ROOT / run['original_row']).read_text(encoding='utf-8'))
    for regime in regimes:
        result = base if regime == 'base' else json.loads((OUT / 'runs' / regime / run['run_id'] / 'result.json').read_text(encoding='utf-8'))
        w = regimes[regime]
        for method, m in result['metrics'].items():
            identity = w['goal'] * m['p_goal'] + w['detection'] * m['p_detected'] + w['step'] * m['expected_real_actions']
            err = abs(identity - m['return'])
            worst = max(worst, err)
            rows.append({'regime': regime, 'run_id': run['run_id'], 'method': method, 'return': m['return'], 'identity': identity, 'abs_error': err})
        if result['metrics']['q']['return'] > result['metrics']['dp']['return'] + 1e-9:
            above_dp.append(f"{regime}/{run['run_id']}")
        if regime != 'base' and result['q_sha256'] != base['q_sha256']:
            changed += 1
report = {'weight_identity_max_abs_error': worst, 'weight_identity_ok': worst < 1e-6, 'q_above_dp': above_dp,
          'runs_with_q_sha_different_from_base': changed, 'new_runs': len(plan['runs']) * (len(regimes) - 1)}
with open(OUT / 'weight_identity.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
(OUT / 'CHECKS.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
print(json.dumps(report, indent=1))
sys.exit(0 if report['weight_identity_ok'] and not above_dp else 1)

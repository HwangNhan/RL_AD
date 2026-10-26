"""V2.3 capacity audit summary - READ ONLY, no training and no environment run.

Inputs (all already on disk):
  * outputs/v2_3/capacity_audit/20261024T101537Z/capacity_audit.json  coverage diagnostics (Candidate C, seeds 36-40),
    completed in the previous session before it was interrupted; read as-is;
  * outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json      Q/DP of t1-t3 under the frozen Candidate C;
  * outputs/v2_2/extension/20261024T100057Z/extension_result.json       Q/DP of t4-t6 under the frozen Candidate C.
"""
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]

from rladpath.experiment_v2 import freeze_v22  # noqa: E402

DIAGNOSTIC = ROOT / 'outputs/v2_3/capacity_audit/20261024T101537Z/capacity_audit.json'
CONFIRMATION = ROOT / 'outputs/v2_2/tuning/20261024T092558Z/confirmation_result.json'
EXTENSION = ROOT / 'outputs/v2_2/extension/20261024T100057Z/extension_result.json'


def main():
    diagnostic = json.loads(DIAGNOSTIC.read_text(encoding='utf-8'))
    official = {}
    for c in json.loads(CONFIRMATION.read_text(encoding='utf-8'))['clusters']:
        official[c['cluster']] = ('V2.2 confirmation, seeds 21-25', c['seeds'])
    for c in json.loads(EXTENSION.read_text(encoding='utf-8'))['q_validation']:
        official[c['cluster']] = ('V2.2 structural validation, seeds 31-35', c['seeds'])
    rows = []
    for c in diagnostic['clusters']:
        source, seeds = official[c['cluster']]
        s = c['summary']
        rows.append({
            'cluster': c['cluster'], 'exact_reachable_states': c['reachable_states'], 'decision_states': c['decision_states'],
            'state_action_pairs': c['state_action_pairs'], 'mean_branching_factor': round(c['mean_branching_factor'], 3),
            'switch_states': c['switch_states'], 'training_episodes_current': diagnostic['hyperparameters']['episodes'],
            'q_table_states_mean': s['q_table_states'], 'state_coverage_mean': s['state_coverage_tried'],
            'state_action_coverage_mean': s['state_action_coverage_tried'],
            'switch_state_visits_min_mean': s['switch_visits_min'], 'switch_states_never_tried_mean': s['switch_states_never_tried'],
            'fallback_occupancy_mean_diagnostic': s['fallback_occupancy_mass'], 'q_over_dp_diagnostic_seeds_36_40': s['q_over_dp'],
            'learning_curve_q_over_dp_mean': s['learning_curve_mean'],
            'q_over_dp_current': statistics.fmean(x['q_over_dp'] for x in seeds), 'q_over_dp_current_source': source,
            'fallback_occupancy_current': statistics.fmean(x['fallback_occupancy_mass'] for x in seeds)})
    out = ROOT / 'outputs/v2_3/capacity_audit' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out.mkdir(parents=True)
    record = {'mode': 'read_only_summary', 'training_run': False,
              'inputs': {p.relative_to(ROOT).as_posix(): freeze_v22.sha256_file(p) for p in (DIAGNOSTIC, CONFIRMATION, EXTENSION)},
              'clusters': rows}
    (out / 'capacity_audit_summary.json').write_text(json.dumps(record, indent=1), encoding='utf-8')
    for r in rows:
        print(r['cluster'], r['exact_reachable_states'], r['state_action_pairs'], r['mean_branching_factor'],
              round(r['q_table_states_mean'], 1), round(r['state_coverage_mean'], 3), round(r['state_action_coverage_mean'], 3),
              r['switch_states'], r['switch_states_never_tried_mean'], round(r['fallback_occupancy_current'], 4),
              round(r['q_over_dp_current'], 3))
    print(out)


if __name__ == '__main__':
    main()
